"""All three combined models in every month that can be scored, with and without the simulated buildings.

Only real readings are scored. For each building and month the three algorithms are trained on every
source's rows from before the month, once without and once with the
simulated buildings (data/simulation.py), and the month is forecast at each
midnight. Repeated with several simulation and network seeds.

Precision, recall and F1 need classes, and these models forecast kW, so the
forecast is turned into two decisions:

- load band (every building): low, medium or high, cut at the terciles of
  that building's own readings before the month;
- generator choice (Azm): the smallest allowed configuration covering the
  forecast plus the 10% reserve, against the one the actual load needed.

Both are macro averages over the classes that occur (course_metrics.confusion):
a class needed in 2 hours counts as much as one needed in 700. "F1 by hours"
weights each class by the hours it was needed instead.

- Validation: 16 building-months of the three main buildings. Together they
  cover every calendar month; they chose the settings.
- Test: the last month of each main building, read after the settings were
  fixed. They had been opened earlier in the project, so these scores are
  post-hoc, not a fresh test.
- Other buildings: five community meters, February to July 2025, scored for
  the first time after the settings were fixed. Their earlier months are in
  the training data, as for any building.
"""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from ..data.combined import COMMUNITY_SOURCES
from ..data.simulation import BUILDINGS, SEED
from ..generators.policy import load_policy, recommend
from ..models.combined_training import MONTHS, Data
from ..models.global_model import ALGORITHMS, LABELS, SIMULATED_SHARE, GlobalModel
from .course_metrics import confusion, regression_metrics

VALIDATION = [*(("Azm", 2026, month) for month in (5, 6, 7, 8)),
              ("Household 3", 2024, 9), ("Household 3", 2024, 12),
              *(("Household 3", 2025, month) for month in (1, 2, 3, 4, 5, 6)),
              *(("Souraya", 2026, month) for month in (7, 8, 9, 10))]
OTHER = [(f"Community {site}", 2025, month) for site in COMMUNITY_SOURCES for month in (2, 3, 4, 5, 6, 7)]
PERIODS = ("validation", "test", "other buildings")
BANDS = ("low", "medium", "high")
REPEATS = 2
BEFORE, AFTER, BASELINE = "without simulated buildings", "with simulated buildings", "same hour last week"
MEASURES = ("nmae_pct", "band_precision", "band_recall", "band_f1", "band_f1_by_hours", "generator_precision",
            "generator_recall", "generator_f1", "generator_f1_by_hours")


