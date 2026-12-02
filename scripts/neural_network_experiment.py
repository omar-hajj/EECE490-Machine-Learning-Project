r"""Standalone Azm neural-network experiment; does not change the application.

Run from the repository root:
    .\.venv\Scripts\python.exe scripts/neural_network_experiment.py

Requires the existing prepared hourly data. Tune on June/July and compare on
August 2026. August was previously examined: this is exploratory, not a fresh
final test. September labels are excluded. Outputs are ignored by Git.

Each model family (neural network, Ridge, XGBoost) is run on two input sets so
the comparison is fair:
  cyclical_hour  the original inputs: 24/48/168-hour lags, weekday, sine and
                 cosine of the hour (a linear model cannot learn a different
                 daily shape per weekday from these);
  hour_of_week   the served model's kind of inputs: the 168 hours of the week
                 as categories, plus the same 24/48/168-hour lags.
Targets: load, PV, and net load (load minus PV), which is what the served model
forecasts. Results are written up in MODEL_TUNING.md.
"""
import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import time

import joblib
import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from xgboost import XGBRegressor

ROOT = Path(__file__).resolve().parents[1]
GRID = {
    'neural_network': [{'layers': layers, 'alpha': alpha}
                       for layers in ([16], [32], [32, 16]) for alpha in (.001, .1)],
    'ridge': [{'alpha': alpha} for alpha in (1., 10., 100., 1000.)],
    'xgboost': [{'max_depth': depth, 'n_estimators': 200, 'learning_rate': .05}
                for depth in (2, 3, 4)],
}


def feature_rows(values, inputs='cyclical_hour'):
    rows = []
    for stamp, actual in sorted(values.items()):
        previous = [stamp - timedelta(hours=h) for h in (24, 48, 168)]
        if not all(t in values for t in previous):
            continue
        available = max(t + timedelta(hours=1) for t in previous)
        assert available <= stamp.replace(hour=0)
        if inputs == 'hour_of_week':
            features = {'hour_of_week': str(stamp.weekday() * 24 + stamp.hour)}
        else:
            features = {'weekday': str(stamp.weekday()),
                        'hour_sin': math.sin(2 * math.pi * stamp.hour / 24),
                        'hour_cos': math.cos(2 * math.pi * stamp.hour / 24)}
        features.update({f'lag_{h}': values[t] for h, t in zip((24, 48, 168), previous)})
        rows.append((stamp, features, actual, available))
    return rows


def preprocessing(train, evaluation):
    vectorizer = DictVectorizer(sparse=False)
    scaler = StandardScaler()
    x = scaler.fit_transform(vectorizer.fit_transform([r[1] for r in train]))
    z = scaler.transform(vectorizer.transform([r[1] for r in evaluation]))
    return x, np.array([r[2] for r in train]), z, vectorizer, scaler


def network(parameters, seed):
    return MLPRegressor(hidden_layer_sizes=tuple(parameters['layers']), alpha=parameters['alpha'],
                        activation='relu', solver='adam', learning_rate_init=.001,
                        batch_size=64, random_state=seed, shuffle=True, early_stopping=False)


def fit_predict(train, evaluation, family, parameters, seed=42):
    details = {}
    if family == 'neural_network':
        # Explicit time-ordered stopping instead of sklearn's random validation split.
        stop_start = train[-1][0].replace(hour=0) - timedelta(days=7)
        inner = [r for r in train if r[0] < stop_start]
        stopping = [r for r in train if r[0] >= stop_start]
        if len(inner) < 64 or not stopping:
            raise ValueError('Too little earlier history for chronological stopping')
        x, y, z, _, _ = preprocessing(inner, stopping)
        mean, scale = float(np.mean(y)), max(float(np.std(y)), 1e-8)
        model = network(parameters, seed)
        best, best_epoch, patience = math.inf, 1, 0
        for epoch in range(1, 401):
            model.partial_fit(x, (y - mean) / scale)
            predicted = np.maximum(0, model.predict(z) * scale + mean)
            mae = float(np.mean(abs(predicted - np.array([r[2] for r in stopping]))))
            if mae < best - 1e-5:
                best, best_epoch, patience = mae, epoch, 0
            else:
                patience += 1
            if patience >= 30:
                break
        details = {'epochs': best_epoch, 'stopping_start': stop_start.isoformat(),
                   'stopping_last_target': stopping[-1][0].isoformat()}
    x, y, z, vectorizer, scaler = preprocessing(train, evaluation)
    mean, scale = 0., 1.
    if family == 'neural_network':
        mean, scale = float(np.mean(y)), max(float(np.std(y)), 1e-8)
        model = network(parameters, seed)
        for _ in range(best_epoch):
            model.partial_fit(x, (y - mean) / scale)
    elif family == 'ridge':
        model = Ridge(alpha=parameters['alpha'], solver='cholesky').fit(x, y)
    else:
        model = XGBRegressor(objective='reg:squarederror', tree_method='hist', n_jobs=1,
                             random_state=42, min_child_weight=5, **parameters).fit(x, y)
    raw = model.predict(z) * scale + mean
    bundle = {'model': model, 'vectorizer': vectorizer, 'scaler': scaler,
              'target_mean': mean, 'target_scale': scale, 'parameters': parameters,
              'seed': seed, 'training_last_target': train[-1][0].isoformat()}
    return np.maximum(0, raw), bundle, {**details, 'raw_negative_predictions': int(sum(raw < 0))}


