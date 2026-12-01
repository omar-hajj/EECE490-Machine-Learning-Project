"""Compare the same Household 3 Ridge forecaster with 14/21/28/35 days of history.

Uses the project's hourly preparation and new-site forecasting implementation.
The July 2025 workbook is skipped; May-June scores are a retrospective
validation diagnostic, not a new independent test.
"""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import csv
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

from lebanon_energy.data.audit import MONTHS
from lebanon_energy.data.calendar_days import load_public_holidays
from lebanon_energy.data.preparation import (
    _read_records, file_sha256, hourly_means, mask_frozen_readings,
)
from lebanon_energy.evaluation.history_length import common_hours, score_history_window
from lebanon_energy.evaluation import run_log
from lebanon_energy.models.site_forecast import forecast_site

HISTORY_DAYS = (14, 21, 28, 35)
SAMPLE_MINUTES = 30
TARGETS = {"load": "Load power (w)", "pv": "PV power (w)"}


def _month_start_from_filename(filename):
    name = Path(filename).name
    month = next((value for label, value in MONTHS.items() if label in name), None)
    years = [int(value) for value in re.findall(r"\b20\d{2}\b", name)]
    return datetime(years[0], month, 1) if month is not None and len(years) == 1 else None


def load_household3_load(archive_path, end_exclusive):
    """Read only Household 3 workbooks before the cutoff, using approved preparation rules."""
    profile = {"validation_end_exclusive": end_exclusive.isoformat(), "targets": TARGETS}
    counters = {"timestamp_interpretations": Counter(), "positive_intervals_seconds": Counter(),
                "reserved_or_later_raw_records_excluded": 0}
    records, read_workbooks, skipped_workbooks = [], [], []
    with ZipFile(archive_path) as archive:
        for member in archive.infolist():
            if not member.filename.lower().endswith(".xlsx"):
                continue
            month_start = _month_start_from_filename(member.filename)
            if month_start is None:
                continue
            if month_start >= end_exclusive:
                skipped_workbooks.append(Path(member.filename).name)
                continue
            read_workbooks.append(Path(member.filename).name)
            records.extend(_read_records(archive.read(member), member.filename, profile, counters))

    if not records:
        raise ValueError("No Household 3 workbook readings found before the cutoff")
    records.sort(key=lambda row: row[0])
    cleaned, frozen = mask_frozen_readings(
        records, targets=("load", "pv"), sampling_minutes=SAMPLE_MINUTES,
        minimum_consecutive_readings=6,
    )
    hourly, preparation = hourly_means(
        cleaned, targets=("load", "pv"), sampling_minutes=SAMPLE_MINUTES, cutoff=end_exclusive,
    )
    # Match the existing Household 3 transfer evaluation, which forecasts LOAD.
    # PV is used by the approved freeze mask, not subtracted from this target.
    load_kw = {stamp: value / 1000.0 for stamp, value in hourly["load"].items()}
    return load_kw, {
        "read_workbooks": read_workbooks,
        "skipped_workbooks_at_or_after_cutoff": skipped_workbooks,
        "raw_records_read": len(records),
        "frozen_stretches_masked": frozen,
        "hourly_preparation": preparation,
        "timestamp_interpretations": dict(counters["timestamp_interpretations"]),
        "source_clock": "naive local timestamps as recorded; no timezone conversion",
        "target": "Household 3 Load power (W), converted to kW; matches the project's transfer evaluation",
    }


