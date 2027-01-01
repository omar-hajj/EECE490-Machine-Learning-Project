"""Train the one combined model (Ridge, XGBoost, neural network) on every dataset, score it, build the bundle.

1. Evaluation (unless --skip-evaluation). For each scored building and
   month, all three algorithms are trained on the rows of every source that
   existed before that month began (calendar time, all sources), and the
   month is forecast at each midnight from earlier readings. The previous
   approach, a Ridge fitted on that building's own history alone with the
   same inputs and cutoff, and "same hour last week" are scored on the same
   hours. Both are fixed-origin (one fit per month), so the comparison is
   like for like; the official September result in FINAL_RESULTS.md used a
   nightly refit and stays the record of the old served model.
   - Validation months: Azm August 2026, Household 3 June 2025, Souraya
     October 2026.
   - Earlier test months (already opened, so post-hoc): Azm September 2026,
     Household 3 July 2025, Souraya November 1-26 2026.
2. Served bundle: all three algorithms trained on every source in full,
   except Azm from August 1 2026 on, which the Azm page replays. The served
   algorithm is the one with the lowest mean error over the 16 validation
   months of scripts/evaluate_simulated_data.py (run it first), which cover
   the whole year; without that record, over the three months above.

Margins in the evaluation come from each model's errors on the 28 days
before each forecast; for days before the month they are in-sample, which
makes the first days of a month slightly optimistic for every method alike.
"""

import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path

from ..data import combined
from ..data.calendar_days import load_public_holidays
from ..data.preparation import file_sha256
from ..data.simulation import SEED as SIMULATION_SEED, simulated_training
from ..features.recent import RecentInputs
from ..generators.policy import Generator, recommend
from .global_model import ALGORITHMS, LABELS, SIMULATED, GlobalModel, scaled_table
from .ridge import make_pipeline
from .walk_forward import recent_error_margin

AZM_SERVING_END = datetime(2026, 8, 1)
MONTHS = {
    "Azm": {"validation": (datetime(2026, 8, 1), datetime(2026, 9, 1)),
            "test": (datetime(2026, 9, 1), datetime(2026, 10, 1))},
    "Household 3": {"validation": (datetime(2025, 6, 1), datetime(2025, 7, 1)),
                    "test": (datetime(2025, 7, 1), datetime(2025, 8, 1))},
    "Souraya": {"validation": (datetime(2026, 10, 1), datetime(2026, 11, 1)),
                "test": (datetime(2026, 11, 1), datetime(2026, 11, 27))},
}
SYNTHETIC = "Synthetic community"
QUANTILE, WINDOW_DAYS, MINIMUM_DAYS = 0.9, 28, 7


def feature_rows(series, holidays):
    """[(stamp, features, actual or None)] for every hour that has its inputs."""
    rows, inputs = [], RecentInputs(series, holidays)
    stamp, end = min(series).replace(hour=0) + timedelta(days=8), max(series) + timedelta(hours=1)
    while stamp < end:
        features, _ = inputs.features(stamp)
        if features is not None:
            rows.append((stamp, features, series.get(stamp)))
        stamp += timedelta(hours=1)
    return rows


def scaled(rows):
    """(scaled inputs, scaled targets) of [(features, actual kW)]."""
    import numpy as np
    return (scaled_table([features for features, _ in rows]),
            np.array([actual / features["level_kw"] for features, actual in rows]))


def synthetic_rows(sources, cutoff, holidays):
    """Scaled training rows from Sami's synthetic community blocks, made from data before `cutoff`."""
    load, pv = combined.community_totals(sources)
    blocks = combined.synthetic_community(load, pv, cutoff)
    rows = []
    for block in blocks:
        first, inputs = min(block), RecentInputs(block, holidays)
        for hour in range(7 * 24, 14 * 24):
            stamp = first + timedelta(hours=hour)
            features, _ = inputs.features(stamp)
            if features is not None:
                rows.append((features, block[stamp]))
    return scaled(rows)


