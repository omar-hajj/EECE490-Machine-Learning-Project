"""Inputs of the combined model: recent history, known at midnight, and the building's current level.

They extend features/holidays.py (hour of the week, same hour yesterday and
last week, holiday handling) with what the last four weeks looked like. With
only two past readings per hour, one odd reading misleads the forecast;
averages and earlier days of the same kind steady it.

`level_kw` is the building's average absolute net load over the last 28 days.
The combined model divides by it, so a campus and a home look alike, and so
does a building before and after its load rises.

Every value uses only hours that finished before the midnight of the day
being forecast. When an extra input is missing, the same hour yesterday
stands in; when yesterday or last week is missing there is no forecast from
the model (None), as before, and the service falls back.
"""

from datetime import timedelta
import math

from .holidays import holiday_aware_features

KW_INPUTS = ("lag_168h", "lag_24h", "lag_48h", "lag_336h", "similar_day_1", "similar_day_2", "similar_day_3",
             "week_mean", "four_week_mean", "yesterday_mean", "yesterday_max", "week_level", "week_max", "late_evening")
FLAGS = ("lag_24h_is_holiday", "day_off", "yesterday_off", "tomorrow_off")
LEVEL_DAYS, SIMILAR_DAYS_BACK = 28, 21
LOWEST_LEVEL_SHARE = 0.25  # of the long-run level: keeps a long closure from inflating the scaled values


class RecentInputs:
    """Inputs for any hour of one series. `series`: {hour: kW}; `holidays`: set of dates."""

    def __init__(self, series, holidays):
        self.series, self.holidays = series, holidays
        self._days, self._cache = {}, (None, None)
        for stamp, value in series.items():
            self._days.setdefault(stamp.date(), {})[stamp.hour] = value
        self._total, self._running = [], {}
        total = count = 0.0
        for day in sorted(self._days):
            values = self._days[day].values()
            total, count = total + math.fsum(map(abs, values)), count + len(values)
            self._running[day] = (total, count)
        self._order = sorted(self._running)

    def _off(self, day):
        return day.weekday() >= 5 or day in self.holidays

    def _before(self, day):
        """(sum of |kW|, hours) of everything before `day`."""
        from bisect import bisect_left
        position = bisect_left(self._order, day)
        return self._running[self._order[position - 1]] if position else (0.0, 0.0)

    def _day(self, day):
        """Values shared by the 24 hours of `day`."""
        if self._cache[0] == day:
            return self._cache[1]
        back = lambda days: self._days.get(day - timedelta(days=days), {})
        total, count = self._before(day)
        earlier_total, earlier_count = self._before(day - timedelta(days=LEVEL_DAYS))
        overall = total / count if count else 0.0
        hours = count - earlier_count
        level = max((total - earlier_total) / hours if hours else 0.0, LOWEST_LEVEL_SHARE * overall, 1e-6)
        yesterday = list(back(1).values())
        week = [value for days in range(1, 8) for value in back(days).values()]
        late = [back(1)[hour] for hour in (21, 22, 23) if hour in back(1)]
        mean = lambda values: math.fsum(values) / len(values) if values else None
        off = self._off(day)
        shared = {"level_kw": level, "yesterday_mean": mean(yesterday), "yesterday_max": max(yesterday, default=None),
                  "week_level": mean(week), "week_max": max(week, default=None), "late_evening": mean(late),
                  "day_off": float(off), "yesterday_off": float(self._off(day - timedelta(days=1))),
                  "tomorrow_off": float(self._off(day + timedelta(days=1))),
                  "similar": [back(days) for days in range(1, SIMILAR_DAYS_BACK + 1)
                              if self._off(day - timedelta(days=days)) == off],
                  "week": [back(days) for days in range(1, 8)], "same_weekday": [back(7 * k) for k in (1, 2, 3, 4)],
                  "two_days": back(2), "two_weeks": back(14)}
        self._cache = (day, shared)
        return shared

    def features(self, stamp):
        """(inputs, when the latest of them was known), or (None, None) without yesterday's or last week's reading."""
        basic, available = holiday_aware_features(self.series, stamp, self.holidays)
        if basic is None:
            return None, None
        day, hour = self._day(stamp.date()), stamp.hour
        yesterday = basic["lag_24h"]
        similar = [values[hour] for values in day["similar"] if hour in values][:3]
        similar += [similar[-1] if similar else yesterday] * (3 - len(similar))
        week = [values[hour] for values in day["week"] if hour in values]
        same_weekday = [values[hour] for values in day["same_weekday"] if hour in values]
        found = {"lag_48h": day["two_days"].get(hour), "lag_336h": day["two_weeks"].get(hour),
                 "similar_day_1": similar[0], "similar_day_2": similar[1], "similar_day_3": similar[2],
                 "week_mean": math.fsum(week) / len(week) if len(week) >= 4 else None,
                 "four_week_mean": math.fsum(same_weekday) / len(same_weekday) if same_weekday else None,
                 **{name: day[name] for name in ("yesterday_mean", "yesterday_max", "week_level", "week_max",
                                                 "late_evening", "day_off", "yesterday_off", "tomorrow_off")}}
        filled = {name: yesterday if value is None else value for name, value in found.items()}
        if self._days.get(stamp.date() - timedelta(days=1)):
            last = max(self._days[stamp.date() - timedelta(days=1)])
            available = max(available, stamp.replace(hour=0) - timedelta(hours=23 - last))
        return {**basic, **filled, "level_kw": day["level_kw"]}, available
