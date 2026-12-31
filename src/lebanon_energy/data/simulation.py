"""Simulated buildings for training the combined model: many kinds, none a copy of a real one.

Each building is written from first principles as hourly net load in kW:
occupancy, appliances or machines, cooling and heating driven by simulated
weather, solar, closures, level changes, meter noise and gaps. No real
reading is used, so nothing can leak from a scored month. Every parameter is
drawn from a wide range for every building, so no single pattern repeats.

Simulated rows are training data only. They are never used to score a model.
How the number of buildings and their weight were chosen: SIMULATED_DATA.md.
"""

from datetime import date, datetime, timedelta

FAMILIES = ("home", "apartments", "school", "office", "shop", "factory", "always_on", "pumping")
BUILDINGS, SEED = 160, 2026
SCALE_DAYS = (21, 84)  # history used for a simulated building's scale, in days


def _bump(hour, centre, width):
    import numpy as np
    distance = np.abs((hour - centre + 12) % 24 - 12)
    return np.exp(-0.5 * (distance / width) ** 2)


def _open_hours(hour, start, end, ramp):
    """0 when closed, 1 when open, with a ramp of about `ramp` hours at each end."""
    import numpy as np
    return 1 / (1 + np.exp(-(hour - start) / ramp)) * 1 / (1 + np.exp((hour - end) / ramp))


def _autoregressive(rng, count, persistence, deviation):
    """Stationary AR(1) noise with the given standard deviation."""
    import numpy as np
    shocks = rng.normal(0, deviation * np.sqrt(1 - persistence ** 2), count)
    values = np.empty(count)
    values[0] = rng.normal(0, deviation)
    for i in range(1, count):
        values[i] = persistence * values[i - 1] + shocks[i]
    return values


def level_path(rng, days, strength=1.0):
    """Daily multiplier with 0 to 4 lasting level changes, up or down, sudden or gradual."""
    import numpy as np
    path = np.zeros(days)
    for _ in range(rng.integers(0, 5)):
        first, length = int(rng.integers(5, days)), int(rng.choice([1, 1, 3, 7, 14]))
        change = rng.normal(0, 0.35 * strength)
        path += change * np.clip((np.arange(days) - first + 1) / length, 0, 1)
    return np.exp(np.clip(path, -1.4, 1.4))


def _weekday_factors(rng, family):
    import numpy as np
    factors = np.ones(7)
    if family in ("home", "apartments"):
        factors[5:] = rng.uniform(0.85, 1.35, 2)
    elif family == "shop":
        factors[5], factors[6] = rng.uniform(0.9, 1.5), rng.choice([0.05, rng.uniform(0.3, 1.2)])
    elif family in ("always_on", "pumping"):
        factors[5:] = rng.uniform(0.7, 1.1, 2)
    else:
        factors[5] = rng.choice([0.03, rng.uniform(0.3, 0.7), 1.0], p=[0.45, 0.35, 0.2])
        factors[6] = rng.choice([0.03, rng.uniform(0.1, 0.5)], p=[0.85, 0.15])
        if rng.random() < 0.2:
            factors[4] = rng.uniform(0.4, 0.9)
    return factors * rng.uniform(0.92, 1.08, 7)


def _activity(rng, family, hour):
    """Shape of one working day by hour of day, about 0 to 1."""
    import numpy as np
    if family in ("home", "apartments"):
        shape = (rng.uniform(0.1, 0.8) * _bump(hour, rng.uniform(6, 9), rng.uniform(0.8, 2))
                 + rng.uniform(0, 0.6) * _bump(hour, rng.uniform(12, 15), rng.uniform(1, 2.5))
                 + _bump(hour, rng.uniform(18, 22), rng.uniform(1.2, 3)))
    elif family == "always_on":
        shape = 0.6 + rng.uniform(0, 0.4) * _bump(hour, rng.uniform(10, 17), rng.uniform(3, 6))
    elif family == "pumping":
        shape = np.zeros_like(hour, dtype=float)
        for _ in range(rng.integers(1, 4)):
            start = rng.uniform(0, 22)
            shape = np.maximum(shape, _open_hours(hour, start, start + rng.uniform(2, 7), 0.15))
    else:
        opening = {"school": (6.5, 8.5), "office": (7, 9.5), "shop": (8, 11), "factory": (5, 8)}[family]
        length = {"school": (5.5, 9.5), "office": (7, 11), "shop": (8, 14), "factory": (8, 17)}[family]
        start = rng.uniform(*opening)
        shape = _open_hours(hour, start, start + rng.uniform(*length), rng.uniform(0.15, 0.9))
        shape = shape * (1 + rng.uniform(-0.35, 0.5) * _bump(hour, start + rng.uniform(0.5, 6), rng.uniform(0.7, 2.5)))
        if rng.random() < 0.4:
            shape = shape * (1 - rng.uniform(0.1, 0.5) * _bump(hour, rng.uniform(12, 13.5), 0.7))
    return shape


