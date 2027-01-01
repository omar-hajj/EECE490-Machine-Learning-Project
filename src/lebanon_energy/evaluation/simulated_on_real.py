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
import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import numpy as np

from ..data.simulated_year import Building
from ..models.combined_training import Data
from ..models.global_model import LABELS
from ..models.simulated_model import ALGORITHMS, SimulatedModel, encode, encode_building
from .simulated_benchmark import TRAIN, TRAINING_SHARE
from .simulated_data import AFTER, BASELINE, MEASURES, load_bands, load_policy, periods, scores


def seasonal_weather(start, hours):
    """Average Lebanese-coast temperature (C) and relative sunshine for each hour; no day-to-day information."""
    stamps = [start + timedelta(hours=h) for h in range(hours)]
    season = np.array([np.cos(2 * np.pi * (s.timetuple().tm_yday - 205) / 365) for s in stamps])
    hour = np.array([s.hour for s in stamps])
    temperature = 20 + 7 * season + 3 * np.cos(2 * np.pi * (hour - 15) / 24)
    half_day = 6 + 1.2 * season
    sky = np.maximum(np.cos(np.pi * (hour - 11.7) / (2 * half_day)), 0) * (np.abs(hour - 11.7) < half_day)
    return temperature, 0.75 * sky


def stored_weather(path, start, temperature, sun):
    """Copies of `temperature` and `sun` with the hours of an Open-Meteo CSV written over them."""
    temperature, sun = temperature.copy(), sun.copy()
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("time"))
    for row in csv.DictReader(lines[first:]):
        find = lambda name: next(v for k, v in row.items() if k.startswith(name))
        h = int((datetime.fromisoformat(row["time"]) - start) / timedelta(hours=1))
        if 0 <= h < len(sun) and find("temperature_2m") and find("shortwave_radiation"):
            temperature[h], sun[h] = float(find("temperature_2m")), min(float(find("shortwave_radiation")) / 1000, 1)
    return temperature, sun


def real_building(series, holidays, first_scored, weather_dir=None):
    start = min(series).replace(hour=0)
    days = (max(series).date() - start.date()).days + 1
    load, known = np.zeros(days * 24), np.zeros(days * 24, dtype=bool)
    for stamp, value in series.items():
        h = int((stamp - start) / timedelta(hours=1))
        load[h], known[h] = value, True
    dates = [(start + timedelta(days=d)).date() for d in range(days)]
    off = np.array([d.weekday() >= 5 or d in holidays for d in dates])
    before = known & (np.arange(days * 24) < (first_scored - start) / timedelta(hours=1))
    off_hours = np.repeat(off, 24)
    ratio = np.abs(load[before & off_hours]).mean() / np.abs(load[before & ~off_hours]).mean()
    plan = np.where(off, ratio, 1.0)
    weather = forecast = seasonal_weather(start, days * 24)
    if weather_dir:
        weather = stored_weather(weather_dir / "azm_weather_observed.csv", start, *weather)
        forecast = stored_weather(weather_dir / "azm_weather_forecast.csv", start, *forecast)
    return Building("real", start, load, known, plan / plan.max(), holidays, weather[0], forecast[0], weather[1],
                    forecast[1])


def _rows(series, holidays, first_scored, weather_dir):
    b = real_building(series, holidays, first_scored, weather_dir)
    return b.start, encode_building(b, np.ones(len(b.load), dtype=bool))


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
