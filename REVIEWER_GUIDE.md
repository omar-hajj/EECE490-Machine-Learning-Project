# Reviewer guide: start here

**Updated entry point:** [REVIEW_START.md](REVIEW_START.md) supersedes the
operating recommendation and startup walkthrough below. This file retains
historical examples. Schedules are now explicitly simulation only. For its
March synthetic CSV, choose **None (site outside Lebanon)**: it includes
uniform timestamps across a Lebanese DST transition and is not a local clock log.

**Who has the problem.** The generator operator at Azm's campus, which runs
on four diesel units of very different size (146, 237, 315 and 413 kW).
Each hour someone picks which unit runs; too small risks an overload, too
large wastes diesel.

**What the project lets them do.** Get tomorrow's net load hour by hour,
with a safety margin, and the smallest unit that covers it each hour, with
an explanation and a warning when inputs are missing.

## 1. The problem on one real day (current workflow)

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
- **Consequence:** in the 22 hours with one unit, about 2,050 kWh of unused
  capacity, against about 270 kWh for the advice on the same hours
  (rolling-origin forecasts, `outputs/walk_forward/backtest.csv`). No hour
  was undersized either way.
- **The naive alternative** ("same hour last week") would have looked at
  4 August, a quiet day, forecast about 71 kW at 08:00, picked G3, and been
  2 kW short when 148 kW arrived.
- Across May to August the operator ran a larger unit than needed in **65%**
  of 2,519 single-unit hours and never too small. How units are chosen is
  inferred from these records; the school has not confirmed it.

## 2. How to run it

