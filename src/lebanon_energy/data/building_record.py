"""A real building in the form the simulated-only models read: what it lacks is filled by fixed rules.

Weather: a seasonal average unless stored weather is given. Timetable:
working days are 1; weekends and public holidays get one level, the ratio of
mean load on those days to working days.
"""

import csv
from datetime import datetime, timedelta

import numpy as np

from .simulated_year import Building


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
    """Building record of hourly readings {hour: kW}; the timetable is learned from readings before `first_scored`."""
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
    off_load, working_load = np.abs(load[before & off_hours]), np.abs(load[before & ~off_hours])
    ratio = off_load.mean() / working_load.mean() if len(off_load) and working_load.sum() > 0 else 1.0
    plan = np.where(off, ratio, 1.0)
    weather = forecast = seasonal_weather(start, days * 24)
    if weather_dir:
        weather = stored_weather(weather_dir / "azm_weather_observed.csv", start, *weather)
        forecast = stored_weather(weather_dir / "azm_weather_forecast.csv", start, *forecast)
    return Building("real", start, load, known, plan / plan.max(), holidays, weather[0], forecast[0], weather[1],
                    forecast[1])
