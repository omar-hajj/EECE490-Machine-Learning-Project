# Synthetic-data augmentation experiment for community load forecasting

**Status:** completed exploratory side experiment  
**Scope:** six-source community aggregate only  
**Target:** hourly mean gross load power (W)  
**Forecast horizon:** next 24 hours, evaluated as rolling daily forecasts  
**Original project impact:** none; this experiment is separate and does not change the building-level model or application

## 1. Research question

Can additional synthetic training examples, derived only from the six existing consumer datasets, improve the accuracy or safety coverage of the community-level load forecast when compared with training on real observations only?

The purpose is not to make the dataset look larger. The question is whether controlled, data-derived augmentation helps a model generalize to real observations it has not been fitted on.

## 2. Data and scope

The same six sources from the earlier community experiment were used:

- Residential: Household 1 and Household 3
- Industrial: Industrial 1, Industrial 2, and Industrial 3
- Municipality: Municipality

The input archives contained 51 monthly workbooks and 74,292 half-hourly source rows. The existing community loader and cleaning rules were reused without modification. Source readings were paired into complete hourly mean gross-load values and aligned across all six sources. March 30, 2025 was excluded because of inconsistent clock transitions; the known Household 3 frozen interval was masked; incomplete hourly bins were omitted. After alignment, the six-source series contained 3,590 common hourly observations over January–May 2025.

The six-source group follows the user's defined community grouping. The meter workbooks do not establish a common feeder or physical network topology. Industrial 2 and 3 retain the scale/correlation caveats described in the earlier community experiment, and the Municipality series has a large level shift in May whose cause is unconfirmed.

## 3. Evaluation design

The model and split were held consistent with the preceding community experiment:

| Period | Use | Evaluation |
|---|---|---|
| January–March 2025 | Historical training pool | Expanding training history, available only up to each forecast issue time |
| April 2025 | Validation and candidate selection | 25 complete forecast days / 600 hourly predictions |
| May 2025 | Historical holdout comparison | 31 complete forecast days / 744 hourly predictions |

The forecasts are rolling one-day-ahead forecasts. For each date, the model is refitted using data available before that date. April was used to choose among five predeclared augmentation settings. The Ridge regularization parameter was fixed at **alpha = 300**, matching the prior community experiment so the augmentation method, rather than another hyperparameter search, was the focus.

The same-hour-previous-week forecast (168-hour lag) was retained as a baseline. Forecast error was evaluated using WAPE, MAE, and RMSE. Safety upper-estimate coverage was assessed separately: a nonnegative margin equal to the 90th percentile of April actual-minus-predicted residuals was calibrated for each training strategy and carried unchanged into May.

**Holdout caveat:** May was used as the held-out month in the prior community experiment and has already been inspected in the wider project. It is not a fresh, blind, independent test cohort. The results below are therefore exploratory historical evidence, not a final external validation.

## 4. Synthetic-data generation method

A transparent moving-block bootstrap was used instead of a black-box generator:

1. At each forecast issue time, find fully observed, midnight-aligned 14-day blocks whose final reading is strictly before that forecast date.
2. Sample one of those blocks with replacement.
3. For each day in the block, sample a weekday-specific daily level factor from historical complete-day means available before the forecast date. Each factor is the day's mean divided by the median daily mean for that weekday. The empirical factor pool is clipped to its central 90% and normalized by its median.
4. Apply one multiplier to all 24 hourly readings within each synthetic day. Mild perturbation uses half the sampled deviation from 1; full perturbation uses the full deviation.
5. Use the first seven days of the transformed block to provide 24-hour and 168-hour lag context. Convert the following seven days into synthetic supervised training rows using the same 170-feature representation as the real model: 168 hour-of-week indicators, lag 24h, and lag 168h.
6. Append those synthetic rows to the real training rows. The validation and holdout targets remain real observations only.

The multiplier calculation and block selection are restricted to history available before each forecast issue time. Synthetic targets and their lag features all come from the same transformed block, avoiding mismatched independently sampled lag/target values.

### Candidate settings

| Candidate | Synthetic rows as share of real training rows | Perturbation strength |
|---|---:|---:|
| Real-only | 0% | none |
| Half-data mild | 50% | 50% of empirical deviation from 1 |
| Equal-data mild | 100% | 50% of empirical deviation from 1 |
| Half-data full | 50% | 100% of empirical deviation from 1 |
| Equal-data full | 100% | 100% of empirical deviation from 1 |

