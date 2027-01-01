# One combined model for every building (December 3, 2026; updated January 1, 2027)

**Decision (team, December 3):** the service no longer fits a model per
building. Ridge regression, XGBoost and a neural network are each trained
once on every dataset combined, and one of them, **XGBoost**, is served for
Azm and for every uploaded site. All three are stored in the bundle.

**Update, January 1:** 160 simulated buildings joined the training data, and
the inputs, scaling and settings were improved. Error fell for all three
models. How, and the scores for every month: [SIMULATED_DATA.md](SIMULATED_DATA.md).
This file describes the current model; the numbers of the December 3 version
are kept only where marked.

**Against the per-building Ridge it replaced:** better at Azm in August (12.6%
against 16.0%) and September (17.5% against 22.1%, on the same hours), and at
both other buildings. The December 3 version was worse in September (32.1%).
Undersized hours are not better in August (1.0% against 0.7%). The official
September result in `FINAL_RESULTS.md` remains the record of the per-building
model served when the test was opened; it does not describe this model.

**Corrected on December 3.** The first version of this file reported results
from training data with three faults, found by the neural-network evaluation
below: the synthetic community rows were wildly scaled, one German meter
hour was impossible, and the synthetic rows changed from run to run. Every
number here is from the corrected data (see "Data fixes").

Script: `scripts/train_combined_model.py` (about 10 minutes). Code:
`src/lebanon_energy/data/combined.py` (loading),
`src/lebanon_energy/features/recent.py` (inputs),
`src/lebanon_energy/models/global_model.py` (the model),
`src/lebanon_energy/models/combined_training.py` (evaluation and bundle).
Record: `results/combined_model.json`; tables: `outputs/combined_model/summary.md`.

## What it is trained on

Target everywhere: **net load** (load minus on-site solar) in kW; where no
solar is metered, net load is load. 518,853 training rows in the served
bundle, from 19 sources:

