"""One model trained on all sites together, against one model per site.

Sites: Azm (campus, 2026), Household 3 (home, 2024-25), Souraya (building, 2026).
Target: hourly load in kW at every site.

- Each site's load and its history inputs are divided by the site's average
  load over its development period, so sites of very different size share
  one model. Forecasts are multiplied back before scoring, in kW.
- Inputs are the same for every model: same hour yesterday and last week
  (holiday-aware), hour of the week, a yesterday-was-a-holiday flag, the
  extra features of models/tuning.py, and the site's name (a constant for a
  per-site model, a real input for the pooled one).
- Strict timing: a forecast for a day learns only from rows that existed at
  that midnight, at any site. Household 3 ended in July 2025, so it is
  training data for every 2026 forecast, but its own months cannot be
  helped by the 2026 sites and are not scored here.
- Settings: Ridge strength chosen on each site's last development month
  (Azm August, Souraya October), separately for the per-site and the pooled
  model; XGBoost uses the fixed settings of config/walk_forward.json.
- The test months (Azm September, Souraya November) were opened before this
  experiment, so their scores here are a comparison, not a new clean test.
"""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
from zipfile import ZipFile

from ..data.calendar_days import load_public_holidays
from ..data.preparation import _site_records, file_sha256, hourly_means
from ..evaluation.course_metrics import paired_error_z_test, regression_metrics
from ..features.holidays import holiday_aware_features
from .tuning import FEATURE_SETS, extra_features

EXTRAS = FEATURE_SETS["all extras"]
SCALED = ("lag_24h", "lag_168h", *EXTRAS)
ALPHAS = (1.0, 10.0, 100.0, 300.0, 1000.0)
METHODS = ("last_week", "own_ridge", "own_xgboost", "pooled_ridge", "pooled_xgboost")
SCORED_SITES = {
    "azm": {"development": (datetime(2026, 8, 1), datetime(2026, 9, 1)),
            "test": (datetime(2026, 9, 1), datetime(2026, 10, 1))},
    "souraya": {"development": (datetime(2026, 10, 1), datetime(2026, 11, 1)),
                "test": (datetime(2026, 11, 1), datetime(2026, 11, 27))},
}
TEST_START = {"azm": datetime(2026, 9, 1), "household_3": datetime(2025, 7, 1), "souraya": datetime(2026, 11, 1)}


def read_azm_load(archive, sites, protocol, end):
    site = next(item for item in sites if item["site_id"] == "azm")
    profile = {**protocol["azm"], "validation_end_exclusive": end.isoformat()}
    counters = {"timestamp_interpretations": Counter(), "positive_intervals_seconds": Counter(),
                "reserved_or_later_rows_not_used": 0, "workbooks_read": 0, "reserved_workbooks_not_opened": []}
    with ZipFile(archive) as source:
        records = list(_site_records(source, site, profile, counters))
    hourly, _ = hourly_means(records, targets=profile["targets"], sampling_minutes=profile["sampling_minutes"], cutoff=end)
    return hourly["load"]


def load_sites(archive, souraya_csv):
    from ..evaluation.new_site import read_site
    from ..evaluation.transfer_test import read_load

    protocol = json.loads(Path("config/baseline.json").read_text(encoding="utf-8"))
    sites = json.loads(Path("config/sites.json").read_text(encoding="utf-8"))["sites"]
    household, _ = read_load(archive, sites, protocol, datetime(2025, 8, 1))
    return {"azm": read_azm_load(archive, sites, protocol, datetime(2026, 10, 1)),
            "household_3": {stamp: value / 1000 for stamp, value in household.items()},
            "souraya": read_site(souraya_csv)[0]["load"]}


def site_scale(series, test_start):
    values = [value for stamp, value in series.items() if stamp < test_start]
    return math.fsum(values) / len(values)


