# One combined model for every building (December 3, 2026)

**Decision (team, December 3):** the service no longer fits a model per
building. Ridge regression, XGBoost and a neural network were each trained
once on every supplied dataset combined, and the one with the lowest
validation error, **XGBoost**, is now served for Azm and for every uploaded
site. All three trained models are stored in the bundle.

**What this costs, stated plainly:** at Azm, the main case study, the
combined model is less accurate than the per-building Ridge it replaces
(September error 31.7% against 22.1% on the same hours and footing, with
3.4% undersized hours against 2.9%). At Household 3 and Souraya it is about
level or slightly better. The official September result in
`FINAL_RESULTS.md` remains the record of the per-building model that was
served when the test was opened; it does not describe the combined model.

Script: `scripts/train_combined_model.py` (about 20 minutes). Code:
`src/lebanon_energy/data/combined.py` (loading),
`src/lebanon_energy/models/global_model.py` (the model),
`src/lebanon_energy/models/combined_training.py` (evaluation and bundle).
Record: `results/combined_model.json`; tables: `outputs/combined_model/summary.md`.

## What it is trained on

Target everywhere: **net load** (load minus on-site solar) in kW; where no
solar is metered, net load is load. 174,427 training rows in the served
bundle, from 18 sources:

| Group | Sources | Rows |
| --- | --- | ---: |
| Azm campus (to July 31, 2026) | 1 | 2,299 |
| Household 3 | 1 | 6,880 |
| Souraya building | 1 | 4,073 |
| Community sources (Household 1, Municipality, Industrial 1, 2, 3) | 5 | 28,200 |
| Synthetic community total (Sami's moving-block bootstrap, half the real rows, mild strength) | 1 | 2,448 |
| German OPSD homes and industry (grid import minus export) | 9 | 130,527 |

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
| Azm, Aug (validation) | 17.3% | **16.0%** | 53.5% | 16.4% | 29.2% |
| Household 3, Jun (validation) | 53.4% | **47.8%** | 61.3% | 49.9% | 53.1% |
| Souraya, Oct (validation) | 62.4% | 61.7% | 61.0% | **54.2%** | 61.2% |
| **Mean, validation** | | | 58.6% | **40.2%** | 47.8% |
| Azm, Sep (test, post-hoc) | 22.4% | **22.1%** | 57.8% | 31.7% | 29.9% |
| Household 3, Jul (test, post-hoc) | 64.1% | **52.9%** | 58.9% | 54.7% | 57.5% |
| Souraya, Nov (test, post-hoc) | **40.8%** | 47.5% | 50.3% | 42.1% | 42.6% |

Azm generator simulation (upper estimate, 10% reserve, no dip hold):

| Azm | Coverage | Undersized | Oversized |
| --- | ---: | ---: | ---: |
| August, own-building Ridge | 87.7% | 0.7% | 15.7% |
| August, combined XGBoost | 87.9% | 0.8% | 14.0% |
| September, own-building Ridge | 87.7% | 2.9% | 43.1% |
| September, combined XGBoost | 87.7% | 3.4% | 42.8% |

## Why it came out this way

- **Combined Ridge fails because one linear model shares one daily shape.**
  Ridge gives every source the same hour-of-week pattern. A campus peaks at
  the 07:00 switch-on, homes in the evening, German homes differently again;
  the shared shape fits none of them, and at Azm the forecast runs 41 kW low
  on average in August. This is the same finding as the earlier pooling
  experiment (`NEW_SITES.md`), now with far more non-campus data.
- **XGBoost survives combining** because trees can split on the lag values
  and build different shapes for different levels and hours. In August it is
  within half a point of the per-building Ridge at Azm.
- **September exposes the cost.** Azm's September load was far above
  anything in its own history, and the combined model has learned mostly
  from sources whose load does not jump at the start of a term, so it
  follows the jump more slowly (bias +31 kW against +17 kW for the
  per-building Ridge).
- **Smaller sites gain a little.** Souraya and Household 3 have short or
  noisy histories; data from similar homes helps steady the forecast, so the
  combined XGBoost is level with or better than their own Ridge on
  validation.
- **The safety margin carries the safety either way.** Coverage stays near
  88% to 94% for every method because the margin is rebuilt from each
  method's own errors.

## What changed in the service

- `outputs/serving/azm_bundle.joblib` now holds the three combined models,
  the served algorithm, and Azm's scale, profiles and stored margins.
- `POST /forecast` (Azm) and `POST /sites/forecast` (uploads) both use the
  served combined model; responses carry a `model` block naming the
  algorithm and the training sources. The forecast method label is `model`
  instead of `ridge`.
- Demand is now net-load forecast plus the solar profile (the combined model
  forecasts net load only).
- The Why panel shows an exact breakdown only when Ridge is served;
  XGBoost is not linear, so the page says no exact explanation is
  available.
- To serve a different algorithm:
  `python scripts/train_combined_model.py --served ridge` (or
  `neural_network`).
