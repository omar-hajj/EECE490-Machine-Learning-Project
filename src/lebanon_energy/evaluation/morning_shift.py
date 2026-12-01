"""Metrics and daily record construction for an Azm morning-shift diagnostic."""
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from statistics import median


def build_daily_rows(raw: dict, forecasts: dict) -> list[dict]:
    """Build time-safe daily signals and 07:00–10:00 outcome labels.

    ``raw`` maps a date to ``(first_06_hour_timestamp, net_kw)``. ``forecasts``
    maps the hourly timestamp to ``{actual, upper}``. Only the previous 28 days
    and same weekday are used to construct each day's reference median.
    """
    records = []
    for day in sorted(raw):
        _, current_net = raw[day]
        prior = []
        for back in range(1, 29):
            previous_day = day - timedelta(days=back)
            if previous_day.weekday() == day.weekday() and previous_day in raw:
                prior.append(raw[previous_day][1])
        if len(prior) < 2:
            continue
        reference = median(prior)
        future = []
        for hour in range(7, 11):
            stamp = datetime.combine(day, datetime.min.time()).replace(hour=hour)
            prediction = forecasts.get(stamp)
            if prediction and prediction.get("actual") is not None and prediction.get("upper") is not None:
                future.append(prediction)
        if len(future) < 3:
            continue
        breach_hours = sum(item["actual"] > item["upper"] for item in future)
        records.append({
            "date": day.isoformat(), "weekday": day.strftime("%a"),
            "uplift_kw": round(current_net - reference, 3),
            "forecast_hours_available": len(future),
            "upper_breach_hours": breach_hours,
            "risk_day": breach_hours > 0,
        })
    return records


def score_morning_warning(rows: Iterable[Mapping], threshold_kw: float) -> dict:
    """Score warning precision/recall against a pre-defined daily risk label.

    ``risk_day`` means at least one 07:00–10:00 hourly actual net load exceeds
    the midnight upper estimate. It is an upper-estimate breach proxy, not the
    generator undersizing metric.
    """
    if threshold_kw < 0:
        raise ValueError("threshold_kw must be non-negative")
    materialized = list(rows)
    tp = fp = fn = risk_days = flagged_days = 0
    for row in materialized:
        flagged = float(row["uplift_kw"]) >= threshold_kw
        risk = bool(row["risk_day"])
        risk_days += int(risk)
        flagged_days += int(flagged)
        tp += int(flagged and risk)
        fp += int(flagged and not risk)
        fn += int((not flagged) and risk)
    return {
        "days": len(materialized), "risk_days": risk_days, "flagged_days": flagged_days,
        "true_positive_days": tp, "false_positive_days": fp, "missed_risk_days": fn,
        "precision_pct": round(100 * tp / flagged_days, 1) if flagged_days else None,
        "recall_pct": round(100 * tp / risk_days, 1) if risk_days else None,
    }