def feature_table(all_series, holidays):
    """Rows of (site, timestamp, features with history scaled, scaled target or None, scale)."""
    rows = []
    for site, series in all_series.items():
        scale = site_scale(series, TEST_START[site])
        stamp, end = min(series).replace(hour=0) + timedelta(days=8), max(series) + timedelta(hours=1)
        while stamp < end:
            features, _ = holiday_aware_features(series, stamp, holidays)
            extras = extra_features(series, stamp, holidays, EXTRAS) if features is not None else None
            if features is not None and extras is not None:
                values = {**features, **extras, "site": site}
                for name in SCALED:
                    values[name] = values[name] / scale
                actual = series.get(stamp)
                rows.append((site, stamp, values, None if actual is None else actual / scale, scale))
            stamp += timedelta(hours=1)
    return rows


def ridge(alpha):
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return lambda: make_pipeline(StandardScaler(), Ridge(alpha=alpha, solver="cholesky"))


def boosted(parameters):
    from xgboost import XGBRegressor
    return lambda: XGBRegressor(objective="reg:squarederror", tree_method="hist", n_jobs=1, random_state=42,
                                min_child_weight=5, reg_lambda=1, **parameters)


class Table:
    def __init__(self, rows):
        import numpy as np
        from sklearn.feature_extraction import DictVectorizer

        self.sites = np.array([r[0] for r in rows])
        self.stamps = [r[1] for r in rows]
        self.times = np.array([r[1].timestamp() for r in rows])
        self.matrix = DictVectorizer(sparse=False).fit_transform([r[2] for r in rows])
        self.observed = np.array([r[3] is not None for r in rows])
        self.target = np.array([r[3] if r[3] is not None else 0.0 for r in rows])
        self.scale = np.array([r[4] for r in rows])

    def forecast(self, site, first_day, end_day, make_model, pooled):
        """{timestamp: kW}: each day refitted on rows that existed at its midnight."""
        predictions, day = {}, first_day
        while day < end_day:
            before = (self.times < day.timestamp()) & self.observed
            train = before if pooled else before & (self.sites == site)
            today = (self.sites == site) & (self.times >= day.timestamp()) & (self.times < (day + timedelta(days=1)).timestamp())
            if today.any() and train.sum() >= 200:
                model = make_model().fit(self.matrix[train], self.target[train])
                indices = today.nonzero()[0]
                for index, value in zip(indices, model.predict(self.matrix[today])):
                    predictions[self.stamps[index]] = float(value) * self.scale[index]
            day += timedelta(days=1)
        return predictions


def score(series, forecasts, start, end):
    hours = sorted(s for s in series if start <= s < end and s - timedelta(hours=168) in series
                   and all(s in f for f in forecasts.values()))
    actual = [series[s] for s in hours]
    methods = {"last_week": regression_metrics(actual, [series[s - timedelta(hours=168)] for s in hours])}
    for name, values in forecasts.items():
        methods[name] = regression_metrics(actual, [values[s] for s in hours])
    best_own = min(("own_ridge", "own_xgboost"), key=lambda name: methods[name]["mae"])
    best_pooled = min(("pooled_ridge", "pooled_xgboost"), key=lambda name: methods[name]["mae"])
    check = paired_error_z_test(actual, [forecasts[best_pooled][s] for s in hours], [forecasts[best_own][s] for s in hours])
    return {"hours": len(hours), "mean_load_kw": math.fsum(actual) / len(actual), "methods": methods,
            "best_own": best_own, "best_pooled": best_pooled, "pooled_vs_own": check}