| Group | Sources | Rows |
| --- | --- | ---: |
| Azm campus (to July 31, 2026) | 1 | 2,299 |
| Household 3 | 1 | 6,880 |
| Souraya building | 1 | 4,073 |
| Community sources (Household 1, Municipality, Industrial 1, 2, 3) | 5 | 28,200 |
| Synthetic community total (Sami's moving-block bootstrap, half the real rows, mild strength) | 1 | 2,520 |
| German OPSD homes and industry (grid import minus export) | 9 | 130,526 |
| Simulated buildings (160, eight kinds) | 1 | 344,355 |

- **One level per building and day.** A 0.5 kW home and a 120 kW campus cannot
  share raw kW, so inputs and target are divided by the building's mean
  absolute net load over the previous 28 days, and forecasts are multiplied
  back. This is normalisation, not a per-building model: every building is
  forecast by the same fitted model.
- **Weights.** The simulated buildings carry 40% of the total weight; the 18
  other sources share the rest equally, so the German data does not swamp the
  Lebanese sources.
- **Inputs:** the same hour yesterday, last week, two days and two weeks ago
  and on the last three similar days; 7-day and four-week means of the hour;
  recent mean and peak load; days off; hour of the week. Lebanese holidays for
  Lebanese sources, none for German ones.
- **Target:** the difference from a simple typical value, the mean of four of
  those inputs.
- **Settings** were chosen on the 16 validation months: Ridge alpha 1 with
  robust refits; XGBoost depth 8, 300 trees, learning rate 0.05, absolute
  error; network of 32 and 16 units, weight decay 0.001, robust refits.
- **Azm from August 1 on is held back** from the served model so the Azm page
  can replay August and September out of sample. Every other source is
  used in full.
- Known caveats travel with the data: Industrial 2 and 3 look like
  sub-meters, Municipality has an unexplained level change, the synthetic
  rows are derived from the community data, and the German sites are a
  different country and climate.

### Data fixes (December 3)

| Fault | Effect | Fix |
| --- | --- | --- |
| Sami's daily multipliers were applied to the community **net** load, whose daily mean sits near zero | Factors in the hundreds: synthetic values reached -309 kW where the real total never passes 7 kW (spread 21 on the scaled target instead of about 1) | Multipliers are drawn from and applied to the community **load**; recorded solar is subtracted after (synthetic net = load x factor - PV). Spread now 1.4 |
| Germany residential3, 8 July 2017 17:00: 804 kW at a home with median 0.23 kW (meter-counter reset) | One impossible hour, and an inflated scale for that site | Hours above 5 times a site's 99.9th percentile of absolute kW are dropped (that one hour) |
| The synthetic blocks depended on set iteration order, which Python changes in every new process | Different training data in each run: the same network seed gave 21.8 to 37.8 kW MAE at Azm in August | Every series is kept in time order; two separate runs now give identical training data |

Tests: `tests/test_combined_data.py`.

## How it was evaluated

For each building and month, all three algorithms were trained on every
source's rows that existed before the month began, and the month was
forecast at each midnight from earlier readings. On the same hours, the
previous approach (a Ridge fitted on that building's own history with its
original inputs, same cutoff) and "same hour last week" were scored. Every method is
fitted once per month, so the comparison is like for like; it is not the
nightly refit of the official test, so the per-building numbers here differ
slightly from `FINAL_RESULTS.md`.

- **Validation months** in this table: Azm August 2026, Household 3 June 2025,
  Souraya October 2026. The served algorithm is the best over all 16 validation
  months of SIMULATED_DATA.md (Ridge 35.2%, **XGBoost 34.4%**, network 35.2%).
  The three-month rule used on December 3 would have picked the network; the
  rule was changed after seeing this.
- **Earlier test months** had already been opened, so these scores are
  post-hoc: Azm September 2026, Household 3 July 2025, Souraya November 1–26.
- Upper estimate: forecast plus the 90th percentile of the method's own
  errors at that clock hour over the previous 28 days. Errors from before the
  month are in-sample for every method alike.

## Results (error = MAE as a share of mean absolute net load)

| Building, month | Last week | Own-building Ridge (before) | Combined Ridge | **Combined XGBoost (served)** | Combined neural network |
| --- | ---: | ---: | ---: | ---: | ---: |
| Azm, Aug (validation) | 17.3% | 16.0% | 12.9% | **12.6%** | 13.5% |
| Household 3, Jun (validation) | 53.4% | 47.8% | 42.1% | 42.0% | **39.8%** |
| Souraya, Oct (validation) | 62.4% | 61.7% | 42.5% | 42.4% | **40.8%** |
| **Mean of the three** | | | 32.5% | 32.4% | **31.4%** |
| Azm, Sep (test, post-hoc) | 22.4% | 22.1% | 22.0% | **17.5%** | 20.4% |
| Household 3, Jul (test, post-hoc) | 64.1% | 52.9% | 48.5% | 50.2% | **47.8%** |
| Souraya, Nov (test, post-hoc) | 40.8% | 47.5% | 32.9% | 32.8% | **32.6%** |

Azm generator simulation (upper estimate, 10% reserve, no dip hold):

| Azm | Coverage | Undersized | Oversized |
| --- | ---: | ---: | ---: |
| August, own-building Ridge | 87.7% | 0.7% | 15.7% |
| August, combined XGBoost (December 3 version) | 89.2% | 0.8% | 12.5% |
| August, combined XGBoost | 86.2% | 1.0% | 11.4% |
| September, own-building Ridge | 87.7% | 2.9% | 43.1% |
| September, combined XGBoost (December 3 version) | 87.4% | 3.4% | 42.6% |
| September, combined XGBoost | 89.8% | 2.6% | 46.5% |

## Why it came out this way

- **The three algorithms are close.** Over 16 months they are within one
  point, so the lead of XGBoost is small.
- **September improved because the model follows the building.** The December 3
  version could not forecast above the loads it had seen. The 28-day level and
  the typical value now rise with the load, and the simulated buildings contain
  such rises. The first days of term still fail: nothing known at midnight
  announces them.
- **Better forecasts did not make the schedule safer.** The margin is rebuilt
  from each model's own errors, so a more accurate model gets a smaller margin.
  In August this saves oversized hours at slightly more undersized ones.
- **Smaller sites gain.** Souraya's short history benefits most (42% against
  62% in October, 33% against 48% in November).
- **A repeating site no longer loses to "last week".** On the review's example
  upload the error is 1.0 kW against 1.2 kW (3.3 kW with the December 3 version).

## Neural-network evaluation (course chapter 7)

Chapter 6's metrics (MAE, RMSE, bias, train/test gap) are applied to all three
algorithms above. Chapter 7 (Deep Learning, slides 59, 96, 110, 134–135; notes
sections 8, 16, 18, 19, 41) adds how a network itself is judged, and that is
applied to the combined network here: MSE as the regression cost; training
against validation loss per epoch to tell underfitting from overfitting;
the same across model sizes; early stopping on validation loss with patience;
preprocessing fitted on training rows only. Seed spread is added as common
practice, not from the notes.

Script: `scripts/evaluate_neural_network.py` (about 35 minutes). Code:
`src/lebanon_energy/evaluation/neural_network.py`. Record:
`results/neural_network_evaluation.json`; tables and the per-epoch curves:
`outputs/neural_network_evaluation/`.

