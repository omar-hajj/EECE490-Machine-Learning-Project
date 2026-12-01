# Household 3 history-length experiment (December 1, 2026)

## Question

How does the amount of recent meter history supplied to the existing new-site
forecaster affect point accuracy and the availability/coverage of its upper
estimate?

## Method

- Source: the supplied `Household3 Data.zip` (10 monthly workbooks, August 2024
  through June 2025). The July 2025 workbook is deliberately skipped by the
  experiment script; the previously recorded July final-test result is not
  rescored or changed.
- Preparation: the project's existing timestamp parser, frozen-reading mask,
  and complete-hour averaging rule. The known 18-reading meter freeze from
  April 4–5, 2025 is masked; 10 affected hourly buckets are excluded.
- Target: Household 3 **load** (`Load power (w)`, converted to kW), matching the
  existing Household 3 transfer evaluation. This experiment does not claim to
  measure net load.
- Evaluation: daily midnight forecasts for May 1–June 30, 2025 (61 complete
  days, 1,464 target hours), each using only the preceding 14, 21, 28, or 35
  calendar days of readings.
- Model and settings: the existing `forecast_site` implementation, Ridge
  (`alpha=1`), holiday-aware features, 90th-percentile upper estimate, and
  28-day recent-error window. The model and same-hour-last-week baseline are
  compared on identical timestamps where both predictions are available; all
  1,464 point-forecast hours were matched in this dataset. The metric helper
  explicitly excludes unmatched hours from both sides of that comparison.
- July 2025 is not read by this experiment. May–June 2025 had already been used
  in the project's development/validation work, so this is a retrospective
  diagnostic, not a new independent test.

## Results

| Recent history | Point MAE (kW) | nMAE | Same-hour-last-week MAE (kW) | Upper estimate available | Upper coverage when available | Fallback hours |
|---:|---:|---:|---:|---:|---:|---:|
| 14 days | 0.270 | 56.7% | 0.262 | 52.5% | 90.9% | 264 |
| 21 days | 0.266 | 55.8% | 0.262 | 100.0% | 85.4% | 0 |
| 28 days | 0.245 | 51.5% | 0.262 | 100.0% | 89.5% | 0 |
| 35 days | **0.238** | **50.0%** | 0.262 | 100.0% | 87.4% | 0 |

All four settings produced point predictions for 1,464 hours. The 14-day run
produced an upper estimate for only 768 of those hours; its 90.9% coverage is
conditional on those available hours and must not be read as 90.9% coverage of
the full period. The other three settings produced upper estimates for all
1,464 hours.

On the 1,464 common point-forecast hours, 28 and 35 days improved on the
same-hour-last-week baseline by 6.6% and 9.2%, respectively. The 14- and
21-day settings were 2.9% and 1.3% worse than that baseline.

## Interpretation and recommendation

Longer recent history improved point accuracy in this sample, with 35 days
having the lowest MAE. However, point accuracy and safety-margin coverage are
not the same thing: none of the fully available upper estimates reached the
90% target in this period (21 days: 85.4%; 28 days: 89.5%; 35 days: 87.4%).

The result supports treating 14 days as a technical minimum rather than as
evidence that a reliable upper estimate will always be available. It also
supports keeping 35 days as the preferred/full-confidence history setting
for now. It does **not** establish a 90% safety guarantee or justify changing
the operating threshold. When the upper estimate is unavailable or coverage
is below the target, the system should preserve its warning/handoff behavior
rather than present the generator advice as approved.

## Limitations

- This is one building and a two-month retrospective diagnostic on data that
  was already used in development/validation; it is not independent test
  evidence.
- Household 3 is scored as load, matching the existing transfer experiment;
  it is not an evaluation of net load or generator selection.
- Empirical hourly coverage is descriptive and does not guarantee future
  coverage. Adjacent hourly errors may be dependent.
- Generator recommendations are not assessed here.

## Reproduction

From the repository root, with the modeling dependencies installed:

```powershell
python scripts/compare_history_lengths.py --household3-zip "<path to Household3 Data.zip>"
```

The command writes hourly predictions and a JSON report under
`outputs/history_length/`, writes this score-only record to
`results/history_length_household3.json`, and appends its metrics to
`results/run_log.csv`. The source ZIP is hashed before and after the run.
