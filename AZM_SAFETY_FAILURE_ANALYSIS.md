# Azm September safety failure: cause and follow-up diagnostic

## What failed

The official September comparison remains unchanged: **15 of 617 eligible hours (2.4%)** were classified as undersized, above the proposed limit of at most 1%. **14 of the 15** were in the first seven days after term began: **14/164 hours (8.5%)**. In days 8–30, it was **1/453 hours (0.2%)**.

The main pattern was a **sudden rise in weekday morning net load at the start of term**. The forecasting model had learned mostly from quieter August days and relies on recent and same-hour-last-week patterns. At first, those historical patterns did not reflect the new timetable. The safety margin is calculated from recent forecast errors for the same clock hour over a 28-day window, with at least seven usable errors. It therefore cannot anticipate a new regime before errors from that regime have been observed. After the first-week misses enter the error history, the margin widens and contributes to oversized recommendations later in September.

Examples in the official report: 1 September reached a 282 kW hourly peak against a 137 kW forecast; 4 September reached 395 kW against 256 kW; 14 September reached 462 kW against 262 kW. Generator capacities are provisional observed maxima, not confirmed ratings, so these results are simulation outcomes rather than confirmed physical overloads.

## Follow-up diagnostic: can an early-morning reading warn us?

A follow-up diagnostic evaluated a simple signal using only pre-September data. For each day, it compares the first available 5-minute net-load reading in the 06:00 hour with the **median** 06:00 reading from earlier observations on the same weekday in the previous 28 calendar days. I checked two warning thresholds: +10 kW and +20 kW.

A day counts as a **risk day** if at least one available hourly actual net-load value from 07:00–10:00 is above the midnight upper estimate. This is an upper-estimate-breach proxy; it is **not the same as an undersized-generator hour**.

Days were included only when at least two prior same-weekday readings and at least three of the four 07:00–10:00 hourly comparisons were available. Thresholds were assessed on May–July development days and then checked on August holdout days. September was not used to choose or score the warning thresholds.

| Warning threshold | Period | Risk days detected | False alerts | Missed risk days | Precision | Recall |
|---|---|---:|---:|---:|---:|---:|
| +10 kW | May–July development | 8/9 | 11 | 1/9 | 42.1% | 88.9% |
| +10 kW | August holdout | 9/11 | 9 | 2/11 | 50.0% | 81.8% |
| +20 kW | May–July development | 6/9 | 4 | 3/9 | 60.0% | 66.7% |
| +20 kW | August holdout | 6/11 | 4 | 5/11 | 60.0% | 54.5% |

The signal shows a trade-off but is **not reliable enough to use as a safety control**. At +10 kW it catches more risk days, but flags 18 of 31 August days, and half of those alerts are false. At +20 kW it raises fewer alerts, but misses 5 of 11 August risk days. It should not change the generator schedule or be treated as a guarantee.

## Safer current response

Keep the existing operator handoff for known timetable, closure or event changes. The application already has a **Known closure, event or term change** checkbox. When selected, the API marks the known change and tells the operator to use the established procedure; generator recommendations remain simulation-only and operational use is disallowed. The existing reliability test checks this behavior even when input data are complete.

For the first week after a known timetable or operating-regime change, the operator should use the established operating procedure rather than rely on the generated sizing advice. This is only a safeguard for **known and reported** changes; it does not detect an unexpected shift by itself.

## Conclusion

This follow-up tested a plausible early-warning idea and found it too noisy or too easy to miss risk days, depending on the threshold. We therefore **did not add it to the production generator logic**. The evidence supports a clear human handoff for known schedule changes, not automatic switching or an unvalidated numerical warning.

The original September test result, model settings and acceptance threshold were not changed.

## Reproduction

After preparing the Azm hourly baseline and running the pre-September rolling-origin predictions:

```powershell
.\.venv\Scripts\python.exe scripts/analyse_azm_morning_warning.py `
  --workbook "<path to private Azm workbook.xlsx>" `
  --predictions outputs/walk_forward/predictions.csv
```

The script saves per-day diagnostic rows under `outputs/azm_morning_warning/` (local/private) and aggregate metrics in `results/azm_morning_warning_summary.json`. No raw daily meter readings are committed.

This is a retrospective, single-building analysis with May–July development and one August holdout month. It does not establish operational safety, confirmed generator ratings, fuel savings or performance at other buildings.
