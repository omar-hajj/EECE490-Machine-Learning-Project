# Evidence for the application rubric

Start at [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md). This index does not award a grade.
| Criterion | Evidence | Remaining limit |
| --- | --- | --- |
| User/problem | Operator records and representative day in REVIEWER_GUIDE.md | Workflow inferred; operator interview unconfirmed |
| Success | ACCEPTANCE.md: thresholds, sensitivity and failed verdict | Post-test proposal; approval pending |
| Alternative | Equal-information baseline comparison in WEEK2_RESULTS.md | Capacity slack is not fuel use |
| Design | Ridge/tree/weather/weekly-change comparisons; MODEL_TUNING.md; Household 3 14/21/28/35-day history-window diagnostic in HISTORY_LENGTH_EXPERIMENT.md | History-window diagnostic is retrospective, not a fresh independent test |
| Data/test validity | DATA_PROVENANCE.md, leakage tests and source hashes; history experiment uses prior-only windows, excludes July 2025 and records the source hash | May–June 2025 was already used in development/validation; diagnostic is not an independent test |
| User outcome | FINAL_RESULTS.md and ACCEPTANCE.md; Household 3 point MAE and upper-estimate availability/coverage by history length in HISTORY_LENGTH_EXPERIMENT.md | Historical load-forecast diagnostic only; not a generator or field-safety trial |
| Failure analysis | WEEK3_ANALYSIS.md, FINAL_RESULTS.md and AZM_SAFETY_FAILURE_ANALYSIS.md; tested a pre-September morning warning on May–July development and August holdout days | Warning missed 2/11 August risk days at +10 kW and 5/11 at +20 kW; not reliable enough as a safety control |
| Constraint | Missing-meter experiments, refusal and recovery checks | Team must provide course approval evidence |
| Responsible ML | Shift/explanations/oversight; simulation and handoff status in API/UI | Operational assumptions remain unverified |
| Working application | scripts/verify_review.py: fresh CSV, API and Streamlit controls | Native file-picker action is a separate manual check |
| Reliability | tests/test_review_reliability.py; corrupted-model repair; interface outage/retry | HTTP outage is simulated, not a physical network disconnection |
| Recommendation/depth | Failed acceptance retained; explicit simulation boundary; history study treats 14 days as a technical minimum and 35 days as provisional for point accuracy only | History study misses the 90% upper-coverage target and does not justify changing the safety threshold |
| Reproduction | --verify-recorded replay; history experiment and morning-warning scripts, aggregate JSON results, source hashes, reports and tests | Requires authorized private-data access; both diagnostics are retrospective |

## Observed checks, December 1, 2026

- Replayed the recorded September comparison from the original ZIP. **197 monthly scores matched**, largest difference approximately **1.99e-13**, tolerance 1e-6. Including the summary quantile gives 198 numeric checks. This is reproduction of an existing result, not a new independent test.
- The fresh synthetic workshop completed strict import, W-to-kW conversion, 24-hour forecasts and the expected 30/60-kW simulated schedule. Maximum difference from its constructed 20/40-kW pattern was approximately 0.0051 kW. This tests a functional contract, not accuracy on a real building.
- Streamlit AppTest verified outage messaging, retry, sidebar result and removal. The parser reads the generated CSV; parsed state is injected because AppTest does not implement native file selection. API transport is in-process.
- A machine-readable check record is kept in `results/review_verification.json`. Generated fixtures, models and detailed logs are excluded from Git.
- Separately checked the live local browser: native CSV upload, W selection, 960 parsed hours, site creation and a 40-kW forecast peak. No generators were entered in that browser case; the two-unit schedule is verified by the API/AppTest case above. Azm's simulation warning and schedule-change handoff were also inspected visually. This does not replace operator validation.
- The current test suite discovers **168 unittest cases**. In this review environment, **167 passed and one Streamlit-dependent test could not run** because Streamlit was not installed. The four new morning-warning unit tests passed. This is a local environment check, not a full-dependency fresh-clone installation on another machine. Install `requirements-app.lock.txt` before expecting the full suite to run.
- The Household 3 history-length diagnostic reproduced the recorded 14/21/28/35-day comparison over 61 days and 1,464 hourly targets. The source archive hash is recorded in `results/history_length_household3.json`; July 2025 was skipped. This is a retrospective development/validation diagnostic, not a new independent test.
- The Azm morning-warning diagnostic uses only May–July development and August holdout days; September is excluded. It tests a simple signal, finds an unacceptable sensitivity/false-alert trade-off, and retains human handoff for known schedule changes. Details and source hashes are in `AZM_SAFETY_FAILURE_ANALYSIS.md` and `results/azm_morning_warning_summary.json`.

### Uncertainty in the September forecast improvement

On the same 617 eligible hours, Ridge's MAE was 3.29 kW lower than the weekly baseline. A post-hoc percentile bootstrap resampling 30 whole days (5,000 replicates, seed 42) gave a 95% interval for Ridge-minus-baseline MAE of **[-8.18, +1.84] kW**. It includes zero: this month alone does not establish a clear statistical advantage once within-day dependence is acknowledged. Days may also be dependent, so even this interval is descriptive rather than a confirmatory guarantee. The measured scores remain unchanged.

## Corrections made

- Rejected bad CSV rows, duplicate times, nonfinite/negative load/PV, missing PV cells and implicit timezone stripping; disclosed incomplete-hour exclusions.
- Prevented new-site requests from silently ignoring readings after issue time. Inferred issue is now the following midnight even when the last day is partial.
- Added missing/corrupt model refusal and successful repair without API restart.
- Separated complete inputs from operational approval and added schedule-change handoff.
- Removed self-fitting bias in new-site weekday-fallback margins: each past day's profile is fitted strictly before that day.
- Made recorded-result verification reject missing fields, nonfinite values and mismatches, rather than silently compare a subset.

The model-selection settings, original final-test record and acceptance limit were not altered to improve the apparent grade. Hourly errors are correlated: older uncorrected Z/McNemar p-values are descriptive and may overstate certainty. Older reports also use different declared bias-sign conventions. Read the definition before comparing bias. No fuel saving is established by oversizing counts, and no empirical upper estimate guarantees every hour or transient peak.
