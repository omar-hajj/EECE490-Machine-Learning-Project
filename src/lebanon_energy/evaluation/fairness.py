"""Is the ML's advantage real, or does it come from unequal information or effort?

The served method (holiday-aware Ridge plus a margin from its own recent
errors) is compared with the "same hour last week" baseline after giving the
baseline, step by step, what the ML had:

  1. last week, as before;
  2. last week, holiday-aware: on a public holiday, the most recent Sunday;
     otherwise last week, skipping a week that was a holiday (the same rule
     the model's inputs use);
  3. step 2 plus the same safety margin: the upper range of its own errors at
     that hour over the last 28 days (exactly the served margin rule).

Step 3 has the ML's information and its margin, so any difference left is
what the model itself adds. Effort is also equal: the served Ridge strength
(alpha = 1) was fixed in advance, not tuned (config/walk_forward.json).

Periods: May to August (rolling origin) and September (the test month, read
from the saved predictions; nothing is refitted). Decisions are scored with
the same generator rule and 10% reserve as everywhere else.
"""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import csv
import json
import math
from pathlib import Path
from zipfile import ZipFile

from ..data.calendar_days import load_public_holidays
from ..data.preparation import _site_records, file_sha256, hourly_means
from ..features.holidays import holiday_aware_features
from ..generators.policy import choice_errors, load_policy
from ..models.walk_forward import recent_error_margin
from .course_metrics import paired_error_z_test

SERVED, SERVED_UPPER = "ridge_holiday", "ridge_holiday_plus_recent_errors"


def read_azm_hourly(archive, end):
    """{"load": {...}, "pv": {...}} in kW for Azm, nothing at or after `end`."""
    protocol = json.loads(Path("config/baseline.json").read_text(encoding="utf-8"))
    sites = json.loads(Path("config/sites.json").read_text(encoding="utf-8"))["sites"]
    site = next(item for item in sites if item["site_id"] == "azm")
    profile = {**protocol["azm"], "validation_end_exclusive": end.isoformat()}
    counters = {"timestamp_interpretations": Counter(), "positive_intervals_seconds": Counter(),
                "reserved_or_later_rows_not_used": 0, "workbooks_read": 0, "reserved_workbooks_not_opened": []}
    with ZipFile(archive) as source:
        records = list(_site_records(source, site, profile, counters))
    hourly, _ = hourly_means(records, targets=profile["targets"], sampling_minutes=profile["sampling_minutes"], cutoff=end)
    return hourly


def last_week_holiday_aware(net, stamp, holidays):
    """The baseline given the model's holiday rule (None if the needed hour is missing)."""
    features, _ = holiday_aware_features(net, stamp, holidays)
    if features is None:
        return None
    return features["lag_24h"] if stamp.date() in holidays else features["lag_168h"]


def with_margin(net, point, first_day, end_day, quantile=0.9, window_days=28, minimum_days=7):
    """Point forecast plus the served margin rule, built only from errors known at each midnight."""
    residuals, upper, day = {}, {}, first_day
    while day < end_day:
        hours = [day + timedelta(hours=h) for h in range(24)]
        for stamp in hours:
            if stamp in point:
                margin = recent_error_margin(residuals, day, stamp.hour, quantile=quantile,
                                             window_days=window_days, minimum_days=minimum_days)
                if margin is not None:
                    upper[stamp] = point[stamp] + margin
        for stamp in hours:
            if stamp in point and stamp in net:
                residuals[stamp] = net[stamp] - point[stamp]
        day += timedelta(days=1)
    return upper


def read_predictions(path):
    rows = {}
    with Path(path).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row.get(SERVED) and row.get(SERVED_UPPER):
                rows[datetime.fromisoformat(row["timestamp_local"])] = (float(row[SERVED]), float(row[SERVED_UPPER]))
    return rows


def score(net, forecasts, uppers, policy, hours):
    generators, allowed, margin = policy
    actual = [net[h] for h in hours]
    level = math.fsum(abs(a) for a in actual) / len(actual)
    result = {"hours": len(hours)}
    for name, values in forecasts.items():
        errors = [abs(net[h] - values[h]) for h in hours]
        result[name] = {"nmae": math.fsum(errors) / len(errors) / level,
                        "forecast_alone": choice_errors(actual, [values[h] for h in hours], generators,
                                                        allowed_configurations=allowed, reserve_margin_fraction=margin)}
    for name, values in uppers.items():
        choice = choice_errors(actual, [values[h] for h in hours], generators,
                               allowed_configurations=allowed, reserve_margin_fraction=margin)
        result[name] = {"coverage": sum(net[h] <= values[h] for h in hours) / len(hours), "with_margin": choice}
    result["served_vs_baseline_with_everything"] = paired_error_z_test(
        actual, [forecasts["served_ridge"][h] for h in hours], [forecasts["last_week_holiday_aware"][h] for h in hours])
    served_safe = [net[h] <= uppers["served_with_margin"][h] for h in hours]
    baseline_safe = [net[h] <= uppers["baseline_holiday_aware_with_margin"][h] for h in hours]
    result["coverage_hours_only_served"] = sum(a and not b for a, b in zip(served_safe, baseline_safe))
    result["coverage_hours_only_baseline"] = sum(b and not a for a, b in zip(served_safe, baseline_safe))
    return result


