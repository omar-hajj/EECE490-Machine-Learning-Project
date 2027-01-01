"""Forecast the COMING HOUR instead of the coming day, and score it on simulated and real readings.

As each hour begins, the forecast uses every reading up to that moment. This
is an easier task than the day-ahead plan: it can correct a unit choice during
the day, but it cannot plan tomorrow. Do not compare its scores with
day-ahead scores as if they were the same task.

The three models are trained on simulated buildings only, with the settings of
simulated_model.py plus the latest readings. "Blend" is the mean of their
forecasts. Baseline: the latest reading, repeated.

Real validation months chose the design (one hour ahead, noise 0.25, blend).
The test months, the community meters and the simulated test buildings were
scored after that. Weather and timetable of real buildings: simulated_on_real.py.
"""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import numpy as np

from ..data.simulated_year import NOISE
from ..features.look_alike import NAMES
from ..models.coming_hour import MODEL_FILE, TASK
from ..models.combined_training import Data
from ..models.global_model import LABELS
from ..models.simulated_model import ALGORITHMS, SimulatedModel, encode
from .simulated_benchmark import MEASURES, MINIMUM_HOURS, band_scores, bands
from .simulated_data import periods
from .simulated_on_real import _rows

TRAIN, TRAINING_SHARE, TEST = (11, 240), 0.1, (2029, 80)  # (seed, buildings)
LEFT_OUT = {("Azm", "2026-05"), ("Souraya", "2026-07")}  # as in simulated_on_real.py
BASELINE, BLEND = "Latest reading repeated", "Blend of the three"
KEYS = ("table", "extra", "target", "level", "limits")


def score(forecast, rows):
    size = (np.abs(rows["target"]) * rows["level"]).sum()
    return {"nmae": float((np.abs(forecast - rows["target"]) * rows["level"]).sum() / size),
            **{name: float(value) for name, value in band_scores(
                bands(rows["target"], rows["limits"]), bands(forecast, rows["limits"])).items()}}


def _fit_and_predict(algorithm, training, groups):
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=6):
        model = SimulatedModel.fit(training, algorithm)
        return model, [model.predict_scaled(rows) for _, rows in groups]


def main():
    import joblib
    from joblib import Parallel, delayed

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, default=Path("../Data for EECE 490 Project.zip"))
    parser.add_argument("--data-dir", type=Path, default=Path("../Data for EECE 490 Project"))
    parser.add_argument("--souraya-csv", type=Path, default=Path("outputs/new_sites/souraya_hourly.csv"))
    parser.add_argument("--weather", type=Path, default=Path("outputs/weather_azm"))
    parser.add_argument("--output", type=Path, default=Path("results/hour_ahead.json"))
    parser.add_argument("--models", type=Path, default=Path("outputs/serving") / MODEL_FILE)
    args = parser.parse_args()
    data = Data(args.archive, args.data_dir, args.souraya_csv)
    months = [(period, *item) for period, items in periods().items() for item in items]
    first = {}
    for _, site, start, _ in months:
        first[site] = min(first.get(site, start), start)
    with Parallel(n_jobs=8) as parallel:
        real = dict(zip(first, parallel(delayed(_rows)(
            data.series(s), data.holidays[s], first[s], args.weather if s == "Azm" else None, True) for s in first)))
        training = parallel(delayed(encode)(TRAIN[0], i, NOISE, TRAINING_SHARE, True) for i in range(TRAIN[1]))
        unseen = parallel(delayed(encode)(TEST[0], i, NOISE, 1.0, True) for i in range(TEST[1]))
    groups = []
    for period, site, start, end in months:
        origin, rows = real[site]
        low, high = ((t - origin) / timedelta(hours=1) for t in (start, end))
        k = (rows["hour"] >= low) & (rows["hour"] < high)
        if (site, f"{start:%Y-%m}") not in LEFT_OUT:
            groups.append(({"period": f"real, {period}", "site": site, "month": f"{start:%Y-%m}"},
                           {name: rows[name][k] for name in KEYS}))
    for index, rows in enumerate(unseen):
        for month in range(1, 13):
            k = rows["month"] == month
            if k.sum() >= MINIMUM_HOURS:
                groups.append(({"period": "simulated", "site": f"{rows['family']} {index}", "month": str(month)},
                               {name: rows[name][k] for name in KEYS}))
    fitted = Parallel(n_jobs=3, max_nbytes=None)(delayed(_fit_and_predict)(a, training, groups) for a in ALGORITHMS)
    records = []
    for i, (labels, rows) in enumerate(groups):
        forecasts = {BASELINE: rows["extra"][:, len(NAMES)],
                     **{LABELS[a]: predictions[i] for a, (_, predictions) in zip(ALGORITHMS, fitted)}}
        forecasts[BLEND] = np.mean([forecasts[LABELS[a]] for a in ALGORITHMS], axis=0)
        records += [{**labels, "method": method, **score(f, rows)} for method, f in forecasts.items()]
    means = {}
    for period in dict.fromkeys(r["period"] for r in records):
        print(f"\n## {period}\n\n| Method | " + " | ".join(MEASURES) + " |\n| --- |" + " ---: |" * len(MEASURES))
        means[period] = {}
        for method in (BASELINE, *(LABELS[a] for a in ALGORITHMS), BLEND):
            chosen = [r for r in records if (r["period"], r["method"]) == (period, method)]
            means[period][method] = {name: float(np.mean([r[name] for r in chosen])) for name in MEASURES}
            print(f"| {method} | " + " | ".join(f"{100 * v:.1f}%" for v in means[period][method].values()) + " |")
    args.output.write_text(json.dumps({
        "description": __doc__, "run_time_utc": datetime.now(timezone.utc).isoformat(), "training": TRAIN,
        "noise": NOISE, "simulated_test": TEST, "means": means, "records": records}, indent=2), encoding="utf-8")
    args.models.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"models": {a: m for a, (m, _) in zip(ALGORITHMS, fitted)}, "task": TASK,
                 "data": "simulated only"}, args.models)


if __name__ == "__main__":
    main()