**The data is not in this repository:** the school's permission to publish
it was not obtained. The instructor can receive the data ZIP from the team
(Omar El Hajj, Houssein Karnib, Sami Marouni) on request. Check it with
SHA-256 `f7de0f76ca533604134a4968be672c53c49116a37c860babd9bdb15c23b367aa`
and place it in the folder **above** this repository.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.lock.txt
.\.venv\Scripts\python.exe -m pip install streamlit==1.67.0 plotly==7.1.0
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
.\.venv\Scripts\python.exe scripts/run_baselines.py --archive '..\Data for EECE 490 Project.zip' --config config/baseline.json --sites config/sites.json --output-dir outputs/baselines_confirmed_azm
.\.venv\Scripts\python.exe scripts/build_serving_bundle.py
docker compose up --build
```

Then open http://localhost:8501 (the page) and http://localhost:8000/docs
(the API). Without Docker, start `uvicorn` and `streamlit` as in the README.

## 3a. A fresh task you can run without the private data

The Docker setup and the **Add a site** view run from a plain clone of this
repository, with no data ZIP. Checked from a fresh clone on 2026-11-30.

```powershell
docker compose up --build
```

Open http://localhost:8501. The Azm view says "Meter history not found"
(expected without the data). Then:

1. In the sidebar choose **+ Add a site**.
2. Site name: `Example workshop`.
3. Upload `docs/example_site_history.csv` (a synthetic site: 42 days,
   half-hourly, in watts, with solar).
4. Power unit in the file: **W**.
5. Optionally, under Generators, add `Small` 30 kW and `Large` 60 kW.
6. Click **Add the site**.

| | Expected |
| --- | --- |
| Read line | "1,008 hours over 42 days, 02 Mar 2026 to 12 Apr 2026. Net load = load minus PV." |
| Plan for | Monday 13 April 2026 |
| Banner | Green, "Inputs complete" |
| Highest load to plan for | **45 kW** (44.7) at 08:00; forecast peak 42 kW at 08:00 |
| With the two generators | **Small 00:00 to 08:00, Large 08:00 to 18:00, Small 18:00 to 24:00** |
| History check | Forecast error **1.2 kW** (5% of average load), baseline 1.2 kW, against the baseline **"worse"**, hours below the upper estimate **95%** |
| Sidebar | The new site appears under Sites |

The "worse" is correct: the synthetic file repeats the same week with
random noise, so "same hour last week" is already near-perfect. The page
reports this rather than claiming a gain.

## 3b. A representative Azm case and its expected result (needs the data)

In the page: site **Azm**, view **Tomorrow**, set **Plan for** to
**2026-08-11**, switch on **Show what actually happened**.

| | Expected |
| --- | --- |
| Banner | Green, "Inputs complete" |
| Plan | G3 00:00 to 07:00, **G2 07:00 to 11:00**, G3 11:00 to 24:00 |
| Highest load to plan for | **163 kW at 07:00** (forecast peak 117 kW before the margin) |
| What actually happened | Peak **148 kW at 08:00**; no hour above the planned unit |
| Forecast error over the day | **7.2 kW** per hour, against **17.2 kW** for "same hour last week" |
| Against the operator | G2 for 4 hours then G3, instead of G1 for 8 hours |

The page uses the served model (trained on data before August 1, its margin
updated from the readings sent), so its plan can differ slightly from the
rolling-origin plan in section 1.

## 4. Two difficult cases

**Meter feed down.** Same day, set **Missing at midnight** to **Last 24 hours
of meter data**. Expected: amber banner "Fallback in use" saying all 24 hours
use last week's reading; plan G3, **G2 07:00 to 13:00**, G3; highest load to
plan for **178 kW at 08:00**. The plan is longer on G2 (more cautious) and
still has no undersized hour. This is the approved constraint: the operator
is told, and still gets a plan.

**First day of term.** Set **Plan for** to **2026-09-01** (the default).
Expected plan: G3, G2 07:00 to 15:00, G3, G2 18:00 to 20:00, G3; highest load
to plan for **197 kW at 07:00**. What actually happened (from the test
month, not shown in the page because September is reserved): 162 kW at
06:00, **282, 267 and 241 kW at 07:00 to 09:00**. **Four undersized hours.**
This is the system's known failure: the first week after the load jumps.
It is why the recommendation says not to use it in the first week of a term.

## 5. The strongest claim and its evidence

> In ordinary months, the advice cuts the operator's oversized hours from
> 65% to about 21% while keeping undersized hours at 0.5%; it fails the
> safety condition only at the start of term. Most of the safety comes
> from the margin; the model's own contribution is less waste at equal
> safety (shown against a baseline given the same holidays and margin).

- Fair-baseline check and the September constraint test: [WEEK2_RESULTS.md](WEEK2_RESULTS.md).

- Acceptance condition and verdict by period: [ACCEPTANCE.md](ACCEPTANCE.md).
- The test month, opened once: [FINAL_RESULTS.md](FINAL_RESULTS.md).
- Model choice and the missing-input test: [WEEK2_RESULTS.md](WEEK2_RESULTS.md).
- Failure analysis and responsible ML: [WEEK3_ANALYSIS.md](WEEK3_ANALYSIS.md).

## 6. Results you can check independently

| Check | Command | Expected | Time |
| --- | --- | --- | --- |
| September test, repeated and compared with the record | `scripts/final_test.py --archive '..\Data for EECE 490 Project.zip' --verify-recorded` | "197 scores compared ... MATCH" (verified on 2026-11-30 with difference 0) | 2 to 3 min |
| May to August comparison | `scripts/walk_forward.py`, then open `outputs/walk_forward/summary.md` | All months: holiday-aware Ridge 16.3% against 19.2% for last week; upper estimate coverage 92.1%, 14 undersized and 554 oversized of 2,694 hours | 3 min |
| Acceptance verdict | After the two above: `scripts/build_backtest_table.py`, then `scripts/build_backtest_table.py --predictions outputs/final_test/predictions.csv --output outputs/final_test/backtest.csv`, then `scripts/check_acceptance.py --archive '..\Data for EECE 490 Project.zip'` | The table in ACCEPTANCE.md | 1 min |
| Unit tests | `python -m unittest discover -s tests` | All pass | 1 min |

Every score is also appended to `results/run_log.csv`. Who did what is in
[CONTRIBUTIONS.md](CONTRIBUTIONS.md).
