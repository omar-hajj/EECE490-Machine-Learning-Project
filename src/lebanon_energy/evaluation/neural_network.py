"""Standard neural-network evaluation of the combined neural network.

The course's chapter 6 metrics (MAE, RMSE, bias, train/test gap) are applied
to all three algorithms in COMBINED_MODEL.md. Chapter 7 (Deep Learning)
adds how a neural network itself is evaluated: MSE as the regression cost,
training against validation error to tell underfitting from overfitting
(also across model complexity), a train / validation / test split with
settings chosen on validation and the test scored once, early stopping on
validation loss with patience, and preprocessing fitted on training rows
only. This module applies them:

1. Learning curves: training and validation loss after every epoch, on a
   chronological holdout (the last 15% of every source's rows, in time).
   Loss = weighted mean squared error on the scaled target, the quantity
   the network minimises; validation MAE is reported beside it.
2. Best epoch and the over-fitting gap: the epoch with the lowest
   validation loss, and how far validation loss sits above training loss
   there and at the end.
3. Early stopping as served: the served network stops when a random 10%
   of training rows stops improving. Rows next to each other in time are
   near-copies, so that check is optimistic; the chronological curve shows
   whether it stopped near the right epoch.
4. Model complexity (chapter 7, "Evaluate the network"): networks from
   8 to 128 units in the first layer, each early-stopped on the
   chronological holdout (patience 10 epochs); training and validation
   loss at the stopping point show where the served size (32, 16) sits
   between underfitting and overfitting.
5. Seed stability (common practice, not from the notes): five random initialisations, each trained exactly as
   served, scored on the validation and test months: spread of MAE, RMSE
   and R^2 (variance explained) in kW.

Run: scripts/evaluate_neural_network.py (about 40 minutes).
"""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path

SEEDS = (0, 1, 2, 3, 4)
SIZES = ((8,), (16, 8), (32, 16), (64, 32), (128, 64))
PATIENCE = 10
EPOCHS = 60
HOLDOUT = 0.15


def chronological_split(training, holdout=HOLDOUT):
    """Last `holdout` share of each source's rows (they are in time order) for validation."""
    train, validation = {}, {}
    for source, (rows, targets) in training.items():
        cut = int(len(targets) * (1 - holdout))
        train[source] = (rows[:cut], targets[:cut])
        validation[source] = (rows[cut:], targets[cut:])
    return train, validation


def stack(parts):
    from ..models.global_model import source_weights

    weights = source_weights({source: len(targets) for source, (_, targets) in parts.items()})
    rows, targets, sample_weight = [], [], []
    for source, (source_rows, source_targets) in parts.items():
        rows += source_rows
        targets += source_targets
        sample_weight += [weights[source]] * len(source_targets)
    return rows, targets, sample_weight


def learning_curve(training, seed, epochs=EPOCHS, hidden_layer_sizes=None, patience=None):
    """Per-epoch weighted MSE on training and chronological validation rows (scaled units)."""
    import numpy as np
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler

    from ..models.global_model import NETWORK

    train, validation = chronological_split(training)
    rows, y, w = stack(train)
    val_rows, val_y, val_w = stack(validation)
    vectorizer = DictVectorizer(sparse=False).fit(rows)
    scaler = StandardScaler().fit(vectorizer.transform(rows))
    x, val_x = scaler.transform(vectorizer.transform(rows)), scaler.transform(vectorizer.transform(val_rows))
    y, w, val_y, val_w = map(np.asarray, (y, w, val_y, val_w))
    settings = dict(NETWORK, early_stopping=False)
    if hidden_layer_sizes:
        settings["hidden_layer_sizes"] = hidden_layer_sizes
    network = MLPRegressor(**settings, random_state=seed, shuffle=True)
    curve = []
    for epoch in range(1, epochs + 1):
        network.partial_fit(x, y, sample_weight=w)
        fitted, predicted = network.predict(x), network.predict(val_x)
        curve.append({"epoch": epoch,
                      "train_loss": float(np.average((y - fitted) ** 2, weights=w)),
                      "validation_loss": float(np.average((val_y - predicted) ** 2, weights=val_w)),
                      "validation_mae": float(np.average(np.abs(val_y - predicted), weights=val_w))})
        best_so_far = min(range(len(curve)), key=lambda i: curve[i]["validation_loss"])
        if patience and len(curve) - 1 - best_so_far >= patience:
            break
    best = min(curve, key=lambda point: point["validation_loss"])
    last = curve[-1]
    return {"seed": seed, "hidden_layer_sizes": list(network.hidden_layer_sizes), "epochs_run": len(curve), "curve": curve, "best_epoch": best["epoch"],
            "best_validation_loss": best["validation_loss"], "train_loss_at_best": best["train_loss"],
            "gap_at_best": best["validation_loss"] - best["train_loss"],
            "gap_at_end": last["validation_loss"] - last["train_loss"],
            "validation_loss_rise_after_best_pct": 100 * (last["validation_loss"] / best["validation_loss"] - 1),
            "train_rows": len(y), "validation_rows": len(val_y)}