def summary_markdown(report):
    lines = ["# Does the ML gain survive a fair baseline?", "",
             "Each step gives the 'same hour last week' baseline more of what the served model has. "
             "Undersized and oversized hours use the generator rule with the 10% reserve.", ""]
    for label, part in report["periods"].items():
        lines += [f"## {label} ({part['hours']} hours)", "",
                  "| Forecast | Information | Error (nMAE) | Undersized | Oversized | Coverage |",
                  "| --- | --- | ---: | ---: | ---: | ---: |"]
        rows = (("last_week", "last week", None), ("last_week_holiday_aware", "last week + holidays", None),
                ("baseline_holiday_aware_with_margin", "last week + holidays + safety margin", "upper"),
                ("served_ridge", "served model, no margin", None),
                ("served_with_margin", "served model + safety margin (what is served)", "upper"))
        for key, text, kind in rows:
            entry = part[key]
            if kind == "upper":
                choice, nmae, coverage = entry["with_margin"], "", f"{entry['coverage']:.1%}"
            else:
                choice, nmae, coverage = entry["forecast_alone"], f"{entry['nmae']:.1%}", ""
            lines.append(f"| {key} | {text} | {nmae} | {choice['undersized_hours']} ({choice['undersized_share']:.1%}) | "
                         f"{choice['oversized_hours']} ({choice['oversized_share']:.1%}) | {coverage} |")
        check = part["served_vs_baseline_with_everything"]
        lines += ["", f"Served model minus holiday-aware baseline, absolute error: {check['mean_difference_kw']:+.2f} kW, "
                  f"z = {check['z']:+.2f}, p = {check['p_value_two_sided']:.3f}. Hours covered by the served upper estimate "
                  f"but not the baseline's: {part['coverage_hours_only_served']}; the reverse: {part['coverage_hours_only_baseline']}.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--development", type=Path, default=Path("outputs/walk_forward/predictions.csv"))
    parser.add_argument("--test", type=Path, default=Path("outputs/final_test/predictions.csv"))
    parser.add_argument("--policy", type=Path, default=Path("config/azm_generators.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/fairness"))
    args = parser.parse_args()
    hourly = read_azm_hourly(args.archive, datetime(2026, 10, 1))
    net = {s: hourly["load"][s] - hourly["pv"][s] for s in hourly["load"].keys() & hourly["pv"].keys()}
    holidays, policy = set(load_public_holidays()), load_policy(args.policy)
    served = {**read_predictions(args.development), **read_predictions(args.test)}
    first, end = min(served).replace(hour=0), datetime(2026, 10, 1)
    plain = {s: net[s - timedelta(hours=168)] for s in served if s - timedelta(hours=168) in net}
    aware = {s: v for s in served if (v := last_week_holiday_aware(net, s, holidays)) is not None}
    aware_upper = with_margin(net, aware, first, end)
    periods = {"May to August (rolling origin)": (first, datetime(2026, 9, 1)),
               "September (test month, already opened)": (datetime(2026, 9, 1), end)}
    report = {"run_time_utc": datetime.now(timezone.utc).isoformat(), "source_sha256": file_sha256(args.archive),
              "served_alpha_fixed_in_advance": json.loads(Path("config/walk_forward.json").read_text())["ridge_alpha"],
              "periods": {}}
    for label, (start, stop) in periods.items():
        hours = sorted(s for s in served if start <= s < stop and s in net and s in plain and s in aware and s in aware_upper)
        forecasts = {"last_week": plain, "last_week_holiday_aware": aware,
                     "served_ridge": {s: served[s][0] for s in hours}}
        uppers = {"baseline_holiday_aware_with_margin": aware_upper, "served_with_margin": {s: served[s][1] for s in hours}}
        report["periods"][label] = score(net, forecasts, uppers, policy, hours)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (args.output_dir / "summary.md").write_text(summary_markdown(report), encoding="utf-8")
    print(summary_markdown(report))


if __name__ == "__main__":
    main()
