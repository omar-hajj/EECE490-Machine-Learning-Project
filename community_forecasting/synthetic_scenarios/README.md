# Synthetic demand scenarios — Method 2

This is a separate, exploratory **stress-test experiment** for the six-source community forecast. It asks how the existing real-data-only forecaster and its fixed upper estimate behave under hypothetical increases in demand.

It is intentionally different from [`../synthetic_augmentation/`](../synthetic_augmentation/): Method 1 adds transformed historical examples to model training; Method 2 does **not** train on synthetic data. It creates counterfactual target profiles while keeping real forecasts fixed.

## Result at a glance

The real May 2025 reference had 37.10% WAPE and 52.4% upper-estimate coverage. Under the upper-tail full-day elevated-demand scenario, the simulated May mean hourly gross load was 26.12% higher, WAPE rose to 42.18%, and coverage fell to 39.1%. All ten scenario configurations increased error relative to the unmodified May reference.

This is expected sensitivity behaviour, not evidence that the scenarios are likely or that the model can predict an unannounced load shock. The results are for research discussion only and do not change the operational model.

See [`SYNTHETIC_SCENARIO_STRESS_TEST.md`](SYNTHETIC_SCENARIO_STRESS_TEST.md) for the complete method, results, graphs, and limitations.

## Reproduce

Keep the six source ZIP archives private, outside the repository. From the repository root:

```bash
python -m pip install -r community_forecasting/requirements-community.txt
python community_forecasting/synthetic_scenarios/scripts/run_synthetic_scenarios.py \
  --data-dir data/community_private \
  --output-dir community_forecasting/synthetic_scenarios/results
```

Run the tests:

```bash
python -m unittest discover -s community_forecasting/synthetic_scenarios/tests -v
```

## Files

- `SYNTHETIC_SCENARIO_STRESS_TEST.md` — full methodology, results, interpretation, and limitations.
- `scripts/run_synthetic_scenarios.py` — reproducible scenario generation and evaluation.
- `tests/test_synthetic_scenarios.py` — checks the historical cutoff, selected-hour changes, and scenario intensity ordering.
- `results/scenario_metrics.csv` — aggregate real-reference and scenario metrics.
- `results/scenario_intensity_diagnostics.csv` — calibration multiplier and history-size summaries.
- `results/scenario_stress_summary.json` — machine-readable summary and input archive hashes.
- `results/verification.txt` — execution summary.
- `plots/` — WAPE, upper-estimate coverage, and scenario load-increase charts.

Raw meter workbooks and timestamp-level synthetic profiles are not included. Do not upload the private input archives without permission.
