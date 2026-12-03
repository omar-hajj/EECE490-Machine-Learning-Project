#!/usr/bin/env python3
"""Evaluate data-derived synthetic augmentation for community load forecasting.

Synthetic examples are generated only from historical data available before each
forecast issue time. The experiment compares real-only training against a small,
predeclared set of moving-block-bootstrap augmentation settings. Raw readings
and timestamp-level predictions are never exported.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# Reuse the original, separately maintained loader and cleaning rules.
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from community_forecasting.scripts import run_community_forecasting as cf  # noqa: E402

ALPHA = 300.0  # held fixed from the preceding community experiment
SEED = 4902026
BLOCK_DAYS = 14
BLOCK_HOURS = BLOCK_DAYS * 24
VALID_TARGET_START = date(2025, 4, 1)
TEST_TARGET_START = date(2025, 5, 1)

# These candidates are fixed before inspecting April validation scores.
CANDIDATES = [
    {"name": "no_augmentation", "ratio": 0.0, "strength": 0.0},
    {"name": "half_data_mild", "ratio": 0.5, "strength": 0.5},
    {"name": "equal_data_mild", "ratio": 1.0, "strength": 0.5},
    {"name": "half_data_full", "ratio": 0.5, "strength": 1.0},
    {"name": "equal_data_full", "ratio": 1.0, "strength": 1.0},
]


def _complete_day_means(series: dict[datetime, float], cutoff: datetime):
    by_day: dict[date, list[float]] = defaultdict(list)
    for ts, value in series.items():
        if ts < cutoff:
            by_day[ts.date()].append(float(value))
    means = {}
    for day, values in by_day.items():
        if len(values) == 24:
            means[day] = float(np.mean(values))
    return means


def empirical_daily_factors(series: dict[datetime, float], cutoff: datetime):
    """Return weekday-conditioned, robust daily level factors using past data only."""
    means = _complete_day_means(series, cutoff)
    weekday_values: dict[int, list[float]] = defaultdict(list)
    for day, value in means.items():
        weekday_values[day.weekday()].append(value)
    weekday_medians = {
        wd: float(np.median(vals)) for wd, vals in weekday_values.items()
        if vals and float(np.median(vals)) > 0
    }
    factors: dict[int, list[float]] = defaultdict(list)
    for day, value in means.items():
        median = weekday_medians.get(day.weekday())
        if median and median > 0:
            factors[day.weekday()].append(value / median)
    # Clip each weekday's multiplier pool to its central 90% to avoid allowing
    # one abnormal day to dominate the synthetic transformations.
    pools = {}
    for wd in range(7):
        vals = np.asarray(factors.get(wd, [1.0]), dtype=float)
        if len(vals) >= 4:
            lo, hi = np.quantile(vals, [0.05, 0.95])
            vals = np.clip(vals, lo, hi)
        vals = vals / np.median(vals)
        pools[wd] = vals.tolist() if len(vals) else [1.0]
    return pools


def candidate_block_starts(series: dict[datetime, float], cutoff: datetime):
    """Find 14-day midnight-aligned blocks fully observed before cutoff."""
    starts = []
    for start in sorted(t for t in series if t.hour == 0 and t < cutoff):
        end = start + timedelta(hours=BLOCK_HOURS - 1)
        if end >= cutoff:
            continue
        if all(start + timedelta(hours=h) in series for h in range(BLOCK_HOURS)):
            starts.append(start)
    return starts


def make_synthetic_rows(series: dict[datetime, float], cutoff: datetime,
                        target_count: int, strength: float, rng: np.random.Generator):
    """Create supervised rows from bootstrapped 14-day history blocks.

    Each block is transformed with weekday-specific daily multipliers sampled
    from the observed pre-cutoff distribution. The first 7 days provide lag
    history; the following 7 days provide synthetic training rows. Thus every
    lag and target is derived from the same transformed sequence.
    """
    if target_count <= 0:
        return np.empty((0, 170), dtype=float), np.empty((0,), dtype=float), {
            "rows": 0, "blocks": 0, "factor_min": None, "factor_max": None
        }
    starts = candidate_block_starts(series, cutoff)
    if not starts:
        return np.empty((0, 170), dtype=float), np.empty((0,), dtype=float), {
            "rows": 0, "blocks": 0, "factor_min": None, "factor_max": None
        }
    pools = empirical_daily_factors(series, cutoff)
    xs, ys, all_factors = [], [], []
    blocks_needed = math.ceil(target_count / (7 * 24))
    for _ in range(blocks_needed):
        start = starts[int(rng.integers(0, len(starts)))]
        raw_block = {start + timedelta(hours=h): float(series[start + timedelta(hours=h)])
                     for h in range(BLOCK_HOURS)}
        factors_by_day = {}
        for day_offset in range(BLOCK_DAYS):
            day = (start + timedelta(days=day_offset)).date()
            pool = pools[day.weekday()]
            empirical = float(pool[int(rng.integers(0, len(pool)))])
            multiplier = max(0.05, 1.0 + strength * (empirical - 1.0))
            factors_by_day[day] = multiplier
            all_factors.append(multiplier)
        synthetic = {
            ts: value * factors_by_day[ts.date()]
            for ts, value in raw_block.items()
        }
        # Only second-week targets are used: their 24h and 168h lags are
        # present inside this same synthetic 14-day block.
        for h in range(7 * 24, BLOCK_HOURS):
            ts = start + timedelta(hours=h)
            x = cf.feature(ts, synthetic)
            if x is not None:
                xs.append(x)
                ys.append(synthetic[ts])
    X = np.vstack(xs)[:target_count] if xs else np.empty((0, 170), dtype=float)
    y = np.asarray(ys[:target_count], dtype=float)
    diag = {
        "rows": int(len(y)),
        "blocks": int(blocks_needed),
        "factor_min": float(min(all_factors)) if all_factors else None,
        "factor_max": float(max(all_factors)) if all_factors else None,
    }
    return X, y, diag


def forecast_augmented_day(series: dict[datetime, float], target_day: date,
                           ratio: float, strength: float, seed: int):
    target_times = [datetime.combine(target_day, time(hour=h)) for h in range(24)]
    if any(ts not in series for ts in target_times):
        return None
    valid_times, X_all, y_all = cf._cached_features(series)
    index = {t: i for i, t in enumerate(valid_times)}
    try:
        X_test = np.vstack([X_all[index[t]] for t in target_times])
    except KeyError:
        return None
    X_real, y_real = cf.training_rows(series, datetime.combine(target_day, time.min))
    if len(y_real) < 168:
        return None
    X_syn, y_syn, diag = make_synthetic_rows(
        series,
        datetime.combine(target_day, time.min),
        int(round(len(y_real) * ratio)),
        strength,
        np.random.default_rng(seed + target_day.toordinal()),
    )
    if len(y_syn):
        X_train = np.vstack([X_real, X_syn])
        y_train = np.concatenate([y_real, y_syn])
    else:
        X_train, y_train = X_real, y_real
    model = make_pipeline(StandardScaler(), Ridge(alpha=ALPHA))
    model.fit(X_train, y_train)
    pred = model.predict(X_test)
    actual = np.asarray([series[t] for t in target_times], dtype=float)
    baseline = np.asarray([series[t - timedelta(hours=168)] for t in target_times], dtype=float)
    return {"actual": actual, "ridge": pred, "baseline": baseline,
            "real_train_rows": int(len(y_real)), "synthetic_train_rows": int(len(y_syn)),
            "synthetic_blocks": diag["blocks"],
            "factor_min": diag["factor_min"], "factor_max": diag["factor_max"]}


def month_augmented(series, month: int, ratio: float, strength: float):
    days = sorted({t.date() for t in series if t.year == 2025 and t.month == month})
    out = []
    for day in days:
        result = forecast_augmented_day(series, day, ratio, strength, SEED)
        if result is not None:
            out.append((day, result))
    return out


def flat(rows, key):
    return np.concatenate([row[key] for _, row in rows]) if rows else np.array([], dtype=float)


def score(rows):
    actual, pred = flat(rows, "actual"), flat(rows, "ridge")
    base = flat(rows, "baseline")
    m = cf.metrics(actual, pred)
    m["baseline_wape_pct"] = cf.metrics(actual, base)["wape_pct"]
    m["days"] = int(len(rows))
    return m


def write_csv(path: Path, headers, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def run(data_dir: Path, output_dir: Path):
    records, workbook_audit, input_hashes = cf.load_all_sources(data_dir)
    hourly_by_site = cf.hourly_series(records)
    restricted = [cf.restrict(hourly_by_site[s]) for s in cf.SITES]
    community = cf.aggregate_series(restricted)

    # Predeclared candidate selection uses April only. The existing alpha=300
    # and cleaning rules are held fixed to isolate the augmentation effect.
    validation_rows = []
    validation_objects = {}
    april_generation_diagnostics = []
    for candidate in CANDIDATES:
        rows = month_augmented(community, 4, candidate["ratio"], candidate["strength"])
        result = score(rows)
        validation_objects[candidate["name"]] = rows
        validation_rows.append({**candidate, **result})
        syn_counts = [r["synthetic_train_rows"] for _, r in rows]
        factor_lows = [r["factor_min"] for _, r in rows if r["factor_min"] is not None]
        factor_highs = [r["factor_max"] for _, r in rows if r["factor_max"] is not None]
        april_generation_diagnostics.append([
            candidate["name"], len(rows),
            int(np.mean(syn_counts)) if syn_counts else 0,
            int(max(syn_counts)) if syn_counts else 0,
            min(factor_lows) if factor_lows else "",
            max(factor_highs) if factor_highs else "",
        ])
    # Deterministic tie break: prefer less synthetic augmentation.
    selected = min(validation_rows, key=lambda r: (r["wape_pct"], r["ratio"], r["strength"]))

    # Once the setting is selected on April, evaluate only that setting on May.
    # May is an internal historical holdout already inspected in the earlier
    # community experiment, not a fresh blind test.
    may_aug = month_augmented(community, 5, selected["ratio"], selected["strength"])
    may_real = month_augmented(community, 5, 0.0, 0.0)
    apr_aug = validation_objects[selected["name"]]
    apr_real = validation_objects["no_augmentation"]

    def upper_summary(april_rows, may_rows):
        apr_error = flat(april_rows, "actual") - flat(april_rows, "ridge")
        may_actual = flat(may_rows, "actual")
        may_pred = flat(may_rows, "ridge")
        margin = max(0.0, float(np.quantile(apr_error, 0.90)))
        return {
            "april_calibrated_margin_w": margin,
            "april_coverage_pct": float(np.mean(flat(april_rows, "actual") <= flat(april_rows, "ridge") + margin) * 100),
            "may_coverage_pct": float(np.mean(may_actual <= may_pred + margin) * 100),
        }

    real_apr_score = score(apr_real)
    selected_apr_score = score(apr_aug)
    real_may_score = score(may_real)
    selected_may_score = score(may_aug)
    upper_real = upper_summary(apr_real, may_real)
    upper_selected = upper_summary(apr_aug, may_aug)

    validation_csv_rows = []
    for row in validation_rows:
        validation_csv_rows.append([
            row["name"], row["ratio"], row["strength"], row["days"], row["hours"],
            row["mae_w"], row["rmse_w"], row["wape_pct"], row["bias_w"],
            row["underforecast_pct"], row["baseline_wape_pct"],
        ])
    write_csv(output_dir / "april_augmentation_diagnostics.csv",
              ["candidate", "forecast_days", "mean_synthetic_rows_per_day", "max_synthetic_rows_per_day",
               "min_sampled_daily_multiplier", "max_sampled_daily_multiplier"],
              april_generation_diagnostics)
    write_csv(output_dir / "april_validation_candidates.csv",
              ["candidate", "synthetic_to_real_ratio", "perturbation_strength", "days", "hours",
               "mae_w", "rmse_w", "wape_pct", "bias_w", "underforecast_pct", "weekly_baseline_wape_pct"],
              validation_csv_rows)

    evaluation_rows = []
    for label, period, metrics, upper in [
        ("real_only", "April validation", real_apr_score, upper_real["april_coverage_pct"]),
        ("selected_synthetic", "April validation", selected_apr_score, upper_selected["april_coverage_pct"]),
        ("real_only", "May historical holdout", real_may_score, upper_real["may_coverage_pct"]),
        ("selected_synthetic", "May historical holdout", selected_may_score, upper_selected["may_coverage_pct"]),
    ]:
        evaluation_rows.append([label, period, metrics["days"], metrics["hours"], metrics["mae_w"],
                                metrics["rmse_w"], metrics["wape_pct"], metrics["bias_w"],
                                metrics["underforecast_pct"], metrics["baseline_wape_pct"], upper])
    write_csv(output_dir / "evaluation_summary.csv",
              ["model", "period", "days", "hours", "mae_w", "rmse_w", "wape_pct", "bias_w",
               "underforecast_pct", "weekly_baseline_wape_pct", "upper_coverage_pct"],
              evaluation_rows)

    # Aggregate only the synthetic generation diagnostics; no timestamp-level
    # predictions or private load readings are written.
    diag_rows = []
    for label, rows in [("real_only", may_real), ("selected_synthetic", may_aug)]:
        counts = [r["synthetic_train_rows"] for _, r in rows]
        factors_min = [r["factor_min"] for _, r in rows if r["factor_min"] is not None]
        factors_max = [r["factor_max"] for _, r in rows if r["factor_max"] is not None]
        diag_rows.append([label, len(rows), int(np.mean(counts)) if counts else 0,
                          int(max(counts)) if counts else 0,
                          min(factors_min) if factors_min else "",
                          max(factors_max) if factors_max else ""])
    write_csv(output_dir / "synthetic_generation_diagnostics.csv",
              ["model", "forecast_days", "mean_synthetic_rows_per_day", "max_synthetic_rows_per_day",
               "min_sampled_daily_multiplier", "max_sampled_daily_multiplier"], diag_rows)

    summary = {
        "experiment": "Synthetic-data augmentation for community-level load forecasting",
        "status": "completed",
        "scope": "Separate research side experiment; no changes to the original building-level model or community forecasting experiment.",
        "community_definition": "The same user-defined six-source aggregate as the separate community experiment; a shared physical feeder is not independently verified.",
        "sources": list(cf.SITES),
        "raw_workbooks_loaded": int(len(workbook_audit)),
        "raw_rows_loaded": int(len(records)),
        "input_archive_sha256": input_hashes,
        "target": "hourly mean gross load power, W; not energy and not net load",
        "preprocessing": "Reused the existing community experiment loader, DST exclusion, Household 3 freeze mask, complete-hour rule, and six-source common timestamp intersection.",
        "split": {
            "historical_training": "Data before each rolling forecast issue time; initially Jan-Mar 2025",
            "validation": "April 2025 rolling one-day-ahead forecasts; used to choose among five predeclared augmentation settings",
            "historical_holdout": "May 2025 rolling one-day-ahead forecasts",
            "caveat": "May is an internal historical holdout already examined in the prior community experiment, so it is not a fresh blind test or independent cohort."
        },
        "model": {
            "estimator": "StandardScaler + Ridge regression",
            "alpha": ALPHA,
            "features": "168 hour-of-week indicators plus 24-hour and 168-hour load lags",
            "forecast_protocol": "Rolling next-day forecasts; refit each day using only observations available before that day.",
            "baseline": "Same hour previous week",
        },
        "synthetic_method": {
            "type": "14-day moving-block bootstrap with weekday-conditioned daily level perturbation",
            "description": "Sample an observed contiguous 14-day block available before the forecast issue time. Apply one multiplier per day, sampled from the pre-issue weekday-specific empirical distribution of complete-day mean load relative to its weekday median. Use the first 7 days as lag context and the next 7 days as synthetic supervised examples.",
            "perturbation_strength": "0.5 shrinks sampled deviation from 1 by half; 1.0 uses the full empirical deviation. Per-day factors are clipped to the central 90% of observed same-weekday factors and normalized by their median.",
            "candidates": CANDIDATES,
            "selection": "Lowest April WAPE; ties prefer less synthetic data, then lower perturbation strength.",
            "limitations": "Synthetic rows are transformed resamples of the same limited history, not new independent measurements. The method cannot create genuinely unseen operating regimes, validate meter provenance, or establish a real-world demand distribution."
        },
        "selected_candidate": {k: selected[k] for k in ["name", "ratio", "strength"]},
        "april_validation": {
            "real_only": real_apr_score,
            "selected_synthetic": selected_apr_score,
            "all_candidates": validation_rows,
            "weekly_baseline_wape_pct": real_apr_score["baseline_wape_pct"],
            "upper_estimate_real_only": upper_real,
            "upper_estimate_selected_synthetic": upper_selected,
        },
        "may_historical_holdout": {
            "real_only": real_may_score,
            "selected_synthetic": selected_may_score,
            "weekly_baseline_wape_pct": real_may_score["baseline_wape_pct"],
            "upper_estimate_real_only": upper_real,
            "upper_estimate_selected_synthetic": upper_selected,
        },
        "interpretation": "Point-forecast results on the real May holdout are the key comparison. Synthetic data are not credited with improvement unless the selected augmentation improves May WAPE versus real-only training. Safety coverage is reported separately and must not be inferred from point accuracy.",
        "input_privacy": "Only aggregate metrics and synthetic-generation diagnostics are exported; raw workbook readings and hourly predictions are not included.",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "synthetic_augmentation_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")

    print("Synthetic augmentation experiment complete.")
    print(f"Selected on April: {selected['name']} (ratio={selected['ratio']}, strength={selected['strength']})")
    print(f"May WAPE real-only: {real_may_score['wape_pct']:.2f}%")
    print(f"May WAPE selected synthetic: {selected_may_score['wape_pct']:.2f}%")
    print(f"May upper coverage real-only: {upper_real['may_coverage_pct']:.1f}%")
    print(f"May upper coverage selected synthetic: {upper_selected['may_coverage_pct']:.1f}%")
    print(f"Summary: {(output_dir / 'synthetic_augmentation_summary.json').resolve()}")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True,
                        help="Folder containing the six private source ZIP archives")
    parser.add_argument("--output-dir", type=Path,
                        default=Path("synthetic_augmentation/results"))
    args = parser.parse_args()
    run(args.data_dir, args.output_dir)


if __name__ == "__main__":
    main()
