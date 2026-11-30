"""Evaluate the project's method on a new site's hourly data (first use: the Souraya building).

Nothing is changed for the new site. The split mirrors Azm's:
  development  the first months, used for every comparison and for choosing tuned settings;
  test         the last month (November 2026 for Souraya), scored once, after the choices are fixed.

Three questions are answered:
  1. Daily rolling origin with the fixed settings of config/walk_forward.json: how do the
     baselines, Ridge, XGBoost and the upper estimates do month by month, test month included?
  2. The tuning procedure (models/tuning.py grid, selected on development folds only) against
     the untuned Ridge on the test month: does the tuning carry over to a third site?
  3. Against the site's own commercial forecast (Victron's day-ahead consumption total, logged
     at midnight): who forecasts the day's energy better?
"""

import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path

from ..data.calendar_days import load_public_holidays
from ..models.walk_forward import POINT_METHODS, UPPER_METHODS, run, summarize
from .course_metrics import paired_error_z_test, regression_metrics
from .transfer_test import CURRENT, select, test as score_test_month


def read_site(path):
    """{target: {timestamp: kW}} and the Victron day-ahead total (kWh) logged in each midnight hour."""
    series, victron = {"load": {}, "net": {}}, {}
    with Path(path).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["complete"] != "True" or row["load_w"] in ("", None):
                continue
            stamp = datetime.fromisoformat(row["timestamp_local"])
            load = float(row["load_w"]) / 1000
            series["load"][stamp] = load
            if row.get("pv_w") not in ("", None):
                series["net"][stamp] = load - float(row["pv_w"]) / 1000
            if stamp.hour == 0 and row.get("victron_day_forecast_wh") not in ("", None):
                victron[stamp.date()] = float(row["victron_day_forecast_wh"]) / 1000
    return series, victron


def daily_totals(values):
    """{date: kWh} for days with all 24 hours present."""
    days = {}
    for stamp, value in values.items():
        days.setdefault(stamp.date(), []).append(value)
    return {day: math.fsum(parts) for day, parts in days.items() if len(parts) == 24}


def victron_comparison(series, table, victron, start, end):
    """Day's energy: Victron's forecast, our Ridge (sum of 24 hourly forecasts) and last week's day."""
    actual = daily_totals({s: v for s, v in series.items() if start <= s < end})
    ridge = daily_totals({s: e["ridge_holiday"] for s, e in table.items()
                          if start <= s < end and e.get("ridge_holiday") is not None})
    last_week = {day: actual_week for day in actual
                 if (actual_week := daily_totals(series).get(day - timedelta(days=7))) is not None}
    days = sorted(day for day in actual if day in ridge and day in victron and day in last_week)
    if not days:
        return None
    truth = [actual[d] for d in days]
    lagged = {d: victron.get(d + timedelta(days=1)) for d in days}
    same_day_error = math.fsum(abs(victron[d] - actual[d]) for d in days) / len(days)
    paired = [d for d in days if lagged[d] is not None]
    next_day_error = math.fsum(abs(lagged[d] - actual[d]) for d in paired) / len(paired) if paired else None
    return {"days": len(days), "first_day": days[0].isoformat(), "last_day": days[-1].isoformat(),
            "mean_actual_kwh": math.fsum(truth) / len(truth),
            "victron_alignment_check_mae_kwh": {"logged_on_the_day": same_day_error, "logged_the_next_midnight": next_day_error},
            "victron": regression_metrics(truth, [victron[d] for d in days]),
            "ridge": regression_metrics(truth, [ridge[d] for d in days]),
            "last_week": regression_metrics(truth, [last_week[d] for d in days]),
            "ridge_vs_victron": paired_error_z_test(truth, [ridge[d] for d in days], [victron[d] for d in days])}


def months(first_day, end, test_start):
    periods = {"All development months": (first_day, test_start)}
    month = first_day
    while month < end:
        following = (month.replace(day=1) + timedelta(days=32)).replace(day=1)
        periods[f"{month:%B %Y}" + (" (test)" if month >= test_start else "")] = (month, min(following, end))
        month = following
    return periods


def evaluate(series, victron, holidays, configuration, test_start, end):
    first_day = min(series).replace(hour=0) + timedelta(days=16)
    table = run(series, holidays, configuration, first_day, end)
    summary = summarize(table, None, configuration["quantile"], months(first_day, end, test_start))
    chosen, selection = select(series, holidays, first_day, test_start)
    test_month = score_test_month(series, holidays, {"untuned": CURRENT, "tuned": chosen}, test_start, end)
    return table, {"first_origin": first_day.isoformat(), "rolling_origin": summary,
                   "tuning": {"selection": selection, "test_month": test_month},
                   "victron_development": victron_comparison(series, table, victron, first_day, test_start),
                   "victron_test": victron_comparison(series, table, victron, test_start, end)}


