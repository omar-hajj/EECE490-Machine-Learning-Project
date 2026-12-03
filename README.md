# Day-ahead load forecasting for Lebanese buildings (EECE 490 project)

Many buildings in Lebanon run on their own diesel generators, often with
solar and batteries, because grid power is unreliable. Whoever runs them
decides each day which generator to run and when, usually without a
forecast. This project forecasts a building's net load for tomorrow, hour by
hour, from that building's own meter history, adds a safety margin, and,
when the building's generators are known, recommends the smallest one that
covers each hour. The operator keeps the final decision.

- **Who it is for:** the facility or generator operator of a Lebanese
  building with a meter log.
- **Main case study:** Azm's campus in Tripoli, which runs on four diesel
  generators of very different size. It is the one building whose
  generators are in the data, so it gets the full generator simulation.
- **Generalisation test:** the same method, unchanged, on two more
  buildings of different kinds in other regions: a home in the South and an
  off-grid building in Mount Lebanon.
- **New buildings:** the page's **Add a site** view takes any building's
  meter history as a CSV and fits the same method to it.

**Team:** Omar El Hajj, Houssein Karnib, Sami Marouni. **Status (December 1, 2026):**
working prototype with 168 discovered unittest cases. In the current review
environment, 167 passed and one Streamlit-dependent test could not run because
Streamlit was not installed; see `REVIEW_EVIDENCE.md`. Interface/recovery checks
and a reproduced Azm final-test comparison are also recorded. The official
September result and forecast-model settings were not changed by the history-length
or morning-warning diagnostics.

**Use boundary:** generator schedules are simulations using unconfirmed
equipment ratings and operating rules. September fails the proposed safety
limit. A green input banner means complete inputs, not operational approval.
The operator keeps the final decision; the application switches no equipment.

## Served model (changed December 3, 2026)

The service now uses **one combined model for every building**, not a model
per building. Ridge regression, XGBoost and a neural network were each
trained on all supplied datasets together (Azm, Household 3, Souraya, the
five community sources, Sami's synthetic community data and the German OPSD
homes and industry: 174,498 rows from 18 sources), and **XGBoost**, the
lowest on the validation months, is served. Details and results:
[COMBINED_MODEL.md](COMBINED_MODEL.md).

At Azm the combined model is better than the per-building Ridge it replaced
on the validation month (August: 14.2% against 16.0% error) but worse on
September (same footing: 32.1% against 22.1% error; 3.4% against 2.9%
undersized hours). The combined neural network was also evaluated the
chapter 7 way (learning curves, model size, early stopping, seeds): it fits
well, with no sign of overfitting. The results below and the official September test
describe the **per-building Ridge** that was served when they were run.

## Start here

Reviewers: follow **[REVIEWER_GUIDE.md](REVIEWER_GUIDE.md)**. It is the one
walkthrough: the result to assess, one real day traced through the current
workflow, a fresh task with expected results (no private data needed), the
reproduction commands, and the difficult cases. This README is the project
overview; the other documents are supporting evidence.

The latest [verification receipt](results/review_verification.json) records
the checks and code hashes. The September replay matched 197 monthly scores
within 1e-6; the largest difference was approximately 1.99e-13.

## Does it work beyond one building?

One method, applied to each building's own history, with the settings fixed
in advance (not tuned to any one building). Each row is that building's
test month, a month nothing had been built on:

| Building | Kind | Region | Test month | Error: same hour last week | Error: method | Error: method, tuned | Hours below the upper estimate (target 90%) |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| Azm | Campus; four diesel generators | Tripoli, North | Sep 2026 | 22.4% | **20.2%** | 18.4%* | 88.7% |
| Household 3 | Home; solar, battery, grid | Deir Qanoun en Nahr, South | Jul 2025 | 67.4% | **53.5%** | 49.4% | 89.1% |
| Souraya | Building (evening peaks, likely residential); solar, battery, one generator, off-grid | Mtaylib, Mount Lebanon | Nov 2026 | 24.4% | **24.4%** | 20.9% | 90.5% |

Error is the average hourly error as a share of the average load. *Azm's
tuned figure is after the fact: its test month had already been opened when
the tuning was done ([MODEL_TUNING.md](MODEL_TUNING.md)).

