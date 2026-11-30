"""Acceptance check: is the generator advice worth using, against what the operator does today?

The condition (stated in ACCEPTANCE.md, with its justification):
  A  safety:  hours where the advised unit is below the actual load (undersized) <= 1% of hours;
  B  value:   hours with a larger unit than needed (oversized) below the operator's share on the same hours;
  C  continuity: with the meter feed missing, every hour still gets a plan.

Inputs are saved results only: the hour-by-hour backtest tables (served rule with
its 10% reserve and 3-hour minimum run), the hourly generator table for May-August,
and, for September, the operator's generator status read from the source ZIP
(the operator's choices, not a model). No model is refitted.
"""

import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from ..data.preparation import file_sha256
from ..generators.capacity import hourly_generator_table, read_records

UNDERSIZED_LIMIT = 0.01
SENSITIVITY = (0.005, 0.01, 0.02, 0.03)


def read_backtest(path):
    rows = {}
    with Path(path).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["verdict"]:
                rows[datetime.fromisoformat(row["timestamp_local"])] = row
    return rows


def operator_table(rows):
    """{timestamp: configuration} for hours where one configuration ran the whole hour."""
    return {datetime.fromisoformat(r["timestamp_local"]) if isinstance(r["timestamp_local"], str) else r["timestamp_local"]:
            r["configuration"] for r in rows if r["configuration"] not in ("mixed", "none", "", None)}


def count_no_generator(rows, start):
    """Whole hours from `start` in which the status columns show no generator running."""
    return sum(1 for r in rows if r["configuration"] == "none" and datetime.fromisoformat(str(r["timestamp_local"])) >= start)


def outcome(backtest, hours, capacities, operator=None):
    """Shares of undersized and oversized hours for the served rule and, if given, the operator."""
    count = len(hours)
    rule = {"hours": count,
            "undersized": sum(backtest[h]["verdict"] == "undersized" for h in hours),
            "oversized": sum(backtest[h]["verdict"] == "oversized" for h in hours)}
    rule.update(undersized_share=rule["undersized"] / count, oversized_share=rule["oversized"] / count)
    result = {"rule": rule}
    if operator is not None:
        under = over = 0
        for h in hours:
            ran = math.fsum(capacities[u] for u in operator[h].split("+"))
            actual, needed = max(float(backtest[h]["actual_kw"]), 0.0), float(backtest[h]["needed_capacity_kw"])
            under += ran < actual
            over += ran >= actual and ran > needed
        result["operator"] = {"hours": count, "undersized": under, "oversized": over,
                              "undersized_share": under / count, "oversized_share": over / count}
    return result


def verdict(part, continuity):
    rule, operator = part["rule"], part.get("operator")
    checks = {"A_undersized_at_most_1pct": rule["undersized_share"] <= UNDERSIZED_LIMIT,
              "B_less_oversizing_than_operator": None if operator is None else rule["oversized_share"] < operator["oversized_share"],
              "C_every_hour_planned_without_meter_data": continuity}
    known = [value for value in checks.values() if value is not None]
    return {**checks, "passes": all(known) and None not in checks.values(),
            "sensitivity_A": {f"{limit:.1%}": rule["undersized_share"] <= limit for limit in SENSITIVITY}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--policy", type=Path, default=Path("config/azm_generators.json"))
    parser.add_argument("--development", type=Path, default=Path("outputs/walk_forward/backtest.csv"))
    parser.add_argument("--test", type=Path, default=Path("outputs/final_test/backtest.csv"))
    parser.add_argument("--hourly-generators", type=Path, default=Path("outputs/generators/azm_hourly_generators.csv"))
    parser.add_argument("--missing-inputs", type=Path, default=Path("outputs/missing_inputs/results.json"))
    parser.add_argument("--output", type=Path, default=Path("results/acceptance_azm.json"))
    args = parser.parse_args()
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    capacities = {g["generator_id"]: float(g["usable_capacity_kw"]) for g in policy["generators"]}
    sites = json.loads(Path("config/sites.json").read_text(encoding="utf-8"))["sites"]
    azm = next(s for s in sites if s["site_id"] == "azm")
    with args.hourly_generators.open(encoding="utf-8", newline="") as stream:
        operator = operator_table(list(csv.DictReader(stream)))
    september_rows, _ = hourly_generator_table(read_records(args.archive, azm, datetime(2026, 10, 1)))
    operator.update({stamp: config for stamp, config in operator_table(september_rows).items() if stamp >= datetime(2026, 9, 1)})
    no_generator_september = count_no_generator(september_rows, datetime(2026, 9, 1))
    missing = json.loads(args.missing_inputs.read_text(encoding="utf-8"))["scenarios"]
    continuity = all(entry["hours_without_forecast"] == 0 for name, entry in missing.items() if name.endswith("|with_fallback"))

    development, test = read_backtest(args.development), read_backtest(args.test)
    periods = {
        "May-August (rolling origin)": (development, [h for h in development if h < datetime(2026, 9, 1)]),
        "September (test)": (test, list(test)),
        "September days 1-7 (start of term)": (test, [h for h in test if h.day <= 7]),
        "September days 8-30": (test, [h for h in test if h.day > 7]),
    }
    report = {"run_time_utc": datetime.now(timezone.utc).isoformat(), "undersized_limit": UNDERSIZED_LIMIT,
              "condition_written": "2026-11-30, after the September test had been opened (see ACCEPTANCE.md)",
              "source_sha256": file_sha256(args.archive),
              "september_hours_with_no_generator_running": no_generator_september, "periods": {}}
    for label, (table, hours) in periods.items():
        hours = sorted(hours)
        shared = [h for h in hours if h in operator]
        part = {"all_scored_hours": outcome(table, hours, capacities),
                "hours_with_one_operator_configuration": outcome(table, shared, capacities, operator)}
        part["verdict"] = verdict(part["hours_with_one_operator_configuration"], continuity)
        report["periods"][label] = part
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("September hours with no generator running (excluded from the operator comparison):", no_generator_september)
    for label, part in report["periods"].items():
        rule = part["all_scored_hours"]["rule"]
        same = part["hours_with_one_operator_configuration"]
        print(f"{label}: rule undersized {rule['undersized']}/{rule['hours']} ({rule['undersized_share']:.1%}), "
              f"oversized {rule['oversized_share']:.1%} | on {same['rule']['hours']} operator hours: rule over "
              f"{same['rule']['oversized_share']:.1%}, operator over {same['operator']['oversized_share']:.1%}, "
              f"operator under {same['operator']['undersized']} | passes {part['verdict']['passes']} "
              f"{ {k: v for k, v in part['verdict'].items() if k.startswith(('A_', 'B_'))} }")


if __name__ == "__main__":
    main()