def summary_markdown(site, report):
    lines = [f"# {site}: the project's method on a new site", "",
             f"Development: {report['first_origin'][:10]} to {report['test_start'][:10]}. "
             f"Test: {report['test_start'][:10]} to {report['end_exclusive'][:10]}, opened once.", ""]
    for target, part in report["targets"].items():
        lines += [f"## Target: {target}", ""]
        for label, section in part["rolling_origin"]["periods"].items():
            lines += [f"### {label} ({section['hours']} hours, mean {section['mean_actual_net_kw']:.2f} kW)", "",
                      "| Method | nMAE | Largest error (kW) |", "| --- | ---: | ---: |"]
            lines += [f"| {m} | {e['nmae']:.1%} | {e['largest_error_kw']:.1f} |" for m, e in section["point"].items()]
            lines += ["", "| Upper estimate | Coverage |", "| --- | ---: |"]
            lines += [f"| {m} | {e['quantile_scores']['empirical_hourly_coverage']:.1%} |" for m, e in section["upper"].items()]
            lines.append("")
        tuning = part["tuning"]
        chosen, test = tuning["selection"]["selected"], tuning["test_month"]
        lines += ["### Tuning: selected on development folds, scored on the test month", "",
                  f"Selected: {chosen['model']}, alpha {chosen['alpha']:.3g}, features '{chosen['features']}' "
                  f"(development MAE {chosen['mean_fold_mae']:.3f} kW against {tuning['selection']['current']['mean_fold_mae']:.3f} untuned).", "",
                  "| Test month | MAE (kW) | nMAE | MBE (kW) | Upper coverage |", "| --- | ---: | ---: | ---: | ---: |"]
        for name, m in test["methods"].items():
            coverage = m.get("upper_coverage")
            lines.append(f"| {name} | {m['mae']:.3f} | {m['nmae']:.1%} | {m['mbe']:+.3f} | {'' if coverage is None else f'{coverage:.1%}'} |")
        check = test.get("tuned_vs_untuned")
        if check:
            lines += ["", f"Tuned minus untuned absolute error: {check['mean_difference_kw']:+.3f} kW, z = {check['z']:+.2f}, "
                      f"p = {check['p_value_two_sided']:.3f}."]
        lines.append("")
        for key, title in (("victron_development", "development"), ("victron_test", "test")):
            comparison = part.get(key)
            if not comparison:
                continue
            lines += [f"### Day's energy against Victron's forecast ({title}, {comparison['days']} days, "
                      f"mean {comparison['mean_actual_kwh']:.1f} kWh)", "",
                      "| Forecast of the day's kWh | MAE (kWh) | nMAE | MBE (kWh) |", "| --- | ---: | ---: | ---: |"]
            for name in ("victron", "ridge", "last_week"):
                m = comparison[name]
                lines.append(f"| {name} | {m['mae']:.1f} | {m['nmae']:.1%} | {m['mbe']:+.1f} |")
            z = comparison["ridge_vs_victron"]
            lines += ["", f"Ridge minus Victron absolute error: {z['mean_difference_kw']:+.1f} kWh, z = {z['z']:+.2f}, "
                      f"p = {z['p_value_two_sided']:.3f} (negative favours Ridge).", ""]
    return "\n".join(lines)


def main():
    from threadpoolctl import threadpool_limits

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hourly", type=Path, default=Path("outputs/new_sites/souraya_hourly.csv"))
    parser.add_argument("--site-name", default="Souraya building")
    parser.add_argument("--test-start", type=datetime.fromisoformat, default=datetime(2026, 11, 1))
    parser.add_argument("--config", type=Path, default=Path("config/walk_forward.json"))
    parser.add_argument("--targets", nargs="+", default=["load", "net"])
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/new_sites/souraya_evaluation"))
    args = parser.parse_args()
    series, victron = read_site(args.hourly)
    configuration = json.loads(args.config.read_text(encoding="utf-8"))
    holidays = set(load_public_holidays())
    end = max(series["load"]).replace(hour=0)  # last complete day is excluded if partial
    end = end + timedelta(days=1) if all(end + timedelta(hours=h) in series["load"] for h in range(24)) else end
    report = {"run_time_utc": datetime.now(timezone.utc).isoformat(), "site": args.site_name,
              "test_start": args.test_start.isoformat(), "end_exclusive": end.isoformat(), "targets": {}}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with threadpool_limits(limits=1):
        for target in args.targets:
            table, part = evaluate(series[target], victron if target == "load" else {}, holidays, configuration,
                                   args.test_start, end)
            report["first_origin"] = part.pop("first_origin")
            report["targets"][target] = part
            columns = ["timestamp_local", "actual", *POINT_METHODS, *UPPER_METHODS]
            with (args.output_dir / f"predictions_{target}.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=columns)
                writer.writeheader()
                for stamp, entry in sorted(table.items()):
                    writer.writerow({"timestamp_local": stamp.isoformat(), **{c: entry.get(c) for c in columns[1:]}})
            print(f"Evaluated {target}", flush=True)
    (args.output_dir / "results.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    (args.output_dir / "summary.md").write_text(summary_markdown(args.site_name, report), encoding="utf-8")
    print(summary_markdown(args.site_name, report))


if __name__ == "__main__":
    main()
