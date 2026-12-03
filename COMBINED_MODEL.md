# One combined model for every building (December 3, 2026)

**Decision (team, December 3):** the service no longer fits a model per
building. Ridge regression, XGBoost and a neural network were each trained
once on every supplied dataset combined, and the one with the lowest
validation error, **XGBoost**, is now served for Azm and for every uploaded
site. All three trained models are stored in the bundle.

**What this costs, stated plainly:** at Azm, the main case study, the
combined XGBoost is better than the per-building Ridge it replaces on the
validation month (August error 14.2% against 16.0%) but worse on September
(32.1% against 22.1% on the same hours and footing, with 3.4% undersized
hours against 2.9%). At Household 3 it is level; at Souraya it is clearly
better. The official September result in `FINAL_RESULTS.md` remains the
record of the per-building model that was served when the test was opened;
it does not describe the combined model.

**Corrected the same day.** The first version of this file reported results
from training data with three faults, found by the neural-network evaluation
below: the synthetic community rows were wildly scaled, one German meter
hour was impossible, and the synthetic rows changed from run to run. Every
number here is from the corrected data (see "Data fixes").

Script: `scripts/train_combined_model.py` (about 20 minutes). Code:
`src/lebanon_energy/data/combined.py` (loading),
`src/lebanon_energy/models/global_model.py` (the model),
`src/lebanon_energy/models/combined_training.py` (evaluation and bundle).
Record: `results/combined_model.json`; tables: `outputs/combined_model/summary.md`.

## What it is trained on

Target everywhere: **net load** (load minus on-site solar) in kW; where no
solar is metered, net load is load. 174,498 training rows in the served
bundle, from 18 sources:

