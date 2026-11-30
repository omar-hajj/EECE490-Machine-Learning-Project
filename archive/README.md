# Archive: earlier work, superseded

These documents record the first week of the project. They are kept so the
history of decisions can be checked, but each has been superseded; read the
current document listed beside it instead.

| Archived document | What it was | Superseded by |
| --- | --- | --- |
| [PROJECT_PLAN.md](PROJECT_PLAN.md) | The first scope: every site, a "location-only" input mode, open questions | [../README.md](../README.md), [../REVIEWER_GUIDE.md](../REVIEWER_GUIDE.md) |
| [DATA_AUDIT.md](DATA_AUDIT.md) | First inspection of the data ZIP | [../DATA_PROVENANCE.md](../DATA_PROVENANCE.md) |
| [VILLAGE_CLOCK_INSPECTION.md](VILLAGE_CLOCK_INSPECTION.md) | Clock check of the seven village sites at the March 2025 time change | Summarised in [../DATA_PROVENANCE.md](../DATA_PROVENANCE.md) (Municipality excluded) |
| [BASELINE_RESULTS.md](BASELINE_RESULTS.md) | Baselines on one validation month for all eight sites | Rolling-origin results in [../WEEK2_RESULTS.md](../WEEK2_RESULTS.md) |
| [MODEL_RESULTS.md](MODEL_RESULTS.md) | First Ridge, XGBoost and weather runs on one validation month; daily peak error; first P90 | [../WEEK2_RESULTS.md](../WEEK2_RESULTS.md) (model choice), [../FINAL_RESULTS.md](../FINAL_RESULTS.md) (test) |
| [AZM_BACKTEST_RESULTS.md](AZM_BACKTEST_RESULTS.md) | May–July backtests, a failed July calibration of the P90, the first API demo | [../WEEK2_RESULTS.md](../WEEK2_RESULTS.md) (served method and API) |
| [LOCATION_ONLY_RESULTS.md](LOCATION_ONLY_RESULTS.md) | Trial: forecasting a site from its location alone, without its history | Not pursued: worse in all 12 comparisons; see [../NEW_SITES.md](../NEW_SITES.md) for the multi-site work |
| [WEEK1_COMMANDS.md](WEEK1_COMMANDS.md) | The README's week-1 sections: commands for the runs above, setup notes, village weather | [../README.md](../README.md) |

Two findings from this period still matter and are cited in the current
documents: the July calibration of the P90 model failed its held-out check
(why the served method uses a margin from recent errors instead), and the
location-only trial lost to history-based forecasts (why each site needs its
own history).