class Data:
    def __init__(self, archive, data_dir, souraya_csv):
        lebanon = set(load_public_holidays())
        self.lebanese_holidays = lebanon
        self.sources = combined.load_everything(archive, data_dir, souraya_csv)
        self.holidays = {name: (lebanon if calendar == combined.LEBANON else set())
                         for name, (_, calendar) in self.sources.items()}
        self.rows = {name: feature_rows(series, self.holidays[name])
                     for name, (series, _) in self.sources.items() if not name.startswith("_")}

        self._simulated = {}

    def series(self, name):
        return self.sources[name][0]

    def simulated(self, seed=SIMULATION_SEED):
        """Simulated buildings: made without any real reading, so the same rows serve every cutoff."""
        if seed not in self._simulated:
            self._simulated[seed] = simulated_training(seed=seed)
        return self._simulated[seed]

    def training(self, cutoff, azm_end=None, simulation_seed=SIMULATION_SEED):
        """{source: (scaled rows, scaled targets)} for every source before `cutoff` (None: everything).

        simulation_seed None leaves the simulated buildings out.
        """
        training = {}
        for name, rows in self.rows.items():
            end = cutoff or datetime.max
            if name == "Azm" and azm_end:
                end = min(end, azm_end)
            kept = [(features, actual) for stamp, features, actual in rows if stamp < end and actual is not None]
            if len(kept) < 7 * 24:
                continue
            training[name] = scaled(kept)
        synthetic_cutoff = cutoff or max(self.series("Community Municipality")) + timedelta(hours=1)
        rows, targets = synthetic_rows(self.sources, synthetic_cutoff, self.lebanese_holidays)
        if len(targets) >= 7 * 24:
            training[SYNTHETIC] = (rows, targets)
        if simulation_seed is not None:
            training[SIMULATED] = self.simulated(simulation_seed)
        return training


def generator_outcomes(actuals, uppers, policy):
    generators = [Generator(item["generator_id"], float(item["usable_capacity_kw"])) for item in policy["generators"]]
    allowed, reserve = policy["allowed_configurations"], float(policy["reserve_margin_fraction"])
    under = over = 0
    for actual, upper in zip(actuals, uppers):
        picked = recommend(max(upper, 0.0), generators, allowed_configurations=allowed,
                           reserve_margin_fraction=reserve)["selected_capacity_kw"]
        needed = recommend(max(actual, 0.0), generators, allowed_configurations=allowed,
                           reserve_margin_fraction=0.0)["selected_capacity_kw"]
        if picked is None or picked < actual:
            under += 1
        elif needed is not None and picked > needed:
            over += 1
    return under, over


def score_month(data, site, start, end, models, policy=None):
    series, rows = data.series(site), data.rows[site]
    basic = ("hour_of_week", "lag_24h", "lag_168h", "lag_24h_is_holiday")  # the previous approach's inputs
    own = [({name: f[name] for name in basic}, a) for stamp, f, a in rows if stamp < start and a is not None]
    own_ridge = make_pipeline(1.0).fit([f for f, _ in own], [a for _, a in own])
    window = [(stamp, f) for stamp, f, _ in rows if start - timedelta(days=WINDOW_DAYS) <= stamp < end]
    stamps, features = [s for s, _ in window], [f for _, f in window]
    forecasts = {"Same hour last week": {s: series.get(s - timedelta(hours=168)) for s in stamps},
                 "Own-building Ridge (previous approach)": dict(zip(stamps, map(float, own_ridge.predict([{name: f[name] for name in basic} for f in features]))))}
    for algorithm, model in models.items():
        forecasts[f"Combined {LABELS[algorithm]}"] = dict(zip(stamps, model.for_site().predict(features)))
    scored = [s for s in stamps if start <= s < end and series.get(s) is not None
              and all(f.get(s) is not None for f in forecasts.values())]
    actual = [series[s] for s in scored]
    level = math.fsum(abs(a) for a in actual) / len(actual)
    result = {"hours": len(scored), "mean_abs_net_kw": level, "methods": {}}
    for name, forecast in forecasts.items():
        errors = [series[s] - forecast[s] for s in scored]
        entry = {"mae_kw": math.fsum(abs(e) for e in errors) / len(errors),
                 "bias_kw_actual_minus_forecast": math.fsum(errors) / len(errors)}
        entry["nmae_pct"] = 100 * entry["mae_kw"] / level
        if name != "Same hour last week":
            residuals = {s: series[s] - forecast[s] for s in forecast if s in series and forecast[s] is not None}
            covered, uppers, kept = 0, [], []
            for s in scored:
                margin = recent_error_margin(residuals, s.replace(hour=0), s.hour, quantile=QUANTILE,
                                             window_days=WINDOW_DAYS, minimum_days=MINIMUM_DAYS)
                if margin is not None:
                    uppers.append(forecast[s] + margin)
                    kept.append(series[s])
                    covered += series[s] <= forecast[s] + margin
            entry["upper_coverage_pct"] = 100 * covered / len(kept) if kept else None
            if policy is not None and kept:
                under, over = generator_outcomes(kept, uppers, policy)
                entry.update(undersized_hours=under, undersized_pct=100 * under / len(kept),
                             oversized_hours=over, oversized_pct=100 * over / len(kept), sized_hours=len(kept))
        result["methods"][name] = entry
    return result