| Group | Sources | Rows |
| --- | --- | ---: |
| Azm campus (to July 31, 2026) | 1 | 2,299 |
| Household 3 | 1 | 6,880 |
| Souraya building | 1 | 4,073 |
| Community sources (Household 1, Municipality, Industrial 1, 2, 3) | 5 | 28,200 |
| Synthetic community total (Sami's moving-block bootstrap, half the real rows, mild strength) | 1 | 2,520 |
| German OPSD homes and industry (grid import minus export) | 9 | 130,526 |

- **One scale per source.** A 0.5 kW home and a 120 kW campus cannot share
  raw kW, so each source's target and history inputs are divided by its
  mean absolute net load, and forecasts are multiplied back. For a new
  upload the scale is the mean of its history. This is normalisation, not a
  per-building model: every building is forecast by the same fitted model.
- **Equal weight per source.** Each of the 18 sources carries the same total
  weight, so the German data (75% of the rows) does not swamp the Lebanese
  sources. It still has 9 of 18 shares.
- **Inputs** are the project's holiday-aware features: hour of the week,
  the same hour yesterday and last week, and a yesterday-was-a-holiday flag.
  Lebanese holidays for Lebanese sources, none for German ones.
- **Settings** were fixed in advance: Ridge alpha 1 (the project's value),
  XGBoost depth 3, 200 trees, learning rate 0.05 (`config/walk_forward.json`),
  neural network with layers of 32 and 16 units and weight decay 0.001
  (from Houssein's experiment), early stopping.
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
previous approach (a Ridge fitted on that building's own history, same
inputs and cutoff) and "same hour last week" were scored. Every method is
fitted once per month, so the comparison is like for like; it is not the
nightly refit of the official test, so the per-building numbers here differ
slightly from `FINAL_RESULTS.md`.

- **Validation months** chose the served algorithm: Azm August 2026,
  Household 3 June 2025, Souraya October 2026.
- **Earlier test months** had already been opened, so these scores are
  post-hoc: Azm September 2026, Household 3 July 2025, Souraya November 1–26.
- Upper estimate: forecast plus the 90th percentile of the method's own
  errors at that clock hour over the previous 28 days. Errors from before the
  month are in-sample for every method alike.

## Results (error = MAE as a share of mean absolute net load)

| Building, month | Last week | Own-building Ridge (before) | Combined Ridge | **Combined XGBoost (served)** | Combined neural network |
| --- | ---: | ---: | ---: | ---: | ---: |
| Azm, Aug (validation) | 17.3% | 16.0% | 17.9% | **14.2%** | 18.0% |
| Household 3, Jun (validation) | 53.4% | **47.8%** | 48.1% | 48.0% | 49.4% |
| Souraya, Oct (validation) | 62.4% | 61.7% | **46.4%** | 48.2% | 49.2% |
| **Mean, validation** | | | 37.5% | **36.8%** | 38.8% |
| Azm, Sep (test, post-hoc) | 22.4% | **22.1%** | 24.9% | 32.1% | 30.2% |
| Household 3, Jul (test, post-hoc) | 64.1% | 52.9% | **52.0%** | 54.4% | 55.0% |
| Souraya, Nov (test, post-hoc) | 40.8% | 47.5% | **33.8%** | 34.1% | 35.2% |

Azm generator simulation (upper estimate, 10% reserve, no dip hold):

| Azm | Coverage | Undersized | Oversized |
| --- | ---: | ---: | ---: |
| August, own-building Ridge | 87.7% | 0.7% | 15.7% |
| August, combined XGBoost | 89.2% | 0.8% | 12.5% |
| September, own-building Ridge | 87.7% | 2.9% | 43.1% |
| September, combined XGBoost | 87.4% | 3.4% | 42.6% |
| September, combined Ridge | 88.0% | 4.1% | 45.2% |

## Why it came out this way

- **The three algorithms are close.** Mean validation error 36.8% to 38.8%;
  XGBoost was chosen by the rule fixed in advance (lowest mean), but its lead
  over Ridge (0.7 points) is small enough to be noise. With the corrected
  data, one shared Ridge works: the per-source scaling and the lag inputs
  carry most of each building's shape. (The first version said combined
  Ridge failed at 58%; that failure came from the broken synthetic rows.)
- **August at Azm is better than before.** Data from many buildings steadies
  the forecast: the combined XGBoost is 14.2% against 16.0% for Azm's own
  Ridge, with fewer oversized hours (12.5% against 15.7%) at equal safety.
- **September exposes the cost of trees.** Azm's September load was far above
  anything in its own history. A tree cannot predict above the largest value
  it was trained on, and the combined model learned mostly from sources whose
  load does not jump at the start of a term, so it follows the jump slowly
  (bias +29.9 kW against +16.9 kW for the per-building Ridge). The combined
  Ridge, which extrapolates linearly, is much closer (24.9%). This is the
  same finding as the earlier per-building comparison (`WEEK2_RESULTS.md`).
- **Smaller sites gain.** Souraya's short history benefits most (46–49%
  against 62% on validation, 34% against 48% on test).
- **A perfectly repeating site favours "last week".** On the review's
  example upload (the same week repeated with noise) the combined model's
  error is 3.3 kW against 1.2 kW for "same hour last week"; the per-building
  Ridge matched the baseline. A model trained on other buildings
  under-forecasts that site's daytime level. The margin, rebuilt from the
  site's own errors, still gives the right generator schedule.
- **The safety margin carries the safety either way.** Coverage stays near
  87% to 95% for every method because the margin is rebuilt from each
  method's own errors.

## Neural-network evaluation (course chapter 7)

Chapter 6's metrics (MAE, RMSE, bias, train/test gap) are applied to all three
algorithms above. Chapter 7 (Deep Learning, slides 59, 96, 110, 134–135; notes
sections 8, 16, 18, 19, 41) adds how a network itself is judged, and that is
applied to the combined network here: MSE as the regression cost; training
against validation loss per epoch to tell underfitting from overfitting;
the same across model sizes; early stopping on validation loss with patience;
preprocessing fitted on training rows only. Seed spread is added as common
practice, not from the notes.

Script: `scripts/evaluate_neural_network.py` (about 40 minutes). Code:
`src/lebanon_energy/evaluation/neural_network.py`. Record:
`results/neural_network_evaluation.json`; tables and the per-epoch curves:
`outputs/neural_network_evaluation/`.

**Holdout.** The last 15% of every source's rows, in time (never a random
split), with the encoder and scaler fitted on the first 85% only. Loss is the
weighted MSE on the scaled target (each source divided by its mean absolute
net load), the quantity the network minimises.

