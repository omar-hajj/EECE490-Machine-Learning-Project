# Day-ahead load forecasting for Lebanese buildings

EECE 490 application project. Team: **Omar El Hajj, Houssein Karnib, Sami Marouni.**

Many Lebanese buildings run on their own diesel generators. Each day someone
picks which generator runs each hour, usually by habit. Too small risks an
overload; too large wastes diesel.

This project gives that operator, for tomorrow:

1. an hourly forecast of the building's **net load** (load minus solar),
2. an **upper estimate** to plan for (target: 90% of hours below it), and
3. a **simulated generator schedule**: the smallest unit that covers each hour.

The operator keeps the decision. The software switches no equipment.

---

## Results

Error below is **nMAE**: mean absolute error divided by mean actual load.
Lower is better. It is not an accuracy score.

### Forecasting the coming hour (newest, January 2027)

The same three models, trained **only on simulated buildings**, now also
forecast the **coming hour** from every reading up to that moment. Scores on
**real** readings (mean over building-months; blend = mean of the three):

| Azm, Household 3, Souraya | Error | Accuracy | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **3 test months (post-hoc)** | | | | | |
| Latest reading repeated | 31.4% | 83.1% | 75.7% | 75.0% | 75.3% |
| Ridge | **22.6%** | 88.7% | **82.8%** | **80.6%** | **81.4%** |
| XGBoost | 24.0% | 87.5% | 80.5% | 79.4% | 79.7% |
| Neural network | 22.9% | 88.1% | 81.7% | 79.2% | 80.3% |
| Blend | 22.7% | **88.7%** | 82.6% | 80.3% | 81.2% |
| **14 validation months**: blend | 27.9% | 84.9% | 81.2% | 80.8% | 80.4% |
| Latest reading repeated | 38.5% | 80.8% | 75.4% | 75.5% | 75.4% |

- **This is an easier task than planning tomorrow.** It can correct a unit
  choice during the day; it cannot replace the day-ahead plan. At 3 or 6
  hours ahead the gain over the day-ahead forecast is under 2 points of F1.
- **It fails on the five community meters:** blend F1 72.0% against 78.2% for
  repeating the latest reading (its error is lower, 36.3% against 50.7%).
- On 80 new simulated buildings the blend reaches 89.3% accuracy and 86.3% F1.
- The validation months chose this design. The test months were opened earlier
  in the project, so they are not a fresh test.
- **In the app** it is a "Coming hour" card beside the day-ahead plan, which is
  unchanged. It shows the blend, an upper estimate, the smallest unit that
  covers it, and its error over the last 28 days against repeating the latest
  reading. Where repeating did better, the card says to prefer it.
- The app has no live weather or timetable, so it uses seasonal average
  weather and working/off days. Run that way on the three real test months it
  reached 88.8% accuracy and 81.9% F1 (post-hoc, one check, not in the record;
  Azm alone: 75.1% F1).
- It needs 38 days of readings and the reading for the hour just ended;
  otherwise the card says why it is empty. API: `POST /coming-hour`.
- More simulated buildings (3 times), mixed noise, larger models, blending and
  predicting the band directly improved the **day-ahead** F1 by less than a
  point: that task seems to have reached its limit with this information.

Script: `scripts/evaluate_hour_ahead.py` (about 2 minutes, needs the data).
Record: `results/hour_ahead.json`. It also writes the model the app uses,
`outputs/serving/coming_hour.joblib` (not in Git; the day-ahead plan works without it).

### Day ahead, simulated buildings (January 2027)

Ridge, XGBoost and a neural network trained **only on simulated data** (160
buildings of eight kinds, 14 months each) and tested once on **80 other
simulated buildings**, over all 12 calendar months:

