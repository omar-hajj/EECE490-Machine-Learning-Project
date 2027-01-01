"""Forecast of the coming hour from every reading up to now, for the service.

Mean of Ridge, XGBoost and a neural network trained on simulated buildings
only (scripts/evaluate_hour_ahead.py). Separate from the day-ahead model,
which still makes the plan. There is no live weather feed or timetable, so
every building gets seasonal average weather and a working/off timetable
learned from its own readings (data/building_record.py).
"""

from datetime import timedelta

import numpy as np

from ..data.building_record import real_building
from ..features.look_alike import FIRST_DAY, NAMES
from .simulated_model import encode_building
from .walk_forward import recent_error_margin

MODEL_FILE = "coming_hour.joblib"
TASK = "coming hour"
CHECK_DAYS, MINIMUM_ERROR_DAYS, QUANTILE = 28, 7, 0.9
MINIMUM_DAYS, LONGEST_HISTORY_DAYS = FIRST_DAY + MINIMUM_ERROR_DAYS, 120


def forecast_coming_hour(series, now, holidays, models):
    """Forecast for the hour starting at `now` from `series` {hour: kW}; readings from `now` on are ignored."""
    midnight = now.replace(hour=0)
    series = {s: v for s, v in series.items() if midnight - timedelta(days=LONGEST_HISTORY_DAYS) <= s < now}
    result = {"hour_local": now.isoformat(), "available": False, "earlier_today": [], "recent_check": None}
    if not series:
        return {**result, "reason": "No readings before this hour."}
    latest, first = max(series), min(series)
    result["latest_reading_local"] = latest.isoformat()
    if latest != now - timedelta(hours=1):
        return {**result, "reason": f"The reading for {now - timedelta(hours=1):%d %b, %H:%M} is missing. "
                                    "Use the day-ahead plan until readings return."}
    if (midnight - first).days < MINIMUM_DAYS:
        return {**result, "reason": f"Needs at least {MINIMUM_DAYS} days of readings; "
                                    f"{max((midnight - first).days, 0)} are available."}
    # The hour to forecast is added with a placeholder: no input reads the value of its own hour.
    b = real_building({**series, now: 0.0}, holidays, midnight - timedelta(days=CHECK_DAYS))
    hours = np.arange(len(b.load))
    target = int((now - b.start) / timedelta(hours=1))
    rows = encode_building(b, hours >= target - 24 * (CHECK_DAYS + 1) - now.hour, hour_ahead=True)
    if not len(rows["hour"]) or rows["hour"][-1] != target:
        return {**result, "reason": "The same hour yesterday or last week is missing, so the model cannot run."}
    forecast = np.mean([model.predict_scaled(rows) for model in models.values()], axis=0) * rows["level"]
    if not np.isfinite(forecast).all():
        raise ValueError("Coming-hour model produced a nonfinite value")
    repeated = rows["extra"][:, len(NAMES)] * rows["level"]  # the latest reading
    by_hour = {b.start + timedelta(hours=int(h)): (float(f), float(r))
               for h, f, r in zip(rows["hour"], forecast, repeated)}
    errors = {stamp: series[stamp] - value for stamp, (value, _) in by_hour.items() if stamp < now}

    def upper(stamp):
        margin = recent_error_margin(errors, midnight, stamp.hour, quantile=QUANTILE, window_days=CHECK_DAYS,
                                     minimum_days=MINIMUM_ERROR_DAYS)
        return None if margin is None else by_hour[stamp][0] + margin

    checked = [stamp for stamp in errors if midnight - timedelta(days=CHECK_DAYS) <= stamp < midnight]
    if checked:
        result["recent_check"] = {
            "days": CHECK_DAYS, "hours": len(checked),
            "mae_kw": float(np.mean([abs(errors[s]) for s in checked])),
            "latest_reading_mae_kw": float(np.mean([abs(series[s] - by_hour[s][1]) for s in checked]))}
    result["earlier_today"] = [{"timestamp_local": s.isoformat(), "net_kw": by_hour[s][0], "net_upper_kw": upper(s),
                                "actual_kw": series[s]} for s in sorted(errors) if s >= midnight]
    return {**result, "available": True, "net_kw": by_hour[now][0], "net_upper_kw": upper(now),
            "latest_reading_kw": series[latest]}
