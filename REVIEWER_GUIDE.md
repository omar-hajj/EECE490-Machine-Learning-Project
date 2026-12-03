# Reviewer guide: start here

This is the single walkthrough for a reviewer. The [README](README.md) gives
the project overview and the full list of documents.

**User:** the facility or generator operator of a building with an
electricity-meter history. **Task:** inspect tomorrow's hourly net demand
after solar, its empirical upper estimate, and a simulated generator
schedule. Azm's campus in Tripoli is the main case: it runs on four diesel
units of very different size (historical maxima 146, 237, 315 and 413 kW),
and each hour someone picks which one runs. Too small risks an overload, too
large wastes diesel.

**Recommendation today:** a supervised forecasting and planning prototype.
Generator ratings and operating rules are unconfirmed, September failed the
team's proposed safety limit, and the application switches no equipment.
A green input banner means complete inputs, not operational approval.

**Served model (changed December 3, 2026):** the page and API now use one
combined XGBoost for every building, trained on 18 sources at once
([COMBINED_MODEL.md](COMBINED_MODEL.md)). The September result below is the
record of the per-building Ridge that was served when the test was opened.
The walkthroughs in sections 4 and 5 were rechecked with the combined model
on December 3.

## 1. The result to assess

| September 2026 test (opened once) | Result |
| --- | ---: |
| Eligible hours shared by all methods | 617 of 720 |
| Weekly baseline ("same hour last week") net-load nMAE | 22.4% |
| Holiday-aware Ridge net-load nMAE | 20.2% |
| Empirical upper-estimate coverage | 88.7%, below the intended 90% |
| Simulated undersizing | 15/617 hours, 2.4%: fails the proposed 1% limit |

nMAE is MAE divided by average actual power, not classification accuracy.
Equipment capacities are historical observed maxima, not verified ratings.
No measured fuel or financial saving is claimed. A post-hoc day-block
bootstrap gives Ridge minus weekly MAE = -3.29 kW, 95% interval
[-8.18, +1.84] kW: the interval includes zero, so the improvement is not a
conclusive statistical advantage. Much of the safety comes from the error
margin rather than the model alone: the fairness check gives last week's
rule the same holidays and margin ([WEEK2_RESULTS.md](WEEK2_RESULTS.md)).
Tables use different eligible hours; do not combine their percentages.

## 2. The problem on one real day (current workflow)

Tuesday 11 August 2026, from the meter and generator-status records:

| Hours | What the operator ran | Net load | Smallest unit that would have done |
| --- | --- | --- | --- |
| 00:00 to 05:00 | G3 (146 kW) | 65 to 82 kW | G3 |
| 06:00 | switch from G3 to G1 during the hour | 77 kW | G3 |
| 07:00 to 14:00 | **G1 (413 kW)** | **93 to 148 kW** | G3, except 08:00 (148 kW): G2 |
| 15:00 | switch back during the hour | 42 kW | G3 |
| 16:00 to 23:00 | G3 | 40 to 79 kW | G3 |

- The operator moves to the largest unit for the whole working day, almost
  certainly because the morning peak slightly exceeds G3. From 11:00 the
  load is under 106 kW and G1 runs at about a quarter of its capacity.
- In the 22 hours with one unit: about 2,050 kWh of unused capacity, against
  about 270 kWh for the advice on the same hours (rolling-origin forecasts,
  `outputs/walk_forward/backtest.csv`). No hour was undersized either way.
- "Same hour last week" would have looked at 4 August, a quiet day,
  forecast about 71 kW at 08:00, picked G3, and been 2 kW short.
- Across May to August the operator ran a larger unit than needed in **65%**
  of 2,519 single-unit hours and never too small. How units are chosen is
  inferred from these records; the school has not confirmed it.

## 3. Install

