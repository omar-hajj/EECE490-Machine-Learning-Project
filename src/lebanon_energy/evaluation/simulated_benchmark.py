"""Train the three simulated-only models and score them on simulated buildings they have never seen.

Every score here comes from SIMULATED readings. It says how well the models
forecast buildings like the simulated ones, not how well they would do in a
real building.

- Training, tuning and test buildings use different seeds (no building is
  shared). Settings were chosen on the tuning buildings; the test buildings
  were scored once, after everything was fixed.
- Each building is scored per calendar month (12 months), then averaged.
- Bands: each hour is low, medium or high, cut at the terciles of the
  building's readings before the month. Accuracy is the share of hours in the
  right band; precision, recall and F1 are macro averages over the bands.
- The test is repeated at higher noise, without retraining, because the noise
  chosen for the simulation largely decides the scores.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from ..data.simulated_year import NOISE
from ..data.simulation import FAMILIES
from ..models.global_model import LABELS
from ..models.simulated_model import ALGORITHMS, SETTINGS, SimulatedModel, encode

TRAIN, TUNING, TEST = (11, 160), (12, 40), (2027, 80)  # (seed, buildings)
TRAINING_SHARE, MINIMUM_HOURS = 0.12, 200
NOISE_LEVELS = (0.25, 0.5, 1.0)
LAST_WEEK = "Same hour last week"
MEASURES = ("nmae", "accuracy", "precision", "recall", "f1")


def bands(values, limits):
    return (values >= limits[:, 0]).astype(int) + (values >= limits[:, 1]).astype(int)


def band_scores(actual, forecast):
    """Accuracy and macro precision, recall and F1 over the bands that occur."""
    counts = np.zeros((3, 3))
    np.add.at(counts, (actual, forecast), 1)
    precision, recall, f1 = [], [], []
    for c in range(3):
        if counts[c].sum():
            p = counts[c, c] / counts[:, c].sum() if counts[:, c].sum() else 0.0
            r = counts[c, c] / counts[c].sum()
            precision.append(p), recall.append(r), f1.append(2 * p * r / (p + r) if p + r else 0.0)
    return {"accuracy": np.trace(counts) / counts.sum(), "precision": np.mean(precision), "recall": np.mean(recall),
            "f1": np.mean(f1)}


def score(predict, buildings):
    records = []
    for index, b in enumerate(buildings):
        forecast = predict(b)
        for month in range(1, 13):
            k = b["month"] == month
            if k.sum() < MINIMUM_HOURS:
                continue
            kw = b["level"][k]
            error = (np.abs(forecast[k] - b["target"][k]) * kw).sum() / (np.abs(b["target"][k]) * kw).sum()
            records.append({"building": index, "family": b["family"], "month": month, "nmae": float(error),
                            **{name: float(value) for name, value in band_scores(
                                bands(b["target"][k], b["limits"][k]), bands(forecast[k], b["limits"][k])).items()}})
    return records


def mean(records, **match):
    chosen = [r for r in records if all(r[key] == value for key, value in match.items())]
    return {name: float(np.mean([r[name] for r in chosen])) for name in MEASURES}


def _cells(values):
    return " | ".join(f"{100 * values[name]:.1f}%" for name in MEASURES)


def summary_markdown(result):
    header = ["| Model | Error (nMAE) | Accuracy | Precision | Recall | F1 |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    lines = ["# Simulated-only models, scored on unseen simulated buildings", "", "**Simulated readings only.**", ""]
    for noise, methods in result["by_noise"].items():
        lines += [f"## Noise {noise}", "", *header, *(f"| {name} | {_cells(v)} |" for name, v in methods.items()), ""]
    for title, key in (("Calendar month", "by_month"), ("Kind of building", "by_family")):
        lines += [f"## {title} (noise {NOISE}): error / F1", "", f"| {title} | " + " | ".join(LABELS.values()) + " |",
                  "| --- | ---: | ---: | ---: |"]
        lines += [f"| {name} | " + " | ".join(f"{100 * v[a]['nmae']:.1f}% / {100 * v[a]['f1']:.1f}%" for a in LABELS.values())
                  + " |" for name, v in result[key].items()] + [""]
    return "\n".join(lines)


def _fit_and_score(algorithm, training, tests):
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=6):
        model = SimulatedModel.fit(training, algorithm)
        return model, {noise: score(model.predict_scaled, buildings) for noise, buildings in tests.items()}


def main():
    import joblib
    from joblib import Parallel, delayed

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tuning", action="store_true", help="Score the tuning buildings and save nothing")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--output", type=Path, default=Path("results/simulated_benchmark.json"))
    parser.add_argument("--models", type=Path, default=Path("outputs/simulated_models/models.joblib"))
    parser.add_argument("--summary", type=Path, default=Path("outputs/simulated_models/summary.md"))
    args = parser.parse_args()
    seed, count = TUNING if args.tuning else TEST
    levels = (NOISE,) if args.tuning else NOISE_LEVELS
    tasks = [(TRAIN[0], i, NOISE, TRAINING_SHARE) for i in range(TRAIN[1])]
    tasks += [(seed, i, noise, 1.0) for noise in levels for i in range(count)]
    encoded = Parallel(n_jobs=args.jobs)(delayed(encode)(*task) for task in tasks)
    training, rest = encoded[:TRAIN[1]], encoded[TRAIN[1]:]
    tests = {noise: rest[i * count:(i + 1) * count] for i, noise in enumerate(levels)}
    fitted = Parallel(n_jobs=3, max_nbytes=None)(delayed(_fit_and_score)(a, training, tests) for a in ALGORITHMS)
    records = {LAST_WEEK: {noise: score(lambda b: b["table"][:, 0], group) for noise, group in tests.items()},
               **{LABELS[a]: scores for a, (_, scores) in zip(ALGORITHMS, fitted)}}
    split = lambda key, values: {str(v): {name: mean(r[NOISE], **{key: v}) for name, r in records.items()} for v in values}
    result = {"description": __doc__, "run_time_utc": datetime.now(timezone.utc).isoformat(), "data": "simulated only",
              "noise": NOISE, "training": TRAIN, "training_rows": sum(len(b["target"]) for b in training),
              "scored_buildings": (seed, count), "settings": SETTINGS,
              "by_noise": {str(noise): {name: mean(r[noise]) for name, r in records.items()} for noise in levels},
              "by_month": split("month", range(1, 13)), "by_family": split("family", FAMILIES)}
    print(summary_markdown(result))
    if args.tuning:
        return
    for path in (args.output, args.models, args.summary):
        path.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    args.summary.write_text(summary_markdown(result), encoding="utf-8")
    joblib.dump({"models": {a: model for a, (model, _) in zip(ALGORITHMS, fitted)}, "noise": NOISE,
                 "data": "simulated only"}, args.models)


if __name__ == "__main__":
    main()
