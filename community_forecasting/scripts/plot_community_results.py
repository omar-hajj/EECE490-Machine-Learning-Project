#!/usr/bin/env python3
"""Create charts from the summary-only community forecasting JSON output."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--summary",
        type=Path,
        default=Path("community_forecasting/results/community_forecasting_summary.json"),
    )
    parser.add_argument(
        "--monthly-means",
        type=Path,
        default=Path("community_forecasting/results/monthly_mean_load_w.csv"),
    )
    parser.add_argument("--output-dir", type=Path, default=Path("community_forecasting/plots"))
    args = parser.parse_args()

    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    results = summary["forecast_results"]
    args.output_dir.mkdir(parents=True, exist_ok=True)

    chart_specs = [
        ("Six-source direct", "all_six_sources_direct"),
        ("Six-source bottom-up", "all_six_sources_bottom_up"),
        ("Six-source category sum", "all_six_category_level_sum"),
        ("Four-source sensitivity", "screened_four_source_direct"),
        ("Four-source bottom-up", "screened_four_source_bottom_up"),
        ("Four-source category sum", "screened_four_source_category_level_sum"),
        ("Three-source, no Municipality", "three_source_without_municipality_direct"),
    ]
    labels = [label for label, _ in chart_specs]
    ridge = [results[key]["test"]["ridge"]["wape_pct"] for _, key in chart_specs]
    baseline = [results[key]["test"]["baseline"]["wape_pct"] for _, key in chart_specs]

    y = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(11, 7))
    h = 0.36
    ax.barh(y - h / 2, ridge, height=h, label="Ridge")
    ax.barh(y + h / 2, baseline, height=h, label="Same hour last week")
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlabel("WAPE (%) — May 2025; lower is better")
    ax.set_title("Next-day forecast error by aggregation strategy")
    ax.grid(axis="x", alpha=0.25)
    ax.legend()
    for i, (r, b) in enumerate(zip(ridge, baseline)):
        ax.text(r + 0.35, i - h / 2, f"{r:.1f}%", va="center", fontsize=8)
        ax.text(b + 0.35, i + h / 2, f"{b:.1f}%", va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(args.output_dir / "forecast_accuracy.png", dpi=180)
    plt.close(fig)

    coverage_specs = [
        ("Six-source direct", "all_six_sources_direct"),
        ("Six-source bottom-up", "all_six_sources_bottom_up"),
        ("Six-source category sum", "all_six_category_level_sum"),
        ("Four-source sensitivity", "screened_four_source_direct"),
        ("Three-source, no Municipality", "three_source_without_municipality_direct"),
    ]
    cov_labels = [label for label, _ in coverage_specs]
    coverage = [
        results[key]["test"]["ridge_upper_coverage_pct"] for _, key in coverage_specs
    ]
    y = np.arange(len(cov_labels))
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.barh(y, coverage)
    ax.axvline(90, linestyle="--", label="90% calibration target")
    ax.set_yticks(y, cov_labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Actual hours at or below upper estimate (%)")
    ax.set_title("Upper-estimate coverage on the May 2025 test month")
    ax.grid(axis="x", alpha=0.25)
    ax.legend()
    for i, value in enumerate(coverage):
        ax.text(value + 1, i, f"{value:.1f}%", va="center", fontsize=9)
    fig.tight_layout()
    fig.savefig(args.output_dir / "upper_estimate_coverage.png", dpi=180)
    plt.close(fig)

    # Plot category-level monthly means from the aggregate audit CSV.
    import csv
    with args.monthly_means.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    category_rows = {
        "Residential": {},
        "Industrial": {},
        "Municipality": {},
    }
    for row in rows:
        label = row["site_or_aggregate"]
        month = row["month"]
        value_kw = float(row["mean_load_w"]) / 1000.0
        if label == "Residential category total":
            category_rows["Residential"][month] = value_kw
        elif label == "Industrial category total (all three)":
            category_rows["Industrial"][month] = value_kw
        elif label == "Municipality":
            category_rows["Municipality"][month] = value_kw

    months = sorted(set().union(*(set(values) for values in category_rows.values())))
    fig, ax = plt.subplots(figsize=(11, 6))
    for category, values in category_rows.items():
        x = [month for month in months if month in values]
        y_values = [values[month] for month in x]
        ax.plot(x, y_values, marker="o", linewidth=2, label=category)
    ax.set_xlabel("Month")
    ax.set_ylabel("Mean load (kW)")
    ax.set_title("Monthly mean load by consumer category")
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(args.output_dir / "category_monthly_mean.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
