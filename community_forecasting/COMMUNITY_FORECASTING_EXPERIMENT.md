# Mixed-consumer / community-level load forecasting experiment

**Status:** completed initial side experiment  
**Data window:** January–May 2025  
**Target:** hourly gross load power (W)  
**Scope:** standalone experiment; existing building-level project unchanged

## 1. Research question

The experiment investigates whether several residential, industrial, and municipality meter series can be treated as one user-defined group, combined into an hourly load series, and forecast one day ahead. It compares:

1. a Ridge model trained directly on the combined load;
2. a bottom-up approach that forecasts each source independently and sums the predictions;
3. a category-level approach that forecasts residential, industrial, and municipality totals separately and sums those predictions; and
4. a same-hour-last-week baseline.

Following the user's definition, the six supplied Lebanese consumer datasets are treated as one community for this experiment. The workbooks do not contain feeder, topology, or site-membership identifiers, so the grouping is based on the user's confirmation. It does **not** independently establish that the meters share a physical feeder or electricity-supply connection. The aggregate is therefore a user-defined Lebanon-wide mixed-consumer aggregate, not a measured load for a verified electrical network.

## 2. Data inventory and compatibility checks

The six uploaded archives contain **51 monthly workbooks and 74,292 half-hour observations** in total:

| Category | Sources | Months available |
|---|---|---|
| Residential | Household 1, Household 3 | Aug–Sep 2024 and Dec 2024–Jul 2025 |
| Industrial | Industrial 1, Industrial 2, Industrial 3 | Jan–Jul 2025 |
| Municipality | Municipality | Aug–Sep 2024 and Dec 2024–Jul 2025 |

All workbooks use the same five columns: time, load power (W), grid power (W), PV power (W), and battery power (W). The model target is the `Load power (W)` column only. Grid, PV, and battery channels are not added to load, and no solar subtraction is performed. This experiment forecasts **gross load power**, not net load, energy (kWh), or generator demand. The common period across all six sources is January–July 2025. The initial experiment uses January–May 2025 so May can serve as the held-out month within this side experiment.

### Data-quality findings

| Check | Finding | Treatment |
|---|---|---|
| Sampling interval | All sources use 30-minute readings | Convert each hour to the mean of its `:00` and `:30` readings; incomplete hours are omitted |
| Blank measurement cells | No blank load/grid/PV/battery cells were found in the source workbooks | No blanket imputation |
| Duplicate timestamps | No duplicate timestamps found in the source workbooks | None required |
| March 30, 2025 clock change | Five sources jump from March 29 23:30 to March 30 01:00; the Municipality source jumps from March 30 05:30 to 07:00 | Exclude March 30 for every source rather than guess at clock alignment |
| Household 3 meter freeze | 18 half-hour readings from April 4 19:30 through April 5 04:00 repeat all four channels exactly | Mask this known interval; 10 hourly bins become incomplete and are excluded |
| Industrial 2 and 3 | Jan–May matched-period medians are about 0.028 W and 3.05 W; 76.9% and 78.2% of their readings are below 10 W. They are highly correlated with one another (r = 0.975) and with Industrial 1 (r = 0.860 and 0.831) | Include them in the literal six-source aggregate because the user grouped all sources, but flag possible scale, submeter, or overlap issues. Also run a screened sensitivity excluding both |
| Municipality levels | Monthly average load changes substantially, including about 254 W in April to 688 W in May | Retain in the main six-source experiment but flag the shift as unexplained |

The differing March 30 clock transition is not a missing-cell problem. It is a timestamp-alignment problem. Excluding that whole date avoids silently adding measurements with potentially different local-clock meanings.

### Aggregate definitions

The **primary six-source aggregate** sums Household 1, Household 3, Industrial 1, Industrial 2, Industrial 3, and Municipality. This follows the user's requested grouping, but its interpretation is limited by the Industrial 2/3 quality flags and the Municipality level shift.

Two screened sensitivities are also reported:

- **Four-source sensitivity:** Household 1 + Household 3 + Industrial 1 + Municipality. This excludes Industrial 2 and 3 because their measurement scale and independence are not established.
- **Three-source sensitivity:** Household 1 + Household 3 + Industrial 1. This also excludes Municipality to show how much the municipality series affects the combined result.

These sensitivities are diagnostic alternatives, not claims that the omitted meters do not belong to the user-defined group.

## 3. Hourly aggregation and cleaning

Each source is recorded at 30-minute intervals. For each clock hour, the hourly load is the arithmetic mean of the two half-hour readings at `HH:00` and `HH:30`. An hour is retained only if both readings exist. No missing reading is interpolated.

The entire date 2025-03-30 is omitted from every source because the source clocks change at different times that day. Household 3's known frozen interval is also masked before hourly aggregation. The source workbooks are read-only; no original file is changed.

## 4. Forecasting protocol

### Target and horizon

The target is the next calendar day's 24 hourly gross-load values. This is a rolling one-day-ahead backtest: each daily forecast uses only information available before that target day, and the model is refitted at each forecast issue date.

### Models

**Baseline:** same hour of the previous week (`t − 168 hours`).

