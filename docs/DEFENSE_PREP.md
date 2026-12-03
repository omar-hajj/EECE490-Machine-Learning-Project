# Defence preparation (Friday, 4 December)

Every member should be able to defend the whole project: each technical
choice with its evidence, and what would change the conclusion. Rehearse
by answering questions on every section below. Every number here comes from
a logged run; the source document is given.

## 1. Why the margin from recent errors, not a P90 model

**The choice.** To size the generator we add a margin to the forecast: for
each clock hour, the upper range (90th percentile) of the forecast's own
errors at that hour over the last 28 days. We did not use a quantile (P90)
model.

**The evidence.**
- From May to August, the XGBoost P90 model's coverage swung between 79%
  and 97% by month. The margin stayed between 89% and 98%
  (`WEEK2_RESULTS.md`).
- A fixed correction of the P90 model, calibrated on early July, failed on
  late July: coverage fell from 96% to 84% (`archive/AZM_BACKTEST_RESULTS.md`).
- On the September test: margin 88.7% coverage and 2.4% of hours too small;
  XGBoost P90 80.4% and 7.0% (`FINAL_RESULTS.md`).
- The margin is what makes the advice safe. A plain forecast is too small in
  about 10% of September hours; with the margin, 2.4%. Even a simple baseline
  becomes nearly as safe with it (`WEEK2_RESULTS.md`, fairness check).

**What would change the conclusion.** If the load stopped changing level, a
quantile model would have stable coverage too. And the margin's weakness is
known: it reacts within days but forgets slowly, so after the first week of
September it stayed too wide (48% of hours oversized). A shorter or weighted
window could fix that; it needs new data to test.

**Likely questions.**
- *Is 90% a guarantee?* No. It is an empirical figure on hourly averages; it
  says nothing about peaks inside an hour.
- *Why 28 days?* Fixed in advance; long enough for 7+ errors per clock hour,
  short enough to follow a change in level.

## 2. Why Ridge and not XGBoost (and no weather), and what changed on December 3

**The choice (per building, the model the September test measured).** A
Ridge regression on yesterday's and last week's load at the same hour, the
hour of the week and holidays.

**Since December 3 (team decision).** One combined model serves every
building. Ridge, XGBoost and a neural network were each trained once on all
18 sources (174,498 rows; each source scaled by its own mean load and
weighted equally); XGBoost was lowest on validation (36.8% against Ridge
37.5% and the network 38.8%) and is served. It is better at Azm in August
(14.2% against 16.0% for Azm's own Ridge) and at Souraya, level at
Household 3, and worse at Azm in September (32.1% against 22.1%, post-hoc),
where trees cannot follow load above anything seen. Details and the
chapter 7 network evaluation: `COMBINED_MODEL.md`.

**The evidence.**
- May to August: Ridge (holiday-aware) 16.3% error, XGBoost 17.2%, best
  baseline 19.2%. September: 20.2%, 21.0% and 22.4% (`WEEK2_RESULTS.md`,
  `FINAL_RESULTS.md`).
- Ridge against XGBoost is not significant (September p = 0.14); Ridge
  against the baseline is (p < 0.05 in every split) (`MODEL_TUNING.md`). So:
  keep the simpler model.
- Trees cannot predict above the largest value they were trained on;
  September's load (peak 462 kW) was above anything seen (395 kW). Ridge
  follows a rising level through yesterday's value.
- Forecast weather made it slightly worse: 16.7% against 16.3%. The load
  follows the timetable, not the temperature, in these months.
- Every Ridge forecast splits exactly into its inputs, so the page can
  explain each peak (`WEEK3_ANALYSIS.md`). The served XGBoost is explained
  with TreeSHAP, which also adds up to the forecast, but each effect then
  depends on the other inputs.
- A neural network (scikit-learn MLP, five seeds) given the same inputs did
  not beat Ridge on net load in August: 13.3 to 13.8 kW against 11.8 kW
  (`MODEL_TUNING.md` section 5; exploratory, August was not a fresh month).

**What would change the conclusion.** At the Souraya building XGBoost was
slightly better (18.6% against 19.7%, `NEW_SITES.md`), so "simpler is
enough" is an Azm finding. With a full year of data, or a winter with
heating load, weather and trees might earn their place.

**Likely questions.**
- *Didn't a neural network beat Ridge?* Only when Ridge was given a sine and
  cosine of the hour instead of the hour of the week (26.2 against 19.5 kW on
  load). With the same hour-of-week inputs Ridge was best: 19.0 kW on load,
  11.8 on net load, against 19.6 and 13.6 for the network on average.
- *Did you tune Ridge?* The served model's strength was fixed in advance
  (alpha 1). Tuning later found a better setting (19% lower validation
  error, 8% on clean unseen data), but it was found after the test, so the
  tested model stayed served until the combined model replaced it on
  December 3 (`MODEL_TUNING.md`).
- *Why one model for all sites now, when pooling was worse before?* The
  first pooled test used three sites in raw units, so the home with the most
  rows pulled the shared shape toward a home's (`NEW_SITES.md`). The combined
  model divides each source by its own mean load, gives every source equal
  weight, and has 18 sources. It is now better at Azm in August, but still
  worse in September (`COMBINED_MODEL.md`).
- *Why XGBoost and not Ridge for the combined model?* The rule fixed in
  advance: lowest mean validation error. The lead is 0.7 points, so Ridge
  (exact Why panel) is one flag away if the school prefers it.
- *What is the simulated data built from?* Real 14-day stretches of the
  six-source community total, each day scaled by a factor drawn from the
  real spread of that weekday's daily levels (Sami's moving-block
  bootstrap). Only real readings go in, so it adds no new regimes.