| Model | Error | Accuracy | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Same hour last week | 13.0% | 84.0% | 78.9% | 79.3% | 78.9% |
| Ridge | 8.9% | 87.6% | 83.3% | 83.2% | 82.8% |
| XGBoost | 8.3% | **88.4%** | **84.2%** | **83.9%** | **83.7%** |
| Neural network | **8.2%** | 88.3% | 84.1% | **83.9%** | **83.7%** |

Accuracy, precision, recall and F1 ask whether the forecast puts each hour in
the right load band (low, medium, high). F1 is at least 82% in every calendar
month for all three models. By kind of building it goes from about 75%
(always-on sites) to 91% (apartments).

**These are not real-building results.** How regular the simulated buildings
are largely decides the score. The same models on noisier simulated buildings:

| Simulated noise | Last week: error / F1 | XGBoost: error / F1 | Network: error / F1 |
| --- | ---: | ---: | ---: |
| 0.25 (used above) | 13.0% / 78.9% | 8.3% / 83.7% | 8.2% / 83.7% |
| 0.5 | 19.0% / 73.3% | 13.0% / 78.3% | 12.9% / 78.4% |
| 1.0 | 31.3% / 65.5% | 22.5% / 70.6% | 22.5% / 70.8% |

The noise level was lowered to 0.25 after the models scored about 67% F1 at
1.0. At 0.25 the simulated buildings are slightly more regular than the Azm
campus in May and August, and far more regular than the real homes here. The
models also get two inputs the page does not have: the building's timetable
and a day-ahead weather forecast, and are **not** the served model.

**The same models on real buildings** (no retraining, same hours as the served
model; XGBoost shown). They do not reach 80% there, but they match the served
model at the three main buildings without having seen one real reading:

| Real readings | Last week: error / F1 | Served model | Simulated-only |
| --- | ---: | ---: | ---: |
| Azm, Household 3, Souraya: 14 months | 49.8% / 65.5% | 36.1% / 71.7% | 37.0% / **73.0%** |
| The same buildings: 3 test months (post-hoc) | 42.5% / 62.0% | 33.6% / 65.4% | 33.4% / **68.1%** |
| Five community meters: 30 months | 68.4% / 65.5% | **46.3% / 67.4%** | 51.3% / 65.1% |

Azm used its stored weather forecast; the other buildings had none, so they got
a seasonal average. The timetable was only working days and days off. Two of
the 16 validation months are left out because their hours differ. The reverse
of what one might fear also holds: training on noisier simulated buildings
(1.0) was worse on real readings for error in every group and model.
Record: `results/simulated_on_real.json`; script:
`scripts/test_simulated_models_on_real.py` (needs the data).

Reproduce (about 2 minutes, no data needed):
`.\.venv\Scripts\python.exe scripts/train_simulated_models.py`. Record:
`results/simulated_benchmark.json`.

**Sections 1 to 4 below are results on real buildings.**

### 1. The test month: Azm, September 2026 (opened once)

This tested the **per-building Ridge** model, served until 3 December.

| | Same hour last week | Our model |
| --- | ---: | ---: |
| Error (617 eligible hours) | 22.4% | **20.2%** |
| Hours below the upper estimate (target 90%) | | 88.7% |
| Hours the simulated generator was too small | | 15 of 617 (2.4%) |

- The gain over the baseline is small. A day-level bootstrap of the MAE
  difference gives a 95% interval of −8.18 to +1.84 kW: **it includes zero**.
- **It fails our safety limit** (at most 1% of hours too small). 14 of the
  15 failures were in the first week of term, when the load jumped.

### 2. Against the operator: Azm, May to August

| | Operator (what was actually run) | Our advice |
| --- | ---: | ---: |
| Hours with a larger generator than needed | 65% | about 21% |
| Hours with too small a generator | 0% | 0.5% |

Over 2,519 single-generator hours. The operator never undersizes; the
advice wastes far less capacity but is not perfectly safe. Most of the
safety comes from the error margin: a simple baseline given the same
holidays and margin is nearly as safe ([WEEK2_RESULTS.md](WEEK2_RESULTS.md)).