- **The method matched or beat the weekly baseline in these cases.** Upper
  coverage was near 90%, but that is hourly empirical coverage, not a safety
  guarantee or evidence that future months will behave the same way.
- **The tuning procedure carries over too:** chosen on earlier months only,
  it lowered the error on Household 3's and Souraya's unseen months (by 8%
  and 14%), and at Azm by 8% after the fact.
- **Accuracy depends on the kind of building.** A campus with a timetable
  is predictable; a single home is not. No setting fixes that.
- **The tested pooled model was worse at Azm.** Training a single model on
  these three buildings made Azm worse, and forecasting a
  building from its location alone, without its history, lost in all 12
  comparisons. What generalises is the method, not one trained model
  ([NEW_SITES.md](NEW_SITES.md)).
- **Limits:** three buildings in three regions is evidence, not proof for
  every building in Lebanon. Each building needs at least 14 days of its own
  meter history, and generator advice needs its generator ratings.

## Results at Azm, the main case study

- **Normal months (May to August):** the advice runs a larger generator
  than needed in about 21% of hours, against 65% for what the operator
  actually ran, and too small a generator in 0.5% of hours (the operator:
  0%).
- **Test month (September, opened once):** the method chosen beforehand was
  still the best of those compared (error 20.2% against 22.4% for the
  baseline; 2.4% of hours too small, against about 10% for a forecast used
  alone). It **fails the proposed safety condition for September overall**:
  2.4% undersized against a limit of at most 1%. Most failures were in the
  first week of term (8.5% undersized), and after that it barely beats the
  operator on simulated oversizing
  ([ACCEPTANCE.md](ACCEPTANCE.md)).
- **Follow-up warning diagnostic (not adopted):** a pre-September experiment
  tested whether the first available 06:00 net-load reading could flag a later
  07:00–10:00 breach of the midnight upper estimate. On the August holdout,
  a +10 kW threshold detected 9/11 risk days but produced 9 false alerts; a
  +20 kW threshold detected 6/11 and missed 5/11. A risk day is an
  upper-estimate-breach proxy, not an undersized-generator hour. Neither
  threshold was reliable enough for operational use; the existing human
  handoff for known timetable changes remains in place. See
  [AZM_SAFETY_FAILURE_ANALYSIS.md](AZM_SAFETY_FAILURE_ANALYSIS.md).
- **What the ML adds:** given the same holiday information and the same
  safety margin, a simple baseline is nearly as safe; the model's own
  contribution is lower simulated oversizing at similar undersizing rates.
- **Simpler choices held up:** Ridge over XGBoost, no weather input, one
  model per building.

The September point-forecast improvement is modest: Ridge's MAE was 3.29 kW
lower than the weekly baseline. A post-hoc bootstrap resampling whole days
(30 days, 5,000 replicates) gave a descriptive 95% interval of **[-8.18, +1.84]
kW** for Ridge-minus-baseline MAE. It includes zero; this month alone does
not establish a conclusive statistical advantage. Days may remain dependent.

**What remains unconfirmed:** usable generator ratings, allowed parallel
combinations, reserve and switching rules, operator agreement with the
post-test 1% threshold. The missing-meter-data constraint (every hour still
gets a plan) was chosen by the team and was not formally approved by the professor. We cannot
replace these facts with software assumptions. No fuel or monetary saving
has been measured; capacity slack and oversizing are proxies.

## Documents

