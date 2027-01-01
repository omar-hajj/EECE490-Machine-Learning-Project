"""Score the simulated-only models on REAL readings, next to the app's model, on the same hours.

The models are not retrained or adjusted. What real buildings lack is filled
by rules fixed before any score was seen:

- Weather: Azm uses its stored day-ahead forecast and observed weather
  (Open-Meteo). Other buildings have none here, so they get a seasonal average
  with no day-to-day information.
- Timetable: working days are 1; weekends and public holidays get one level
  per building, the ratio of mean load on those days to working days before
  the building's first scored month.

"Noise 0.25" is the saved model of simulated_benchmark.py; "noise 1.0" is the
same model trained on simulated buildings with the full noise. The app's model
is the record of evaluate_simulated_data.py, retrained before every month on
earlier real data and simulated buildings.
"""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import numpy as np

from ..data.building_record import real_building
from ..models.combined_training import Data
from ..models.global_model import LABELS
from ..models.simulated_model import ALGORITHMS, SimulatedModel, encode, encode_building
from .simulated_benchmark import TRAIN, TRAINING_SHARE
from .simulated_data import AFTER, BASELINE, MEASURES, load_bands, load_policy, periods, scores


def _rows(series, holidays, first_scored, weather_dir, hour_ahead=False):
    b = real_building(series, holidays, first_scored, weather_dir)
    return b.start, encode_building(b, np.ones(len(b.load), dtype=bool), hour_ahead)


def _fit(algorithm, training):
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=6):
        return SimulatedModel.fit(training, algorithm)


def main():
    import joblib
    from joblib import Parallel, delayed

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, default=Path("../Data for EECE 490 Project.zip"))
    parser.add_argument("--data-dir", type=Path, default=Path("../Data for EECE 490 Project"))
    parser.add_argument("--souraya-csv", type=Path, default=Path("outputs/new_sites/souraya_hourly.csv"))
    parser.add_argument("--policy", type=Path, default=Path("config/azm_generators.json"))
    parser.add_argument("--weather", type=Path, default=Path("outputs/weather_azm"))
    parser.add_argument("--record", type=Path, default=Path("results/simulated_data.json"))
    parser.add_argument("--models", type=Path, default=Path("outputs/simulated_models/models.joblib"))
    parser.add_argument("--output", type=Path, default=Path("results/simulated_on_real.json"))
    args = parser.parse_args()
    data, policy = Data(args.archive, args.data_dir, args.souraya_csv), load_policy(args.policy)
    months = [(period, *item) for period, items in periods().items() for item in items]
    first = {}
    for _, site, start, _ in months:
        first[site] = min(first.get(site, start), start)
    with Parallel(n_jobs=6) as parallel:
        encoded = dict(zip(first, parallel(delayed(_rows)(
            data.series(s), data.holidays[s], first[s], args.weather if s == "Azm" else None) for s in first)))
        noisy = parallel(delayed(encode)(TRAIN[0], i, 1.0, TRAINING_SHARE) for i in range(TRAIN[1]))
    models = {("noise 0.25", a): m for a, m in joblib.load(args.models)["models"].items()}
    fitted = Parallel(n_jobs=3, max_nbytes=None)(delayed(_fit)(a, noisy) for a in ALGORITHMS)
    models.update({("noise 1.0", a): m for a, m in zip(ALGORITHMS, fitted)})
    app = json.loads(args.record.read_text(encoding="utf-8"))["records"]
    records, differing = [], []
    for period, site, start, end in months:
        origin, rows = encoded[site]
        low, high = ((t - origin) / timedelta(hours=1) for t in (start, end))
        k = (rows["hour"] >= low) & (rows["hour"] < high)
        recorded = [r for r in app if (r["site"], r["month"]) == (site, f"{start:%Y-%m}")
                    and r["method"] in (AFTER, BASELINE)]
        if k.sum() != recorded[0]["hours"]:
            differing.append(f"{site} {start:%Y-%m}: {k.sum()} of {recorded[0]['hours']} hours")
            continue
        part = {name: rows[name][k] for name in ("table", "extra")}
        actual, level = rows["target"][k] * rows["level"][k], rows["level"][k]
        limits = load_bands(v for s, v in data.series(site).items() if s < start)
        for (training, algorithm), model in models.items():
            forecast = (model.predict_scaled(part) * level).tolist()
            result = scores(actual.tolist(), forecast, limits, policy if site == "Azm" else None)
            records.append({"period": period, "site": site, "month": f"{start:%Y-%m}", "algorithm": algorithm,
                            "method": f"simulated only, {training}", **result})
        records += recorded
    lines = [f"Months left out (different hours): {differing}"]
    for period in ("validation", "test", "other buildings"):
        lines += ["", f"## {period}", "", "| Model | Method | " + " | ".join(MEASURES) + " |",
                  "| --- | --- |" + " ---: |" * len(MEASURES)]
        for algorithm, method in [(None, BASELINE), *((a, m) for a in ALGORITHMS for m in (
                AFTER, "simulated only, noise 0.25", "simulated only, noise 1.0"))]:
            chosen = [r for r in records if (r["period"], r["algorithm"], r["method"]) == (period, algorithm, method)]
            cells = [[r[name] for r in chosen if name in r] for name in MEASURES]
            lines.append(f"| {LABELS.get(algorithm, '')} | {method} | " + " | ".join(
                f"{np.mean(v) * (1 if name == 'nmae_pct' else 100):.1f}" if v else ""
                for name, v in zip(MEASURES, cells)) + " |")
    print("\n".join(lines))
    args.output.write_text(json.dumps({"description": __doc__, "run_time_utc": datetime.now(timezone.utc).isoformat(),
                                       "months_left_out": differing, "records": records}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
