"""Inputs that compare the day ahead with past days of a similar timetable and similar weather.

`day_inputs` reads meter values and observed weather only before the
midnight of the day it describes; for that day itself it reads the timetable
and the weather forecast.
"""

import numpy as np

HISTORY_DAYS, FIRST_DAY = 42, 31
MEANS = ("recent", "timetable", "timetable_weather", "timetable_weather_weekday")
NAMES = ("temperature", "temperature_day", "temperature_change", "temperature_week_change",
         "sun", "sun_change", "sun_week_change", "plan", "plan_yesterday", "plan_week",
         *(f"alike_{name}" for name in MEANS), "miss_yesterday", "miss_3_days", "miss_week",
         "miss_hour_yesterday", "miss_hour_week", "spread_hour_week", "alike_day_mean", "alike_day_max")
LATEST_NAMES = ("latest", "latest_miss", "miss_2_hours_ago", "miss_3_hours_ago", "miss_last_3_hours",
                "miss_last_6_hours", "miss_last_12_hours", "miss_last_24_hours", "latest_change", "latest_shifted")
FIRST_MEAN = NAMES.index("alike_recent")
KW = np.arange(FIRST_MEAN, len(NAMES))  # columns in kW, to be divided by the building's level


def _means(b, load, known, day):
    """(24, 4) same-hour means over earlier days, weighted by recency, timetable and weather likeness."""
    past = np.arange(max(0, day - HISTORY_DAYS), day)
    age = day - past
    temperature, sun = b.temperature.reshape(-1, 24), b.sun.reshape(-1, 24)
    ahead_temperature = b.temperature_forecast.reshape(-1, 24)[day].mean()
    ahead_sun = b.sun_forecast.reshape(-1, 24)[day].sum()
    past_sun = sun[past].sum(1)
    timetable = np.exp(-((b.plan[past] - b.plan[day]) / 0.08) ** 2) + 1e-4
    weather = (np.exp(-((temperature[past].mean(1) - ahead_temperature) / 3) ** 2)
               * np.exp(-((past_sun - ahead_sun) / max(past_sun.max(), 1e-9) / 0.15) ** 2) + 1e-3)
    weekday = 1 + 2 * (age % 7 == 0)
    weights = (timetable * np.exp(-age / 4), timetable * np.exp(-age / 12), timetable * weather * np.exp(-age / 14),
               timetable * weekday * weather * np.exp(-age / 30))
    columns = []
    for weight in weights:
        weight = weight[:, None] * known[past]
        columns.append((weight * load[past]).sum(0) / np.maximum(weight.sum(0), 1e-12))
    return np.column_stack(columns)


def building_inputs(b):
    """(days, 24, len(NAMES)) array; rows of the first FIRST_DAY days are not meaningful."""
    days = len(b.plan)
    known = b.known.reshape(days, 24).astype(float)
    load = np.where(b.known, b.load, 0).reshape(days, 24)
    temperature, sun = b.temperature.reshape(days, 24), b.sun.reshape(days, 24)
    temperature_ahead, sun_ahead = b.temperature_forecast.reshape(days, 24), b.sun_forecast.reshape(days, 24)
    means = np.zeros((days, 24, len(MEANS)))
    for day in range(8, days):
        means[day] = _means(b, load, known, day)
    miss = (load - means[:, :, 2]) * known  # how far the weather look-alike was off on each past hour
    daily_miss = miss.sum(1) / np.maximum(known.sum(1), 1)
    out = np.zeros((days, 24, len(NAMES)))
    for day in range(FIRST_DAY, days):
        week, t, s = slice(day - 7, day), temperature_ahead[day], sun_ahead[day]
        constant = lambda value: np.full(24, value)
        out[day] = np.column_stack([
            t, constant(t.mean()), t - temperature[day - 1], t - temperature[week].mean(0),
            s, s - sun[day - 1], s - sun[week].mean(0),
            constant(b.plan[day]), constant(b.plan[day - 1]), constant(b.plan[week].mean()),
            means[day], constant(daily_miss[day - 1]), constant(daily_miss[day - 3:day].mean()),
            constant(daily_miss[week].mean()), miss[day - 1], miss[week].mean(0), np.abs(miss[week]).mean(0),
            constant(means[day, :, 2].mean()), constant(means[day, :, 2].max())])
    return out


def latest_inputs(b, look_alike):
    """(hours, len(LATEST_NAMES)) array in kW for a forecast of the coming hour, made as that hour begins.

    Row h uses readings up to hour h-1 only. "Miss" is how far a reading was
    from that hour's look-alike value; a missing reading counts as no miss.
    `look_alike`: building_inputs(b) with one row per hour.
    """
    usual = look_alike[:, FIRST_MEAN:FIRST_MEAN + len(MEANS)].mean(axis=1)
    value = np.where(b.known, b.load, usual)
    miss = value - usual
    total = np.concatenate([[0.0], np.cumsum(miss)])  # total[h]: misses of hours before h

    def ago(values, hours):
        return np.concatenate([np.zeros(hours), values[:-hours]])

    def mean_miss(hours):
        out = np.zeros(len(miss))
        out[hours:] = (total[hours:-1] - total[:-1 - hours]) / hours
        return out

    return np.column_stack([ago(value, 1), ago(miss, 1), ago(miss, 2), ago(miss, 3),
                            *(mean_miss(hours) for hours in (3, 6, 12, 24)),
                            ago(value, 1) - ago(value, 2), ago(value, 1) + usual - ago(usual, 1)])
