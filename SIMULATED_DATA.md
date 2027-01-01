# Simulated buildings, new inputs, and results month by month (January 1, 2027)

This file is about simulated data **added to real data** for the served model.
The later models trained and tested on simulated buildings only are in the
[README](README.md), "Day ahead, simulated buildings".

**Goal:** better forecasts from all three models (Ridge, XGBoost, neural
network) in every month of the year, judged by precision, recall and F1 as
well as error, without fitting the models to one simulated pattern.

**Short answer.** Two things changed: 160 varied simulated buildings joined
the training data, and the models received better inputs and settings.
Error fell in all 16 validation months for all three models. **Most of the
gain comes from the inputs and settings.** The simulated buildings add a
clear gain mainly at Azm.

## Before and after

Before = the model served from December 3 (two past readings per hour, no
simulated buildings). Means over months, real readings only.

| | nMAE | Band precision | Band recall | Band F1 | Azm generator F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Validation, 16 months** | | | | | |
| Ridge | 39.1% to **35.2%** | 68.0% to 72.9% | 69.6% to 73.4% | 67.3% to **72.2%** | 55.2% to **56.3%** |
| XGBoost (served) | 40.3% to **34.4%** | 69.1% to 73.4% | 71.9% to 72.5% | 68.5% to **71.8%** | 52.0% to **59.6%** |
| Neural network | 43.3% to **35.2%** | 64.9% to 72.4% | 69.1% to 72.3% | 65.7% to **71.4%** | 52.7% to **59.0%** |
| **Test, 3 months (post-hoc)** | | | | | |
| Ridge | 36.9% to **34.5%** | 69.1% to 69.5% | 69.6% to 65.9% | 68.4% to 66.8% | 45.9% to **49.6%** |
| XGBoost (served) | 40.1% to **33.6%** | 69.1% to 68.8% | 65.7% to 64.2% | 66.1% to 65.4% | 21.7% to **50.8%** |
| Neural network | 39.9% to **33.7%** | 67.7% to 69.9% | 66.6% to 63.3% | 66.2% to 64.8% | 23.8% to **52.1%** |
| **Five other buildings, 30 months** | | | | | |
| Ridge | 52.7% to **48.1%** | 68.4% to 67.6% | 70.5% to 67.7% | 66.2% to 64.8% | |
| XGBoost (served) | 52.2% to **46.3%** | 63.6% to 68.7% | 65.9% to 69.5% | 60.6% to **67.4%** | |
| Neural network | 57.9% to **47.2%** | 65.2% to 67.6% | 68.2% to 68.0% | 64.5% to **65.5%** | |

**What did not improve:** band F1 on the three test months (about one point
lower for every model), and Ridge's band F1 on the other buildings.

### How P, R and F1 are defined here

The models forecast kW, so F1 needs a decision made from the forecast:

- **Load band** (every building): low, medium or high, cut at the terciles of
  that building's readings before the month.
- **Generator choice** (Azm): the smallest allowed configuration covering the
  forecast plus 10%, against the one the load really needed.

Both are macro averages: a class needed in 2 hours counts as much as one
needed in 700. That is strict. Weighted by hours, the served XGBoost scores
78.2% on bands and 94.7% on generators over the validation months, but the
latter is easy: "same hour last week" already gets 93.4%.

## Month by month (served XGBoost, before to after)

| Calendar month | Building | nMAE | Band F1 |
| --- | --- | ---: | ---: |
| January | Household 3 | 49.0% to 44.7% | 67.6% to 69.5% |
| February | Household 3 | 59.6% to 49.0% | 72.2% to 74.9% |
| March | Household 3 | 57.0% to 49.2% | 65.1% to 68.9% |
| April | Household 3 | 70.2% to 53.3% | 49.4% to 56.1% |
| May | Household 3 | 54.2% to 39.9% | 74.7% to 76.1% |
| May | Azm | 14.7% to 13.6% | 58.3% to 63.5% |
| June | Household 3 | 48.1% to 42.1% | 81.6% to 83.9% |
| June | Azm | 22.4% to 17.3% | 50.0% to **48.8%** |
| July | Household 3 (test) | 54.4% to 50.1% | 65.4% to 68.2% |
| July | Azm | 10.8% to 8.7% | 65.2% to 72.8% |
| July | Souraya | 32.8% to 31.1% | 78.3% to 82.4% |
| August | Azm | 14.2% to 12.5% | 64.1% to 68.7% |
| August | Souraya | 31.7% to 27.8% | 76.6% to 80.4% |
| September | Household 3 | 37.3% to 31.6% | 71.7% to 76.3% |
| September | Souraya | 35.1% to 31.8% | 78.6% to 82.7% |
| September | Azm (test) | 32.1% to 17.7% | 52.8% to **49.3%** |
| October | Souraya | 48.2% to 42.0% | 80.1% to 80.6% |
| November | Souraya (test) | 34.0% to 32.9% | 80.1% to **78.7%** |
| December | Household 3 | 59.4% to 56.0% | 61.8% to 63.5% |

- **Weak months remain.** Band F1 stays below 60% at Azm in June and
  September and at Household 3 in April. At Azm in June most hours fall in one
  band, so the macro average hangs on a few hours (81.1% weighted by hours).
