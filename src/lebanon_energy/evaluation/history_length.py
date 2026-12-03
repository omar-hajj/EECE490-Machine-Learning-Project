"""Scoring helpers for the new-site historical-window comparison."""

import math


def score_history_window(rows):
    """Summarize one history-window run.

    `rows` maps timestamps to dictionaries containing actual, point, upper,
    baseline, and method. Missing point/upper values are counted as unavailable.
    The model-versus-baseline comparison uses only rows where actual, point, and
    baseline are all available, so both methods are scored on identical hours.
    """
    rows = list(rows.values()) if isinstance(rows, dict) else list(rows)
    if not rows:
        raise ValueError("At least one scored row is required")

    def finite_pairs(field):
        pairs = []
        for row in rows:
            actual, estimate = row.get("actual"), row.get(field)
            if actual is None or estimate is None:
                continue
            actual, estimate = float(actual), float(estimate)
            if not math.isfinite(actual) or not math.isfinite(estimate):
                raise ValueError(f"Non-finite value in {field} comparison")
            pairs.append((actual, estimate))
        return pairs

    point = finite_pairs("point")
    upper = finite_pairs("upper")

    # Fair baseline comparison: require an actual, model prediction and
    # baseline prediction for the same row/hour.
    matched = []
    for row in rows:
        actual, point_estimate, baseline_estimate = (
            row.get("actual"), row.get("point"), row.get("baseline")
        )
        if actual is None or point_estimate is None or baseline_estimate is None:
            continue
        actual = float(actual)
        point_estimate = float(point_estimate)
        baseline_estimate = float(baseline_estimate)
        if not all(math.isfinite(value) for value in (actual, point_estimate, baseline_estimate)):
            raise ValueError("Non-finite value in matched baseline comparison")
        matched.append((actual, point_estimate, baseline_estimate))

    point_mae = (math.fsum(abs(actual - estimate) for actual, estimate in point) / len(point)
                 if point else None)
    upper_coverage = (sum(actual <= estimate for actual, estimate in upper) / len(upper)
                      if upper else None)
    mean_actual = math.fsum(actual for actual, _ in point) / len(point) if point else None

    matched_point_mae = (
        math.fsum(abs(actual - prediction) for actual, prediction, _ in matched) / len(matched)
        if matched else None
    )
    baseline_mae = (
        math.fsum(abs(actual - baseline) for actual, _, baseline in matched) / len(matched)
        if matched else None
    )
    matched_mean_actual = (
        math.fsum(actual for actual, _, _ in matched) / len(matched) if matched else None
    )

    methods = [row.get("method") for row in rows]
    expected_hours = len(rows)
    return {
        "eligible_hours": expected_hours,
        "point_hours": len(point),
        "point_availability_fraction": len(point) / expected_hours,
        "mae_kw": point_mae,
        "nmae_pct": 100 * point_mae / mean_actual if point_mae is not None and mean_actual else None,
        "baseline_comparison_hours": len(matched),
        "point_mae_on_baseline_hours_kw": matched_point_mae,
        "baseline_mae_kw_same_available_hours": baseline_mae,
        "baseline_nmae_pct_same_available_hours": (
            100 * baseline_mae / matched_mean_actual
            if baseline_mae is not None and matched_mean_actual else None
        ),
        "relative_mae_improvement_vs_baseline_pct": (
            100 * (1 - matched_point_mae / baseline_mae)
            if matched_point_mae is not None and baseline_mae not in (None, 0) else None
        ),
        "upper_hours": len(upper),
        "upper_availability_fraction": len(upper) / expected_hours,
        "upper_coverage_pct_when_available": 100 * upper_coverage if upper_coverage is not None else None,
        "undersized_upper_hours": sum(actual > estimate for actual, estimate in upper),
        "ridge_hours": sum(method == "model" for method in methods),
        "fallback_hours": sum(method not in ("model", "unavailable") for method in methods),
        "unavailable_point_hours": sum(method == "unavailable" for method in methods),
    }


def common_hours(results_by_window, history_days, field):
    """Return timestamps with a non-missing field in every requested window."""
    windows = [results_by_window[days] for days in history_days]
    if not windows:
        return set()
    available = []
    for result in windows:
        available.append({stamp for stamp, row in result.items() if row.get(field) is not None})
    return set.intersection(*available) if available else set()
