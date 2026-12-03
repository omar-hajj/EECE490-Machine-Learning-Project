# Contribution log

Required in the final submission: who did what. Team: **Omar El Hajj,
Houssein Karnib, Sami Marouni.**

## How the work was shared

There were no single owners per stream: all three members worked across
data, models and product. The log below records who did each piece. The
roadmap's three streams are kept only as labels: **A** data, **B** models
and evaluation, **C** product (API, page, Docker, documentation).

## Contributions not visible in the Git history

Work such as the proposal, contact with the school and the other sites,
obtaining the data, reviewing results, the poster and the slides does not
appear as commits. Each member states their own part here; the log below
records the rest.

| Member | Main contributions outside the code |
| --- | --- |
| Omar El Hajj | Obtained the data: contacted Azm, the Souraya building and the owners of the Starco and AUB-Mayfair files; wrote the 3-week roadmap; reframed the project from one school to Lebanese buildings in general, so the method is not fitted to a single site; asked for the pooled-model, fair-baseline and tuning checks, and decided to keep the tested model in the API; on December 3 decided to replace it with one combined model for every building, accepting and publishing its September cost at Azm; asked for the page's location input and new-site upload |
| Houssein Karnib | Audited the raw Azm data and set the hourly preparation rules; worked on the poster and the presentation slides; reviewed the model results and the December 1 reliability changes |
| Sami Marouni | Supplied the Household 3 workbooks; agreed the 14/21/28/35-day history comparison with the July 2025 test month kept untouched; reviewed the Azm first-week safety failure and the morning-warning follow-up, and supported keeping it as a human-review diagnostic rather than a safety control; integrated both experiments into the repository |

## Use of an AI assistant

Much of the code, analysis and documentation in this repository was produced
with AI assistance. Earlier project work used Claude through Claude Code; seven
commits name it as co-author, and later commits by team members also contain
changes it wrote. The Household 3 history-length experiment in pull request #2
was developed with ChatGPT assistance: ChatGPT drafted the experiment script,
metric helper, tests and report based on the supplied project code and data.
For the Azm morning-warning diagnostic, ChatGPT also assisted with the warning
analysis script, evaluation helper, tests and draft report; Sami reviewed the
results and limitations, and the warning was not added to production safety or
generator-selection logic. For the separate community-level experiment in
`community_forecasting/`, ChatGPT assisted with inspecting the six supplied
archives, implementing the audit and forecasting scripts, preparing tests and
plots, and drafting the report; Sami supplied the datasets, confirmed the
grouping assumption, kept the main building-level project unchanged, and is
responsible for explaining its methods, results and limitations. The synthetic
augmentation follow-up under `community_forecasting/synthetic_augmentation/`
was also AI-assisted: ChatGPT implemented the data-derived generation method,
rolling evaluation, tests, plots, and report. Sami requested that it remain a
separate experiment, reviewed its findings and limitations, and did not adopt
it in the operational model. The second follow-up under
`community_forecasting/synthetic_scenarios/` was also AI-assisted: ChatGPT
implemented historically calibrated rule-based counterfactual demand scenarios,
stress-test evaluation, tests, plots, and the report. Sami requested the second
method as a separate experiment and reviewed its purpose and limitations; the
synthetic scenarios were not used to train or modify the operational model.
For the requested operator-interface visual
refresh, ChatGPT assisted with branding, visual styling, and Streamlit page
changes in `src/lebanon_energy/app/main.py`; the refresh is presentation-only
and does not change model training, forecasts, API behavior, safety margins,
generator selection, or recorded results. The December 1 reliability changes
(strict CSV import, refusal of a missing or corrupt model, simulation-only
labelling, interface checks and the reproduction script) were made with
Codex. The December 3 combined model (data assembly, training of Ridge,
XGBoost and the neural network on 18 sources, the serving switch), the
chapter 7 neural-network evaluation, the three data fixes it led to, the
retraining and the documentation and slide updates were written with Claude
through Claude Code; Omar asked for each step, chose the served model and
reviewed the results. Forecast settings and the official September scores were
not changed by any of this.

- **The team** chose the problem and the user, obtained the data, set the
  requirements from the course rubric and roadmap, and decided between the
  options at each step. Examples: relying on Azm with Household 3 as the
  transfer site; opening the September test when it was run; keeping the
  tested model in the API rather than the tuned one; treating Souraya as
  forecast-only; asking for the pooled-model and fairness checks; serving
  one combined model from December 3.
- **The assistant** proposed many of those options and the methods behind
  them, wrote and ran the code, and drafted the documents. Several of its
  findings went against what the team hoped (XGBoost and weather did not
  help, the first week of September fails, pooling three sites did not help,
  the combined model is worse at Azm in September) and are reported as found.