- **Household 3 stays at 32% to 56% error.** It is one home with solar.
- **Azm has no readings from October to March.** Its winter is untested; the
  winter months above come from Household 3 (and community meters in February
  and March).
- **Municipality and Industrial 3 (February) stay very poor** (error 71% to
  123%). Municipality has an unexplained level change (COMBINED_MODEL.md).

## What changed in the models

1. **Inputs** (`src/lebanon_energy/features/recent.py`). Besides the same hour
   yesterday and last week: two days and two weeks ago, the last three similar
   days (working or off), the hour's 7-day and four-week means, yesterday's
   and last week's mean and peak, the late evening, and whether yesterday,
   today and tomorrow are days off. All known at midnight.
2. **Level.** Inputs and target are divided by the building's mean absolute
   net load over the last 28 days, not over its whole history, so forecasts
   follow a building whose load changes.
3. **Target.** The models learn the difference from a simple typical value
   (mean of the last similar day, the 7-day mean, the four-week mean and last
   week). Trees can now follow a rising load.
4. **Fitting.** All three aim at the median: XGBoost with an absolute-error
   objective (depth 8, 300 trees, at least 50 rows of weight per leaf), Ridge
   and the network by refitting with less weight on the hours they miss most.

## The simulated buildings

`src/lebanon_energy/data/simulation.py`: 160 buildings, 344,355 hourly rows,
eight families in equal number (home, apartments, school, office, shop,
factory, always on, pumping). For every building the program draws at random:
season and length, opening hours, weekday pattern, holidays and closures,
lasting level changes, cooling and heating, noise, supply cuts, solar, meter
gaps, and size (about 0.3 to 300 kW). No real reading is used, and simulated
rows are never used for scoring. Together they carry 40% of the training weight.

### What they add (same new inputs, with and without them)

| | nMAE | Band F1 | Azm generator F1 |
| --- | ---: | ---: | ---: |
| Validation: Ridge | 35.0% to 35.2% | 71.8% to 72.2% | 55.2% to 56.3% |
| Validation: XGBoost | 34.6% to 34.4% | 71.8% to 71.8% | 55.5% to 59.6% |
| Validation: network | 35.7% to 35.2% | 70.4% to 71.4% | 53.3% to 59.0% |
| Test: Ridge | 35.1% to 34.5% | 68.2% to 66.8% | 42.2% to 49.6% |
| Test: XGBoost | 34.9% to 33.6% | 67.3% to 65.4% | 39.9% to 50.8% |
| Test: network | 34.9% to 33.7% | 66.0% to 64.8% | 39.1% to 52.1% |
| Other buildings: Ridge | 46.3% to 48.1% | 65.9% to 64.8% | |
| Other buildings: XGBoost | 46.2% to 46.3% | 67.2% to 67.4% | |
| Other buildings: network | 47.8% to 47.2% | 65.2% to 65.5% | |

They help Azm most (XGBoost in September: 22.3% to 17.7%), and they make Ridge
slightly worse on the community meters. More simulated buildings (up to 320)
gave no further gain.

### Are the models overfitting to them?

| Model | Error on the training simulated buildings | On new simulated buildings |
| --- | ---: | ---: |
| Ridge | 25.9% | 26.5% |
| XGBoost | 23.4% | 24.7% |
| Neural network | 24.1% | 25.1% |

Little memorising. Leaving out any one of the eight families moves the mean
real error by at most 0.6 points and band F1 by at most 1 point, so no model
depends on one kind of building.

## Why not higher

The three very different models end within a point of each other (34% to 35%
error, F1 about 0.72). That suggests the limit is the information available
at midnight, mostly past meter readings, rather than the model or the amount
of simulated data. Real gains would need new information: forecast weather
for tomorrow, the school's timetable, or longer histories (above all an Azm
winter).

## Honest limits

- The 16 validation months chose the settings, so those scores are somewhat
  optimistic.
- The three test months were opened earlier in the project, and were also
  scored with a first version of the simulated buildings before the inputs
  were changed. They were not used to choose the settings, but they are not a
  fresh test.
- The five other buildings were scored only after the settings were fixed.
  That is the fairest check here, although their earlier months are in the
  training data, as for any building.
- **The rule for choosing the served model changed after results were seen.**
  The three-month rule would now pick the network (31.4% against 32.4%); over
  all 16 months XGBoost is best (34.4% against 35.2%). The longer rule covers
  the whole year, and XGBoost also keeps the page's explanation.
- "Before" was scored by running the December 3 code on the same hours. That
  one-off script is not in the repository; the "after" and "with and without"
  numbers can be reproduced with the commands below.
- "After" is the mean of two seeds; "before" is one.

## Reproduce

| What | Command (`.\.venv\Scripts\python.exe ...`) | Time |
| --- | --- | --- |
| All months, with and without simulated buildings | `scripts/evaluate_simulated_data.py` | about 20 min |
| Overfitting check | `scripts/check_simulation_overfitting.py` | about 15 min |
| Train and build the served model | `scripts/train_combined_model.py` | about 10 min |

Records: `results/simulated_data.json`, `results/simulation_overfitting.json`,
`results/combined_model.json`. Month tables: `outputs/simulated_data/summary.md`.
