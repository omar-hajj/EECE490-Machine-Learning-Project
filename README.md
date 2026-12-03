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

**Main case:** Azm campus, Tripoli, four diesel generators (146 to 413 kW).
**Other buildings:** a home in South Lebanon (Household 3) and a building in
Mount Lebanon (Souraya). Any building can be added by uploading a meter CSV.

---

## If you have two hours

| Time | Do this | Where |
| --- | --- | --- |
| 10 min | Read the results and the limits below | This page |
| 10 min | See the problem on one real day at Azm | [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) section 2 |
| 20 min | Install and run the scripted check (expected output is given) | [Run it](#run-it) below |
| 20 min | Try the page by hand: add a site, compare with the expected table | [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) section 4 |
| 20 min | Read the test month and the failure | [FINAL_RESULTS.md](FINAL_RESULTS.md), [AZM_SAFETY_FAILURE_ANALYSIS.md](AZM_SAFETY_FAILURE_ANALYSIS.md) |
| 20 min | Read the served model and the neural-network check | [COMBINED_MODEL.md](COMBINED_MODEL.md) |
| 20 min | Check any rubric criterion | [Where the evidence is](#where-the-evidence-is) below |

---

## Results

Error below is **nMAE**: mean absolute error divided by mean actual load.
Lower is better. It is not an accuracy score.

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

### 3. The served model since 3 December: one model for every building

Ridge, XGBoost and a small neural network were each trained once on **18
sources** (174,498 hourly rows): Azm, Household 3, Souraya, five community
meters, simulated community data, and nine German sites. XGBoost had the
lowest validation error (36.8%, against Ridge 37.5% and network 38.8%) and
is served. Its lead over Ridge is small.

| Building, month | Own-building Ridge | Combined XGBoost (served) |
| --- | ---: | ---: |
| Azm, August (validation) | 16.0% | **14.2%** |
| Azm, September (post-hoc) | **22.1%** | 32.1% |
| Household 3, July (post-hoc) | **52.9%** | 54.4% |
| Souraya, November (post-hoc) | 47.5% | **34.1%** |

- **Better** at Azm in August and much better at Souraya (short history).
- **Worse at Azm in September**: the load rose above anything in training,
  and tree models cannot forecast above that. Too-small hours in the
  simulation: 3.4% against 2.9%.
- September was already opened, so these test rows are post-hoc, not a
  fresh test.
- The neural network was checked as in course chapter 7 (training against
  validation loss, five sizes, early stopping, five seeds). That check
  exposed three data bugs, which we fixed before retraining. After the fix,
  the gap is 4–5%, a good fit.

Details: [COMBINED_MODEL.md](COMBINED_MODEL.md).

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
- **The served model is worse than the old one at Azm in September**
  (32.1% against 22.1%), and on a perfectly repeating example file it loses
  to "same hour last week" (3.3 kW against 1.2 kW).
- **Generator ratings are not confirmed.** Capacities are the highest loads
  seen on each unit. The schedule is a simulation.
- **No fuel or money saving is measured.** "Oversized hours" is a proxy.
- **The missing-data constraint was chosen by the team** and was not
  formally approved by the professor.
- **Three buildings are not all of Lebanon.** Each building needs at least
  14 days of its own meter history.
- **The raw data is private** (permission to publish was not obtained), so
  a reviewer needs the ZIP from the team to rerun the Azm results. See the
  note in [Run it](#run-it) about the model file.

---

## How it works

1. **Prepare:** half-hourly meter readings become complete hourly averages
   in kW. Incomplete hours are dropped and counted.
2. **Forecast:** the model uses only what is known at midnight: the same
   hour yesterday and last week, hour of the week, and holidays.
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

Expected: 177 tests, all pass (checked 3 December 2026, Python 3.13).

### The model file (important)

The page, the API and the upload view all need
`outputs/serving/azm_bundle.joblib` (0.5 MB). It is **not in Git**: it is
built from the private data and contains Azm-derived values. Until
3 December, uploads worked on a plain clone without it. **Since the switch
to the combined model they do not**: without the file, the API answers
"Model missing" and `verify_review.py` fails. Get the file (or the data ZIP)
from the team and place it at that path.

### Scripted check (needs the model file, not the data ZIP)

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
expected values. With Docker: `docker compose up --build` (it mounts
`outputs/`, so the model file is still needed).

### With the private data

Put `Data for EECE 490 Project.zip` in the folder above this repository.
Its SHA-256 is in [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) section 5. Then run:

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
| 4 | ML design decision | Ridge/XGBoost/network, weather, holidays, margin methods, pooling, combined model: [MODEL_TUNING.md](MODEL_TUNING.md), [COMBINED_MODEL.md](COMBINED_MODEL.md) | XGBoost's lead over Ridge is small |
| 5 | Data and test validity | Chronological split, September opened once, leakage check: [WEEK2_RESULTS.md](WEEK2_RESULTS.md), [DATA_PROVENANCE.md](DATA_PROVENANCE.md) | |
| 6 | Measured user outcome | [FINAL_RESULTS.md](FINAL_RESULTS.md), [ACCEPTANCE.md](ACCEPTANCE.md), bootstrap interval | The served model was not in the one-time test |
| 7 | Failure analysis | First-week failure and tested warning: [AZM_SAFETY_FAILURE_ANALYSIS.md](AZM_SAFETY_FAILURE_ANALYSIS.md) | Warning not reliable enough to adopt |
| 8 | Constraint | Missing meter data, tested on September: [WEEK2_RESULTS.md](WEEK2_RESULTS.md) | Chosen by the team, not approved |
| 9 | Responsible ML | Shift, explanations, oversight, simulation-only label: [WEEK3_ANALYSIS.md](WEEK3_ANALYSIS.md) | Operating assumptions unverified |
| 10 | Working application | `verify_review.py` and the page task: [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) §4 | Needs the model file since 3 December |
| 11 | Reliability | Bad uploads refused, missing/corrupt model refused and recovered, outage and retry: [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) §6 | Outage simulated in-process |
| 12 | Recommendation and depth | Below; decision traces in [FINAL_RESULTS.md](FINAL_RESULTS.md), [COMBINED_MODEL.md](COMBINED_MODEL.md) | |
| 13 | Independent reproduction | `--verify-recorded` replay; [results/run_log.csv](results/run_log.csv); [Reproduce each table](#reproduce-each-results-table) | Needs the private data |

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
| New site, Souraya; one model on three sites | Pooling three sites was worse at Azm; the later 18-source model is in section 3 | [NEW_SITES.md](NEW_SITES.md) |

---

## Repository

| Path | Contents |
| --- | --- |
| `src/lebanon_energy/` | `data/`, `features/`, `models/`, `evaluation/`, `generators/`, `api/`, `app/` |
| `scripts/` | One command per step |
| `tests/` | Unit tests |
| `config/` | Settings and recorded decisions |
| `results/` | Scores of every logged run and the one-time test records (in Git) |
| `outputs/` | Generated files, data and the model file (not in Git) |
| `docs/` | Slides, poster, defence notes, example CSV |
| `archive/` | Superseded week 1 documents |

**Data:** no raw measurements are in Git, only scores. Every run checks the
data ZIP's SHA-256 before and after reading it.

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
| Combined model (served) | COMBINED_MODEL.md | `train_combined_model.py` (about 20 min), then `build_serving_bundle.py` |
| Chapter 7 network evaluation | COMBINED_MODEL.md | `evaluate_neural_network.py` (about 40 min) |
| Souraya | NEW_SITES.md | `prepare_victron_site.py --archive <zip>`, then `evaluate_new_site.py` |
| Pooling three sites | NEW_SITES.md | `pooled_sites.py --archive <zip>` |
| Household 3 test of the tuning | MODEL_TUNING.md | **Already run once.** `transfer_test.py --archive <zip>` rehearses on June |
| History length | HISTORY_LENGTH_EXPERIMENT.md | `compare_history_lengths.py --household3-zip <zip>` |
| Morning warning | AZM_SAFETY_FAILURE_ANALYSIS.md | `analyse_azm_morning_warning.py --workbook <file> --predictions outputs/walk_forward/predictions.csv` |
| Week 1 runs | archive/ | [archive/WEEK1_COMMANDS.md](archive/WEEK1_COMMANDS.md) |

On some Windows machines Smart App Control briefly blocks the first
scikit-learn import after installing; run the command again.