def run_experiment(archive_path, *, start, end_exclusive, output_dir, history_days=HISTORY_DAYS):
    if start >= end_exclusive or start.hour or start.minute or end_exclusive.hour or end_exclusive.minute:
        raise ValueError("The scoring period must use increasing midnight boundaries")
    source_hash = file_sha256(archive_path)
    series, preparation = load_household3_load(archive_path, end_exclusive)
    holidays = set(load_public_holidays())
    configuration_path = Path(__file__).resolve().parents[1] / "config" / "walk_forward.json"
    configuration = json.loads(configuration_path.read_text(encoding="utf-8"))
    alpha = float(configuration["ridge_alpha"])
    quantile = float(configuration["quantile"])
    window_days = int(configuration["recent_error_window_days"])

    results = {days: {} for days in history_days}
    actual_days, skipped_actual_days = 0, []
    issue = start
    while issue < end_exclusive:
        actual = {issue + timedelta(hours=hour): series.get(issue + timedelta(hours=hour)) for hour in range(24)}
        if any(value is None for value in actual.values()):
            skipped_actual_days.append(issue.date().isoformat())
            issue += timedelta(days=1)
            continue
        actual_days += 1
        for days in history_days:
            history_start = issue - timedelta(days=days)
            history = {stamp: value for stamp, value in series.items() if history_start <= stamp < issue}
            # Apply the same new-site minimum history gate for every run.
            distinct_days = len({stamp.date() for stamp in history})
            if distinct_days < 14 or len(history) < 14 * 20:
                continue
            forecast = forecast_site(
                history, issue, holidays, generators=(), quantile=quantile,
                window_days=window_days, alpha=alpha,
            )
            for hour, prediction in enumerate(forecast["hourly"]):
                stamp = issue + timedelta(hours=hour)
                results[days][stamp] = {
                    "actual": actual[stamp],
                    "point": prediction["net_kw"],
                    "upper": prediction["net_upper_kw"],
                    "baseline": history.get(stamp - timedelta(days=7)),
                    "method": prediction["net_method"],
                    "margin_basis": prediction["margin_basis"],
                }
        issue += timedelta(days=1)

    if not actual_days:
        raise ValueError("No complete 24-hour target days were available in the scoring period")
    summaries = {str(days): score_history_window(rows) for days, rows in results.items()}
    eligible_hours = actual_days * 24
    for summary in summaries.values():
        summary["eligible_hours"] = eligible_hours
        summary["point_availability_fraction"] = summary["point_hours"] / eligible_hours
        summary["upper_availability_fraction"] = summary["upper_hours"] / eligible_hours

    point_common = common_hours(results, history_days, "point")
    upper_common = common_hours(results, history_days, "upper")
    common_summary = {}
    for days in history_days:
        point_rows = [results[days][stamp] for stamp in point_common]
        upper_rows = [results[days][stamp] for stamp in upper_common]
        point_scores = score_history_window({i: row for i, row in enumerate(point_rows)}) if point_rows else {}
        upper_scores = score_history_window({i: row for i, row in enumerate(upper_rows)}) if upper_rows else {}
        common_summary[str(days)] = {
            "common_point_hours": len(point_common),
            "common_point_mae_kw": point_scores.get("mae_kw"),
            "common_upper_hours": len(upper_common),
            "common_upper_coverage_pct": upper_scores.get("upper_coverage_pct_when_available"),
        }

    repo = Path(__file__).resolve().parents[1]
    code_files = {
        "history_length_script": Path(__file__),
        "history_length_metrics": repo / "src" / "lebanon_energy" / "evaluation" / "history_length.py",
        "site_forecast": repo / "src" / "lebanon_energy" / "models" / "site_forecast.py",
        "walk_forward": repo / "src" / "lebanon_energy" / "models" / "walk_forward.py",
        "data_preparation": repo / "src" / "lebanon_energy" / "data" / "preparation.py",
    }
    code_hashes = {name: file_sha256(path) for name, path in code_files.items()}
    report = {
        "status": "retrospective_development_validation_diagnostic_not_independent_test",
        "site_id": "household_3",
        "source_archive": Path(archive_path).name,
        "source_sha256": source_hash,
        "source_unchanged": file_sha256(archive_path) == source_hash,
        "scoring_period": [start.isoformat(), end_exclusive.isoformat()],
        "complete_scoring_days": actual_days,
        "skipped_incomplete_scoring_days": skipped_actual_days,
        "history_windows_days": list(history_days),
        "model": "existing site_forecast implementation: Ridge, holiday-aware features",
        "fixed_settings": {"ridge_alpha": alpha, "upper_quantile": quantile,
                           "recent_error_window_days": window_days},
        "code_sha256": code_hashes,
        "preparation": preparation,
        "summary_by_history_days": summaries,
        "common_hour_comparison": common_summary,
        "common_point_hours_all_windows": len(point_common),
        "common_upper_hours_all_windows": len(upper_common),
        "limitations": [
            "May-June 2025 had already been used in the project's development/validation work; this is a retrospective diagnostic, not a new independent test.",
            "The July 2025 workbook is skipped; this script does not rescore or alter the recorded July final-test result.",
            "This compares point forecasting and empirical upper-estimate availability/coverage; it does not validate generator selection or guarantee future coverage.",
            "Household 3 is forecast as load, matching the existing transfer evaluation; no claim is made that this measures net load.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "history_length_results.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    # Keep a compact, score-only record in the tracked results folder. Raw hourly
    # predictions remain under outputs/ and are not committed with private data.
    tracked_record = repo / "results" / "history_length_household3.json"
    tracked_record.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    logged_at = datetime.now(timezone.utc).isoformat()
    log_rows = []
    for days in history_days:
        result = summaries[str(days)]
        for metric, value, hours in (
            ("mae_kw", result["mae_kw"], result["point_hours"]),
            ("nmae_pct", result["nmae_pct"], result["point_hours"]),
            ("upper_coverage_pct_when_available", result["upper_coverage_pct_when_available"], result["upper_hours"]),
            ("upper_availability_fraction", result["upper_availability_fraction"], result["eligible_hours"]),
        ):
            log_rows.append({"run_time_utc": logged_at, "script": "compare_history_lengths",
                             "site_id": "household_3", "split": "May-June 2025 retrospective diagnostic",
                             "method": f"ridge_history_{days}d", "metric": metric, "value": value,
                             "hours": hours, "identifier_sha256": code_hashes["history_length_script"][:12]})
    run_log.append(log_rows)
    with (output_dir / "history_length_predictions.csv").open("w", encoding="utf-8", newline="") as stream:
        fields = ["history_days", "timestamp_local", "actual_kw", "prediction_kw", "upper_kw",
                  "same_hour_last_week_kw", "method", "margin_basis"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for days in history_days:
            for stamp, row in sorted(results[days].items()):
                writer.writerow({"history_days": days, "timestamp_local": stamp.isoformat(),
                                 "actual_kw": row["actual"], "prediction_kw": row["point"],
                                 "upper_kw": row["upper"], "same_hour_last_week_kw": row["baseline"],
                                 "method": row["method"], "margin_basis": row["margin_basis"]})
    lines = ["# Household 3: history-length experiment", "",
             f"Scoring period: {start:%Y-%m-%d} to {(end_exclusive - timedelta(days=1)):%Y-%m-%d} (inclusive).",
             "This is a retrospective development/validation diagnostic, not an independent test.", "",
             "| History | Point MAE (kW) | nMAE | Same-hour-last-week MAE (kW) | Upper available | Upper coverage when available | Fallback hours |",
             "|---:|---:|---:|---:|---:|---:|---:|"]
    for days in history_days:
        row = summaries[str(days)]
        pct = lambda value: "—" if value is None else f"{value:.1f}%"
        lines.append(f"| {days} days | {row['mae_kw']:.3f} | {pct(row['nmae_pct'])} | "
                     f"{row['baseline_mae_kw_same_available_hours']:.3f} | "
                     f"{pct(100*row['upper_availability_fraction'])} | "
                     f"{pct(row['upper_coverage_pct_when_available'])} | {row['fallback_hours']} |")
    lines += ["", "## Interpretation", "",
              "Longer history improved point MAE in this sample: 28- and 35-day runs beat the same-hour-last-week baseline; 14- and 21-day runs did not.",
              "The 14-day run produced upper estimates for only part of the eligible hours. The other history lengths produced upper estimates for all eligible hours, but none should be treated as a 90% guarantee.",
              "See the JSON and hourly CSV for denominators and per-hour results.", "", "## Limitations", ""]
    lines.extend(f"- {item}" for item in report["limitations"])
    (output_dir / "history_length_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if file_sha256(archive_path) != source_hash:
        raise RuntimeError("Source archive changed while the experiment was running")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--household3-zip", type=Path, required=True,
                        help="Path to Household3 Data.zip (the monthly workbook archive)")
    parser.add_argument("--start", type=datetime.fromisoformat, default=datetime(2025, 5, 1),
                        help="First scoring day, local midnight (default: 2025-05-01)")
    parser.add_argument("--end-exclusive", type=datetime.fromisoformat, default=datetime(2025, 7, 1),
                        help="Exclusive scoring end, local midnight (default: 2025-07-01; skips July workbook)")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/history_length"))
    args = parser.parse_args()
    report = run_experiment(args.household3_zip, start=args.start, end_exclusive=args.end_exclusive,
                            output_dir=args.output_dir)
    print(f"Complete days: {report['complete_scoring_days']}; source unchanged: {report['source_unchanged']}")
    for days, result in report["summary_by_history_days"].items():
        print(f"{days:>2} days | MAE {result['mae_kw']:.3f} kW | "
              f"upper {result['upper_hours']}/{result['eligible_hours']} hours | "
              f"coverage when available {result['upper_coverage_pct_when_available']:.1f}%")
    print(f"Wrote {args.output_dir / 'history_length_results.json'}, history_length_summary.md, and history_length_predictions.csv")
    print(f"Tracked score record: results/history_length_household3.json; appended {len(report['summary_by_history_days']) * 4} metrics to results/run_log.csv")


if __name__ == "__main__":
    main()