- **Main-project numbers** are produced by the main project's scripts and
  recorded in `results/run_log.csv`; the September test reproduces exactly
  with `scripts/final_test.py --verify-recorded`. The separate community
  experiment's metrics and audit outputs are under `community_forecasting/results/`.
- **Each member** is responsible for understanding the parts they present
  and every member can explain the choices behind the whole project.

## Log

| Date | Who | Stream | Work | Where |
| --- | --- | --- | --- | --- |
| 2026-12-03 | Sami Marouni | C | Requested and reviewed the presentation-layer refresh of the Streamlit operator interface; the work changes branding and visual styling only, not forecasting or generator logic. | `src/lebanon_energy/app/main.py` |
| 2026-12-03 | Sami Marouni | B | Requested a separate synthetic-data augmentation follow-up for the six-source community forecast; reviewed the method, negative result, and limitations, and kept it separate from operational forecasting. | `community_forecasting/synthetic_augmentation/` |
| 2026-12-03 | Sami Marouni | B | Requested a second, separate synthetic-data method for rule-based demand-scenario stress testing; reviewed its distinction from training augmentation and its research-only limitations. | `community_forecasting/synthetic_scenarios/` |
| 2026-12-01 | Sami Marouni | B | Supplied the Household 3 workbooks; approved the 14/21/28/35-day comparison while keeping the prior July test month excluded; reviewed point-error and upper-coverage findings; prepared and uploaded the experiment changes. | `scripts/compare_history_lengths.py`, `src/lebanon_energy/evaluation/history_length.py`, `tests/test_history_length.py`, `HISTORY_LENGTH_EXPERIMENT.md` |
| 2026-12-01 | Sami Marouni | B | Reviewed the Azm first-week safety failure and the early-morning warning follow-up; interpreted the May–July development and August holdout results; supported retaining operator handoff rather than adopting the warning as a safety control. | `scripts/analyse_azm_morning_warning.py`, `src/lebanon_energy/evaluation/morning_shift.py`, `tests/test_morning_shift.py`, `AZM_SAFETY_FAILURE_ANALYSIS.md` |
| 2026-12-01 | Houssein Karnib | B, C | Reliability and review changes, made with Codex: strict CSV import, refusal and repair of a missing or corrupt model, simulation-only labelling, Streamlit interface checks, `verify_review.py` | `src/lebanon_energy/data/upload.py`, `api/service.py`, `app/main.py`, `scripts/verify_review.py`, `tests/` |
| 2026-12-02 | Houssein Karnib | B | Neural-network experiment: MLP, Ridge and XGBoost tuned on June/July folds and compared on August, five seeds | `scripts/neural_network_experiment.py`, `MODEL_TUNING.md` section 5 |
| 2026-12-02 | Omar El Hajj | B, C | Neural-network comparison rerun with equal inputs for every model and on net load; one reviewer guide; data file name corrected in commands | `scripts/neural_network_experiment.py`, `MODEL_TUNING.md`, `REVIEWER_GUIDE.md` |
| 2026-11-04 | Omar El Hajj | All | Wrote the 3-week roadmap | `EECE490_3-Week_Roadmap.docx` |
| 2026-11-08 | Omar El Hajj | C | Created the GitHub repository | initial commit |
| 2026-11-09 | Houssein Karnib | A, B | Data audit; complete-hour hourly preparation; three baselines; Ridge and XGBoost (history/calendar and forecast weather); direct net-load P90; May–July backtests and July calibration check; village weather download; location-only trial; output verifiers; 59 tests | `src/lebanon_energy/`, `scripts/`, `*_RESULTS.md`, `archive/DATA_AUDIT.md` |
| 2026-11-09 | Houssein Karnib | C | FastAPI `/forecast` demo serving Ridge demand and weekday-profile PV with explicit fallbacks | `src/lebanon_energy/api/service.py` |
| 2026-11-10 | Omar El Hajj | C | Observed generator capacities and draft selection rule from the Azm status/power columns | `src/lebanon_energy/generators/capacity.py`, `config/azm_generators.json`, `GENERATORS.md` |
| 2026-11-10 | Omar El Hajj | B | Use-linked metric: wrong-generator hours (undersized vs. oversized) for every validation method | `src/lebanon_energy/evaluation/generator_choice.py`, `generators/policy.py` (`choice_errors`) |
| 2026-11-10 | Omar El Hajj | C | First Dockerfile, compose file and serving requirements; started this log | `Dockerfile`, `docker-compose.yml`, `requirements-serve.lock.txt` |
| 2026-11-10 | Omar El Hajj | A | Week 1 data checks: Azm load jumps, Household 3 meter freeze (masked) and power balance, reproducible check script | `DATA_PROVENANCE.md`, `scripts/data_checks.py`, `config/baseline.json` |
| 2026-11-10 | Omar El Hajj | A | Lebanese public holiday list with sources, calendar columns; scripted Azm weather download; hourly generator columns | `config/lebanon_public_holidays.csv`, `scripts/build_calendar.py`, `scripts/download_azm_weather.py`, `scripts/build_hourly_generators.py` |
| 2026-11-10 | Omar El Hajj | A | Data provenance note: sources, every change, excluded files checked against the data, open questions for the school | `DATA_PROVENANCE.md` |
| 2026-11-10 | Omar El Hajj | B | Daily peak error for Azm and Household 3 | `src/lebanon_energy/evaluation/peak_scores.py`, `archive/MODEL_RESULTS.md` |
| 2026-11-10 | Omar El Hajj | C | Split the code into data, features, models, evaluation, generators, api and app folders | `src/lebanon_energy/` |
| 2026-11-15 | Omar El Hajj | B | Daily rolling-origin check of net load (baselines, Ridge, XGBoost, change-from-last-week, forecast weather, four upper estimates); model choice; comparison with what the operator ran; run log | `src/lebanon_energy/models/walk_forward.py`, `config/walk_forward.json`, `WEEK2_RESULTS.md`, `results/run_log.csv` |
| 2026-11-15 | Omar El Hajj | A | Holiday-aware features; feature table and leakage check; missing-input test sets and evaluation | `src/lebanon_energy/features/holidays.py`, `evaluation/leakage.py`, `evaluation/missing_inputs.py` |
| 2026-11-15 | Omar El Hajj | B | Error analysis by hour, day type, temperature and holiday; 3 worst days; Household 3 transfer check; guarded one-shot September test script, rehearsed on August | `src/lebanon_energy/evaluation/error_analysis.py`, `evaluation/final_test.py`, `WEEK3_ANALYSIS.md` |
| 2026-11-15 | Omar El Hajj | A | Exact explanations of the Ridge forecast; Responsible ML write-up (explainability, distribution shift, human oversight) and limitations | `src/lebanon_energy/models/explain.py`, `WEEK3_ANALYSIS.md` |
| 2026-11-15 | Omar El Hajj | C | Why panel, Backtest page and Failure gallery; backtest table; peak drivers in the API | `src/lebanon_energy/app/main.py`, `evaluation/backtest_table.py`, `api/service.py` |
| 2026-11-15 | Omar El Hajj | B | September final test, run once; results table, first-week analysis, worst days and final recommendation | `results/final_test_azm.json`, `FINAL_RESULTS.md` |
| 2026-11-15 | Omar El Hajj | All | Draft poster panels, 5-minute presentation outline and prepared Q&A answers | `docs/POSTER.md`, `docs/PRESENTATION.md` |
| 2026-11-15 | Omar El Hajj | C | Fresh-clone test on the same laptop (clone, install from lock files, tests, full pipeline, results compared); README table mapping each results table to its command | `README.md` |
| 2026-11-15 | Omar El Hajj | C | Served model bundle; API returns upper estimate, generator recommendation, fallbacks and input status; minimum-run rule; Streamlit Tomorrow view and Trust banner; second Dockerfile and two-service compose file; README quick start | `src/lebanon_energy/models/serving.py`, `api/service.py`, `app/main.py`, `generators/policy.py`, `Dockerfile.app`, `docker-compose.yml` |
| 2026-11-16 | Omar El Hajj | B | Scored the model with the chapter 6 metrics (regression metrics by split, fold consistency, confusion matrix of the generator choice, McNemar and Z-tests); tuned regularization, features, ensemble and sizing rule on pre-September folds; post-hoc September check | `src/lebanon_energy/evaluation/course_metrics.py`, `models/tuning.py`, `MODEL_TUNING.md` |
| 2026-11-16 | Omar El Hajj | B | One-shot clean test of the tuning procedure on Household 3's July 2025, rehearsed on June first | `src/lebanon_energy/evaluation/transfer_test.py`, `results/final_test_household_3.json`, `MODEL_TUNING.md` |
| 2026-11-16 | Omar El Hajj | C | New site view: CSV upload, generator entry, on-the-fly forecast for an unseen site (`POST /sites/forecast`); page redesign and colour pass | `src/lebanon_energy/models/site_forecast.py`, `api/service.py`, `app/main.py`, `docs/example_site_history.csv` |
| 2026-11-16 | Omar El Hajj | C | Built and ran both Docker images with `docker compose up --build`; checked the API and the three page views from the containers | `Dockerfile`, `Dockerfile.app`, `docker-compose.yml` |
| 2026-11-30 | Omar El Hajj | C | Repository made navigable for reviewers: README rewritten around the reviewer guide (356 to 188 lines), seven superseded week 1 documents moved to `archive/` with a guide, stale statements fixed, a note on why some figures differ between documents | `README.md`, `archive/` |
| 2026-11-30 | Omar El Hajj | B | Fair-baseline check (baseline given the same holidays and safety margin); missing-meter-data test on September with where the system stays useful; fresh-clone run with no private data and an expected-result task for reviewers | `src/lebanon_energy/evaluation/fairness.py`, `evaluation/missing_inputs.py`, `WEEK2_RESULTS.md`, `REVIEWER_GUIDE.md` |
| 2026-11-30 | Omar El Hajj | All | Rubric gaps: acceptance condition checked against the operator's own choices (September operator choices read from the records), one real day traced through the current workflow, reviewer guide with expected results, `--verify-recorded` rerun of the September test (all 197 scores matched) | `ACCEPTANCE.md`, `REVIEWER_GUIDE.md`, `src/lebanon_energy/evaluation/acceptance.py`, `evaluation/final_test.py` |
| 2026-11-30 | Omar El Hajj | B | Pooling experiment: one model on Azm, Household 3 and Souraya against per-site models, with per-site scaling and strict cross-site timing | `src/lebanon_energy/models/pooled.py`, `scripts/pooled_sites.py`, `NEW_SITES.md` |
| 2026-11-30 | Omar El Hajj | A, B | Third site: Victron log converter (time-weighted hourly data), Souraya evaluation with development/test split, tuning transfer, comparison with the Victron forecast; assessment of the Starco and AUB-Mayfair files | `src/lebanon_energy/data/victron.py`, `evaluation/new_site.py`, `config/new_sites.json`, `NEW_SITES.md` |
| 2026-12-02 | Sami Marouni | B | Supplied six residential, industrial and municipality source archives; confirmed that these six sources should be treated as one community for this side experiment; set the scope as separate from the main building-level project and reviewed the findings for repository integration. | `community_forecasting/` |
| 2026-12-02 | Houssein Karnib | B | Outside-data trials: German OPSD homes and industry and NASA POWER weather against Azm-only training; run and written up on 3 December | `outside_data/` |
| 2026-12-03 | Omar El Hajj | B | Applied the project's building-level forecaster unchanged to the community aggregates: same accuracy, May coverage 84.3% against 52.4% for a fixed April margin, at a band about three times wider | `community_forecasting/scripts/run_project_forecaster.py`, `community_forecasting/results/project_forecaster_may2025.json`, `community_forecasting/COMMUNITY_FORECASTING_EXPERIMENT.md` section 5.4 |
| 2026-12-03 | Omar El Hajj | B, C | Combined global model: Ridge, XGBoost and a neural network each trained once on 18 sources (Azm, Household 3, Souraya, five community meters, Sami's simulated community data, nine German sites; 174,498 rows), each source scaled by its mean load and weighted equally; XGBoost (lowest validation error) served for Azm and every upload. Written with Claude | `src/lebanon_energy/data/combined.py`, `models/combined_training.py`, `models/global_model.py`, `models/serving.py`, `api/service.py`, `results/combined_model.json`, `COMBINED_MODEL.md` |
| 2026-12-03 | Omar El Hajj | B | Neural-network evaluation following course chapter 7: training against validation loss per epoch, five network sizes with early stopping, five seeds. It exposed three data faults (simulated rows built on the wrong scale, one impossible German meter hour, training data that changed between runs), which were fixed before the model was retrained and every number re-reported. Written with Claude | `src/lebanon_energy/evaluation/neural_network.py`, `scripts/evaluate_neural_network.py`, `results/neural_network_evaluation.json`, `tests/test_neural_network_evaluation.py`, `tests/test_combined_data.py`, `COMBINED_MODEL.md` |
| 2026-12-03 | Omar El Hajj | C | Presentation materials, reviewer guide and README brought in line with the combined model: new slide 8 comparing it with each building's own Ridge, speaker notes, defence answers, expected results and the `verify_review.py` tolerance. Written with Claude | `docs/presentations/Lebanon-Energy.pptx`, `docs/PRESENTATION.md`, `docs/POSTER.md`, `docs/DEFENSE_PREP.md`, `REVIEWER_GUIDE.md`, `README.md`, `scripts/verify_review.py` |