| Document | What it answers |
| --- | --- |
| [COMBINED_MODEL.md](COMBINED_MODEL.md) | The served model since December 3: Ridge, XGBoost and a neural network trained on every dataset combined; results against the per-building Ridge |
| [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) | **Start here as a reviewer:** what to assess, how to run it, expected results, difficult cases |
| [REVIEW_EVIDENCE.md](REVIEW_EVIDENCE.md), [REVIEW_CONFIRMATIONS.md](REVIEW_CONFIRMATIONS.md) | Optional rubric evidence index and outstanding confirmations |
| [AZM_SAFETY_FAILURE_ANALYSIS.md](AZM_SAFETY_FAILURE_ANALYSIS.md) | Azm first-week safety failure and pre-September early-warning diagnostic (not adopted) |
| [ACCEPTANCE.md](ACCEPTANCE.md) | When the advice is worth using, against the operator's own choices, by period |
| [FINAL_RESULTS.md](FINAL_RESULTS.md) | Azm's September test: results, what held, what failed, the recommendation |
| [WEEK2_RESULTS.md](WEEK2_RESULTS.md) | Model choice, the fair-baseline check, generator advice, the missing-data constraint, leakage check |
| [WEEK3_ANALYSIS.md](WEEK3_ANALYSIS.md) | Errors by condition, worst days, explainability, distribution shift, human oversight, limitations |
| [MODEL_TUNING.md](MODEL_TUNING.md) | The model scored with the course's chapter 6 metrics, tuning, a clean test of the tuning on Household 3, and Ridge against a neural network and XGBoost on equal inputs |
| [NEW_SITES.md](NEW_SITES.md) | The Souraya building, why two more data sources could not be used, and one model for all buildings |
| [HISTORY_LENGTH_EXPERIMENT.md](HISTORY_LENGTH_EXPERIMENT.md) | Household 3 experiment comparing 14, 21, 28 and 35 days of meter history |
| [community_forecasting/README.md](community_forecasting/README.md), [community_forecasting/COMMUNITY_FORECASTING_EXPERIMENT.md](community_forecasting/COMMUNITY_FORECASTING_EXPERIMENT.md) | Separate mixed-consumer community-level forecasting side experiment, with code, audit, results and limitations |
| [outside_data/README.md](outside_data/README.md) | Exploratory trials with outside data for Azm (German OPSD homes and industry, NASA POWER weather): German homes do not help net load, week-old weather hurts, German solar helps Azm's solar forecast by about 6% |
| [GENERATORS.md](GENERATORS.md) | Generator capacities, the selection rule, the wrong-generator metric |
| [DATA_PROVENANCE.md](DATA_PROVENANCE.md), [BASELINE_PROTOCOL.md](BASELINE_PROTOCOL.md) | Where the data comes from, every change made to it, the hourly rules |
| [docs/POSTER.md](docs/POSTER.md), [docs/PRESENTATION.md](docs/PRESENTATION.md) | Poster text; presentation outline |
| [CONTRIBUTIONS.md](CONTRIBUTIONS.md) | Who did what |
| [archive/](archive/README.md) | Week 1 documents, superseded, with what replaced each |

### How to read the numbers

The same comparison can appear with slightly different figures. The
differences are deliberate, and each document states which applies:

- **Net load or load.** Azm's results use net load (load minus solar), what
  the generators supply. The multi-site and pooling results use load.
- **With or without the 3-hour dip-hold rule.** Generator outcomes computed
  with the served rule (upper estimate, 10% reserve, 3-hour dip hold) are
  slightly higher on oversizing: September 49.8% instead of 47.8%; May to
  August 20.6% instead of 19.7% on the operator's hours. Undersized hours
  barely change.
  The legacy parameter is named `minimum_run_hours`, but it holds the larger
  configuration through short dips; it does not enforce every unit's minimum
  on/off time, startup or synchronization constraints.
- **Refitted daily or served bundle.** Rolling-origin and test results refit
  the model every night; the page and the API use one saved model trained
  before August 1, so their plans can differ slightly.

## Quick start (with the data)

The data ZIP is not in Git. Put `Data for EECE 490 Project.zip` in the folder
above this one (or pass its path to `--archive`). From this folder, in
PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.lock.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-app.lock.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Build the hourly data and the served combined model (it also reads the
community ZIPs in `..\Data for EECE 490 Project`, the Souraya CSV and the
German data in `outside_data/data`; `scripts/train_combined_model.py` also
re-runs the evaluation):

```powershell
.\.venv\Scripts\python.exe scripts/run_baselines.py --archive '..\Data for EECE 490 Project.zip' --config config/baseline.json --sites config/sites.json --output-dir outputs/baselines_confirmed_azm
.\.venv\Scripts\python.exe scripts/build_serving_bundle.py
```

Then start the API and the page in **two separate terminals**:

```powershell
.\.venv\Scripts\python.exe -m uvicorn lebanon_energy.api.service:app --host 127.0.0.1 --port 8000
```

```powershell
.\.venv\Scripts\python.exe -m streamlit run src/lebanon_energy/app/main.py
```