The lowest April WAPE determined the selected setting. Ties would prefer less synthetic data and then lower perturbation strength. A fixed random seed makes the experiment reproducible.

## 5. Results

### April validation: candidate selection

| Training strategy | WAPE | MAE (W) | RMSE (W) | Weekly baseline WAPE |
|---|---:|---:|---:|---:|
| Real-only | 33.58% | 369.96 | 458.76 | 37.29% |
| Half-data mild | **33.51%** | **369.24** | 465.00 | 37.29% |
| Equal-data mild | 33.85% | 373.02 | 471.39 | 37.29% |
| Half-data full | 33.68% | 371.13 | 467.36 | 37.29% |
| Equal-data full | 34.31% | 378.05 | 477.04 | 37.29% |

Half-data mild was selected. Its WAPE advantage over real-only was only **0.07 percentage points**, a very small difference. Increasing synthetic data to 1.0x real training rows did not help validation performance; both equal-data variants were worse than real-only. The weekly baseline was 37.29% WAPE.

![April WAPE across synthetic augmentation settings](plots/april_candidate_wape.png)

### May historical holdout: selected strategy versus real-only

| Training strategy | WAPE | MAE (W) | RMSE (W) | Weekly baseline WAPE | Upper-estimate coverage |
|---|---:|---:|---:|---:|---:|
| Real-only | **37.10%** | **614.50** | **773.67** | 44.61% | **52.4%** |
| Selected half-data mild | 37.44% | 620.01 | 778.25 | 44.61% | 51.6% |

The selected augmentation setting was **0.33 percentage points worse** in May WAPE than real-only training. MAE and RMSE were also slightly worse. Upper-estimate coverage fell from 52.4% to 51.6%. Both forecasting models beat the previous-week baseline on point WAPE, but neither reached reliable safety coverage.

![May heldout WAPE comparison](plots/may_holdout_wape.png)

The April-calibrated upper margin achieved 90% coverage in April by construction. Applied unchanged to May, coverage fell substantially for both strategies. Synthetic augmentation did not improve this safety result.

## 6. Interpretation

This experiment does **not** provide evidence that the tested synthetic-data augmentation improves the real-data forecast. The mild half-data setting had a negligible validation advantage, but the advantage did not transfer to May. The selected augmented model was slightly worse than real-only training on the historical holdout, including its safety coverage.

A plausible explanation is that the synthetic samples mostly recycle the same observed temporal patterns and daily-level variation. They can change the weighting and scale distribution of familiar examples, but they do not introduce independent measurements or new demand regimes. When the real series shifts, as observed in May, resampling the earlier history cannot teach the model what the new pattern means.

The most defensible result is therefore a negative one: **with this dataset, model, and transparent augmentation scheme, synthetic training examples did not produce a reliable improvement.** More synthetic examples should not be treated as a substitute for more representative real measurements.

## 7. Limitations and safe use

- The source set is small and mixed. Industrial 2 and Industrial 3 have previously identified scale/correlation concerns; the Municipality series has an unexplained level shift.
- The user-defined six-source community grouping is not independently verified against feeder/network topology.
- The synthetic values are transformations of historical observations, not independent data. Their apparent sample count must not be interpreted as an equivalent increase in evidence.
- The experiment tests one Ridge feature design and a small predeclared set of augmentation settings. It does not establish that every possible synthetic-data method is ineffective.
- April includes only 25 complete forecast days. A 0.07 percentage-point WAPE difference is too small to treat as convincing improvement, especially with serially related hourly errors.
- May is not a fresh blind holdout because it was inspected in the earlier community experiment.
- The target is gross load power in W, not energy consumption in kWh or net load. This side experiment does not justify generator sizing or operational safety decisions.

**Recommendation:** keep the synthetic-data method as a documented research experiment only. Retain real-only training as the reference. Do not integrate synthetic augmentation into the operational model unless a later, independently collected and untouched real-data evaluation demonstrates a repeatable improvement in both point accuracy and safety coverage.

## 8. Reproducibility and privacy

The script is `scripts/run_synthetic_augmentation.py`. It imports the prior community loader from `community_forecasting/scripts/run_community_forecasting.py` so that the same source parsing and cleaning rules are reused. The included tests verify that daily factors do not use future observations, sampled blocks end before the forecast cutoff, and synthetic output is deterministic for a fixed seed.

The results directory contains aggregate metrics and diagnostics only. Raw readings, timestamps, and hourly prediction traces are not exported. Keep the six original source archives and workbooks private unless explicit permission to publish them is obtained.