def month_scores(data, site, start, end, model):
    """MAE, RMSE, R^2 and bias in kW for one building and month (fixed model, forecasts at each midnight)."""
    from ..models.global_model import site_scale

    series = data.series(site)
    window = [(stamp, features) for stamp, features, actual in data.rows[site] if start <= stamp < end and actual is not None]
    predictions = model.for_site(site_scale(series, start)).predict([f for _, f in window])
    actual = [series[stamp] for stamp, _ in window]
    errors = [a - p for a, p in zip(actual, predictions)]
    mean = math.fsum(actual) / len(actual)
    total = math.fsum((a - mean) ** 2 for a in actual)
    level = math.fsum(abs(a) for a in actual) / len(actual)
    mae = math.fsum(abs(e) for e in errors) / len(errors)
    return {"hours": len(errors), "mae_kw": mae, "nmae_pct": 100 * mae / level,
            "rmse_kw": math.sqrt(math.fsum(e * e for e in errors) / len(errors)),
            "r2": 1 - math.fsum(e * e for e in errors) / total if total else None,
            "bias_kw_actual_minus_forecast": math.fsum(errors) / len(errors)}


def complexity_curve(training, seed=0):
    """Train / validation loss at the early-stopping point for each network size (chapter 7, slide 96)."""
    points = []
    for sizes in SIZES:
        result = learning_curve(training, seed, epochs=EPOCHS, hidden_layer_sizes=sizes, patience=PATIENCE)
        points.append({"hidden_layer_sizes": list(sizes), "best_epoch": result["best_epoch"],
                       "train_loss": result["train_loss_at_best"], "validation_loss": result["best_validation_loss"],
                       "gap": result["gap_at_best"], "epochs_run": result["epochs_run"]})
    return points


def spread(values):
    values = [v for v in values if v is not None]
    mean = math.fsum(values) / len(values)
    return {"mean": mean, "min": min(values), "max": max(values),
            "std": math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (len(values) - 1)) if len(values) > 1 else 0.0}


