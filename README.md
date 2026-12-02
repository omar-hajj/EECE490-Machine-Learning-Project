# Community-level load forecasting (side experiment)

This folder contains a **separate, reproducible experiment** that groups six Lebanese electricity-consumer datasets as one user-defined community and compares direct aggregate forecasting with bottom-up and category-level forecasting. It does not change the existing building-level forecasting model, its data, settings, results, app, or generator recommendations.

## Result at a glance

For the primary six-source aggregate (Household 1, Household 3, Industrial 1, Industrial 2, Industrial 3, and Municipality), the May 2025 test WAPE was **37.10%** for one Ridge model trained on the combined total, compared with **37.27%** when six separate site predictions were summed, **37.13%** when residential/industrial/municipality category predictions were summed, and **44.61%** for the same-hour-last-week baseline.

The safety result was poor: a margin calibrated to 90% coverage on April achieved only **52.4% coverage** in May. The Municipality series had a large, unexplained level increase and was a major contributor. A screened four-source sensitivity without the two questionable industrial traces was similarly inaccurate and unsafe; excluding Municipality improved the three-source sensitivity to 19.31% WAPE and 82.0% coverage, still below the 90% target.

See [`COMMUNITY_FORECASTING_EXPERIMENT.md`](COMMUNITY_FORECASTING_EXPERIMENT.md) for the complete data audit, method, results, caveats, and conclusions. Summary charts are [`forecast_accuracy.png`](plots/forecast_accuracy.png) and [`upper_estimate_coverage.png`](plots/upper_estimate_coverage.png).

## Community definition and limitations

The six datasets are grouped together based on the user's definition. The source workbooks do not provide feeder/topology identifiers or independently verify that the sites share a physical electricity-supply connection. Treat the result as a **user-defined Lebanon-wide synthetic aggregate**, not measured demand on a verified shared feeder or network.

## Data sources and privacy

The experiment reads six private ZIP archives containing monthly XLSX files:

- `Household1 Data.zip`
- `Household3 Data.zip`
- `Industrial 1 Data.zip`
- `Industrial 2 Data.zip`
- `Industrial 3 Data.zip`
- `Municipality Data.zip`

The script accepts uploaded variants with suffixes such as `(1)`. Keep the ZIPs in a local folder such as `data/community_private/`. **Do not commit the original ZIPs or raw/half-hourly/hourly readings.** Permission to publish the source meter data has not been established. The committed result files contain only audit counts, monthly summaries, correlations, and forecasting metrics.

## Reproduce

Requires Python 3.10+, NumPy, and scikit-learn. A minimal standalone dependency list is in [`requirements-community.txt`](requirements-community.txt).

From the project root:

```bash
python community_forecasting/scripts/run_community_forecasting.py \
  --data-dir data/community_private \
  --output-dir community_forecasting/results
```

The script parses XLSX files inside the six ZIP archives using Python's standard library, creates hourly means from complete pairs of half-hour readings, tunes Ridge regularization separately for the six-source total and screened sensitivities using April only, evaluates May, and writes summary-only outputs under `results/`.

## Output files

- `results/community_forecasting_summary.json` — full summary, input archive hashes, data checks, alpha selections, and scores.
- `results/site_audit_summary.csv` — per-source summary statistics and flags.
- `results/workbook_audit_counts.csv` — row counts, timestamp boundaries, duplicate and blank-cell counts, and interval summaries per workbook.
- `results/monthly_mean_load_w.csv` — monthly mean power summaries, not raw time series.
- `results/alpha_tuning.csv` — April validation results for the Ridge regularization candidates, by aggregate definition.
- `results/forecast_scores.csv` — validation and May test metrics.

## Interpretation boundary

This is a retrospective experiment that combines meter series the user identified as belonging to one Lebanese community. It is not evidence of demand on a physically verified shared feeder, municipality, or generator network. It does not estimate fuel savings or generator capacity, and it does not replace or modify the original application.