**Holdout.** The last 15% of every source's rows, in time (never a random
split), with the scaler fitted on the first 85% only. Loss is the weighted MSE
on the scaled target the network learns (the difference from the typical
value). The losses cannot be compared with those of the December 3 version,
whose target was different.

**Learning curves, five seeds (60 epochs):**

| Seed | Best epoch | Training loss | Validation loss | Gap | Validation loss rise after best |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 37 | 0.430 | 0.380 | -0.050 | +1.3% |
| 1 | 6 | 0.486 | 0.382 | -0.104 | +3.8% |
| 2 | 4 | 0.487 | 0.384 | -0.104 | +1.1% |
| 3 | 5 | 0.488 | 0.381 | -0.107 | +4.2% |
| 4 | 22 | 0.441 | 0.381 | -0.061 | +1.7% |

**Model complexity** (each size stopped early on the holdout, patience 10):

| Hidden layers | Stopped at epoch | Training loss | Validation loss | Gap |
| --- | ---: | ---: | ---: | ---: |
| (8) | 24 | 0.512 | 0.387 | -0.125 |
| (16, 8) | 6 | 0.501 | 0.389 | -0.112 |
| **(32, 16), used** | 5 | 0.489 | 0.382 | -0.107 |
| (64, 32) | 5 | 0.475 | 0.377 | -0.098 |
| (128, 64) | 9 | 0.425 | 0.373 | -0.053 |

**Seed stability** (five seeds, each trained exactly as in the bundle, then
scored on the months):

| Building, month | MAE kW (range over seeds) | RMSE kW | R² (range) | nMAE |
| --- | --- | ---: | --- | ---: |
| Azm, Aug (validation) | 11.46 (11.11 to 11.73) | 20.54 | 0.31 (0.30 to 0.34) | 13.2% |
| Household 3, Jun (validation) | 0.193 (0.188 to 0.197) | 0.371 | 0.69 (0.67 to 0.70) | 40.9% |
| Souraya, Oct (validation) | 2.40 (2.37 to 2.43) | 3.92 | 0.67 (0.66 to 0.69) | 41.4% |
| Azm, Sep (test, post-hoc) | 27.87 (26.93 to 29.12) | 46.91 | 0.79 (0.78 to 0.79) | 19.5% |
| Household 3, Jul (test, post-hoc) | 0.432 (0.426 to 0.441) | 0.606 | 0.71 (0.71 to 0.72) | 48.2% |
| Souraya, Nov (test, post-hoc) | 1.93 (1.90 to 1.96) | 3.04 | 0.82 (0.81 to 0.82) | 32.2% |

**What it shows:**

- **No sign of overfitting in the loss.** Validation loss is below training
  loss for every seed and size. The last weeks of the sources are simply
  easier to predict than the earlier ones, so the gap alone proves little; the
  clearer sign is that validation loss rises only 1% to 4% after its best
  epoch while training loss keeps falling.
- **Size matters little.** From 8 to 128 units validation loss goes from 0.387
  to 0.373. The largest is about 2% better; the size fixed in advance is kept.
- **Early stopping.** The network in the bundle stopped after 37 epochs in its
  last refit, on a random 10% of the training rows (R² 0.56 there). The
  chronological holdout puts the best epoch at 4 to 37, on a flat curve.
- **Stable across seeds.** The MAE range over five seeds is 3% to 5% of the
  mean, and 8% at Azm in September.
- **The network improved most** from the update: Azm August 17.8% to 13.2%,
  September 29.3% to 19.5%.
- **What first exposed the data faults.** In December, before the fixes, this
  check showed validation loss 40 against training loss 4.8 at every size: a
  gap no model setting could close. Almost all of it came from the synthetic
  rows and one German meter hour (see "Data fixes").

## What changed in the service

- `outputs/serving/azm_bundle.joblib` now holds the three combined models,
  the served algorithm, and Azm's profiles and stored margins. The API refuses
  a bundle built before January 2027 (its inputs differ) and asks to rebuild it.
- `POST /forecast` (Azm) and `POST /sites/forecast` (uploads) both use the
  served combined model; responses carry a `model` block naming the
  algorithm and the training sources. The forecast method label is `model`
  instead of `ridge`.
- Demand is now net-load forecast plus the solar profile (the combined model
  forecasts net load only).
- The Why panel splits the peak forecast into input contributions that add
  up to it: exactly for Ridge, and with XGBoost's built-in TreeSHAP for the
  served XGBoost (checked on 200 rows: parts add up within 0.001 kW). Unlike
  Ridge, an XGBoost part also depends on the other inputs. The neural
  network has no breakdown.
- To serve a different algorithm:
  `python scripts/train_combined_model.py --served ridge` (or
  `neural_network`).