**Ridge regression:** 168 hour-of-week indicator features plus two load-history features: the same hour on the previous day (`t − 24 hours`) and the same hour one week earlier (`t − 168 hours`). The same feature set is used for aggregate, category, and individual-source models.

The Ridge regularization parameter was selected separately for each aggregate definition from `[0.1, 1, 10, 100, 300, 1000]`, using April rolling-origin validation only. The selected values were:

- **Six-source primary aggregate:** alpha = **300**.
- **Four-source sensitivity:** alpha = **100**.
- **Three-source sensitivity without Municipality:** alpha = **100**.

May was not used to select these values.

### Periods

- **Initial history / training:** January 1–March 31, 2025.
- **Validation and alpha selection:** April 1–30, 2025. Complete forecast days only; 25 days / 600 forecast hours remained after clock, frozen-reading, and lag rules.
- **Held-out month for this side experiment:** May 1–31, 2025; 31 days / 744 hourly forecasts.

May is held out within this side experiment, but it is not a newly collected independent cohort. These source data have also been examined elsewhere in the wider project, so the May scores should be described as retrospective side-experiment evidence rather than a completely untouched external test.

### Metrics

WAPE is the sum of absolute errors divided by the sum of actual load. Because actual load is nonnegative, it is equivalent here to MAE divided by mean actual load. Lower is better. Bias is mean prediction minus actual load; negative bias means average underprediction.

For a simple safety check, an additive margin was calibrated as the nonnegative 90th percentile of April's actual-minus-Ridge residuals and then held fixed for May. Coverage is the percentage of May hours where actual load is no greater than the Ridge forecast plus that margin. This is an empirical check, not a guarantee.

## 5. Results

### 5.1 May 2025: primary six-source aggregate and alternatives

![May 2025 forecast error comparison](plots/forecast_accuracy.png)

| Forecast target / strategy | Ridge WAPE | Weekly baseline WAPE | Ridge MAE | Ridge mean bias | Ridge upper coverage |
|---|---:|---:|---:|---:|---:|
| **Six-source aggregate — direct Ridge (primary)** | **37.10%** | 44.61% | 0.615 kW | −0.264 kW | 52.4% |
| Six-source aggregate — sum of six source forecasts | 37.27% | 44.61% | 0.617 kW | −0.255 kW | 53.6% |
| Six-source aggregate — category forecasts summed | 37.13% | 44.61% | 0.615 kW | −0.238 kW | 54.8% |
| Four-source screened sensitivity — direct Ridge | 37.50% | 44.90% | 0.598 kW | −0.242 kW | 53.6% |
| Four-source screened sensitivity — sum of four source forecasts | 37.72% | 44.90% | 0.602 kW | −0.242 kW | 53.2% |
| Four-source screened sensitivity — category forecasts summed | 37.61% | 44.90% | 0.600 kW | −0.232 kW | 53.4% |
| Three-source sensitivity — without Municipality | **19.31%** | 23.92% | 0.175 kW | +0.013 kW | 82.0% |

Each row uses 744 May forecast hours. For the six-source definition, the direct Ridge model reduced WAPE by about **16.8% relative to the weekly baseline**, but upper-estimate coverage was only **52.4%**. Direct, bottom-up, and category-level forecasting were very similar: their WAPE scores differed by less than 0.2 percentage points. In this experiment, how the combined load was forecast mattered much less than the quality and composition of the input series.

The four-source screened sensitivity is also close to the primary six-source result. This suggests that including Industrial 2 and 3 did not materially change aggregate accuracy in this particular test, but it does not establish that those two meters are independent consumers or that their scale is correct.

Removing Municipality improves the three-source sensitivity substantially (19.31% WAPE) and increases coverage to 82.0%, but it still misses the 90% target. This is a diagnostic result, not proof that Municipality should be excluded from a real community forecast.

### 5.2 Individual category results

The category-level monthly mean-load plot below shows the different trajectories in the residential, industrial, and municipality series. The municipality series rises sharply in May, which is one reason the mixed aggregate's May error and safety coverage deteriorate.

![Monthly mean load by consumer category](plots/category_monthly_mean.png)

| Consumer/category | Ridge WAPE | Weekly baseline WAPE | Ridge upper coverage |
|---|---:|---:|---:|
| Residential total (Household 1 + Household 3) | 25.67% | 31.92% | 80.9% |
| Industrial total (Industrial 1 + 2 + 3) | 31.31% | 34.33% | 88.4% |
| Municipality | 81.91% | 89.95% | 57.5% |

Industrial 1 alone was more predictable in May (16.17% Ridge WAPE versus 16.24% baseline, with 88.4% upper coverage). Industrial 2 and 3 have suspiciously small typical readings and high correlations with the other industrial traces, so the summed industrial-category result needs source-provider confirmation before it is treated as a true independent-customer total.

At the individual-site level, Household 1 is a notable exception: the same-hour-last-week baseline (7.91% WAPE) outperformed Ridge (11.91% WAPE) in May. Household 3 benefited more from Ridge. Results should not be generalized from the aggregate alone.

### 5.3 Why safety coverage fell

![May 2025 upper-estimate coverage](plots/upper_estimate_coverage.png)

