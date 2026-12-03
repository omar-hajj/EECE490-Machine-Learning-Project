"""Apply the main project's building-level forecaster, unchanged, to the community aggregates.

Uses `lebanon_energy.models.site_forecast.forecast_site` (holiday-aware Ridge on
hour of the week, yesterday and last week, refitted daily, with an upper
estimate = forecast + 90th percentile of its own errors at that clock hour over
the last 28 days). Each May 2025 day is forecast at midnight from earlier hours
only, on the same hourly series and the same 744 hours as
`run_community_forecasting.py`, so the scores are directly comparable with the
fixed April margin reported there.

Run from the repository root (about 10 minutes):
    python community_forecasting/scripts/run_project_forecaster.py \
        --data-dir <folder with the six source ZIPs> \
        --output community_forecasting/results/project_forecaster_may2025.json
"""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'src'))
sys.path.insert(0, str(HERE))
import run_community_forecasting as community  # noqa: E402
from lebanon_energy.data.calendar_days import load_public_holidays  # noqa: E402
from lebanon_energy.models.site_forecast import forecast_site  # noqa: E402

GROUPS = {
    'all_six_sources': list(community.SITES),
    'three_source_without_municipality': ['Household1', 'Household3', 'Industrial 1'],
}


def score(series, holidays):
    actual, point, upper, baseline = [], [], [], []
    for day in range(1, 32):
        issue = datetime(2025, 5, day)
        try:
            result = forecast_site(series, issue, holidays)
        except ValueError:
            continue
        for row in result['hourly']:
            stamp = datetime.fromisoformat(row['timestamp_local'])
            earlier = stamp - timedelta(hours=168)
            if stamp in series and earlier in series and row['net_kw'] is not None and row['net_upper_kw'] is not None:
                actual.append(series[stamp])
                point.append(row['net_kw'])
                upper.append(row['net_upper_kw'])
                baseline.append(series[earlier])
    a, p, u, b = (np.asarray(v, dtype=float) for v in (actual, point, upper, baseline))
    return {'hours': int(len(a)),
            'ridge_wape_pct': float(np.abs(p - a).sum() / a.sum() * 100),
            'baseline_wape_pct': float(np.abs(b - a).sum() / a.sum() * 100),
            'upper_coverage_pct': float(np.mean(a <= u) * 100),
            'mean_margin_w': float(np.mean(u - p)),
            'mean_load_w': float(np.mean(a))}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=HERE.parent / 'results' / 'project_forecaster_may2025.json')
    args = parser.parse_args()
    records, _, hashes = community.load_all_sources(args.data_dir)
    hourly = community.hourly_series(records)
    restricted = {site: community.restrict(hourly[site]) for site in community.SITES}
    holidays = set(load_public_holidays())
    report = {'method': 'lebanon_energy.models.site_forecast.forecast_site, default settings (quantile 0.9, 28-day window)',
              'target': 'hourly gross load (W), same as run_community_forecasting.py',
              'scored_period': ['2025-05-01', '2025-06-01'], 'input_sha256': hashes, 'groups': {}}
    for name, sites in GROUPS.items():
        report['groups'][name] = {'sources': sites,
                                  **score(community.aggregate_series([restricted[s] for s in sites]), holidays)}
        print(name, report['groups'][name], flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Written to', args.output)


if __name__ == '__main__':
    main()