def run(all_series, holidays, xgboost_parameters, progress=print):
    table = Table(feature_table(all_series, holidays))
    report = {"rows": int(len(table.stamps)), "rows_by_site": dict(Counter(table.sites.tolist())), "sites": {}}
    for site, windows in SCORED_SITES.items():
        dev_start, dev_end = windows["development"]
        chosen = {}
        for pooled in (False, True):
            search = {}
            for alpha in ALPHAS:
                predictions = table.forecast(site, dev_start, dev_end, ridge(alpha), pooled)
                hours = [s for s in predictions if s in all_series[site]]
                search[alpha] = math.fsum(abs(all_series[site][s] - predictions[s]) for s in hours) / len(hours)
            chosen["pooled" if pooled else "own"] = {"alpha": min(search, key=search.get), "development_mae_by_alpha": search}
            progress(f"{site}: {'pooled' if pooled else 'own'} Ridge alpha {chosen['pooled' if pooled else 'own']['alpha']}")
        result = {"ridge_selection": chosen}
        for split, (start, end) in windows.items():
            forecasts = {"own_ridge": table.forecast(site, start, end, ridge(chosen["own"]["alpha"]), False),
                         "pooled_ridge": table.forecast(site, start, end, ridge(chosen["pooled"]["alpha"]), True),
                         "own_xgboost": table.forecast(site, start, end, boosted(xgboost_parameters), False),
                         "pooled_xgboost": table.forecast(site, start, end, boosted(xgboost_parameters), True)}
            result[split] = score(all_series[site], forecasts, start, end)
            progress(f"{site}: scored {split}")
        report["sites"][site] = result
    return report


def summary_markdown(report):
    names = {"last_week": "Same hour last week", "own_ridge": "Per-site Ridge", "own_xgboost": "Per-site XGBoost",
             "pooled_ridge": "Pooled Ridge (all sites)", "pooled_xgboost": "Pooled XGBoost (all sites)"}
    lines = ["# One model for all sites, against one model per site", "",
             f"Training rows: {report['rows']:,} ({', '.join(f'{s} {n:,}' for s, n in report['rows_by_site'].items())}). "
             "Target: hourly load, kW. A forecast learns only from rows that existed at its midnight.", ""]
    for site, result in report["sites"].items():
        selection = result["ridge_selection"]
        lines += [f"## {site}", "", f"Ridge strength chosen on the development month: per-site {selection['own']['alpha']:g}, "
                  f"pooled {selection['pooled']['alpha']:g}.", ""]
        for split in ("development", "test"):
            part = result[split]
            label = "development month (used to choose the Ridge strength)" if split == "development" else \
                "test month (already opened once; a comparison, not a new clean test)"
            lines += [f"### {label}: {part['hours']} hours, mean {part['mean_load_kw']:.1f} kW", "",
                      "| Method | MAE (kW) | nMAE | MBE (kW) |", "| --- | ---: | ---: | ---: |"]
            for method in METHODS:
                m = part["methods"][method]
                lines.append(f"| {names[method]} | {m['mae']:.2f} | {m['nmae']:.1%} | {m['mbe']:+.2f} |")
            check = part["pooled_vs_own"]
            lines += ["", f"Best pooled ({names[part['best_pooled']]}) minus best per-site ({names[part['best_own']]}) "
                      f"absolute error: {check['mean_difference_kw']:+.3f} kW, z = {check['z']:+.2f}, "
                      f"p = {check['p_value_two_sided']:.3f} (negative favours pooling).", ""]
    return "\n".join(lines)


def main():
    from threadpoolctl import threadpool_limits

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, required=True, help="The original data ZIP (Azm and Household 3)")
    parser.add_argument("--souraya", type=Path, default=Path("outputs/new_sites/souraya_hourly.csv"))
    parser.add_argument("--config", type=Path, default=Path("config/walk_forward.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/pooled"))
    args = parser.parse_args()
    source_sha = file_sha256(args.archive)
    all_series = load_sites(args.archive, args.souraya)
    xgboost_parameters = json.loads(args.config.read_text(encoding="utf-8"))["xgboost"]
    with threadpool_limits(limits=1):
        report = run(all_series, set(load_public_holidays()), xgboost_parameters)
    report.update({"run_time_utc": datetime.now(timezone.utc).isoformat(), "source_sha256": source_sha,
                   "source_unchanged": file_sha256(args.archive) == source_sha,
                   "souraya_sha256": file_sha256(args.souraya), "test_period_scored_before": True})
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "results.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    (args.output_dir / "summary.md").write_text(summary_markdown(report), encoding="utf-8")
    print(summary_markdown(report))


if __name__ == "__main__":
    main()