For the six-source primary aggregate, April validation achieved 90.0% coverage using an additive margin of about **0.322 kW**. Applied unchanged to May, coverage fell to **52.4%**.

The six-source mean load changed from approximately **1.125 kW in April to 1.656 kW in May**, a rise of about **47%**. The largest component of this increase is the Municipality series: its mean rose from **0.254 kW to 0.688 kW**. Household 3 also rose (0.259 to 0.350 kW), while Household 1 was almost unchanged (0.297 to 0.296 kW) and Industrial 1 rose modestly (0.252 to 0.260 kW). The reason for the Municipality shift is not confirmed. It may reflect real activity, a meter/configuration change, or another data issue. We therefore do not interpret it as a known change in community demand.

The screened four-source sensitivity also experienced a major shift: its mean increased from about 1.062 kW in April to 1.595 kW in May, and its April-calibrated upper estimate covered only 53.6% of May hours. The Municipality series is therefore a major issue even after the suspect industrial traces are removed.

The result is clear: an April-calibrated safety margin did not transfer robustly into May. The combined forecast is **not suitable for operational safety decisions** in its current form.

### 5.4 The main project's forecaster on the same community

The models above are a reimplementation for this experiment, with a safety
margin fixed from April. The main project's building-level forecaster
(`lebanon_energy.models.site_forecast.forecast_site`, the method behind the
app's **Add a site** view) was then applied **unchanged** to the same hourly
aggregates and scored on the same 744 May hours. It differs in two ways:
Lebanese public holidays are handled, and the upper estimate is recomputed
every day from the forecast's own errors at each clock hour over the last 28
days, instead of being fixed once from April.

| Aggregate | Method | Ridge WAPE | Weekly baseline WAPE | Upper coverage (target 90%) | Mean margin above the forecast |
|---|---|---:|---:|---:|---:|
| Six sources | This experiment (margin fixed from April) | 37.10% | 44.61% | 52.4% | 322 W |
| Six sources | **Main project's forecaster** | **36.79%** | 44.61% | **84.3%** | 996 W |
| Three sources, no Municipality | This experiment | 19.31% | 23.92% | 82.0% | 119 W |
| Three sources, no Municipality | **Main project's forecaster** | **19.28%** | 23.92% | **87.8%** | 282 W |

The identical baseline scores confirm that both methods score the same hours.

- **Accuracy is the same.** The point forecasts differ by less than 0.4 points
  of WAPE; the forecasting model is not what separates the two.
- **The rolling margin recovers most of the lost coverage** (52.4% to 84.3%),
  because it widens as the May errors arrive, where a margin fixed from April
  cannot react to the 47% rise in load.
- **It is not free.** The six-source margin averages 996 W, three times the
  fixed 322 W and about 60% of May's mean load (1,656 W). Most of the extra
  coverage is bought with a much wider band.
- **It still misses 90%,** as at Azm in September (88.7%): a sudden level shift
  hurts the first days before the margin catches up.

Script: `scripts/run_project_forecaster.py`; record:
`results/project_forecaster_may2025.json` (summary scores only). May had already
been examined in this experiment, so this is a retrospective comparison.

## 6. Conclusions

1. **The multi-consumer aggregation is technically feasible.** With aligned units and a common hourly grid, the six source series can be combined and forecast one day ahead.
2. **Aggregation strategy made little difference in May.** Direct aggregate, bottom-up, and category-level forecasts had nearly identical WAPE for the six-source group.
3. **Source quality and composition matter.** The Municipality level shift dominates the mixed aggregate error. Industrial 2 and 3 have scale / overlap concerns that need source-provider clarification.
4. **Point accuracy did not imply safety, and the margin method matters more than the model.** The six-source Ridge model beat the weekly baseline on WAPE, but its April-calibrated upper estimate covered only 52.4% of May hours. The main project's forecaster, applied unchanged, gave the same accuracy and 84.3% coverage, because its margin is updated daily; the price is a band about three times wider (section 5.4).
5. **This is a user-defined synthetic community aggregate, not a verified feeder forecast.** The analysis follows the user's grouping assumption, but physical locations and shared supply topology are not independently verified in the workbooks.
6. **The original project remains unchanged.** This experiment does not alter the existing building-level model, official test results, application, or generator recommendations.

## 7. Recommendation and next steps

Keep this as a documented research extension, not an operational feature. Before interpreting it as a real shared-community forecast, obtain reliable site-to-community/feeder membership, confirm the scale and independence of Industrial 2 and 3, and ask the Municipality data provider to explain the March clock transition and abrupt monthly level shifts. If those checks are resolved, rerun the same predeclared evaluation protocol on a verified set of independent consumers and a later untouched test period.

## 8. Reproduction

See [`README.md`](README.md) for the command and expected local ZIP filenames. The analysis script is [`scripts/run_community_forecasting.py`](scripts/run_community_forecasting.py); the comparison with the main project's forecaster (section 5.4) is [`scripts/run_project_forecaster.py`](scripts/run_project_forecaster.py). It writes summary-only outputs under `results/`; it does not export raw readings or timestamp-level forecasts.
