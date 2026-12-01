# Reviewer: start here

**User:** a facility operator with a building's electricity-meter history.
**Task:** inspect tomorrow's hourly net demand after solar, its empirical upper
estimate, and a simulated generator schedule. Azm University is the main case.

**Recommendation today:** a supervised forecasting/planning prototype.
Generator ratings and operating rules are unconfirmed. September failed the
team's proposed safety limit. The application does not switch equipment, and
its operational restriction is now separate from the input-completeness banner.

## 1. The result to assess

| Original September comparison | Result |
| --- | ---: |
| Eligible hours shared by all methods | 617 of 720 |
| Weekly baseline net-load nMAE | 22.4% |
| Holiday-aware Ridge net-load nMAE | 20.2% |
| Empirical upper-estimate coverage | 88.7%, below intended 90% |
| Simulated undersizing | 15/617 hours, 2.4%: fails proposed 1% limit |

nMAE is MAE divided by average actual power, not classification accuracy.
Equipment capacities are historical observed maxima, not verified ratings.
No measured fuel or financial saving is claimed. See [FINAL_RESULTS.md](FINAL_RESULTS.md)
and [ACCEPTANCE.md](ACCEPTANCE.md). Later tuning is explicitly post-hoc.

The baseline fairness study in [WEEK2_RESULTS.md](WEEK2_RESULTS.md) also gives
last week's rule the same holidays and error-margin method. Much of the
safety improvement comes from the margin, rather than ML alone. Tables use
different eligible hours; do not combine percentages from different tables.

A post-hoc day-block uncertainty check gives Ridge-minus-weekly MAE = -3.29 kW,
with descriptive 95% interval [-8.18, +1.84] kW. The interval includes zero;
the observed improvement is not a conclusive statistical advantage for future
months. See [REVIEW_EVIDENCE.md](REVIEW_EVIDENCE.md).

## 2. Try a fresh task without private data

From the repository root, using Python 3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.lock.txt -r requirements-app.lock.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
.\.venv\Scripts\python.exe scripts/verify_review.py
```

This generates `outputs/review_verification/fresh_workshop.csv`: 40 days of
half-hour readings in watts, yielding 960 complete hourly values. The synthetic
net load is 20 kW outside 08:00–18:00 and 40 kW inside. It is a functional
check, not real-world accuracy evidence. Expected issue: June 10, 2026.
All 24 forecasts should be within 1 kW of the known pattern. With Small=30 kW
and Large=60 kW, expect Small 00–08, Large 08–18, Small 18–24.

The command checks strict import, API results, invalid-input refusal and
repeatability. Streamlit AppTest checks adding the site, outage messaging,
retry, the displayed result, sidebar state and removal. Its HTTP transport
is intercepted; native file selection and a real network outage are not claimed.

For a manual interface check, start these in separate terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn lebanon_energy.api.service:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m streamlit run src/lebanon_energy/app/main.py --server.address 127.0.0.1
```

Open http://localhost:8501; choose **+ Add a site**, upload the generated CSV,
select **W**, choose **None (site outside Lebanon)** for this synthetic case,
enter the two generators above and click **Add the site**. Inspect the schedule
and warning. No private ZIP or Azm model is needed by this route.

## 3. Reproduce the real-data result

Obtain authorized access to the private ZIP from the team; publishing permission
is not established. Use the actual file path:

```powershell
.\.venv\Scripts\python.exe scripts/verify_review.py --reproduce --archive 'Data for EECE 490 Project (1).zip'
```

This replays the already-used September record with unchanged settings. It
does not tune or claim a new independent test. It requires matching result
structure and numeric differences <=1e-6. The official record is not overwritten.
Detailed outputs stay under ignored `outputs/review_verification/`.

## 4. Inspect a difficult case

- Duplicate timestamps, NaN, missing PV cells, negative load/PV or offset
  timestamps: reject the upload with a row-specific message; no silent clock shift.
- An incomplete half-hour pair: exclude that hour and disclose the count.
- Missing/corrupt Azm model: refuse with HTTP 503 and recovery instructions.
- API unavailable: show the error, then allow retry; no fake forecast is saved.
- Complete Azm inputs: green input status does not remove the simulation warning.
- Known closure, event or term change: flag operator handoff; no claim of predicting it.

Run regression tests: `.\.venv\Scripts\python.exe -m unittest discover -s tests`.

## 5. Evidence and unresolved facts

[REVIEW_EVIDENCE.md](REVIEW_EVIDENCE.md) maps the grading criteria to actual
checks. [REVIEW_CONFIRMATIONS.md](REVIEW_CONFIRMATIONS.md) lists external facts
still needed. Each member must complete their truthful contribution record
and be able to defend one technical choice. Passing a synthetic workflow
does not make September's failed safety condition pass.
