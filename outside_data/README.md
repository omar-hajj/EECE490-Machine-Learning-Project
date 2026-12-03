# Outside-data experiments

This folder recreates the external-data trials previously removed from the
project. It does not replace or update the dashboard models.

**Status:** code only. The source downloads and the run's outputs are not in
the repository, so no result from these trials is reported or used anywhere
in the project's conclusions.

## Sources actually used

- OPSD Household Data, version 2020-04-15: German residential and industrial
  cumulative energy counters. The original ZIP is under `data/`.
- NASA POWER: Azm hourly temperature, radiation, humidity and wind, April to
  August 2026 in UTC. The original CSV is under `data/`.
- EIA and ENTSO-E: not downloaded or trained in the earlier work; no fabricated
  experiments for these sources are included.

## Run

From the project root, using the existing Python environment and prepared data:

```powershell
.\.venv\Scripts\python.exe outside_data/run_experiments.py
```

Requires `outputs/baselines_confirmed_azm/hourly_data.csv` and the two source
downloads in this folder's `data/`. Data and generated outputs are excluded
from Git by this folder's `.gitignore`; code/documentation can be committed.

## Comparisons

- Lebanese-only vs OPSD Residential 4 vs available German homes: net demand
  and solar, Ridge and XGBoost.
- German industrial solar alone and combined with homes.
- Industrial sites individually and together at 10%, 25%, 50%, 100% training
  weights, using Ridge. Select site, weight and alpha on June only.
- NASA history-only controls vs seven-day-old weather for demand, solar and
  net demand, Ridge and XGBoost. No actual prediction-day weather is used.

Train before June and select on June; refit before July and compare on July.
July was already examined: these are exploratory comparisons, not fresh final
tests. The historic NASA archive's publication timing remains unverified.
This run evaluates one Lebanese campus, not all Lebanon.

OPSD hourly files use the last cumulative counter within each hour. Differences
are indexed at the current hour, correcting the earlier one-hour-early trial.
Filled flags are excluded at both endpoints. The minute-boundary approximation,
different calendar/timezone conventions and different meter boundaries remain
limitations. Industrial net-demand comparisons are omitted without export data.

Results are saved in `outputs/results.json`, with all selection scores and
source hashes; `outputs/predictions.csv` contains the forecasts. The final
console message confirms that saved average errors were independently
recomputed. Settings are not selected by the lowest July score.

This reconstructs the experiments with the corrected OPSD timing; it does not
promise to reproduce the earlier erroneous timing results.