## 3. Why the test is fair, and what it shows

**The choice.** A chronological split fixed before modelling: train April 16
to July 31, select on August, test on September, opened once.

**The evidence.**
- Every input is known at midnight. Checked on all 137 days by deleting all
  data from midnight on and confirming the inputs do not change: zero
  violations (`WEEK2_RESULTS.md`).
- The test script refuses to run twice; its result is recorded, and a rerun
  reproduces all 197 scores exactly (`REVIEWER_GUIDE.md`).
- Against the operator's own choices on the same hours: in May to August
  the advice is oversized 21% of hours against the operator's 65%, at 0.5%
  undersized. In September it fails the 1% safety limit (2.4%), almost all in
  the first week of term (8.5%) (`ACCEPTANCE.md`).
- The baseline was given the same holidays and the same margin; the model
  still wastes less at equal safety (`WEEK2_RESULTS.md`).

**What would change the conclusion.** The acceptance condition was written
after the test; at a 3% limit September would pass, at 2% it fails. New
data from October onwards would give a clean test of the tuned model.
Confirmed generator ratings could turn some "too small" hours into safe
ones.

**Likely questions.**
- *Why September as the test month?* It is the last month, so strictly after
  everything used to build the model, and the hardest: term starts and the
  load rises above anything seen.
- *You analysed September after opening it. Isn't that test reuse?* Yes for
  the later analyses (tuning, pooling, the acceptance condition), and each is
  labelled as such. The tuning got its own clean test on a month nothing had
  read (Household 3, July 2025).

## 4. How much meter history does a new-site forecast need?

**The question.** Does changing the amount of recent Household 3 meter history
change point-forecast accuracy or the availability and coverage of the upper
estimate?

**The method.** The existing new-site Ridge forecaster was evaluated at daily
midnight issue times from May 1 through June 30, 2025 (61 days, 1,464 hourly
targets). Each forecast used only the preceding 14, 21, 28 or 35 calendar days.
The July 2025 workbook was excluded because July had already been used for the
recorded Household 3 transfer test. This evaluates Household 3 load, not net
load or generator selection.

**The results.**

| History | Point MAE | Upper estimate available | Coverage when available |
|---:|---:|---:|---:|
| 14 days | 0.270 kW | 52.5% (768/1,464 hours) | 90.9% |
| 21 days | 0.266 kW | 100% | 85.4% |
| 28 days | 0.245 kW | 100% | 89.5% |
| 35 days | **0.238 kW** | 100% | 87.4% |

The 35-day window had the lowest point MAE in this sample. The 14-day run
produced an upper estimate for only 768 of 1,464 hours, so its 90.9% coverage
is conditional on those available hours. None of the fully available upper
estimates reached the 90% target.

**What I conclude.** The diagnostic supports treating 14 days as a technical
minimum for producing point forecasts, but upper estimates may be unavailable
that early. Thirty-five days is a provisional option for better point accuracy
in this sample only; it is not a safety setting or an operating guarantee.
Do not change the production safety threshold based on this experiment.

**Limitations.** May–June 2025 had already been used in development/validation,
so this is a retrospective diagnostic rather than independent test evidence.
It covers one building, predicts load rather than net load, and does not test
generator selection. A later untouched month or another building could change
the conclusion.

