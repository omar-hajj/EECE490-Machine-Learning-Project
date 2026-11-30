# New sites (November 30, 2026)

Three new data sources were supplied. One could be used for hourly
forecasting; two could not. Nothing in the original Azm evaluation or its
final test changes. Site details are in `config/new_sites.json`.

## What each source contains

| Source | Location (as stated by the team) | What is in it | Used? |
| --- | --- | --- | --- |
| `Building_log_..._.zip` (Souraya building) | Mtaylib, near the US Embassy in Awkar | A Victron energy-system log, June 1 to November 26, 2026: building consumption, solar, battery, generator, every 1 to 60 seconds | **Yes** |
| `Beirut-Starco/` (10 files) | Beirut Souks | One reading a month of cumulative counters for about 260 meters (electricity, water, gas, heating, cooling), January to October 2026 | No |
| `AUB-Mayfair/Trend Log` | Sidani Street, Hamra | One series, two values a day (12-hour averages), January 1 to November 20, 2026, labelled "Solar PM 16 PH1" at site "AUB-MC" | No |

- **Starco** gives one number per meter per month. A day-ahead hourly
  forecast needs hourly readings; ten monthly points per meter cannot train
  or test one.
- **AUB-Mayfair** is a solar meter, not the building's load, and is averaged
  over 12 hours. (Its header says "AUB-MC"; the team confirmed the label is not
  a concern.) Two solar values a day cannot train an hourly load forecast.

## Souraya: how the data was prepared

`scripts/prepare_victron_site.py --archive <zip>` (module
`src/lebanon_energy/data/victron.py`):

- The export is one worksheet of 177 columns and about 4.3 GB of XML. It is
  read as a stream; only the columns needed are parsed, and the header is
  checked against the expected names before any value is used.
- **Load** = AC consumption L1 + L2 + L3. **Solar** = AC-coupled PV L1 + L2 +
  L3. **Net load** = load − solar: what the battery and generator must cover.
- Readings arrive every 1 to 60 seconds, so each hourly value is a
  **time-weighted** average: a reading counts until the next one, for at most
  5 minutes. An hour is kept only when readings cover at least 95% of it.
- Result: **4,294 complete hours of 4,296**. One hour is lost to a logger
  gap; one is excluded because the clock repeated it.
- **Clock:** Lebanese local time with summer time. The log jumps from
  23:59:52 back to 23:00 on October 24 when clocks went back; that repeated
  hour is excluded rather than split.
- The source ZIP's SHA-256 is recorded and checked before and after reading
  (`outputs/new_sites/souraya_hourly.json`).

### What the building looks like

- Load: mean 8.0 kW, median 7.7 kW, peak 24.2 kW. Highest in August (10.4 kW
  average), lowest in November (5.5 kW). Daily peak at 17:00 to 18:00.
- Solar up to 27 kW. Battery state of charge between 11% and 100%.
- **Off-grid in this period:** AC input 1 was never active. The generator
  (AC input 2) ran in parts of 620 hours, the whole hour in 214, drawing
  about 31 kW on average while running (42 kW at most).

## Souraya: how it was evaluated

`scripts/evaluate_new_site.py` (module `src/lebanon_energy/evaluation/new_site.py`):

- The same method and settings as Azm, unchanged: daily rolling origin, each
  day forecast at midnight from earlier hours only.
- **Development:** June 17 to October 31 (the first 16 days are history).
  Every comparison, and the choice of tuned settings, uses only these months.
- **Test:** November 1 to 26, opened once after those choices were fixed.
- Two targets: load, and net load.

## Results: load

| Method | Development nMAE | Test (November) nMAE |
| --- | ---: | ---: |
| Same hour last week | 25.1% | 24.4% |
| Weekday average | 26.5% | 54.7% |
| Ridge, holiday-aware (Azm's served model) | 19.7% | 24.4% |
| XGBoost | 18.6% | 21.8% |
| **Tuned (Ridge, alpha 300, extra features)** | (used to select it) | **20.9%** |

| Upper estimate (target 90%) | Development | Test |
| --- | ---: | ---: |
| Ridge + recent errors (Azm's served rule) | 94.2% | 90.5% |
| XGBoost P90 | 91.4% | 96.2% |

- **The method transfers.** Ridge beats both baselines on development
  (19.7% against 25.1%) and the upper estimate holds near 90% on the unseen
  month.
- **The tuning procedure transfers.** Selected on development folds, the
  tuned model is 14% better than untuned on the test month (MAE 1.14 against
  1.33 kW, p < 0.001) and almost removes the bias (−0.14 against −0.69 kW).
  This is the third site where tuning helps on unseen data (Azm validation,
  Household 3, Souraya).
- **XGBoost does slightly better than Ridge here** (18.6% against 19.7%),
  unlike Azm. "Keep the simpler model" is an Azm finding, not a rule.
- **The weekday average collapses in autumn** (51% to 55%) because the load
  fell steadily from August to November and an average of past months lags.
- The untuned Ridge over-forecasts in November (MBE −0.69 kW): the load kept
  falling, and the model learned summer levels.

## Results: net load (load minus solar)

| Method | Development nMAE | Test nMAE |
| --- | ---: | ---: |
| Same hour last week | 45.6% | 39.8% |
| Ridge, holiday-aware | 38.0% | 44.5% |
| XGBoost | 35.2% | 32.1% |
| **Tuned (Lasso, extra features)** | (used to select it) | **33.7%** |

Net load is much harder than load: solar varies with clouds, and nothing in
the model knows tomorrow's weather. Upper-estimate coverage still holds
(93% development, 92% to 93% test). In November mean net load is only
0.65 kW, so percentages are large on small numbers.

## Against the building's own commercial forecast

The Victron system forecasts each day's total consumption. Comparing the
day's energy (sum of our 24 hourly forecasts against Victron's value logged
at midnight):

| Day's kWh | Development (75 days) | Test (15 days) |
| --- | ---: | ---: |
| **Victron's forecast** | **11.3%** | **10.7%** |
| Our Ridge (untuned) | 13.2% | 20.5% |
| Same day last week | 17.5% | 15.7% |

- **Victron's forecast beats ours on daily energy**, narrowly on development
  (p = 0.06) and clearly on the test month (p = 0.002). In November our
  untuned Ridge carried its summer bias over 24 hours.
- It is an honest benchmark result: a commercial forecaster with longer
  history and weather input does better on the day's total. Our model's
  advantage is the hourly shape and the calibrated upper estimate, which
  Victron's single daily number does not give.
- Caveats: Victron's value is updated every 2 hours; we use the one logged
  in the midnight hour (known by 01:00 at the latest). Its exact definition
  ("Total (day-ahead) forecasted consumption") is the manufacturer's and was
  not verified. Only days with a value and all 24 hours are compared.

## What this does not cover

- **No generator advice for Souraya.** It has one generator, so the decision
  is *when* to run it, which depends on the battery, not *which* unit to
  run. The generator's rating is also unknown.
- The page's **Add a site** view can show a Souraya plan:
  `outputs/new_sites/souraya_for_upload.csv` is the prepared history in the
  upload format. That plan uses the page's on-the-fly model, not the tuned
  settings above.
- These results were added after the Azm final test and do not change it.

## Reproduce

```powershell
.\.venv\Scripts\python.exe scripts/prepare_victron_site.py --archive '..\MoreData\Building_log_20260601-0000_to_20261126-2331.zip'
.\.venv\Scripts\python.exe scripts/evaluate_new_site.py
```

The preparation takes about a minute; the evaluation about 30 minutes.