def scores(actual, predicted):
    actual, predicted = np.array(actual), np.array(predicted)
    error = predicted - actual
    return {'hours': len(actual), 'mae_kw': float(np.mean(abs(error))),
            'rmse_kw': float(np.sqrt(np.mean(error ** 2))),
            'normalized_mae': float(np.mean(abs(error)) / np.mean(actual)),
            'bias_kw': float(np.mean(error))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT / 'outputs/baselines_confirmed_azm/hourly_data.csv')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'outputs/neural_network')
    args = parser.parse_args()
    if not args.data.is_file():
        parser.error('Prepared hourly data missing; run scripts/run_baselines.py first.')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    values = {'load': {}, 'pv': {}}
    input_sets = ('cyclical_hour', 'hour_of_week')
    with args.data.open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            stamp = datetime.fromisoformat(row['timestamp_local_unverified'])
            if row['site_id'] == 'azm' and stamp < datetime(2026, 9, 1):
                value = float(row['value_source_units'])
                if not math.isfinite(value) or value < 0:
                    raise ValueError('Nonfinite/negative prepared demand or PV')
                if stamp in values[row['target']]:
                    raise ValueError('Repeated prepared timestamp')
                values[row['target']][stamp] = value
    values['net'] = {t: values['load'][t] - values['pv'][t] for t in values['load'].keys() & values['pv'].keys()}
    report = {'status': 'exploratory_previously_examined_august', 'targets': {},
              'protocol': {'selection': 'Mean June/July MAE; fit strictly before each month.',
                  'evaluation': 'August 2026; September target labels excluded.',
                  'inputs': 'Exact 24/48/168-hour lags with either cyclical hour + weekday, or hour-of-week categories; no weather.',
                  'stopping': 'Last 7 training days only; patience 30; cap 400; fresh full-training refit.',
                  'output': 'Nonnegative clipping applied equally to learned demand/PV predictions.',
                  'seeds': '42 chosen in advance; 7,19,73,101 are stability checks, not seed selection.',
                  'limitations': 'One campus; August previously used. The hour_of_week set matches the kind of inputs the served model uses but not its holiday handling or its exact lags. No generator or nationwide claim.'},
              'data_sha256': hashlib.sha256(args.data.read_bytes()).hexdigest(),
              'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    saved = []
    began = time.monotonic()
    with threadpool_limits(limits=1):
        for target, series in values.items():
          rows_by_input = {name: feature_rows(series, name) for name in input_sets}
          selected, searches, measured, predictions = {}, {}, {}, {}
          for inputs in input_sets:
            rows = rows_by_input[inputs]
            for family, candidates in GRID.items():
                logs = []
                for parameters in candidates:
                    folds = []
                    for month in (6, 7):
                        start, end = datetime(2026, month, 1), datetime(2026, month + 1, 1)
                        train = [r for r in rows if r[0] < start]
                        evaluation = [r for r in rows if start <= r[0] < end]
                        p, _, details = fit_predict(train, evaluation, family, parameters)
                        folds.append({'month': month, 'training_rows': len(train),
                                      **scores([r[2] for r in evaluation], p), **details})
                    logs.append({'parameters': parameters, 'folds': folds,
                                 'mean_fold_mae': float(np.mean([f['mae_kw'] for f in folds]))})
                selected[f'{family}/{inputs}'] = min(logs, key=lambda r: r['mean_fold_mae'])['parameters']
                searches[f'{family}/{inputs}'] = logs
                print(target, inputs, family, 'selected:', selected[f'{family}/{inputs}'], flush=True)
            cutoff = datetime(2026, 8, 1)
            train = [r for r in rows if r[0] < cutoff]
            evaluation = [r for r in rows if cutoff <= r[0] < datetime(2026, 9, 1)]
            actual = [r[2] for r in evaluation]
            predictions['last_week'] = np.array([series[r[0] - timedelta(hours=168)] for r in evaluation])
            for family in GRID:
                parameters = selected[f'{family}/{inputs}']
                for seed in ((42, 7, 19, 73, 101) if family == 'neural_network' else (42,)):
                    p, bundle, details = fit_predict(train, evaluation, family, parameters, seed)
                    name = (f'neural_network_seed_{seed}' if family == 'neural_network' else family) + f'/{inputs}'
                    file_name = name.replace('/', '__')
                    path = args.output_dir / f'{target}_{file_name}.joblib'
                    joblib.dump(bundle, path)
                    reloaded = joblib.load(path)
                    matrix = reloaded['scaler'].transform(reloaded['vectorizer'].transform([r[1] for r in evaluation]))
                    replay = np.maximum(0, reloaded['model'].predict(matrix) * reloaded['target_scale'] + reloaded['target_mean'])
                    assert np.allclose(p, replay, atol=1e-6, rtol=1e-6)
                    predictions[name] = p
                    measured[name] = {**scores(actual, p), **details}
            measured['last_week'] = scores(actual, predictions['last_week'])
            for method, prediction in predictions.items():
                if method != 'last_week' and not method.endswith(f'/{inputs}'):
                    continue
                if method == 'last_week' and inputs != input_sets[0]:
                    continue
                saved.extend({'target': target, 'method': method, 'timestamp': r[0].isoformat(),
                              'actual_kw': r[2], 'prediction_kw': float(p),
                              'issue_time': r[0].replace(hour=0).isoformat(),
                              'latest_input_available_at': r[3].isoformat()}
                             for r, p in zip(evaluation, prediction))
          if [r[0] for r in rows_by_input[input_sets[0]]] != [r[0] for r in rows_by_input[input_sets[1]]]:
              raise ValueError('The two input sets must score the same hours')
          seeds = {inputs: [v['mae_kw'] for k, v in measured.items() if k.startswith('neural_network') and k.endswith(inputs)]
                   for inputs in input_sets}
          report['targets'][target] = {'selection': searches, 'selected_parameters': selected,
              'training_rows': len(train), 'evaluation_hours': len(evaluation), 'evaluation': measured,
              'neural_network_seed_mae_kw': {k: {'mean': float(np.mean(v)), 'range': [min(v), max(v)]} for k, v in seeds.items()}}
          print(target, 'August MAE kW:', {k: round(v['mae_kw'], 3) for k, v in measured.items()}, flush=True)
    report['elapsed_seconds'] = time.monotonic() - began
    (args.output_dir / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    prediction_path = args.output_dir / 'predictions.csv'
    with prediction_path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(saved[0]))
        writer.writeheader(); writer.writerows(saved)
    # Independent CSV replay of pairing, timing, actuals and MAE.
    grouped = {}
    with prediction_path.open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            key = (row['target'], row['method'])
            group = grouped.setdefault(key, {})
            stamp = datetime.fromisoformat(row['timestamp'])
            assert stamp not in group
            assert datetime.fromisoformat(row['latest_input_available_at']) <= datetime.fromisoformat(row['issue_time'])
            group[stamp] = float(row['actual_kw']), float(row['prediction_kw'])
    for (target, method), group in grouped.items():
        assert group.keys() == grouped[(target, 'last_week')].keys()
        assert all(actual == values[target][t] for t, (actual, _) in group.items())
        mae = math.fsum(abs(a-p) for a, p in group.values()) / len(group)
        assert abs(mae - report['targets'][target]['evaluation'][method]['mae_kw']) < 1e-8
    (args.output_dir / 'verification.json').write_text(json.dumps({'saved_models_replayed': len(list(args.output_dir.glob('*.joblib'))),
        'paired_scores_and_input_timing_verified': True, 'model_comparisons': len(grouped)}, indent=2))
    print('Verified. Results saved to', args.output_dir, flush=True)


if __name__ == '__main__':
    main()