def simulate_building(rng, family, strength=1.0, solar=0.5, largest_solar=3.0):
    """(net load {hour: kW}, set of holiday dates known in advance) for one random building."""
    import numpy as np

    days = int(rng.integers(63, 141))
    start = datetime(2024, 1, 1) + timedelta(days=int(rng.integers(0, 1000)))
    hour, day = np.tile(np.arange(24), days), np.repeat(np.arange(days), 24)
    dates = [(start + timedelta(days=i)) for i in range(days)]
    weekday = np.array([d.weekday() for d in dates])
    season = np.array([np.cos(2 * np.pi * (d.timetuple().tm_yday - 205) / 365) for d in dates])  # +1 in late July

    # Days: weekday pattern, announced holidays, unannounced closures, one long break, slow drift.
    factors = _weekday_factors(rng, family)
    working = factors[weekday].copy()
    announced = rng.random(days) < rng.uniform(0, 0.04)
    working[announced] = factors[6]
    working[rng.random(days) < rng.uniform(0, 0.02)] *= rng.uniform(0.05, 0.6)
    closes = {"school": 0.7, "office": 0.25, "factory": 0.3}.get(family, 0.15)
    if rng.random() < closes:
        first, length = int(rng.integers(0, days)), int(rng.integers(7, 50))
        working[first:first + length] *= rng.uniform(0.1, 0.7)
    working *= np.exp(_autoregressive(rng, days, rng.uniform(0.2, 0.9), rng.uniform(0.02, 0.2)))
    level = level_path(rng, days, strength)

    # Activity, moved a little from day to day.
    shape = _activity(rng, family, (hour + np.repeat(rng.normal(0, rng.uniform(0, 0.5), days), 24)) % 24)
    if family not in ("home", "apartments", "always_on", "pumping") and rng.random() < 0.3:
        shape = np.maximum(shape, rng.uniform(0.1, 0.4) * _bump(hour, rng.uniform(18, 22), 2))
    base = rng.uniform(0.05, 0.8)
    load = base * level_path(rng, days, 0.4 * strength)[day] + shape * (working * level)[day]

    # Cooling and heating follow simulated weather.
    temperature = (rng.uniform(15, 21) + rng.uniform(5, 9) * season + _autoregressive(rng, days, 0.75, rng.uniform(1, 3)))[day] \
        + rng.uniform(2, 5) * np.cos(2 * np.pi * (hour - 15) / 24)
    presence = rng.uniform(0, 0.4) + shape * working[day]
    load += rng.uniform(0, 0.09) * np.maximum(temperature - rng.uniform(21, 26), 0) * presence
    load += rng.uniform(0, 0.05) * np.maximum(rng.uniform(10, 16) - temperature, 0) * presence

    # Hourly noise (strong in a home, weak where many loads add up) and irregular appliance use.
    noise = {"home": (0.15, 0.6), "apartments": (0.08, 0.25)}.get(family, (0.03, 0.2))
    load = load * np.exp(_autoregressive(rng, len(load), rng.uniform(0, 0.8), rng.uniform(*noise)))
    if family == "home" or rng.random() < 0.3:
        load += (rng.random(len(load)) < rng.uniform(0.01, 0.12)) * rng.exponential(rng.uniform(0.2, 1.2), len(load))
    if rng.random() < 0.1:  # supply cuts at some sites
        load[(rng.random(days) < 0.3)[day] & (np.abs(hour - rng.integers(0, 24)) < rng.integers(1, 4))] *= rng.uniform(0, 0.3)

    # Solar: size, day length and clouds all vary; some sites do not export.
    if rng.random() < solar:
        half_day = 6 + 1.2 * season[day]
        sun = np.maximum(np.cos(np.pi * (hour + 0.5 - rng.uniform(11.7, 12.7)) / (2 * half_day)), 0)
        sun = np.where(np.abs(hour + 0.5 - 12.2) < half_day, sun, 0) ** rng.uniform(1, 1.6)
        clear = rng.beta(rng.uniform(2, 8), rng.uniform(0.8, 2.5), days)[day] * np.clip(rng.normal(1, 0.12, len(load)), 0.3, 1.3)
        load = load - rng.uniform(0.2, largest_solar) * load.mean() * sun * clear
        if rng.random() < 0.4:
            load = np.maximum(load, 0.02 * np.abs(load).mean())

    keep = rng.random(len(load)) >= rng.uniform(0, 0.02)
    if rng.random() < 0.3:
        gap = int(rng.integers(0, len(load) - 72))
        keep[gap:gap + int(rng.integers(5, 72))] = False
    load = load * np.exp(rng.uniform(np.log(0.3), np.log(300)))
    series = {start + timedelta(hours=int(i)): float(load[i]) for i in np.flatnonzero(keep)}
    return series, {dates[i].date() for i in np.flatnonzero(announced)}


def training_rows(series, holidays, rng):
    """Scaled (rows, targets) of one simulated series.

    The scale comes from the first part of the series only, as at a real
    site, where it is the average of past readings. After a level change the
    scaled target therefore leaves the usual range, which is how the models
    see loads above anything in a building's own history.
    """
    from ..features.holidays import holiday_aware_features
    from ..models.global_model import scale_row, site_scale

    first = min(series).replace(hour=0)
    scale = site_scale(series, first + timedelta(days=int(rng.integers(*SCALE_DAYS))))
    rows, targets = [], []
    for stamp in sorted(series):
        if stamp < first + timedelta(days=8):
            continue
        features, _ = holiday_aware_features(series, stamp, holidays)
        if features is not None:
            rows.append(scale_row(features, scale))
            targets.append(series[stamp] / scale)
    return rows, targets


def simulated_training(buildings=BUILDINGS, seed=SEED):
    """Scaled (rows, targets) of `buildings` simulated buildings, an equal number of each family.

    Each building has its own random stream, so the result is the same in
    every run and adding buildings does not change the earlier ones.
    """
    import numpy as np

    rows, targets = [], []
    for index in range(buildings):
        rng = np.random.default_rng([seed, index])
        series, holidays = simulate_building(rng, FAMILIES[index % len(FAMILIES)])
        more_rows, more_targets = training_rows(series, holidays, rng)
        rows += more_rows
        targets += more_targets
    return rows, targets
