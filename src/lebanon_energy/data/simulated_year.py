"""Simulated buildings over 14 months, with what an operator could know the evening before.

Used by models/simulated_model.py, which is trained and tested on simulated
buildings only. Same eight kinds of building and random drawing as
simulation.py, plus two things known at midnight: the building's timetable
(closures and breaks announced in advance) and a day-ahead weather forecast
with a realistic error (about 1 C; cloudiness +-0.12).

`noise` scales everything nobody can know in advance: hour-to-hour noise,
day-to-day variation, unannounced closures, supply cuts, random appliances.
It largely decides how high any score can be, so it is always reported. The
default, 0.25, gives "same hour last week" an error of about 13%, a little
more regular than the Azm campus in May (14.6%) and August (17.3%). The
homes in this project are far less regular (about 50%).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from .simulation import FAMILIES, _activity, _autoregressive, _bump, _weekday_factors

DAYS, NOISE = 426, 0.25
LEVEL_CHANGES_PER_DAY = 1 / 120  # lasting changes of the load level, not announced


@dataclass
class Building:
    family: str
    start: datetime
    load: np.ndarray          # net load, kW, one value per hour
    known: np.ndarray         # False where the meter has a gap
    plan: np.ndarray          # timetable: planned activity of each day, 1 = busiest weekday
    holidays: set
    temperature: np.ndarray
    temperature_forecast: np.ndarray
    sun: np.ndarray           # relative sunshine, 0 to 1
    sun_forecast: np.ndarray


def _levels(rng, days, size):
    path = np.zeros(days)
    for _ in range(rng.poisson(LEVEL_CHANGES_PER_DAY * days)):
        first, length = int(rng.integers(5, days)), int(rng.choice([1, 1, 3, 7, 14]))
        path += rng.normal(0, size) * np.clip((np.arange(days) - first + 1) / length, 0, 1)
    return np.exp(np.clip(path, -1.2, 1.2))


def simulate(seed, index, noise=NOISE, days=DAYS):
    """Building number `index` of the set `seed`; the same arguments always give the same building."""
    rng = np.random.default_rng([seed, index])
    family = FAMILIES[index % len(FAMILIES)]
    start = datetime(2024, 1, 1) + timedelta(days=int(rng.integers(0, 366)))
    hour, day = np.tile(np.arange(24), days), np.repeat(np.arange(days), 24)
    dates = [start + timedelta(days=i) for i in range(days)]
    season = np.array([np.cos(2 * np.pi * (d.timetuple().tm_yday - 205) / 365) for d in dates])

    # Timetable: weekday pattern, announced holidays and breaks.
    factors = _weekday_factors(rng, family)
    plan = factors[[d.weekday() for d in dates]].copy()
    announced = rng.random(days) < rng.uniform(0, 0.04)
    plan[announced] = factors[6]
    for _ in range(rng.integers(0, {"school": 3, "office": 1, "factory": 1}.get(family, 0) + 1)):
        first = int(rng.integers(0, days))
        plan[first:first + int(rng.integers(7, 50))] *= rng.uniform(0.1, 0.7)

    # What really happens: unannounced closures, daily variation, lasting level changes.
    working = plan.copy()
    working[rng.random(days) < rng.uniform(0, 0.02) * noise] *= rng.uniform(0.05, 0.6)
    working *= np.exp(_autoregressive(rng, days, rng.uniform(0.2, 0.9), rng.uniform(0.02, 0.2) * noise))
    shape = _activity(rng, family, (hour + np.repeat(rng.normal(0, rng.uniform(0, 0.5) * noise, days), 24)) % 24)
    if family not in ("home", "apartments", "always_on", "pumping") and rng.random() < 0.3:
        shape = np.maximum(shape, rng.uniform(0.1, 0.4) * _bump(hour, rng.uniform(18, 22), 2))
    active = shape * (working * _levels(rng, days, 0.35))[day]
    load = rng.uniform(0.05, 0.8) * _levels(rng, days, 0.14)[day] + active

    # Weather, its forecast, cooling and heating.
    daily = rng.uniform(15, 21) + rng.uniform(5, 9) * season + _autoregressive(rng, days, 0.75, rng.uniform(1, 3))
    temperature = daily[day] + rng.uniform(2, 5) * np.cos(2 * np.pi * (hour - 15) / 24)
    temperature_forecast = temperature + rng.normal(0, 1.2, days)[day]
    presence = rng.uniform(0, 0.4) + shape * working[day]
    load += rng.uniform(0, 0.09) * np.maximum(temperature - rng.uniform(21, 26), 0) * presence
    load += rng.uniform(0, 0.05) * np.maximum(rng.uniform(10, 16) - temperature, 0) * presence

    # Hourly noise, random appliances, supply cuts.
    low, high = {"home": (0.15, 0.6), "apartments": (0.08, 0.25)}.get(family, (0.03, 0.2))
    load *= np.exp(_autoregressive(rng, len(load), rng.uniform(0, 0.8), rng.uniform(low, high) * noise))
    if family == "home" or rng.random() < 0.3:
        load += (rng.random(len(load)) < rng.uniform(0.01, 0.12) * noise) * rng.exponential(
            rng.uniform(0.2, 1.2), len(load))
    if rng.random() < 0.1 * noise:
        cut = (rng.random(days) < 0.3)[day] & (np.abs(hour - rng.integers(0, 24)) < rng.integers(1, 4))
        load[cut] *= rng.uniform(0, 0.3)

    # Solar at half of the buildings; some do not export.
    half_day, noon = 6 + 1.2 * season[day], rng.uniform(11.7, 12.7)
    sky = np.maximum(np.cos(np.pi * (hour + 0.5 - noon) / (2 * half_day)), 0) * (np.abs(hour + 0.5 - 12.2) < half_day)
    clear = rng.beta(rng.uniform(2, 8), rng.uniform(0.8, 2.5), days)
    clear_forecast = np.clip(clear + rng.normal(0, 0.12, days), 0, 1)
    if rng.random() < 0.5:
        load -= (rng.uniform(0.2, 3.0) * load.mean() * sky ** rng.uniform(1, 1.6) * clear[day]
                 * np.clip(rng.normal(1, 0.12 * noise, len(load)), 0.3, 1.3))
        if rng.random() < 0.4:
            load = np.maximum(load, 0.02 * np.abs(load).mean())

    known = rng.random(len(load)) >= rng.uniform(0, 0.02)
    load *= np.exp(rng.uniform(np.log(0.3), np.log(300)))
    return Building(family, start, load, known, plan / factors.max(), {dates[i].date() for i in np.flatnonzero(announced)},
                    temperature, temperature_forecast, sky * clear[day], sky * clear_forecast[day])
