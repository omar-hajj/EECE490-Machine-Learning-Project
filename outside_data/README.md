# Outside-data experiments

This folder recreates the external-data trials previously removed from the
project. It does not replace or update the dashboard models.

**Status:** run on 3 December 2026 (about 90 seconds). The two downloads are
not in the repository (see `.gitignore`); their SHA-256 hashes and every score,
including the June selection search, are in `results/results.json`. These are
exploratory results: they do not change the served model or any reported result.

## Results (July 2026, 734 hours; MAE in kW, nMAE in brackets)

Settings were chosen on June, then each model was refitted and scored on July.

| Forecast | Training data | Ridge | XGBoost |
| --- | --- | ---: | ---: |
| Net load | Azm only | 10.15 (12.2%) | **8.98 (10.8%)** |
| Net load | Azm + German home 4 | 11.15 (13.4%) | 8.59 (10.3%) |
| Net load | Azm + all German homes with solar | 11.12 (13.3%) | 10.60 (12.7%) |
| Net load | Azm only, with Azm weather from 7 days earlier | 14.01 (16.8%) | 13.75 (16.5%) |
| Solar | Azm only | 9.97 (27.4%) | 10.57 (29.0%) |
| Solar | Azm + all German homes | 9.58 (26.3%) | 10.57 (29.1%) |
| Solar | Azm + German industry | 9.43 (25.9%) | 10.30 (28.3%) |
| Solar | Azm + industrial site 2 at 25% weight (chosen on June) | **9.37 (25.8%)** | |
| Solar | Azm only, with Azm weather from 7 days earlier | 14.19 (39.0%) | 28.51 (78.3%) |
| Load | Azm only | 15.54 (13.0%) | 15.74 (13.2%) |
| Load | Azm only, with Azm weather from 7 days earlier | 21.67 (18.1%) | 33.10 (27.7%) |

**What it shows.**
- **German homes do not help net load.** With Ridge they make it worse (11.1
  against 10.2 kW). One home helps XGBoost slightly (8.6 against 9.0 kW), but
  all homes together make it worse (10.6). The loads are too different: a
  German household against a Lebanese campus.
- **Outside solar data helps a little.** The setting chosen on June (industrial
  site 2 at a quarter of the weight) cut Azm's solar error from 9.97 to 9.37 kW,
  about 6%. Sunshine follows the same daily shape everywhere, so this transfer
  is plausible. It is one month and was not tested on fresh data, so it is
  not adopted.
- **Week-old weather hurts everything,** badly for XGBoost (solar 28.5 against
  10.6 kW). Weather from a week ago says little about today's sun or load.
  Day-ahead forecast weather, tested earlier, did not help either
  (`WEEK2_RESULTS.md`).
- XGBoost beat Ridge on Azm's net load in July (9.0 against 10.2 kW). This is
  one month; across May to August and in September Ridge was better or level
  (`WEEK2_RESULTS.md`, `FINAL_RESULTS.md`), and the served model is unchanged.

**Conclusion:** borrowing other buildings' data does not improve Azm's net-load
forecast, which agrees with the pooling experiment in `NEW_SITES.md`: each
building is best forecast from its own history. The small solar gain is noted
as a possible later improvement.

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

Results are saved in `outputs/results.json` (the recorded run is copied to
`results/results.json`, which is committed), with all selection scores and
source hashes; `outputs/predictions.csv` contains the forecasts. The final
console message confirms that saved average errors were independently
recomputed. Settings are not selected by the lowest July score.

This reconstructs the experiments with the corrected OPSD timing; it does not
promise to reproduce the earlier erroneous timing results.
