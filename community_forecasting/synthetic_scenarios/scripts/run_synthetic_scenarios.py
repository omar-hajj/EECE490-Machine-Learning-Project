#!/usr/bin/env python3
"""Rule-based, historically calibrated demand scenarios for a community-load stress test.

Unlike synthetic_augmentation, this experiment never trains on synthetic rows.
It keeps real-only rolling forecasts fixed and creates counterfactual May target
profiles by increasing selected hours using upper-tail pattern variation found
strictly before each forecast date. Outputs contain aggregate metrics only.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, sys
from collections import defaultdict
from datetime import date, datetime, time
from pathlib import Path
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
COMMUNITY_ROOT = SCRIPT_DIR.parents[1]
REPO_ROOT = COMMUNITY_ROOT.parent
sys.path.insert(0, str(REPO_ROOT))
from community_forecasting.scripts import run_community_forecasting as cf  # noqa: E402

ALPHA = 300.0
MIN_HISTORY_DAYS = 28
STRENGTHS = {"moderate": 0.5, "upper_tail": 1.0}
SCENARIOS = {
    "morning_surge": {"hours": tuple(range(6, 11)), "label": "Morning surge (06:00-10:00)", "calibration": "window_share"},
    "midday_surge": {"hours": tuple(range(11, 16)), "label": "Midday surge (11:00-15:00)", "calibration": "window_share"},
    "evening_surge": {"hours": tuple(range(17, 23)), "label": "Evening surge (17:00-22:00)", "calibration": "window_share"},
    "extended_high_activity": {"hours": tuple(range(6, 23)), "label": "Extended high activity (06:00-22:00)", "calibration": "window_share"},
    "full_day_high_demand": {"hours": tuple(range(24)), "label": "Full-day elevated demand (all hours)", "calibration": "daily_level"},
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def complete_daily_profiles(series: dict[datetime, float], cutoff: datetime):
    by_day = defaultdict(dict)
    for ts, value in series.items():
        if ts < cutoff:
            by_day[ts.date()][ts.hour] = float(value)
    return {d: np.asarray([hours[h] for h in range(24)], dtype=float)
            for d, hours in by_day.items()
            if len(hours) == 24 and all(h in hours for h in range(24))}


def historical_uplift_factor(series, cutoff: datetime, scenario_name: str, strength: float):
    """Calibrate q90/median multiplier from complete pre-cutoff daily profiles."""
    if scenario_name not in SCENARIOS:
        raise KeyError(f"Unknown scenario: {scenario_name}")
    if not 0 <= strength <= 1:
        raise ValueError("strength must be between 0 and 1")
    profiles = complete_daily_profiles(series, cutoff)
    spec = SCENARIOS[scenario_name]
    stats = []
    for profile in profiles.values():
        daily_mean = float(np.mean(profile))
        if daily_mean <= 0:
            continue
        statistic = (float(np.mean(profile[list(spec["hours"])]) / daily_mean)
                     if spec["calibration"] == "window_share" else daily_mean)
        if np.isfinite(statistic) and statistic > 0:
            stats.append(statistic)
    if len(stats) < MIN_HISTORY_DAYS:
        raise ValueError(f"Need {MIN_HISTORY_DAYS} complete pre-cutoff days; found {len(stats)}")
    median = float(np.quantile(stats, 0.50))
    q90 = float(np.quantile(stats, 0.90))
    if median <= 0:
        raise ValueError("Historical calibration median must be positive")
    ratio = max(1.0, q90 / median)
    return {
        "multiplier": 1.0 + strength * (ratio - 1.0),
        "empirical_q90_to_median_ratio": ratio,
        "historical_days": len(stats),
        "historical_median_statistic": median,
        "historical_q90_statistic": q90,
    }


def apply_scenario(actual: np.ndarray, hours: tuple[int, ...], multiplier: float):
    values = np.asarray(actual, dtype=float).copy()
    if values.shape != (24,):
        raise ValueError("A scenario profile must contain exactly 24 hourly values")
    if not np.all(np.isfinite(values)) or np.any(values < 0):
        raise ValueError("Load values must be finite and nonnegative")
    if not np.isfinite(multiplier) or multiplier < 1:
        raise ValueError("Scenario multiplier must be finite and at least 1")
    values[list(hours)] *= float(multiplier)
    return values


def flatten(rows, key):
    return np.concatenate([r[key] for _, r in rows]) if rows else np.array([], dtype=float)


def upper_stats(actual, prediction, margin):
    upper = prediction + margin
    return {"upper_coverage_pct": float(np.mean(actual <= upper) * 100),
            "upper_breach_hours": int(np.sum(actual > upper)),
            "calibrated_margin_w": float(margin)}


def evaluate(series):
    april = cf.month_forecasts(series, 4, ALPHA)
    may = cf.month_forecasts(series, 5, ALPHA)
    if len(april) != 25 or len(may) != 31:
        raise RuntimeError(f"Expected 25 April / 31 May forecast days; got {len(april)} / {len(may)}")
    margin = max(0.0, float(np.quantile(flatten(april, "actual") - flatten(april, "ridge"), .90)))
    may_real = flatten(may, "actual")
    may_pred = flatten(may, "ridge")
    may_base = flatten(may, "baseline")
    real_metrics = cf.metrics(may_real, may_pred)
    real_metrics.update(upper_stats(may_real, may_pred, margin))
    real_metrics["baseline_wape_pct"] = cf.metrics(may_real, may_base)["wape_pct"]
    rows = [{"scenario": "real_may_reference", "scenario_label": "Real May reference (not simulated)",
             "strength": "none", "days": 31, "hours": 744, "mean_multiplier": 1.0,
             "load_uplift_pct": 0.0, **real_metrics}]
    diagnostics = []
    details = {"real_may_reference": real_metrics}
    for name, spec in SCENARIOS.items():
        for strength_name, strength in STRENGTHS.items():
            adjusted_days, mults, history_counts = [], [], []
            for day, forecast in may:
                cutoff = datetime.combine(day, time.min)
                cal = historical_uplift_factor(series, cutoff, name, strength)
                adjusted_days.append(apply_scenario(forecast["actual"], spec["hours"], cal["multiplier"]))
                mults.append(cal["multiplier"])
                history_counts.append(cal["historical_days"])
            actual = np.concatenate(adjusted_days)
            metrics = cf.metrics(actual, may_pred)
            metrics.update(upper_stats(actual, may_pred, margin))
            metrics["baseline_wape_pct"] = cf.metrics(actual, may_base)["wape_pct"]
            mean_multiplier = float(np.mean(mults))
            uplift_pct = float((np.sum(actual) / np.sum(may_real) - 1) * 100)
            row = {"scenario": name, "scenario_label": spec["label"], "strength": strength_name,
                   "days": 31, "hours": 744, "mean_multiplier": mean_multiplier,
                   "load_uplift_pct": uplift_pct, **metrics}
            rows.append(row)
            details[f"{name}_{strength_name}"] = row
            diagnostics.append({
                "scenario": name, "scenario_label": spec["label"], "strength": strength_name,
                "days": 31, "hours_per_day_affected": len(spec["hours"]),
                "mean_daily_multiplier": mean_multiplier, "min_daily_multiplier": float(np.min(mults)),
                "max_daily_multiplier": float(np.max(mults)),
                "mean_pre_cutoff_history_days": float(np.mean(history_counts)),
                "min_pre_cutoff_history_days": int(np.min(history_counts)),
                "max_pre_cutoff_history_days": int(np.max(history_counts)),
            })
    return {"margin": margin, "april_days": len(april), "may_days": len(may),
            "real_metrics": real_metrics, "rows": rows, "diagnostics": diagnostics, "details": details}


def write_csv(path: Path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows({key: row.get(key, "") for key in fieldnames} for row in rows)


def plot_results(plot_dir: Path, rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    short_names = {
        "morning_surge": "AM surge",
        "midday_surge": "Midday surge",
        "evening_surge": "PM surge",
        "extended_high_activity": "Extended activity",
        "full_day_high_demand": "Full-day high load",
    }
    labels = ["Real May"] + [f"{short_names[r['scenario']]}\n{r['strength']}" for r in rows[1:]]
    x = np.arange(len(rows))
    plot_dir.mkdir(parents=True, exist_ok=True)
    for key, ylabel, title, filename, refline in [
        ("wape_pct", "WAPE (%)", "Forecast error under simulated demand scenarios", "scenario_wape.png", None),
        ("upper_coverage_pct", "Upper-estimate coverage (%)", "Fixed April-calibrated upper-estimate coverage", "scenario_upper_coverage.png", 90.0),
    ]:
        fig, ax = plt.subplots(figsize=(13, 6))
        ax.bar(x, [float(r[key]) for r in rows])
        if refline is not None:
            ax.axhline(refline, linestyle="--", linewidth=1.2, label="90% reference target")
            ax.legend()
            ax.set_ylim(0, 100)
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.set_xticks(x, labels, rotation=40, ha="right")
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()
        fig.savefig(plot_dir / filename, dpi=180)
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(12, 5.5))
    ax.bar(np.arange(len(rows) - 1), [float(r["load_uplift_pct"]) for r in rows[1:]])
    ax.set_ylabel("Increase in mean hourly gross load (%)")
    ax.set_title("Magnitude of simulated demand changes")
    ax.set_xticks(np.arange(len(rows) - 1), labels[1:], rotation=40, ha="right")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(plot_dir / "scenario_load_uplift.png", dpi=180)
    plt.close(fig)


def run(data_dir: Path, output_dir: Path):
    records, workbook_audit, input_hashes = cf.load_all_sources(data_dir)
    hourly = cf.hourly_series(records)
    site_series = [cf.restrict(hourly[s]) for s in cf.SITES]
    community = cf.aggregate_series(site_series)
    ev = evaluate(community)
    metric_fields = ["scenario", "scenario_label", "strength", "days", "hours", "mean_multiplier",
                     "load_uplift_pct", "mae_w", "rmse_w", "wape_pct", "bias_w", "underforecast_pct",
                     "baseline_wape_pct", "upper_coverage_pct", "upper_breach_hours", "calibrated_margin_w"]
    diag_fields = ["scenario", "scenario_label", "strength", "days", "hours_per_day_affected",
                   "mean_daily_multiplier", "min_daily_multiplier", "max_daily_multiplier",
                   "mean_pre_cutoff_history_days", "min_pre_cutoff_history_days", "max_pre_cutoff_history_days"]
    write_csv(output_dir / "scenario_metrics.csv", metric_fields, ev["rows"])
    write_csv(output_dir / "scenario_intensity_diagnostics.csv", diag_fields, ev["diagnostics"])
    plot_results(output_dir.parent / "plots", ev["rows"])
    summary = {
        "experiment": "Rule-based synthetic demand scenarios for community forecast stress testing",
        "status": "completed", "method_number": 2,
        "scope": "Separate stress test. Synthetic profiles are counterfactual target scenarios only; they are not training rows and do not change the earlier model or augmentation experiment.",
        "community_definition": "Same user-defined six-source aggregate; shared physical feeder is not independently verified.",
        "sources": list(cf.SITES), "raw_workbooks_loaded": len(workbook_audit), "raw_rows_loaded": len(records),
        "input_archive_sha256": input_hashes,
        "target": "Hourly mean gross load power in W; not kWh or net load.",
        "preprocessing": "Reused existing source parsing, DST-transition exclusion, Household 3 frozen-interval mask, complete-hour pairing, and common timestamp intersection.",
        "model": {"estimator": "StandardScaler + Ridge", "alpha": ALPHA,
                  "features": "168 hour-of-week indicators + 24-hour and 168-hour lags",
                  "forecast_protocol": "Rolling next-day fit using only observations before each forecast day.",
                  "baseline": "Same hour previous week"},
        "evaluation": {"validation": "April 2025, 25 complete days / 600 hours; used to calibrate a fixed 90th-percentile residual margin.",
                       "scenario_period": "May 2025, 31 complete days / 744 hours.",
                       "upper_margin": "April actual-minus-Ridge residual q90, clipped at zero and held fixed for all May scenarios.",
                       "holdout_caveat": "May was examined in earlier community analyses; this is not a fresh blind test."},
        "generation_method": {
            "type": "Rule-based historically calibrated profile perturbation",
            "steps": [
                "For each May forecast date, select only complete 24-hour community profiles strictly before that date.",
                "For each time-window scenario, calculate the selected-window mean divided by the same day's full-day mean. For full-day elevated demand, use complete-day mean load.",
                "Calculate q90 divided by median of the historical statistic. This is the pre-cutoff upper-tail multiplier, recalculated each forecast day.",
                "Moderate scenarios apply half the uplift above 1; upper-tail scenarios apply all of it. Scale only selected hours in a copy of that real May target-day profile.",
                "Keep the real-only Ridge and weekly-baseline predictions unchanged. Compare the fixed predictions with counterfactual targets; never fit on simulated values."
            ],
            "scenarios": {k: {"label": v["label"], "hours": list(v["hours"]), "calibration": v["calibration"]} for k, v in SCENARIOS.items()},
            "strengths": STRENGTHS,
            "interpretation": "Tests sensitivity to hypothetical increases, not scenario probability or the ability to predict an unannounced shock. The May target profile is transformed only to construct a counterfactual; it is not an input to the forecast."},
        "results": {"real_may_reference": ev["real_metrics"], "scenarios": ev["details"]},
        "privacy": "Only aggregate metrics, calibration-factor diagnostics, and plots are exported; no raw or timestamp-level profiles/forecasts are exported."
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "scenario_stress_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    (output_dir / "verification.txt").write_text(
        "Synthetic scenario stress test completed.\n"
        f"Source workbooks: {len(workbook_audit)}\nSource rows: {len(records)}\n"
        f"April forecast days: {ev['april_days']}\nMay forecast days: {ev['may_days']}\n"
        f"April-calibrated margin (W): {ev['margin']:.6f}\n"
        f"Real-only May WAPE (%): {ev['real_metrics']['wape_pct']:.6f}\n"
        f"Scenario configurations: {len(SCENARIOS) * len(STRENGTHS)}\n"
        "No synthetic values were used for fitting. Only aggregate outputs were exported.\n",
        encoding="utf-8")
    print(f"Completed. May real-only WAPE={ev['real_metrics']['wape_pct']:.2f}%")
    print(f"Summary: {(output_dir / 'scenario_stress_summary.json').resolve()}")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="Folder with the six private source ZIP archives")
    parser.add_argument("--output-dir", type=Path, default=Path("community_forecasting/synthetic_scenarios/results"))
    args = parser.parse_args()
    run(args.data_dir, args.output_dir)

if __name__ == "__main__":
    main()