The API is at http://localhost:8000/docs and the page at
http://localhost:8501. The Backtest page and Failure gallery also need the
logged results (about 4 minutes):

```powershell
.\.venv\Scripts\python.exe scripts/walk_forward.py
.\.venv\Scripts\python.exe scripts/build_backtest_table.py
.\.venv\Scripts\python.exe scripts/analyse_errors.py
```

With Docker, `docker compose up --build` starts both services after the
build commands above. Minimal API request:

```json
{"issue_time_local": "2026-08-10T00:00:00", "readings": []}
```

With no readings the answer uses the weekday-average fallback and says so in
`input_status`. Readings are complete hourly averages in kW:
`{"timestamp_local": "2026-08-09T23:00:00", "load_kw": 80.5, "pv_kw": 0.0}`.
The separate `operational_status` remains simulation only. Selecting **Known
closure, event or term change** flags operator handoff; it does not predict
the effect of that event.

### Without the private data

After installing the requirements above, run:

```powershell
.\.venv\Scripts\python.exe scripts/verify_review.py
```

This generates `outputs/review_verification/fresh_workshop.csv` and checks
CSV import, API predictions, repeat requests, invalid-input refusal, and the
Streamlit add/retry/remove workflow. API outage is simulated in-process;
AppTest receives parsed data rather than manipulating the native file picker.
Native upload was checked separately in the local browser.

For a manual task, start the two services above, open http://localhost:8501,
and choose **+ Add a site**:

1. Upload the generated CSV, enter a site name, select **W**, and select
   **None (site outside Lebanon)** for this synthetic example.
2. Add **Small = 30 kW** and **Large = 60 kW**; leave parallel operation off,
   reserve at 10%, and **Hold short dips** at 3 hours. Click **Add the site**.
3. Check **960 complete hours over 40 days**, forecast for **June 10, 2026**.
   Expected net demand is 20 kW outside 08:00–18:00 and 40 kW within it;
   forecast error about 1.2 kW per hour (4% of the average) with the combined
   model, against 0 for "same hour last week" on this perfectly repeating
   file; the page correctly says "worse". (Below 1 kW with the per-building
   Ridge served until December 3.)
4. Expected simulated schedule: **Small 00–08, Large 08–18, Small 18–24**.
   The warning must remain visible even when inputs are complete.
5. Remove the site and add it again. If the API is stopped, expect a visible
   connection error; after restarting it, retry should succeed.

This is a synthetic functional check, not real-world accuracy or safety
evidence. The Azm view needs the private data and model; **Add a site** does
not. Alternatively, `docker compose up --build` starts both services from a
plain clone. The older `docs/example_site_history.csv` also works; select
**None (site outside Lebanon)** because its uniform synthetic clock crosses
a Lebanese DST transition.

## Forecasting another building

The page's **Add a site** view takes a CSV of a site's hourly history
(`timestamp`, `load_kw`, optional `pv_kw`; kW or W) and, optionally, its
generators, and returns a plan for the day after the last reading. The API
equivalent is `POST /sites/forecast`. It fits the same method that was
evaluated on the three buildings above to the uploaded history; nothing is
stored. At least 14 days of history are required, and the view also shows
how the method scored on that building's own recent days, which is the only
evidence for a new building. `docs/example_site_history.csv` is a synthetic
file to try it with. The view itself was added after Azm's test month had
been opened.

CSV timestamps must be local ISO times or explicitly day/month/year
(`DD/MM/YYYY HH:MM`), without UTC offsets, and denote interval starts. Use
regular 1, 5, 10, 15, 20, 30 or 60-minute readings; the interval is inferred
from the shortest separation, so missing an entire sampling pattern cannot
be detected without additional source metadata. Incomplete hours are excluded
and counted. Duplicate times, NaN/infinity, negative load/PV and missing PV
cells in a supplied PV column reject the file with an explanation. A missing
PV column is distinct from a missing PV cell. Issue-time and Lebanese DST
checks prevent silently discarding future readings or changing the clock.

Missing or corrupt Azm model files produce a refusal and recovery instruction;
repairing the file allows retry without restarting the API. New-site fallback
error margins now replay each past day using only its earlier history.

## Reproduce each results table

Every command is run as `.\.venv\Scripts\python.exe scripts/<name>.py` from
this folder, after `run_baselines.py` (Quick start). Outputs go to
`outputs/`; scores are also appended to `results/run_log.csv`.

