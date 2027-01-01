"""The model bundle that the API serves.

The bundle holds the three combined models (Ridge regression, XGBoost and a
neural network), each trained once on every supplied dataset together
(models/global_model.py, data/combined.py), and names the one chosen on the
validation months to serve. There is no model per building: Azm, and any
uploaded site, are forecast by that same model, applied in the site's own
units through its level (mean absolute net load of the last 28 days).

For the Azm page the bundle also stores what the API needs around the model:
Azm's weekday profiles (fallbacks and the solar estimate), the margins of
each method from errors on the days before the cutoff, and the draft
generator policy. Azm readings from the cutoff on are not used for training,
so the Azm page can replay August and September honestly.

Build it with scripts/train_combined_model.py.
"""

from datetime import timedelta
import importlib.metadata

from ..data.calendar_days import COVERED_PERIODS
from ..features.recent import RecentInputs
from .baselines import fit_weekday_profile, predict
from .walk_forward import upper_rank_value

INPUTS = "recent history, 28-day level"  # the service refuses a bundle built for other inputs
NET_METHODS = ("model", "last_week", "weekday_average")


def stored_margins(net, holidays, end, model, *, quantile, window_days, fallback_window_days):
    """Per-method, per-hour margins from errors on the last days before `end`.

    The combined model's errors on those days are in-sample (it was trained
    on them), so its stored margin is a starting point only: the API replaces
    it with errors on the days after `end` as readings arrive. The fallbacks
    are replayed from strictly earlier days and their margins are never
    below zero.
    """
    residuals = {method: {hour: [] for hour in range(24)} for method in NET_METHODS}
    by_hour, inputs = {}, RecentInputs(net, holidays)
    for back in range(max(window_days, fallback_window_days), 0, -1):
        day = end - timedelta(days=back)
        profile = fit_weekday_profile(net, day)
        rows, stamps = [], []
        for hour in range(24):
            stamp = day + timedelta(hours=hour)
            actual = net.get(stamp)
            if actual is None:
                continue
            if back <= window_days:
                features = inputs.features(stamp)[0]
                if features is not None:
                    rows.append(features)
                    stamps.append(stamp)
            if back <= fallback_window_days:
                for method in ("last_week", "weekday_average"):
                    result = predict(net, profile, stamp, method)
                    if result is not None:
                        residuals[method][hour].append(actual - result[0])
        for stamp, value in zip(stamps, model.predict(rows) if rows else []):
            by_hour[stamp] = net[stamp] - value
            residuals["model"][stamp.hour].append(by_hour[stamp])
    margins = {method: {hour: max(upper_rank_value(values, quantile), 0.0) if method != "model"
                        else upper_rank_value(values, quantile) for hour, values in hours.items() if values}
               for method, hours in residuals.items()}
    return margins, by_hour


def build(series, holidays, end, configuration, policy, source_sha256, global_models, served_algorithm, training_report):
    """series: Azm {"load": {...}, "pv": {...}} in kW; global_models: {algorithm: GlobalModel}."""
    from .quantiles import signed_net_series

    load, pv = series["load"], series["pv"]
    net = {stamp: value for stamp, value in signed_net_series(load, pv).items() if stamp < end}
    quantile, window = configuration["quantile"], configuration["recent_error_window_days"]
    model = global_models[served_algorithm].for_site()
    margins, errors = stored_margins(net, holidays, end, model, quantile=quantile, window_days=window,
                                     fallback_window_days=configuration["fallback_error_window_days"])
    return {
        "site_id": "azm", "training_end_exclusive": end, "training_rows": training_report["rows"],
        "global_models": global_models, "served_algorithm": served_algorithm, "inputs": INPUTS,
        "models": {"net": model},
        "training_sources": training_report["sources"],
        "profiles": {name: fit_weekday_profile(values, end)
                     for name, values in (("load", load), ("pv", pv), ("net", net))},
        "stored_margins_kw": margins, "stored_model_errors_kw": errors,
        "quantile": quantile, "recent_error_window_days": window,
        "recent_error_minimum_days": configuration["recent_error_minimum_days"],
        "holidays": sorted(holidays), "holiday_covered_periods": list(COVERED_PERIODS),
        "generator_policy": policy,
        "selection_basis": training_report["selection_basis"],
        "source_sha256": source_sha256,
        "versions": {name: importlib.metadata.version(name)
                     for name in ("scikit-learn", "numpy", "joblib", "xgboost")},
    }
