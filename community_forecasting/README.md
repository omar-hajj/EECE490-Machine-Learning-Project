# Community-level load forecasting (side experiment)

This folder contains a **separate, reproducible side experiment** for forecasting the combined load of six consumer datasets that the user confirmed belong to one community: Household 1, Household 3, Industrial 1, Industrial 2, Industrial 3, and Municipality. The source workbooks do not contain feeder or network-topology identifiers, so the group definition follows the user's confirmation; a shared physical feeder is not independently verified.

The experiment does **not** change the existing building-level forecasting model, its official results, the application, or generator recommendations.

## Main finding

For the May 2025 test month, the six-source aggregate produced:

| Forecast strategy | Ridge WAPE | Weekly baseline WAPE | Upper-estimate coverage |
|---|---:|---:|---:|
| One model on the combined total | **37.10%** | 44.61% | 52.4% |
| Forecast six sources separately, then sum | 37.27% | 44.61% | 53.6% |
| Forecast the three consumer categories separately, then sum | 37.13% | 44.61% | 54.8% |

The three point-forecast approaches were very similar and improved on the same-hour-last-week baseline. However, an additive safety margin calibrated to 90% coverage on April achieved only **52.4% coverage** in May. The safety estimate did not transfer reliably across the month change.

**With the main project's forecaster.** Applied unchanged to the same six-source
total and the same 744 May hours, the project's building-level forecaster gave
the same accuracy (36.79% WAPE) and **84.3% coverage**, because its margin is
recomputed every day from the last 28 days. The price is a wider band: 996 W on
average against 322 W for the fixed margin. See section 5.4 of the report.

The experiment also identified data-quality concerns, especially the very low typical readings and high correlations in Industrial 2 and Industrial 3, an unexplained increase in Municipality load, and a known Household 1 identity concern in February/March. These caveats are described in the full report.

### Results graphs

**Monthly load patterns by consumer category**

![Monthly mean load by consumer category](plots/category_monthly_mean.png)

**May 2025 forecast error comparison**

![May 2025 forecast error comparison](plots/forecast_accuracy.png)

**May 2025 upper-estimate coverage**

![May 2025 upper-estimate coverage](plots/upper_estimate_coverage.png)

## Data and privacy

The analysis used six private ZIP archives containing **51 monthly workbooks and 74,292 half-hour observations**. The common period across all six sources is January–July 2025; January–May 2025 was used for this initial experiment, with May as the within-experiment held-out month.

**Do not upload the original meter ZIP archives, Excel workbooks, or raw timestamp-level readings to GitHub.** Permission to publish the original measurements has not been established. The included results are aggregate summaries, audit counts, and forecast metrics only.

## Reproduce the experiment

Requires Python 3.10+, NumPy, and scikit-learn. Plot regeneration also requires Matplotlib. Install the dependencies with:

```bash
python -m pip install -r community_forecasting/requirements-community.txt
```

Keep the six private source ZIPs locally in a folder such as `data/community_private/`, outside this experiment folder. The script recognizes the archive names by their prefixes, including uploaded filenames with suffixes such as `(1)`.

Run from the project root:

```bash
python community_forecasting/scripts/run_community_forecasting.py \
  --data-dir data/community_private \
  --output-dir community_forecasting/results
```

Regenerate the three graphs from the summary-only results and monthly aggregate CSV:

```bash
python community_forecasting/scripts/plot_community_results.py \
  --summary community_forecasting/results/community_forecasting_summary.json \
  --monthly-means community_forecasting/results/monthly_mean_load_w.csv \
  --output-dir community_forecasting/plots
```

Run the included unit tests:

```bash
python -m unittest discover -s community_forecasting/tests -v
```

## Included files

- `COMMUNITY_FORECASTING_EXPERIMENT.md` — full methodology, data audit, results, limitations, and conclusions.
- `CONTRIBUTIONS.md` — contribution record and AI-assistance disclosure for this side experiment.
- `scripts/run_community_forecasting.py` — data processing and forecasting experiment.
- `scripts/plot_community_results.py` — graph generation from summary outputs.
- `scripts/run_project_forecaster.py` — the main project's forecaster applied unchanged to the same aggregates (about 10 minutes).
- `tests/test_community_forecasting.py` — unit tests for key processing and metric functions.
- `results/` — summary JSON, aggregate audit tables, tuning results, forecast scores, and verification receipt; no raw meter readings.
- `plots/` — report graphs (category patterns, forecast error, and upper-estimate coverage).
- `requirements-community.txt` — Python dependencies.

## Interpretation boundary

This is a retrospective side experiment, not a fresh independent external evaluation. The May test month has been examined elsewhere in the wider project. The target is **gross load power**, not net load or energy consumption. The forecast does not establish generator capacity, fuel savings, operational safety, or demand on a verified shared electrical feeder. The poor May upper-estimate coverage is an important negative finding; this experiment is not suitable for operational safety decisions.