To verify the main recorded result and fresh workflow together, use your
actual private ZIP path:

```powershell
.\.venv\Scripts\python.exe scripts/verify_review.py --reproduce --archive '..\Data for EECE 490 Project.zip'
```

This replays the already-used September comparison and requires every result
field to match, with numeric differences <=1e-6. It does not tune parameters,
create a fresh test month, or overwrite `results/final_test_azm.json`.
Detailed verification outputs stay under ignored `outputs/review_verification/`.

| Table | Where | Script | Needs first |
|---|---|---|---|
| Hourly data and baselines (needed by everything) | | `run_baselines.py` (arguments in Quick start) | data ZIP |
| Week 1 per-site models, weather runs, daily peak error, location-only trial | archive/ | commands in [archive/WEEK1_COMMANDS.md](archive/WEEK1_COMMANDS.md) | baselines |
| Wrong-generator hours, August (first version) | GENERATORS.md | `score_generator_choice.py` | the week 1 runs |
| Point forecasts and upper estimates, May–August | WEEK2_RESULTS.md | `prepare_weather_features.py` (arguments in WEEK2_RESULTS.md), then `walk_forward.py` | baselines |
| Operator practice vs. forecast rule | WEEK2_RESULTS.md | `build_hourly_generators.py --archive <zip>`, then `walk_forward.py` | baselines |
| Missing inputs | WEEK2_RESULTS.md | `build_serving_bundle.py`, then `evaluate_missing_inputs.py` | baselines |
| Leakage check | WEEK2_RESULTS.md | `check_leakage.py` | baselines |
| Errors by condition, 3 worst days | WEEK3_ANALYSIS.md | `analyse_errors.py` | `walk_forward.py` |
| Input effects (explainability) | WEEK3_ANALYSIS.md | `explain_model.py` | `build_serving_bundle.py` |
| Chapter 6 metrics and statistical tests | MODEL_TUNING.md | `score_course_metrics.py` | `walk_forward.py` |
| Tuning (regularization, features, ensemble, sizing rule) | MODEL_TUNING.md | `tune_model.py` | `walk_forward.py` |
| Souraya building (new site) | NEW_SITES.md | `prepare_victron_site.py --archive <zip>`, then `evaluate_new_site.py` | the MoreData folder |
| One model for all sites, against per-site models | NEW_SITES.md | `pooled_sites.py --archive <zip>` | `prepare_victron_site.py` |
| Household 3 July test of the tuning | MODEL_TUNING.md, results/final_test_household_3.json | **Already run once; do not rerun.** `transfer_test.py --archive <zip>` rehearses on June | |
| Neural network against Ridge and XGBoost, equal inputs (exploratory, August) | MODEL_TUNING.md section 5 | `neural_network_experiment.py` (about an hour) | `run_baselines.py` |
| Household 3 transfer | WEEK3_ANALYSIS.md | `walk_forward.py --site household_3` | baselines |
| Household 3 history-length diagnostic (14/21/28/35 days) | HISTORY_LENGTH_EXPERIMENT.md | `compare_history_lengths.py --household3-zip <zip>` | Household3 Data.zip |
| Azm morning-warning diagnostic (May–July development; August holdout) | AZM_SAFETY_FAILURE_ANALYSIS.md | `analyse_azm_morning_warning.py --workbook <private Azm workbook> --predictions outputs/walk_forward/predictions.csv` | Azm workbook and pre-September walk-forward predictions |
| September final test, repeated and compared with the record | FINAL_RESULTS.md | `final_test.py --archive <zip> --verify-recorded` | |
| Fair-baseline check (holidays and safety margin given to the baseline) | WEEK2_RESULTS.md | `check_baseline_fairness.py --archive <zip>` | `walk_forward.py`, `final_test.py` |
| Missing meter data on September | WEEK2_RESULTS.md | `evaluate_missing_inputs.py --test-month september --archive <zip>` | `build_serving_bundle.py` |
| Acceptance verdict against the operator | ACCEPTANCE.md, results/acceptance_azm.json | `check_acceptance.py --archive <zip>` | backtest tables |
| September final test | FINAL_RESULTS.md, results/final_test_azm.json | **Already run once; do not rerun.** `final_test.py` without `--open-test-set` rehearses on August | |

