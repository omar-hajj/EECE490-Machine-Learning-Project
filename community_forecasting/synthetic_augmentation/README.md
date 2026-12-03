# Synthetic-data augmentation experiment

This is a **separate research experiment** that asks whether adding synthetic training examples derived from the six existing community datasets improves one-day-ahead community load forecasting.

It does not modify the original building-level model, generator recommendations, Streamlit application, or the earlier community-forecasting experiment.

## Finding at a glance

The April validation period selected a mild augmentation setting that added synthetic examples equal to 50% of the real training-row count. Its April WAPE was **33.51%**, only **0.07 percentage points** better than training on real data only (**33.58%**). On the May historical holdout, however, the selected synthetic model reached **37.44% WAPE**, compared with **37.10%** for real-only training and **44.61%** for the same-hour-last-week baseline. May upper-estimate coverage was **51.6%** with augmentation and **52.4%** without it.

The result does **not** show a reliable benefit from synthetic augmentation. Keep the real-only model as the reference; do not add synthetic-data augmentation to operational forecasting based on this experiment.

See [`SYNTHETIC_AUGMENTATION_EXPERIMENT.md`](SYNTHETIC_AUGMENTATION_EXPERIMENT.md) for methodology, full results, caveats, and interpretation.

## What was simulated

The experiment uses a 14-day moving-block bootstrap. For each forecast date, it samples fully observed 14-day blocks from data available before that date. It applies one daily level multiplier per day, sampled from that weekday's historical distribution of daily mean load relative to the weekday median. The first seven days supply lag context; the next seven days become synthetic training rows. All multipliers are derived from pre-forecast history only.

Five settings were compared on April validation: real-only training, then 0.5x or 1.0x synthetic-to-real row ratios with mild or full empirical perturbation. Ridge alpha was held fixed at 300, matching the earlier community experiment. The setting with the lowest April WAPE was selected before the May comparison.

Synthetic observations are transformed resamples of existing history. They are **not new independent measurements** and cannot create evidence for regimes absent from the original data.

## Reproduce

Keep the six original source ZIPs private, outside GitHub. The ZIP files should be in one folder, for example `data/community_private/`, with filenames beginning with the consumer names used in the earlier community experiment.

From the repository root, install the dependencies already used by the community experiment:

```bash
python -m pip install -r community_forecasting/requirements-community.txt
```

Run:

```bash
python community_forecasting/synthetic_augmentation/scripts/run_synthetic_augmentation.py \
  --data-dir data/community_private \
  --output-dir community_forecasting/synthetic_augmentation/results
```

Run the unit tests:

```bash
python -m unittest discover -s community_forecasting/synthetic_augmentation/tests -v
```

The script imports the existing loader and preprocessing rules from `community_forecasting/scripts/run_community_forecasting.py`; keep that earlier community experiment folder alongside this one.

## Files

- `SYNTHETIC_AUGMENTATION_EXPERIMENT.md` — detailed experiment report.
- `scripts/run_synthetic_augmentation.py` — reproducible experiment.
- `tests/test_synthetic_augmentation.py` — tests for no-future-data factors, block cutoffs, and deterministic synthetic generation.
- `results/april_validation_candidates.csv` — all candidate settings scored on April.
- `results/april_augmentation_diagnostics.csv` — number of synthetic rows and sampled multiplier ranges during April.
- `results/evaluation_summary.csv` — real-only versus selected augmentation on validation and historical holdout.
- `results/synthetic_generation_diagnostics.csv` — aggregate generation diagnostics for the May forecast period.
- `results/synthetic_augmentation_summary.json` — machine-readable summary and methodology.
- `plots/` — comparison charts.

No raw workbook readings or timestamp-level forecasts are exported. Do not upload the original source ZIPs or raw Excel workbooks without permission.

## Scope and limitations

The same six-source, user-defined community grouping and cleaning rules from the earlier community experiment are reused. The source files do not independently verify that these consumers share one physical feeder. The target remains hourly mean **gross load power in watts**, not energy consumption or net load. Previously identified measurement-quality concerns remain relevant, including suspicious industrial scale/correlation patterns and Municipality level changes. May has already been inspected in the wider project, so it is a historical internal holdout, not a fresh blind test.
