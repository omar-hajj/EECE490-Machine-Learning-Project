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

**With the main project's forecaster.** Applied unchanged to the same six-source total and the same 744 May hours, the project's building-level forecaster gave the same accuracy (36.79% WAPE) and **84.3% coverage**, because its margin is recomputed every day from the last 28 days. The price is a wider band: 996 W on average against 322 W for the fixed margin. See section 5.4 of the report.

The experiment also identified data-quality concerns, especially the very low typical readings and high correlations in Industrial 2 and Industrial 3, an unexplained increase in Municipality load, and a known Household 1 identity concern in February/March. These caveats are described in the full report.

## Synthetic-data augmentation follow-up

A separate follow-up tested whether adding synthetic training examples generated from the same six datasets improved the community forecast. It used a 14-day moving-block bootstrap with weekday-conditioned daily-level perturbations. Five predeclared settings were compared on April validation; the selected setting added synthetic rows equal to 50% of the real training rows, with mild perturbation.

| Evaluation | Real-data-only | Selected synthetic augmentation |
|---|---:|---:|
| April validation WAPE | 33.58% | 33.51% |
| May historical holdout WAPE | **37.10%** | 37.44% |
| May upper-estimate coverage | **52.4%** | 51.6% |

The tiny April improvement (0.07 percentage points) did not transfer to May. The augmented model was slightly worse on the May historical holdout, including safety coverage. This experiment therefore provides **no reliable evidence of benefit** and does not justify adding synthetic data to operational forecasting.

See [`synthetic_augmentation/README.md`](synthetic_augmentation/README.md) for the summary and reproduction commands, and [`synthetic_augmentation/SYNTHETIC_AUGMENTATION_EXPERIMENT.md`](synthetic_augmentation/SYNTHETIC_AUGMENTATION_EXPERIMENT.md) for the method, results, caveats, and limitations.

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

## Reproduce the community experiment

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

The script parses XLSX files inside the six ZIP archives using Python's standard library, creates hourly means from complete pairs of half-hour readings, tunes Ridge regularization separately for the six-source total and screened sensitivities using April only, evaluates May, and writes summary-only outputs under `results/`.

## Reproduce the synthetic augmentation follow-up

The follow-up reuses the same private source ZIPs and the existing community loader/cleaning rules. Run it from the project root:

```bash
python community_forecasting/synthetic_augmentation/scripts/run_synthetic_augmentation.py \
  --data-dir data/community_private \
  --output-dir community_forecasting/synthetic_augmentation/results
```

Run its tests with:

```bash
python -m unittest discover -s community_forecasting/synthetic_augmentation/tests -v
```

The script exports aggregate scores and synthetic-generation diagnostics only. It does not export raw readings or timestamp-level predictions. May has already been examined in the earlier community experiment, so it is an internal historical holdout rather than a fresh blind test.

## Output files

- `COMMUNITY_FORECASTING_EXPERIMENT.md` — full community data audit, forecasting method, results, caveats, and conclusions.
- `CONTRIBUTIONS.md` — contribution record and AI-assistance disclosure for the community experiments.
- `scripts/run_community_forecasting.py` — data processing and community forecasting experiment.
- `scripts/run_project_forecaster.py` — application of the main project's forecaster to the community aggregate.
- `scripts/plot_community_results.py` — graph generation from summary-only results.
- `tests/` — unit tests for community forecasting functions.
- `results/` — summary JSON, aggregate audit tables, tuning results, forecast scores, and verification receipt; no raw meter readings.
- `plots/` — report graphs.
- `synthetic_augmentation/` — separate synthetic-data augmentation method, tests, plots, summary outputs, and detailed report.
- `requirements-community.txt` — Python dependencies.

## Interpretation boundary

This is a retrospective experiment that combines meter series the user identified as belonging to one Lebanese community. It is not evidence of demand on a physically verified shared feeder, municipality, or generator network. It does not estimate fuel savings or generator capacity, and it does not replace or modify the original application. The synthetic augmentation follow-up is exploratory and did not show a reliable improvement over real-data-only training.