def periods():
    whole = lambda months: [(site, datetime(year, month, 1), datetime(year + month // 12, month % 12 + 1, 1))
                            for site, year, month in months]
    return {"validation": whole(VALIDATION), "test": [(site, *months["test"]) for site, months in MONTHS.items()],
            "other buildings": whole(OTHER)}


def load_bands(history):
    """The two cut points (kW) that split past readings into equal thirds."""
    ordered = sorted(history)
    return ordered[len(ordered) // 3], ordered[2 * len(ordered) // 3]


def band(value, cuts):
    return BANDS[(value >= cuts[0]) + (value >= cuts[1])]


def f1_by_hours(matrix):
    classes = matrix["per_class"].values()
    return math.fsum(c["needed_hours"] * (c["f1"] or 0.0) for c in classes) / sum(c["needed_hours"] for c in classes)


def scores(actual, forecast, cuts, policy=None):
    matrix = confusion([band(v, cuts) for v in actual], [band(v, cuts) for v in forecast], list(BANDS))
    regression = regression_metrics(actual, forecast)
    result = {"hours": len(actual), "mae_kw": regression["mae"], "nmae_pct": 100 * regression["nmae"],
              "band_precision": matrix["macro_precision"], "band_recall": matrix["macro_recall"],
              "band_f1": matrix["macro_f1"], "band_f1_by_hours": f1_by_hours(matrix)}
    if policy:
        generators, allowed, reserve = policy
        capacities = {g.generator_id: g.usable_capacity_kw for g in generators}
        classes = sorted({math.fsum(capacities[name] for name in units) for units in allowed})

        def pick(value, margin):
            chosen = recommend(max(value, 0.0), generators, allowed_configurations=allowed,
                               reserve_margin_fraction=margin)["selected_capacity_kw"]
            return classes[-1] if chosen is None else chosen

        matrix = confusion([pick(v, 0.0) for v in actual], [pick(v, reserve) for v in forecast], classes)
        result.update(generator_precision=matrix["macro_precision"], generator_recall=matrix["macro_recall"],
                      generator_f1=matrix["macro_f1"], generator_f1_by_hours=f1_by_hours(matrix))
    return result


def score_period(data, site, start, end, model, policy):
    """Scores of `model` (None: same hour last week) on the hours every method can forecast."""
    series = data.series(site)
    window = [(features, actual) for stamp, features, actual in data.rows[site]
              if start <= stamp < end and actual is not None]
    rows, actual = [f for f, _ in window], [a for _, a in window]
    forecast = ([f["lag_168h"] for f in rows] if model is None
                else model.for_site().predict(rows))
    return scores(actual, forecast, load_bands(v for s, v in series.items() if s < start),
                  policy if site == "Azm" else None)


_DATA = {}


def _job(inputs, policy_path, algorithm, cutoff, repeat, simulated, targets):
    """One fit, scored on every (period, site, start, end) that shares its cutoff. Data is loaded once per process."""
    from threadpoolctl import threadpool_limits

    if inputs not in _DATA:
        _DATA[inputs] = Data(*inputs)
    data = _DATA[inputs]
    with threadpool_limits(limits=4):
        training = data.training(cutoff, simulation_seed=SEED + repeat if simulated else None)
        model = GlobalModel.fit(training, algorithm, seed=repeat)
        return [{"period": period, "site": site, "month": f"{start:%Y-%m}", "algorithm": algorithm,
                 "method": AFTER if simulated else BEFORE, "repeat": repeat,
                 **score_period(data, site, start, end, model, load_policy(policy_path))}
                for period, site, start, end in targets]


def average(records, **match):
    """Mean of every measure over the matching records."""
    chosen = [r for r in records if all(r[key] == value for key, value in match.items())]
    return {name: math.fsum(r[name] for r in chosen if name in r) / count
            for name in MEASURES if (count := sum(name in r for r in chosen))}


def summary_markdown(records):
    lines = ["# Simulated buildings: effect on the three models", "",
             "Real months only. Means over months and repeats. P / R / F1 are macro averages.", ""]
    for period in PERIODS:
        lines += [f"## {period.capitalize()}", "",
                  "| Model | Training | nMAE | Band P | Band R | Band F1 | F1 by hours | Azm generator P | R | F1 | F1 by hours |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        rows = [("Same hour last week", "none", average(records, period=period, method=BASELINE))]
        rows += [(LABELS[a], method, average(records, period=period, algorithm=a, method=method))
                 for a in ALGORITHMS for method in (BEFORE, AFTER)]
        for name, method, m in rows:
            lines.append(f"| {name} | {method} | {m['nmae_pct']:.1f}% | " + " | ".join(
                f"{100 * m[k]:.1f}%" if k in m else "" for k in MEASURES[1:]) + " |")
        lines += ["", "| Building, month | Model | nMAE before | after | Band F1 before | after | Generator F1 before | after |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for site, month in dict.fromkeys((r["site"], r["month"]) for r in records if r["period"] == period):
            for a in ALGORITHMS:
                old, new = (average(records, period=period, site=site, month=month, algorithm=a, method=method)
                            for method in (BEFORE, AFTER))
                generator = [f"{100 * m['generator_f1']:.1f}%" if "generator_f1" in m else "" for m in (old, new)]
                lines.append(f"| {site}, {month} | {LABELS[a]} | {old['nmae_pct']:.1f}% | {new['nmae_pct']:.1f}% | "
                             f"{100 * old['band_f1']:.1f}% | {100 * new['band_f1']:.1f}% | {generator[0]} | {generator[1]} |")
        lines.append("")
    return "\n".join(lines)


def main():
    from joblib import Parallel, delayed

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, default=Path("../Data for EECE 490 Project.zip"))
    parser.add_argument("--data-dir", type=Path, default=Path("../Data for EECE 490 Project"))
    parser.add_argument("--souraya-csv", type=Path, default=Path("outputs/new_sites/souraya_hourly.csv"))
    parser.add_argument("--policy", type=Path, default=Path("config/azm_generators.json"))
    parser.add_argument("--jobs", type=int, default=3, help="Parallel fits; each needs about 3 GB of memory")
    parser.add_argument("--output", type=Path, default=Path("results/simulated_data.json"))
    parser.add_argument("--summary", type=Path, default=Path("outputs/simulated_data/summary.md"))
    args = parser.parse_args()

    inputs = (args.archive, args.data_dir, args.souraya_csv)
    by_cutoff = {}
    for period, months in periods().items():
        for site, start, end in months:
            by_cutoff.setdefault(start, []).append((period, site, start, end))
    tasks = [(algorithm, cutoff, repeat, simulated, targets)
             for algorithm in ALGORITHMS for repeat in range(REPEATS) for simulated in (False, True)
             for cutoff, targets in by_cutoff.items()
             # Ridge without simulated rows does not depend on any seed.
             if repeat == 0 or simulated or algorithm != "ridge"]
    found = Parallel(n_jobs=args.jobs, verbose=5)(delayed(_job)(inputs, args.policy, *task) for task in tasks)
    data = Data(*inputs)
    records = [{"period": period, "site": site, "month": f"{start:%Y-%m}", "algorithm": None, "method": BASELINE,
                "repeat": 0, **score_period(data, site, start, end, None, load_policy(args.policy))}
               for targets in by_cutoff.values() for period, site, start, end in targets]
    records += [record for group in found for record in group]
    means = {period: {BASELINE: average(records, period=period, method=BASELINE),
                      **{a: {method: average(records, period=period, algorithm=a, method=method)
                             for method in (BEFORE, AFTER)} for a in ALGORITHMS}} for period in PERIODS}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "description": __doc__, "run_time_utc": datetime.now(timezone.utc).isoformat(),
        "simulated_buildings": BUILDINGS, "simulated_share_of_weight": SIMULATED_SHARE,
        "simulated_rows": len(data.simulated()[1]), "means": means, "records": records}, indent=2), encoding="utf-8")
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(summary_markdown(records), encoding="utf-8")
    print(summary_markdown(records))


if __name__ == "__main__":
    main()