### 3. The served model (one model for every building)

Ridge regression, XGBoost and a small neural network are each trained once on
**19 sources** (518,853 hourly rows): three Lebanese buildings, five community
meters, nine German sites, synthetic community data, and **160 varied simulated
buildings** (new). Scored on 16 real validation months that together cover the
whole year, before and after the January 2027 update:

| Model | Error (nMAE) | Load-band precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Ridge | 39.1% to **35.2%** | 68.0% to 72.9% | 69.6% to 73.4% | 67.3% to **72.2%** |
| **XGBoost (served)** | 40.3% to **34.4%** | 69.1% to 73.4% | 71.9% to 72.5% | 68.5% to **71.8%** |
| Neural network | 43.3% to **35.2%** | 64.9% to 72.4% | 69.1% to 72.3% | 65.7% to **71.4%** |

The models forecast kW; precision, recall and F1 describe whether the
forecast puts each hour in the right band (low, medium, high).

- **Error fell in all 16 validation months**, for all three models. Most of
  the gain comes from better inputs and settings; the simulated buildings help
  mainly at Azm.
- **No sign of overfitting to the simulation:** error on new simulated
  buildings is within 1.3 points of the training ones, and leaving out any
  kind of building barely matters.

| Building, month | Own-building Ridge | Served before | Served now |
| --- | ---: | ---: | ---: |
| Azm, August (validation) | 16.0% | 14.2% | **12.6%** |
| Azm, September (post-hoc) | 22.1% | 32.1% | **17.5%** |
| Household 3, July (post-hoc) | 52.9% | 54.4% | **50.2%** |
| Souraya, November (post-hoc) | 47.5% | 34.1% | **32.8%** |

The post-hoc months were opened earlier, so they are not a fresh test. Every
month, and what did not improve: [SIMULATED_DATA.md](SIMULATED_DATA.md).
Model details: [COMBINED_MODEL.md](COMBINED_MODEL.md).

### 4. Other buildings (per-building method, settings fixed in advance)

| Building | Test month | Same hour last week | Method | Hours below upper estimate |
| --- | --- | ---: | ---: | ---: |
| Azm, campus | Sep 2026 | 22.4% | **20.2%** | 88.7% |
| Household 3, home | Jul 2025 | 67.4% | **53.5%** | 89.1% |
| Souraya, off-grid building | Nov 2026 | 24.4% | 24.4% | 90.5% |

A campus with a timetable is predictable; a single home is not.

---

## What does not work (read this)

- **September fails the safety limit** (2.4% of hours too small against at
  most 1%). The first week of term is the main failure. A 06:00 early
  warning was tested and **not adopted**: too many false alarms. A known
  term change is handed to the operator instead.
- **The 1% limit was proposed after the test** and is not approved by the
  operator.
- **The served model fails the safety limit in September too** (2.6% of hours
  too small), and in August 1.0% are too small, against 0.8% before. Its upper
  estimate covers 86% of August hours, below the 90% target. The update
  improved the forecast, not the safety.
- **Some months stay weak:** band F1 is below 60% at Azm in June and September
  and at Household 3 in April.
- **Azm has no readings from October to March**, so its winter is untested.
- **Generator ratings are not confirmed.** Capacities are the highest loads
  seen on each unit. The schedule is a simulation.
- **No fuel or money saving is measured.** "Oversized hours" is a proxy.
- **The missing-data constraint was chosen by the team** and was not
  formally approved by the professor.
- **Three buildings are not all of Lebanon.** Each building needs at least
  14 days of its own meter history.

---

## How it works

1. **Prepare:** half-hourly meter readings become complete hourly averages
   in kW. Incomplete hours are dropped and counted.
2. **Forecast:** the model uses only what is known at midnight: the same
   hour on recent and similar days, recent averages and peaks, hour of the
   week, and days off.