def fit_all(training, progress):
    models = {}
    for algorithm in ALGORITHMS:
        progress(f"  fitting {LABELS[algorithm]} on {sum(len(t) for _, t in training.values()):,} rows "
                 f"from {len(training)} sources")
        models[algorithm] = GlobalModel.fit(training, algorithm)
    return models


def evaluate(data, policy, progress):
    report = {}
    for period in ("validation", "test"):
        report[period] = {}
        for site, months in MONTHS.items():
            start, end = months[period]
            progress(f"{period}: {site} {start:%Y-%m-%d} to {end:%Y-%m-%d}")
            models = fit_all(data.training(start), progress)
            report[period][site] = {"start": start.isoformat(), "end_exclusive": end.isoformat(),
                                    **score_month(data, site, start, end, models, policy if site == "Azm" else None)}
    means = {algorithm: math.fsum(report["validation"][site]["methods"][f"Combined {LABELS[algorithm]}"]["nmae_pct"]
                                  for site in MONTHS) / len(MONTHS) for algorithm in ALGORITHMS}
    return report, means


def year_round_error(path):
    """{algorithm: mean nMAE} over the 16 validation months recorded by evaluate_simulated_data.py, or None."""
    if not path.is_file():
        return None
    validation = json.loads(path.read_text(encoding="utf-8"))["means"]["validation"]
    return {algorithm: validation[algorithm]["with simulated buildings"]["nmae_pct"] for algorithm in ALGORITHMS}