Tested with Python 3.12 and 3.13. On some Windows machines the first import
of scikit-learn after installing is blocked for a moment by Smart App
Control; running the command again works.

## Project structure

Data, features, models, evaluation and serving are kept in separate folders
under `src/lebanon_energy/`:

| Folder | What it does | Main modules |
|---|---|---|
| `data/` | Read the source ZIP, prepare complete hourly data, weather, calendar, data checks, Victron logs and validate uploads | `preparation`, `audit`, `weather`, `azm_weather`, `calendar_days`, `data_checks`, `victron`, `upload` |
| `features/` | Model inputs known at the midnight issue time | `history`, `holidays`, `village` |
| `models/` | Baselines, Ridge, XGBoost, P90 quantile model, rolling-origin check, served bundle, exact explanations, tuning, pooled model, new-site forecasts | `baselines`, `ridge`, `boosting`, `quantiles`, `walk_forward`, `serving`, `explain`, `tuning`, `pooled`, `site_forecast` |
| `evaluation/` | Error metrics, wrong-generator hours, missing-input test, leakage check, error analysis, backtest table, one-shot final test, acceptance check, fair-baseline check, course metrics, new sites, history-length and morning-warning diagnostics, run log | `metrics`, `generator_choice`, `missing_inputs`, `leakage`, `error_analysis`, `backtest_table`, `final_test`, `acceptance`, `fairness`, `course_metrics`, `new_site`, `history_length`, `morning_shift`, `run_log` |
| `generators/` | Generator capacities, operating pattern, selection rule | `capacity`, `policy` |
| `api/` | FastAPI forecast and generator-advice service | `service` |
| `app/` | Streamlit operator page | `main` |

`scripts/` holds one command per step, `tests/` the unit tests, `config/`
the settings and decisions, `outputs/` (not in Git) every generated file,
`results/` (in Git) the scores of every logged run and the one-time test records, and `archive/` the superseded week 1 documents. [DATA_PROVENANCE.md](DATA_PROVENANCE.md) documents the data.

## Data handling

The data ZIP, `data/` and `outputs/` are ignored by Git: the school's
permission to publish the data was not obtained, so no measurements are on
GitHub, only scores. The data can be given to the instructor on request
(fingerprint in the reviewer guide). Original files are never modified;
every run checks the ZIP's SHA-256 before and after reading it.

## Additional experiment: community-level forecasting

A separate retrospective side experiment combines six user-confirmed community
consumer datasets: Household 1, Household 3, Industrial 1, Industrial 2,
Industrial 3 and Municipality. It compares direct forecasting of the combined
load with bottom-up forecasting of individual sources and category-level
forecasting. This work is separate from the building-level application and
does not change its model, official results, or generator recommendations.

For the May 2025 test month, the direct aggregate Ridge model achieved **37.10%
WAPE**, compared with **44.61%** for the same-hour-last-week baseline. Bottom-up
and category-level forecasts were very similar at 37.27% and 37.13% WAPE.
However, an upper-estimate margin calibrated to 90.0% coverage in April covered
only **52.4%** of May hours. The point forecast improved against the baseline,
but the safety estimate did not transfer reliably.

The building-level forecaster from this project, applied **unchanged** to the
same six-source total and the same May hours, gave the same accuracy (36.79%
WAPE) and **84.3%** coverage, because its margin is recomputed daily from the
last 28 days; the cost is a band about three times wider (996 W against 322 W
on average). It still misses the 90% target, as Azm did in September.

The report also flags unresolved source-quality issues: suspiciously low and
highly correlated Industrial 2/3 traces, an unexplained Municipality level
shift, and timing/identity concerns described in the experiment audit. The
consumer grouping follows Sami's confirmation; the files do not independently
verify a shared physical feeder or network topology. The result should be
treated as a retrospective research aggregate, not an operational feeder or
generator-safety forecast.

See [the experiment README](community_forecasting/README.md) for the full
method, results, plots and reproduction commands, and
[the technical report](community_forecasting/COMMUNITY_FORECASTING_EXPERIMENT.md)
for the detailed audit and interpretation. No original meter workbooks or raw
timestamp-level measurements are included in this repository update.

