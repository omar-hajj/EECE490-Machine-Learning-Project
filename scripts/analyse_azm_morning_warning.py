"""Evaluate a simple early-morning warning on Azm pre-September data.

Run after preparing the hourly baseline and producing rolling-origin
predictions with scripts/walk_forward.py:

python scripts/analyse_azm_morning_warning.py \
  --workbook "<path to private Azm workbook.xlsx>" \
  --predictions outputs/walk_forward/predictions.csv

Per-day diagnostic rows (which contain derived meter measurements) are saved
under outputs/, which is ignored by Git. The committed result contains only
aggregate counts and metrics.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lebanon_energy.evaluation.morning_shift import build_daily_rows, score_morning_warning


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_first_0600_net(workbook: Path) -> dict:
    """Read the first available 5-minute net-load reading in each 06:00 hour."""
    wb = load_workbook(workbook, read_only=True, data_only=True)
    ws = wb.active
    iterator = ws.iter_rows(values_only=True)
    header = next(iterator)
    positions = {str(name).strip(): index for index, name in enumerate(header)}
    for required in ("Time", "Production", "Load Power"):
        if required not in positions:
            wb.close()
            raise ValueError(f"Workbook is missing required column: {required}")
    found = {}
    for row in iterator:
        stamp_value = row[positions["Time"]]
        if isinstance(stamp_value, datetime):
            stamp = stamp_value
        elif isinstance(stamp_value, str):
            try:
                stamp = datetime.fromisoformat(stamp_value.strip())
            except ValueError:
                continue
        else:
            continue
        if stamp.hour != 6:
            continue
        day = stamp.date()
        try:
            net = float(row[positions["Load Power"]]) - float(row[positions["Production"]])
        except (TypeError, ValueError):
            continue
        if day not in found or stamp < found[day][0]:
            found[day] = (stamp, net)
    wb.close()
    return found


def read_forecasts(path: Path) -> dict:
    forecasts = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            stamp_text = row.get("timestamp_local") or row.get("timestamp")
            if not stamp_text:
                raise ValueError("Predictions CSV requires timestamp_local or timestamp")
            stamp = datetime.fromisoformat(stamp_text)
            actual_text = row.get("actual")
            upper_text = row.get("ridge_holiday_plus_recent_errors")
            forecasts[stamp] = {
                "actual": float(actual_text) if actual_text not in (None, "") else None,
                "upper": float(upper_text) if upper_text not in (None, "") else None,
            }
    return forecasts



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/azm_morning_warning"))
    parser.add_argument("--summary-output", type=Path, default=Path("results/azm_morning_warning_summary.json"))
    parser.add_argument("--thresholds", type=float, nargs="+", default=[10.0, 20.0])
    args = parser.parse_args()
    records = build_daily_rows(read_first_0600_net(args.workbook), read_forecasts(args.predictions))
    dev = [r for r in records if "2026-05-01" <= r["date"] <= "2026-07-31"]
    holdout = [r for r in records if "2026-08-01" <= r["date"] <= "2026-08-31"]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.summary_output.parent.mkdir(parents=True, exist_ok=True)
    if records:
        with (args.output_dir / "daily_diagnostics.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    report = {
        "development_period": "2026-05-01 through 2026-07-31",
        "holdout_period": "2026-08-01 through 2026-08-31",
        "september_used_for_selection_or_scoring": False,
        "signal_definition": "First available 5-minute net-load reading in the 06:00 hour minus the median of prior same-weekday 06:00 readings in the preceding 28 calendar days; at least two prior observations required.",
        "risk_day_definition": "At least one available hourly actual net-load value from 07:00–10:00 exceeds the midnight upper estimate. This is an upper-estimate breach proxy, not generator undersizing.",
        "source_workbook_sha256": sha256(args.workbook),
        "presep_predictions_sha256": sha256(args.predictions),
        "eligible_days": {"development": len(dev), "holdout": len(holdout)},
        "thresholds": {
            str(th): {
                "threshold_kw": th,
                "development": score_morning_warning(dev, th),
                "holdout": score_morning_warning(holdout, th),
            } for th in args.thresholds
        },
        "interpretation": "This is a human-review warning diagnostic only. It must not change the generator schedule or be treated as a safety guarantee.",
    }
    args.summary_output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.output_dir / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["thresholds"], indent=2))


if __name__ == "__main__":
    main()