**Learning curves, five seeds (60 epochs):**

| Seed | Best epoch | Training loss | Validation loss | Gap | Validation loss rise after best |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 39 | 0.569 | 0.595 | +0.026 | +0.7% |
| 1 | 54 | 0.565 | 0.595 | +0.030 | +0.1% |
| 2 | 46 | 0.570 | 0.594 | +0.023 | +0.2% |
| 3 | 56 | 0.566 | 0.592 | +0.026 | +0.1% |
| 4 | 55 | 0.565 | 0.597 | +0.032 | +0.3% |

**Model complexity** (chapter 7's "Evaluate the network": each size stopped
early on the holdout, patience 10):

| Hidden layers | Stopped at epoch | Training loss | Validation loss | Gap |
| --- | ---: | ---: | ---: | ---: |
| (8) | 60 | 0.602 | 0.595 | -0.007 |
| (16, 8) | 47 | 0.578 | 0.593 | +0.015 |
| **(32, 16), served** | 39 | 0.569 | 0.595 | +0.026 |
| (64, 32) | 26 | 0.561 | 0.595 | +0.034 |
| (128, 64) | 14 | 0.568 | 0.598 | +0.030 |

**Seed stability** (five seeds, each trained exactly as served, then scored on
the months):

| Building, month | MAE kW (range over seeds) | RMSE kW | R² (range) | nMAE |
| --- | --- | ---: | --- | ---: |
| Azm, Aug (validation) | 15.43 (15.02 to 15.74) | 23.42 | 0.10 (0.04 to 0.16) | 17.8% |
| Household 3, Jun (validation) | 0.231 (0.230 to 0.233) | 0.424 | 0.59 (0.59 to 0.59) | 49.0% |
| Souraya, Oct (validation) | 2.86 (2.83 to 2.88) | 4.42 | 0.58 (0.58 to 0.59) | 49.2% |
| Azm, Sep (test, post-hoc) | 41.89 (39.66 to 43.25) | 73.19 | 0.48 (0.44 to 0.54) | 29.3% |
| Household 3, Jul (test, post-hoc) | 0.496 (0.493 to 0.502) | 0.696 | 0.62 (0.61 to 0.63) | 55.3% |
| Souraya, Nov (test, post-hoc) | 2.10 (2.07 to 2.13) | 3.13 | 0.81 (0.80 to 0.81) | 34.9% |

**What it shows:**

- **Good fit, not overfitting.** Validation loss sits only 4% to 5% above
  training loss at the best epoch, and barely rises after it (0.1% to 0.7% by
  epoch 60). Weight decay and the small network keep it in check.
- **The size hardly matters.** Every size from 8 to 128 units reaches
  validation loss 0.593 to 0.598. The smallest network has the highest
  training loss (slight underfitting); from 64 units on the gap widens and
  early stopping comes sooner (the start of overfitting). The served (32, 16)
  sits in the flat middle. (16, 8) is lowest by 0.002, a difference too small
  to act on, so the size fixed in advance is kept.
- **The served early stopping is about right.** The served network checks a
  random 10% of training rows and stopped after 35 epochs; the chronological
  holdout puts the best epoch at 39 to 56, with a nearly flat curve there.
  The random check is optimistic (R² 0.68, because neighbouring hours are
  near-copies) but stops in the right range.
- **Stable across seeds.** The MAE range over five seeds is about 5% of the
  mean at Azm in August and under 3% elsewhere, except Azm September (9%),
  where every model is extrapolating.
- **R² at Azm in August is low (0.10)** even though the error is small:
  August's net load varies little hour to hour, so there is little variance
  to explain. MAE and nMAE are the fairer measures there.
- **What first exposed the data faults.** Before the fixes the same check
  showed validation loss 40 against training loss 4.8 at every size, with the
  best epoch at 3 to 7: a gap no model setting could close. Broken down by
  source, almost all of it came from the synthetic rows and one German meter
  hour (see "Data fixes").

## What changed in the service

- `outputs/serving/azm_bundle.joblib` now holds the three combined models,
  the served algorithm, and Azm's scale, profiles and stored margins.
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