3. **Upper estimate:** forecast plus the 90th percentile of the building's
   own errors over the last 28 days, recomputed daily.
4. **Schedule:** the smallest generator (or allowed combination) that
   covers the upper estimate plus a 10% reserve, holding through short dips.
5. **Fallbacks:** if meter data is missing, use last week's reading, then
   a weekday average. The page says which one was used.

Code: `src/lebanon_energy/` (data, features, models, evaluation,
generators, api, app). The API is FastAPI; the page is Streamlit.

---

## Run it

### Install (Windows PowerShell, Python 3.12 or 3.13)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.lock.txt -r requirements-app.lock.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Expected: 202 tests, all pass (checked 1 January 2027, Python 3.13).

### Scripted check

```powershell
.\.venv\Scripts\python.exe scripts/verify_review.py
```

It builds a synthetic 40-day CSV (20 kW at night, 40 kW by day), runs it
through import, the API and the page, and checks:

- every forecast hour is within 10% of the known pattern;
- the schedule is Small 00–08, Large 08–18, Small 18–24;
- invalid input is refused and repeat requests match.

It is a functional check, not accuracy evidence.

### By hand in the page

Start the API and the page in two terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn lebanon_energy.api.service:app --host 127.0.0.1 --port 8000
```

```powershell
.\.venv\Scripts\python.exe -m streamlit run src/lebanon_energy/app/main.py
```

Open http://localhost:8501 (API docs: http://localhost:8000/docs). Follow
[REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) section 4 for the steps and the
expected values. With Docker: `docker compose up --build`.

### With the data

**The trained model.** The page and the API load the served model from
`outputs/serving/azm_bundle.joblib`. The second command below rebuilds it
from the data; the team can also supply the file directly. A file built
before January 2027 is refused: rebuild it or ask the team for the new one.
The "Coming hour" card needs a second file, `outputs/serving/coming_hour.joblib`,
written by `scripts/evaluate_hour_ahead.py`.

Put `Data for EECE 490 Project.zip` (supplied by the team) in the folder
above this repository. Its SHA-256 is in [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) section 5. Then run:

```powershell
.\.venv\Scripts\python.exe scripts/run_baselines.py --archive '..\Data for EECE 490 Project.zip' --config config/baseline.json --sites config/sites.json --output-dir outputs/baselines_confirmed_azm
```

```powershell
.\.venv\Scripts\python.exe scripts/build_serving_bundle.py
```

```powershell
.\.venv\Scripts\python.exe scripts/verify_review.py --reproduce --archive '..\Data for EECE 490 Project.zip'
```

The last command replays the September test with unchanged settings and
requires all 197 recorded scores to match within 1e-6. On 1 December the
largest difference was about 2e-13. It does not create a new test.
Building the combined model also reads the community ZIPs, the Souraya CSV
and the German data; see [COMBINED_MODEL.md](COMBINED_MODEL.md).

---

## Where the evidence is

| # | Rubric criterion | Main evidence | Honest limit |
| --- | --- | --- | --- |
| 1 | User and problem | One real Azm day traced: [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) §2; operator oversizes 65% of hours | Operator's method inferred from records; cost not in fuel or money |
| 2 | Definition of success | [ACCEPTANCE.md](ACCEPTANCE.md): condition, sensitivity, failed verdict | Limit proposed after the test |
| 3 | Current alternative | Operator's real choices; baseline given the same holidays and margin: [WEEK2_RESULTS.md](WEEK2_RESULTS.md) | |
| 4 | ML design decision | Ridge/XGBoost/network, weather, holidays, margin methods, pooling, combined model, simulated buildings: [MODEL_TUNING.md](MODEL_TUNING.md), [COMBINED_MODEL.md](COMBINED_MODEL.md), [SIMULATED_DATA.md](SIMULATED_DATA.md) | The three models are close |
| 5 | Data and test validity | Chronological split, September opened once, leakage check: [WEEK2_RESULTS.md](WEEK2_RESULTS.md), [DATA_PROVENANCE.md](DATA_PROVENANCE.md) | |
| 6 | Measured user outcome | [FINAL_RESULTS.md](FINAL_RESULTS.md), [ACCEPTANCE.md](ACCEPTANCE.md), bootstrap interval | The served model was not in the one-time test |
| 7 | Failure analysis | First-week failure and tested warning: [AZM_SAFETY_FAILURE_ANALYSIS.md](AZM_SAFETY_FAILURE_ANALYSIS.md) | Warning not reliable enough to adopt |
| 8 | Constraint | Missing meter data, tested on September: [WEEK2_RESULTS.md](WEEK2_RESULTS.md) | Chosen by the team, not approved |
| 9 | Responsible ML | Shift, explanations, oversight, simulation-only label: [WEEK3_ANALYSIS.md](WEEK3_ANALYSIS.md) | Operating assumptions unverified |
| 10 | Working application | `verify_review.py` and the page task: [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) §4 | |
| 11 | Reliability | Bad uploads refused, missing/corrupt model refused and recovered, outage and retry: [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) §6 | Outage simulated in-process |
| 12 | Recommendation and depth | Below; decision traces in [FINAL_RESULTS.md](FINAL_RESULTS.md), [COMBINED_MODEL.md](COMBINED_MODEL.md) | |
| 13 | Independent reproduction | `--verify-recorded` replay; [results/run_log.csv](results/run_log.csv); [Reproduce each table](#reproduce-each-results-table) | |

**Recommendation.** Use it as a supervised planning aid for a building with
at least 14 days of meter history, in ordinary weeks. Keep the operator's
current practice in the first week of term, after any known timetable
change, and whenever the page shows a fallback. Do not use it to switch
equipment until the generator ratings are confirmed.

---

## Side experiments

| Experiment | Result | Where |
| --- | --- | --- |
| Community of six meters (homes, industry, municipality) | Our forecaster unchanged: 36.8% error against 44.6% baseline; coverage 84.3%, against 52.4% for a fixed margin, at a band about 3× wider | [community_forecasting/](community_forecasting/README.md) |
| Synthetic training data (Sami) | Did not help (May 37.44% against 37.10% without it) | [community_forecasting/synthetic_augmentation/](community_forecasting/synthetic_augmentation/README.md) |
| Outside data (German homes, NASA weather) | German homes did not help Azm's net load; week-old weather hurt | [outside_data/](outside_data/README.md) |
| History length, Household 3 (14–35 days) | Longer is more accurate; none reaches 90% coverage | [HISTORY_LENGTH_EXPERIMENT.md](HISTORY_LENGTH_EXPERIMENT.md) |
| New site, Souraya; one model on three sites | Pooling three sites was worse at Azm; the later combined model is in section 3 | [NEW_SITES.md](NEW_SITES.md) |

---

## Repository

| Path | Contents |
| --- | --- |
| `src/lebanon_energy/` | `data/`, `features/`, `models/`, `evaluation/`, `generators/`, `api/`, `app/` |
| `scripts/` | One command per step |
| `tests/` | Unit tests |
| `config/` | Settings and recorded decisions |
| `results/` | Scores of every logged run and the one-time test records |
| `outputs/` | Generated files and the saved model |
| `docs/` | Slides, poster, defence notes, example CSV |
| `archive/` | Superseded week 1 documents |

**Who did what, and AI use:** [CONTRIBUTIONS.md](CONTRIBUTIONS.md). Much of
the code and writing was done with AI assistants (Claude, Codex, ChatGPT);
that file says who used which, for what, and what each person decided.

---

## Reference

### How to read the numbers

The same comparison can appear with slightly different figures in
different documents. Each document says which case applies.

- **Net load or load.** Azm uses net load (what the generators supply). The
  multi-site and pooling tables use load.
- **With or without the 3-hour dip hold.** With it, oversizing is slightly
  higher (September 49.8% instead of 47.8%). Undersizing barely changes.
- **Refitted daily or saved model.** Backtests refit every night; the page
  and API use one saved model, so plans can differ slightly.
- **Eligible hours differ between tables.** Do not combine percentages
  across tables.

### Upload format

CSV with `timestamp`, `load_kw` (or W) and optional `pv_kw`. Local times,
no UTC offsets, regular 1–60 minute intervals, at least 14 days. Duplicate
times, NaN, negative values or missing PV cells reject the file with a
message. API equivalent: `POST /sites/forecast`.

### Reproduce each results table

Run each as `.\.venv\Scripts\python.exe scripts/<name>.py` after
`run_baselines.py`. Scores are appended to `results/run_log.csv`.

| Table | Document | Script |
| --- | --- | --- |
| September test, compared with the record | FINAL_RESULTS.md | `final_test.py --archive <zip> --verify-recorded` (**do not** pass `--open-test-set`) |
| May–August comparison | WEEK2_RESULTS.md | `walk_forward.py` |
| Operator practice vs. advice | WEEK2_RESULTS.md | `build_hourly_generators.py --archive <zip>`, then `walk_forward.py` |
| Acceptance verdict | ACCEPTANCE.md | three commands, in [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) §5 "Other checks" |
| Fair-baseline check | WEEK2_RESULTS.md | `check_baseline_fairness.py --archive <zip>` |
| Missing meter data (August / September) | WEEK2_RESULTS.md | `evaluate_missing_inputs.py [--test-month september --archive <zip>]` |
| Leakage check | WEEK2_RESULTS.md | `check_leakage.py` |
| Errors by condition, worst days | WEEK3_ANALYSIS.md | `analyse_errors.py` |
| Explainability | WEEK3_ANALYSIS.md | `explain_model.py` |
| Chapter 6 metrics and tests | MODEL_TUNING.md | `score_course_metrics.py` |
| Tuning | MODEL_TUNING.md | `tune_model.py` |
| Network vs. Ridge vs. XGBoost, per building | MODEL_TUNING.md §5 | `neural_network_experiment.py` (about 1 hour) |
| Combined model (served) | COMBINED_MODEL.md | `evaluate_simulated_data.py` (about 20 min), then `train_combined_model.py` (about 10 min) |
| Every month, simulated buildings | SIMULATED_DATA.md | `evaluate_simulated_data.py`, `check_simulation_overfitting.py` |
| Simulated-only models | README, "Day ahead, simulated buildings" | `train_simulated_models.py` (about 2 min, no data needed) |
| Simulated-only models on real readings | README, same section | `test_simulated_models_on_real.py` |
| Forecasting the coming hour | README, "Forecasting the coming hour" | `evaluate_hour_ahead.py` (about 2 min) |
| Chapter 7 network evaluation | COMBINED_MODEL.md | `evaluate_neural_network.py` (about 35 min) |
| Souraya | NEW_SITES.md | `prepare_victron_site.py --archive <zip>`, then `evaluate_new_site.py` |
| Pooling three sites | NEW_SITES.md | `pooled_sites.py --archive <zip>` |
| Household 3 test of the tuning | MODEL_TUNING.md | **Already run once.** `transfer_test.py --archive <zip>` rehearses on June |
| History length | HISTORY_LENGTH_EXPERIMENT.md | `compare_history_lengths.py --household3-zip <zip>` |
| Morning warning | AZM_SAFETY_FAILURE_ANALYSIS.md | `analyse_azm_morning_warning.py --workbook <file> --predictions outputs/walk_forward/predictions.csv` |
| Week 1 runs | archive/ | [archive/WEEK1_COMMANDS.md](archive/WEEK1_COMMANDS.md) |

On some Windows machines Smart App Control briefly blocks the first
scikit-learn import after installing; run the command again.