def summary_markdown(report):
    lines = ["# Combined neural network: standard neural-network evaluation", "",
             "## Learning curves (chronological holdout, scaled target)", "",
             "| Seed | Best epoch | Validation loss at best | Training loss at best | Gap at best | Gap after "
             f"{EPOCHS} epochs | Validation loss rise after best |",
             "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for c in report.get("learning_curves", []):
        lines.append(f"| {c['seed']} | {c['best_epoch']} | {c['best_validation_loss']:.3f} | {c['train_loss_at_best']:.3f} | "
                     f"{c['gap_at_best']:+.3f} | {c['gap_at_end']:+.3f} | {c['validation_loss_rise_after_best_pct']:+.1f}% |")
    if report.get("model_complexity"):
        lines += ["", "## Model complexity (early-stopped, patience 10)", "",
                  "| Hidden layers | Stopped at epoch | Training loss | Validation loss | Gap |",
                  "| --- | ---: | ---: | ---: | ---: |"]
        for c in report["model_complexity"]:
            lines.append(f"| {tuple(c['hidden_layer_sizes'])} | {c['best_epoch']} | {c['train_loss']:.3f} | "
                         f"{c['validation_loss']:.3f} | {c['gap']:+.3f} |")
    if "served_network" not in report:
        return "\n".join(lines) + "\n"
    served = report["served_network"]
    lines += ["", f"Served network: stopped after {served['epochs']} epochs; best R^2 on its random 10% check "
                  f"{served['best_validation_r2']:.3f}.", "",
              "## Seed stability (five seeds, trained as served)", "",
              "| Building, month | MAE kW (mean, min to max) | RMSE kW (mean) | R^2 (mean, min to max) | nMAE (mean) |",
              "| --- | --- | ---: | --- | ---: |"]
    for key, s in report.get("seed_stability", {}).items():
        lines.append(f"| {key} | {s['mae_kw']['mean']:.3f} ({s['mae_kw']['min']:.3f} to {s['mae_kw']['max']:.3f}) | "
                     f"{s['rmse_kw']['mean']:.3f} | {s['r2']['mean']:.3f} ({s['r2']['min']:.3f} to {s['r2']['max']:.3f}) | "
                     f"{s['nmae_pct']['mean']:.1f}% |")
    return "\n".join(lines) + "\n"


def main():
    import joblib
    from threadpoolctl import threadpool_limits

    from ..models.combined_training import AZM_SERVING_END, MONTHS, Data
    from ..models.global_model import GlobalModel

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, default=Path("../Data for EECE 490 Project.zip"))
    parser.add_argument("--data-dir", type=Path, default=Path("../Data for EECE 490 Project"))
    parser.add_argument("--souraya-csv", type=Path, default=Path("outputs/new_sites/souraya_hourly.csv"))
    parser.add_argument("--bundle", type=Path, default=Path("outputs/serving/azm_bundle.joblib"))
    parser.add_argument("--report", type=Path, default=Path("results/neural_network_evaluation.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/neural_network_evaluation"))
    parser.add_argument("--parts", default="curves,complexity,seeds",
                        help="comma list of curves, complexity, seeds; results merge into an existing report")
    args = parser.parse_args()
    parts = set(args.parts.split(","))
    report = json.loads(args.report.read_text(encoding="utf-8")) if args.report.exists() else {}

    with threadpool_limits(limits=4):
        print("Loading every dataset", flush=True)
        data = Data(args.archive, args.data_dir, args.souraya_csv)
        training = data.training(None, azm_end=AZM_SERVING_END)
        if "complexity" in parts:
            print("Model complexity sweep", flush=True)
            report["model_complexity"] = complexity_curve(training)
        if "curves" in parts:
            curves = []
            for seed in SEEDS:
                print(f"Learning curve, seed {seed}", flush=True)
                curves.append(learning_curve(training, seed))
            report["learning_curves"] = curves
        network = joblib.load(args.bundle)["global_models"]["neural_network"].pipeline.steps[-1][1]
        report["served_network"] = {"epochs": int(network.n_iter_), "best_validation_r2": float(network.best_validation_score_),
                  "loss_curve": [float(v) for v in network.loss_curve_],
                  "validation_r2_curve": [float(v) for v in network.validation_scores_]}
        stability = report.get("seed_stability", {})
        for period in ("validation", "test") if "seeds" in parts else ():
            for site, months in MONTHS.items():
                start, end = months[period]
                print(f"Seeds: {site} {period}", flush=True)
                month_training = data.training(start)
                runs = [month_scores(data, site, start, end, GlobalModel.fit(month_training, "neural_network", seed))
                        for seed in SEEDS]
                stability[f"{site}, {period} ({start:%b %Y})"] = {
                    metric: spread([run[metric] for run in runs]) for metric in ("mae_kw", "rmse_kw", "r2", "nmae_pct")}
                stability[f"{site}, {period} ({start:%b %Y})"]["runs"] = runs
        report["seed_stability"] = stability
    report.update({"description": __doc__, "built_utc": datetime.now(timezone.utc).isoformat(), "seeds": list(SEEDS),
                   "epochs": EPOCHS, "holdout_share": HOLDOUT, "patience": PATIENCE})
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.md").write_text(summary_markdown(report), encoding="utf-8")
    with (args.output_dir / "learning_curves.csv").open("w", encoding="utf-8") as stream:
        stream.write("seed,epoch,train_loss,validation_loss,validation_mae\n")
        for c in report.get("learning_curves", []):
            for p in c["curve"]:
                stream.write(f"{c['seed']},{p['epoch']},{p['train_loss']},{p['validation_loss']},{p['validation_mae']}\n")
    print(f"Wrote {args.report} and {args.output_dir}", flush=True)


if __name__ == "__main__":
    main()