**Likely questions.**
- *Why compare 14, 21, 28 and 35 days?* They compare the current 14-day
  technical minimum with progressively longer histories, including the
  35-day setting used in the new-site workflow.
- *Which window is best?* 35 days had the lowest point MAE, but its upper
  coverage was 87.4%; it is not best on every measure.
- *Does 14 days meet the safety objective?* Not reliably: upper estimates were
  available for only 768 of 1,464 hours.
- *Does this prove the application should require 35 days?* No. It is a
  retrospective, one-building diagnostic and does not justify changing the
  production requirement without independent validation.
- *What was your contribution?* I supplied the Household 3 data, agreed to
  examine the four history windows while preserving the July test, reviewed
  the findings and limitations, and integrated the experiment into the
  repository. See `CONTRIBUTIONS.md`.

## 5. Can an early-morning reading flag Azm term-start risk?

**The question.** After most of September's undersized-generator hours occurred
in the first week of term, could a reading available around 06:00 warn the
operator that the following morning may exceed the forecast's upper estimate?

**The method.** For each eligible day, the signal is the first available
5-minute net-load reading in the 06:00 hour minus the median 06:00 reading from
prior observations on the same weekday in the preceding 28 calendar days. At
least two prior same-weekday readings are required. A day is labelled a risk
day if at least one available hourly actual net-load value from 07:00–10:00
exceeds the midnight upper estimate, with at least three of those four hourly
comparisons available. This is an upper-estimate-breach proxy, **not** the
same as an undersized-generator hour.

Thresholds were examined on May–July development days and checked on August
holdout days. September was not used to choose or score the thresholds.
There were 82 eligible development days (9 risk days) and 31 eligible August
days (11 risk days).

| Threshold | Period | Risk days detected | False alerts | Missed risk days | Precision | Recall |
|---|---|---:|---:|---:|---:|---:|
| +10 kW | May–July | 8/9 | 11 | 1/9 | 42.1% | 88.9% |
| +10 kW | August | 9/11 | 9 | 2/11 | 50.0% | 81.8% |
| +20 kW | May–July | 6/9 | 4 | 3/9 | 60.0% | 66.7% |
| +20 kW | August | 6/11 | 4 | 5/11 | 60.0% | 54.5% |

**What I conclude.** The thresholds trade missed risk days against false alerts.
On August, +10 kW caught more risk days but generated 9 false alerts; +20 kW
had fewer false alerts but missed 5 of 11 risk days. Neither is dependable
enough to control generator selection. The warning was therefore not added to
the production logic. For known timetable or operating-regime changes, keep the
existing operator handoff and established operating procedure.

**Limitations.** This is a retrospective, single-building diagnostic. The
risk label measures an upper-estimate breach, not actual generator undersizing
or a physical overload. August is one holdout month; the signal is not a safety
guarantee and does not detect an unexpected regime change unless the reading
is available and the pattern is represented in the reference history.

**Likely questions.**
- *Why use a 06:00 reading?* It is available before the 07:00–10:00 period
  being checked, so it could in principle provide an early warning.
- *What exactly is a risk day?* At least one available 07:00–10:00 hourly
  actual net-load value exceeded the midnight upper estimate. This is only a
  proxy for risk, not the generator undersizing metric.
- *Was September used to choose the thresholds?* No. May–July were development
  data, August was the holdout, and September was excluded from this diagnostic.
- *Which threshold should be deployed?* Neither. +10 kW misses fewer risk days
  but raises many false alerts; +20 kW reduces false alerts but misses too many.
- *What would change the conclusion?* More independent months, more verified
  operating-change examples, and a warning tested on a later untouched period.
- *What was my contribution?* I reviewed the follow-up question and its
  development/holdout evidence, interpreted the trade-off, and supported the
  recommendation to retain human oversight. The diagnostic code and tests
  were developed with coding assistance; see `CONTRIBUTIONS.md`.

## Questions anyone may get

- *Who is the user and what do they do differently?* The generator operator:
  runs the recommended unit each hour instead of the largest one for the
  whole working day (see the traced day in `REVIEWER_GUIDE.md`).
- *How much diesel does it save?* We cannot say. We measure unused capacity,
  not litres; that needs each unit's fuel curve.
- *Why no graph model?* The sites share no relationship structure; the
  guidelines prefer no graph over an unneeded one.
- *How did you use AI?* Answer from `CONTRIBUTIONS.md`, honestly and in your
  own words: what the team decided, what the assistant built, and what you
  personally checked and can explain.
- *What was your own contribution?* Point to your rows in
  `CONTRIBUTIONS.md`, and to what you did outside the code.