From the repository root, with Python 3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.lock.txt -r requirements-app.lock.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
```

Or, for the page and the API together: `docker compose up --build`, then
open http://localhost:8501 (page) and http://localhost:8000/docs (API).

## 4. A fresh task without the data ZIP

**Needs the model file.** Since 3 December the upload view and the API use
the combined model, saved at `outputs/serving/azm_bundle.joblib` (0.5 MB).
That file is built from the private data and is not in Git. Without it the
API answers "Model missing" and this section cannot run. Get the file from
the team (or build it with section 5). The data ZIP itself is not needed.

**Scripted check:**

```powershell
.\.venv\Scripts\python.exe scripts/verify_review.py
```

It generates `outputs/review_verification/fresh_workshop.csv`: 40 days of
half-hour readings in watts (960 complete hours), net load 20 kW outside
08:00 to 18:00 and 40 kW inside. Expected issue date 10 June 2026; all 24
forecasts within 10% of the known pattern (about 21.8 and 40.3 kW with the
combined model; the per-building Ridge was within 1 kW); with Small = 30 kW and Large =
60 kW, Small 00 to 08, Large 08 to 18, Small 18 to 24. It also checks strict
import, invalid-input refusal, repeatability and the Streamlit flow (AppTest,
with the HTTP transport intercepted: native file selection and a real
network outage are not claimed). This is a functional check, not accuracy
evidence.

**By hand in the page.** Start the API and the page in two terminals (or use
Docker):

```powershell
.\.venv\Scripts\python.exe -m uvicorn lebanon_energy.api.service:app --host 127.0.0.1 --port 8000
```

```powershell
.\.venv\Scripts\python.exe -m streamlit run src/lebanon_energy/app/main.py --server.address 127.0.0.1
```

Open http://localhost:8501. The page opens on **Overview**. Without the
data, **Try the demo** (Azm) says "Meter history not found"; that is
expected. Then:

1. In the sidebar choose **+ New forecast** (or **Upload my data** on the
   Overview); enter the site name `Example workshop`.
2. Upload `docs/example_site_history.csv` (synthetic: 42 days, half-hourly,
   in watts, with solar) and choose power unit **W**.
3. Public holidays: **None (site outside Lebanon)**. The synthetic file
   uses uniform timestamps across Lebanon's March clock change, so it is
   not a local clock log; with "Lebanon" the page correctly refuses it.
4. Under Generators add `Small` 30 kW and `Large` 60 kW, then **Add the site**.

| | Expected (rechecked on 3 December 2026, combined model) |
| --- | --- |
| Under the upload | "1,008 complete hours · 02 Mar 2026 to 12 Apr 2026" |
| Plan for | Monday 13 April 2026 |
| Banner | Green, every hour uses the main model |
| Upper estimate (first tile) | **42 kW** (42.1) at 08:00; forecast peak 28 kW at 08:00 |
| With the two generators | **Small 00:00 to 08:00, Large 08:00 to 18:00, Small 18:00 to 24:00** |
| History check | Forecast error **3.3 kW** (14% of average load), baseline 1.2 kW, **"worse"** than the baseline, hours below the upper estimate **91%** |
| Sidebar | The new site appears under Sites |

The "worse" is correct: the file repeats the same week with random noise,
so "same hour last week" is already near-perfect. The combined model was
trained on other buildings and under-forecasts this site's daytime level;
the error margin, rebuilt from this site's own errors, still gives the right
schedule. The page reports this rather than claiming a gain. (With the
per-building Ridge served until December 3 the error was 1.2 kW.)

## 5. With the private data

The data is not in this repository: publishing permission was not obtained.
The instructor can receive the ZIP from the team (Omar El Hajj, Houssein
Karnib, Sami Marouni). Check it with SHA-256
`f7de0f76ca533604134a4968be672c53c49116a37c860babd9bdb15c23b367aa` and place
it in the folder **above** this repository. Then:

```powershell
.\.venv\Scripts\python.exe scripts/run_baselines.py --archive '..\Data for EECE 490 Project.zip' --config config/baseline.json --sites config/sites.json --output-dir outputs/baselines_confirmed_azm
```

```powershell
.\.venv\Scripts\python.exe scripts/build_serving_bundle.py
```

```powershell
.\.venv\Scripts\python.exe scripts/verify_review.py --reproduce --archive '..\Data for EECE 490 Project.zip'
```

The last command replays the already-used September test with unchanged
settings, requires the same result structure and every number within 1e-6,
and writes nothing to the official record. It does not tune anything or
claim a new independent test.

**A representative Azm day.** In the page: **Overview**, then **Try the
demo** (Azm); view **Forecast**, Forecast mode **Replay an earlier date**,
**Plan for** 2026-08-11, switch on **Show what actually happened**.

| | Expected |
| --- | --- |
| Banner | Green, "Inputs complete" |
| Plan | G3 00:00 to 07:00, **G2 07:00 to 09:00**, G3 09:00 to 24:00 |
| Upper estimate (first tile) | **161 kW at 07:00** (forecast peak 104 kW before the margin) |
| What actually happened | Peak **148 kW at 08:00**; no hour above the planned unit |
| Forecast error over the day | **10.7 kW** per hour, against **17.2 kW** for "same hour last week" |
| Against the operator | G2 for 2 hours then G3, instead of G1 for 8 hours |
| Forecast explanation | "Why this peak": an average hour, the three largest input effects and the safety margin, adding up to the plan (TreeSHAP for the served XGBoost) |

Rechecked on 3 December with the combined XGBoost. (With the per-building
Ridge served before: G2 07:00 to 11:00, upper 163 kW, error 7.2 kW.) The page uses the served model
(Azm rows from 1 August held back from its training, its margin updated
from the readings sent), so its plan can differ slightly from the
rolling-origin plan in section 2.

**Other checks:**

| Check | Command | Expected | Time |
| --- | --- | --- | --- |
| September test repeated against the record | `scripts/final_test.py --archive '..\Data for EECE 490 Project.zip' --verify-recorded` | "197 scores compared ... MATCH" | 2 to 3 min |
| May to August comparison | `scripts/walk_forward.py`, then `outputs/walk_forward/summary.md` | Ridge 16.3% against 19.2% for last week; coverage 92.1%; 14 undersized and 554 oversized of 2,694 hours | 3 min |
| Acceptance verdict | `scripts/build_backtest_table.py`, then `scripts/build_backtest_table.py --predictions outputs/final_test/predictions.csv --output outputs/final_test/backtest.csv`, then `scripts/check_acceptance.py --archive '..\Data for EECE 490 Project.zip'` | The table in ACCEPTANCE.md | 1 min |
| Unit tests (no data needed) | `.\.venv\Scripts\python.exe -m unittest discover -s tests` | All pass | 1 min |

Every score is also appended to `results/run_log.csv`.

## 6. Difficult cases

**Meter feed down (needs the data).** Azm, 2026-08-11, set **Missing at
midnight** to **Last 24 hours of meter data**. Expected: amber banner
"Fallback in use", all 24 hours from last week's reading; plan G3, **G2
07:00 to 13:00**, G3; upper estimate **178 kW at 08:00** (rechecked 3 December). Longer on
G2 (more cautious), still no undersized hour: the operator is told and still
gets a plan.

**First day of term (needs the data).** **Plan for** 2026-09-01 (the
default, Forecast mode **Next day**). Expected plan (combined model,
rechecked 3 December): G3, G2 07:00 to 10:00, G3, G2 18:00 to 20:00, G3;
upper estimate **208 kW at 07:00**, forecast peak 129 kW. What actually happened (test
month, not shown in the page): 162 kW at 06:00, then **282, 267 and 241 kW
at 07:00 to 09:00**: four undersized hours. This is the known failure, the
first week after the load jumps, analysed in
[AZM_SAFETY_FAILURE_ANALYSIS.md](AZM_SAFETY_FAILURE_ANALYSIS.md). A known
closure, event or term change is handed to the operator; the system does not
claim to predict it.

**Bad uploads (no data needed).** Duplicate timestamps, NaN, missing PV
cells, negative load or PV, or offset timestamps: the upload is rejected
with a row-specific message, with no silent clock shift. An incomplete
half-hour pair: that hour is excluded and the count is shown.

**Service faults.** Missing or corrupt Azm model: HTTP 503 with recovery
instructions. API unavailable: the page shows the error and allows a retry;
no fake forecast is saved.

## 7. The strongest claim and its evidence

> In ordinary months (May to August), the advice cuts the operator's
> oversized hours from 65% to about 21% while keeping undersized hours at
> 0.5%; it fails the safety condition at the start of term. Most of the
> safety comes from the margin; the model's own contribution is less waste
> at equal safety, shown against a baseline given the same holidays and
> margin.

- Acceptance condition and verdict by period: [ACCEPTANCE.md](ACCEPTANCE.md).
- The test month, opened once: [FINAL_RESULTS.md](FINAL_RESULTS.md).
- Model choice, fair baseline, missing-input test: [WEEK2_RESULTS.md](WEEK2_RESULTS.md).
- Failure analysis and responsible ML: [WEEK3_ANALYSIS.md](WEEK3_ANALYSIS.md).
- Chapter 6 metrics, tuning, and Ridge against a neural network and XGBoost: [MODEL_TUNING.md](MODEL_TUNING.md).
- Rubric evidence map and facts still to confirm: [REVIEW_EVIDENCE.md](REVIEW_EVIDENCE.md), [REVIEW_CONFIRMATIONS.md](REVIEW_CONFIRMATIONS.md).
- Who did what: [CONTRIBUTIONS.md](CONTRIBUTIONS.md).