def summary_markdown(report, means, served, bundle_info):
    lines = ["# Combined model: results", "",
             f"Served algorithm: **{LABELS[served]}**. {bundle_info['selection_basis']}.", "",
             "| Algorithm | Mean nMAE, three months below |", "| --- | ---: |"]
    lines += [f"| {LABELS[a]} | {means[a]:.1f}% |" for a in ALGORITHMS]
    for period in ("validation", "test"):
        for site, result in report[period].items():
            lines += ["", f"## {site}, {period} ({result['start'][:10]} to {result['end_exclusive'][:10]}, "
                          f"{result['hours']} hours, mean |net load| {result['mean_abs_net_kw']:.2f} kW)", "",
                      "| Method | nMAE | MAE (kW) | Bias (kW) | Upper coverage | Undersized | Oversized |",
                      "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
            for name, m in result["methods"].items():
                coverage = f"{m['upper_coverage_pct']:.1f}%" if m.get("upper_coverage_pct") is not None else ""
                under = f"{m['undersized_pct']:.1f}%" if "undersized_pct" in m else ""
                over = f"{m['oversized_pct']:.1f}%" if "oversized_pct" in m else ""
                lines.append(f"| {name} | {m['nmae_pct']:.1f}% | {m['mae_kw']:.3f} | "
                             f"{m['bias_kw_actual_minus_forecast']:+.3f} | {coverage} | {under} | {over} |")
    lines += ["", "## Served bundle", "", f"Trained on {bundle_info['rows']:,} rows:", ""]
    lines += [f"- {name}: {rows:,} rows" for name, rows in bundle_info["sources"].items()]
    return "\n".join(lines) + "\n"


def main():
    import joblib
    from threadpoolctl import threadpool_limits

    from .serving import build

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, default=Path("../Data for EECE 490 Project.zip"))
    parser.add_argument("--data-dir", type=Path, default=Path("../Data for EECE 490 Project"),
                        help="Folder holding the community source ZIPs")
    parser.add_argument("--souraya-csv", type=Path, default=Path("outputs/new_sites/souraya_hourly.csv"))
    parser.add_argument("--config", type=Path, default=Path("config/walk_forward.json"))
    parser.add_argument("--policy", type=Path, default=Path("config/azm_generators.json"))
    parser.add_argument("--served", choices=ALGORITHMS, default=None,
                        help="Serve this algorithm; default: the lowest mean validation error")
    parser.add_argument("--year-round", type=Path, default=Path("results/simulated_data.json"))
    parser.add_argument("--skip-evaluation", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/serving"))
    parser.add_argument("--report", type=Path, default=Path("results/combined_model.json"))
    args = parser.parse_args()

    def progress(message):
        print(message, flush=True)

    configuration = json.loads(args.config.read_text(encoding="utf-8"))
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    source_sha256 = file_sha256(args.archive)
    with threadpool_limits(limits=4):
        progress("Loading every dataset")
        data = Data(args.archive, args.data_dir, args.souraya_csv)
        report, means = ({}, None) if args.skip_evaluation else evaluate(data, policy, progress)
        year_round = year_round_error(args.year_round)
        choice = year_round or means
        served = args.served or (min(choice, key=choice.get) if choice else "ridge")
        basis = ("Chosen with --served or default" if args.served or not choice else
                 "Lowest mean nMAE over 16 validation months (" + ", ".join(
                     f"{LABELS[a]} {year_round[a]:.1f}%" for a in ALGORITHMS) + ")" if year_round else
                 "Lowest mean nMAE over Azm Aug 2026, Household 3 Jun 2025, Souraya Oct 2026")
        progress(f"Serving {LABELS[served]}; fitting the final models on every source")
        training = data.training(None, azm_end=AZM_SERVING_END)
        models = fit_all(training, progress)
        info = {"rows": sum(len(t) for _, t in training.values()),
                "sources": {name: len(t) for name, (_, t) in training.items()},
                "selection_basis": basis}
        azm_parts = combined.azm_parts(args.archive, AZM_SERVING_END)
        bundle = build(azm_parts, data.lebanese_holidays, AZM_SERVING_END, configuration, policy, source_sha256,
                       models, served, info)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / "azm_bundle.joblib"
    joblib.dump(bundle, path)
    receipt = {"built_utc": datetime.now(timezone.utc).isoformat(), "served_algorithm": served,
               "azm_training_end_exclusive": AZM_SERVING_END.isoformat(), "training_rows": info["rows"],
               "training_sources": info["sources"], "model_sha256": file_sha256(path),
               "source_sha256": source_sha256, "versions": bundle["versions"], "policy_status": policy["status"]}
    (args.output_dir / "bundle.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    progress(f"Saved {path}")
    if report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps({"description": __doc__, "mean_validation_nmae_pct": means,
                                           "served_algorithm": served, "selection_basis": basis,
                                           "evaluation": report,
                                           "served_bundle": receipt}, indent=2), encoding="utf-8")
        summary = Path("outputs/combined_model/summary.md")
        summary.parent.mkdir(parents=True, exist_ok=True)
        summary.write_text(summary_markdown(report, means, served, info), encoding="utf-8")
        progress(f"Wrote {args.report} and {summary}")


if __name__ == "__main__":
    main()
