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
  generators are in the data, so it gets the full generator advice.
- **Generalisation test:** the same method, unchanged, on two more
  buildings of different kinds in other regions: a home in the South and an
  off-grid building in Mount Lebanon.
- **New buildings:** the page's **Add a site** view takes any building's
  meter history as a CSV and fits the same method to it.

**Team:** Omar El Hajj, Houssein Karnib, Sami Marouni. **Status (November 30, 2026):**
complete; each building's test month was opened once, and Azm's test
reproduces exactly.

## Start here

**[REVIEWER_GUIDE.md](REVIEWER_GUIDE.md)**: the problem on one real day at
Azm, how to run the system (with or without the private data), a case with
its expected result, two difficult cases, and checks you can rerun.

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

- **The method carries over.** It matches or beats "same hour last week" at
  every building, and the safety margin holds close to 90% at all three.
- **The tuning procedure carries over too:** chosen on earlier months only,
  it lowered the error on Household 3's and Souraya's unseen months (by 8%
  and 14%), and at Azm by 8% after the fact.
- **Accuracy depends on the kind of building.** A campus with a timetable
  is predictable; a single home is not. No setting fixes that.
- **One model for all buildings does not work.** Training a single model on
  the three buildings together made Azm clearly worse, and forecasting a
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
  alone). It **fails the safety condition in the first week of term** (8.5%
  of hours too small), and after that barely beats the operator on waste
  ([ACCEPTANCE.md](ACCEPTANCE.md)).
- **What the ML adds:** given the same holiday information and the same
  safety margin, a simple baseline is nearly as safe; the model's own
  contribution is less waste at equal safety.
- **Simpler choices held up:** Ridge over XGBoost, no weather input, one
  model per building.

## Documents

| Document | What it answers |
| --- | --- |
| [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) | Where to start; expected results to check |
| [ACCEPTANCE.md](ACCEPTANCE.md) | When the advice is worth using, against the operator's own choices, by period |
| [FINAL_RESULTS.md](FINAL_RESULTS.md) | Azm's September test: results, what held, what failed, the recommendation |
| [WEEK2_RESULTS.md](WEEK2_RESULTS.md) | Model choice, the fair-baseline check, generator advice, the missing-data constraint, leakage check |
| [WEEK3_ANALYSIS.md](WEEK3_ANALYSIS.md) | Errors by condition, worst days, explainability, distribution shift, human oversight, limitations |
| [MODEL_TUNING.md](MODEL_TUNING.md) | The model scored with the course's chapter 6 metrics, tuning, and a clean test of the tuning on Household 3 |
| [NEW_SITES.md](NEW_SITES.md) | The Souraya building, why two more data sources could not be used, and one model for all buildings |
| [GENERATORS.md](GENERATORS.md) | Generator capacities, the selection rule, the wrong-generator metric |
| [DATA_PROVENANCE.md](DATA_PROVENANCE.md), [BASELINE_PROTOCOL.md](BASELINE_PROTOCOL.md) | Where the data comes from, every change made to it, the hourly rules |
| [docs/POSTER.md](docs/POSTER.md), [docs/PRESENTATION.md](docs/PRESENTATION.md), [docs/DEFENSE_PREP.md](docs/DEFENSE_PREP.md) | Poster text; presentation outline; each member's technical choice to defend, with evidence |
| [CONTRIBUTIONS.md](CONTRIBUTIONS.md) | Who did what |
| [archive/](archive/README.md) | Week 1 documents, superseded, with what replaced each |

### How to read the numbers

The same comparison can appear with slightly different figures. The
differences are deliberate, and each document states which applies:

- **Net load or load.** Azm's results use net load (load minus solar), what
  the generators supply. The multi-site and pooling results use load.
- **With or without the 3-hour minimum run.** Generator outcomes computed
  with the served rule (upper estimate, 10% reserve, 3-hour minimum run) are
  slightly higher on oversizing: September 49.8% instead of 47.8%; May to
  August 20.6% instead of 19.7% on the operator's hours. Undersized hours
  barely change.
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
.\.venv\Scripts\python.exe -m pip install streamlit==1.67.0 plotly==7.1.0
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Build the hourly data and the served model, then start the API and the page:

```powershell
.\.venv\Scripts\python.exe scripts/run_baselines.py --archive '..\Data for EECE 490 Project.zip' --config config/baseline.json --sites config/sites.json --output-dir outputs/baselines_confirmed_azm
.\.venv\Scripts\python.exe scripts/build_serving_bundle.py
.\.venv\Scripts\python.exe -m uvicorn lebanon_energy.api.service:app --host 127.0.0.1 --port 8000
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

### Without the private data

`docker compose up --build` starts the API and the page from a plain clone.
The Azm views then say the meter history is missing, but the **Add a site**
view works with the committed example file; see section 3a of
[REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) for the steps and the expected result.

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

## Reproduce each results table

Every command is run as `.\.venv\Scripts\python.exe scripts/<name>.py` from
this folder, after `run_baselines.py` (Quick start). Outputs go to
`outputs/`; scores are also appended to `results/run_log.csv`.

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
| Household 3 transfer | WEEK3_ANALYSIS.md | `walk_forward.py --site household_3` | baselines |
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
| `data/` | Read the source ZIP, prepare complete hourly data, weather, calendar, data checks, Victron logs | `preparation`, `audit`, `weather`, `azm_weather`, `calendar_days`, `data_checks`, `victron` |
| `features/` | Model inputs known at the midnight issue time | `history`, `holidays`, `village` |
| `models/` | Baselines, Ridge, XGBoost, P90 quantile model, rolling-origin check, served bundle, exact explanations, tuning, pooled model, new-site forecasts | `baselines`, `ridge`, `boosting`, `quantiles`, `walk_forward`, `serving`, `explain`, `tuning`, `pooled`, `site_forecast` |
| `evaluation/` | Error metrics, wrong-generator hours, missing-input test, leakage check, error analysis, backtest table, one-shot final test, acceptance check, fair-baseline check, course metrics, new sites, run log | `metrics`, `generator_choice`, `missing_inputs`, `leakage`, `error_analysis`, `backtest_table`, `final_test`, `acceptance`, `fairness`, `course_metrics`, `new_site`, `run_log` |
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
