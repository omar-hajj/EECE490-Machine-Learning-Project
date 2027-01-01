"""One forecasting model trained on every supplied dataset together.

There is no model per building. Ridge regression, XGBoost and a neural
network are each fitted once on the rows of all sources combined (see
data/combined.py) plus simulated buildings (data/simulation.py), and every
building, including a new upload, is forecast by the same fitted model.

Buildings differ in size by a factor of a thousand (a 0.8 kW home, a 120 kW
campus), and one building's load can double at the start of a term. So the
inputs and the target of every row are divided by that building's average
absolute net load over the previous 28 days (`level_kw`, features/recent.py),
and forecasts are multiplied back. The level is a property of the data, not
a fitted model, and follows the building as readings arrive.

The models learn the difference from a simple typical value (the mean of the
last similar day, the 7-day mean, the last four same weekdays and last week
at that hour). All three aim at the median rather than the mean, so a few
extreme hours do not pull every forecast: XGBoost through its absolute-error
objective, Ridge and the network by refitting with less weight on the hours
they miss by most. How this was chosen: SIMULATED_DATA.md.

Each real source contributes the same total weight, so the largest dataset
(German homes) cannot dominate the fit. The simulated buildings together
carry a fixed share.
"""

import math

from ..features.recent import FLAGS, KW_INPUTS

ALGORITHMS = ("ridge", "xgboost", "neural_network")
LABELS = {"ridge": "Ridge regression", "xgboost": "XGBoost", "neural_network": "Neural network"}
RIDGE_ALPHA = 1.0
XGBOOST = {"objective": "reg:absoluteerror", "max_depth": 8, "n_estimators": 300, "learning_rate": 0.05,
           "min_child_weight": 50, "subsample": 0.6, "colsample_bytree": 0.6}
NETWORK = {"hidden_layer_sizes": (32, 16), "alpha": 0.001}
REFITS = {"ridge": 7, "neural_network": 3}
SMALLEST_ERROR = 0.05  # scaled; bounds the weight of an hour that is already forecast well
SIMULATED = "Simulated buildings"
SIMULATED_SHARE = 0.4  # of the total weight; chosen on validation months (SIMULATED_DATA.md)
TYPICAL = ("similar_day_1", "week_mean", "four_week_mean", "lag_168h")
COLUMNS = (*KW_INPUTS, *FLAGS, "hour_of_week")
_TYPICAL_COLUMNS = [COLUMNS.index(name) for name in TYPICAL]


def scaled_table(rows):
    """Rows from RecentInputs.features as an array (columns COLUMNS), kW inputs divided by the row's level."""
    import numpy as np

    table = np.empty((len(rows), len(COLUMNS)), dtype=np.float32)
    for position, row in enumerate(rows):
        level = row["level_kw"]
        table[position] = [*(row[name] / level for name in KW_INPUTS), *(row[name] for name in FLAGS),
                           int(row["hour_of_week"])]
    return table


def typical(table):
    """The simple typical value (scaled) that the models correct."""
    return table[:, _TYPICAL_COLUMNS].mean(axis=1)


def input_names(algorithm):
    """The input behind each column of `design`."""
    calendar = ["hour_of_week"] * (168 if algorithm == "ridge" else 2)
    return [*KW_INPUTS, *FLAGS, *calendar]


def design(algorithm, table):
    """Model matrix: Ridge gets one column per hour of the week, the others hour and weekday as numbers."""
    import numpy as np

    values, hour_of_week = table[:, :-1], table[:, -1].astype(int)
    if algorithm != "ridge":
        return np.column_stack([values, hour_of_week % 24, hour_of_week // 24]).astype(np.float32)
    matrix = np.zeros((len(table), values.shape[1] + 168))
    matrix[:, :values.shape[1]] = values
    matrix[np.arange(len(table)), values.shape[1] + hour_of_week] = 1
    return matrix


def make_estimator(algorithm, seed=0):
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    if algorithm == "ridge":
        from sklearn.linear_model import Ridge
        final = Ridge(alpha=RIDGE_ALPHA, solver="cholesky")
    elif algorithm == "xgboost":
        from xgboost import XGBRegressor
        final = XGBRegressor(tree_method="hist", n_jobs=4, random_state=seed, **XGBOOST)
    elif algorithm == "neural_network":
        from sklearn.neural_network import MLPRegressor
        final = MLPRegressor(**NETWORK, early_stopping=True, validation_fraction=0.1, max_iter=300,
                             random_state=seed, warm_start=True)
    else:
        raise ValueError(f"Unknown algorithm {algorithm!r}")
    return Pipeline([("scaler", StandardScaler()), ("model", final)])


def source_weights(counts):
    """Row weight per source so that every source carries the same total weight (mean weight 1).

    The simulated buildings, when present with other sources, carry
    SIMULATED_SHARE of the total and the others share the rest equally.
    """
    counts = {source: count for source, count in counts.items() if count}
    total = sum(counts.values())
    others = [source for source in counts if source != SIMULATED]
    if SIMULATED not in counts or not others:
        return {source: total / (len(counts) * count) for source, count in counts.items()}
    shares = {source: (1 - SIMULATED_SHARE) / len(others) for source in others}
    shares[SIMULATED] = SIMULATED_SHARE
    return {source: total * shares[source] / count for source, count in counts.items()}


def stack(training):
    """(table, targets, row weights) of every source together."""
    import numpy as np

    weights = source_weights({source: len(targets) for source, (_, targets) in training.items()})
    kept = [source for source in training if source in weights]
    return (np.concatenate([training[s][0] for s in kept]), np.concatenate([training[s][1] for s in kept]),
            np.concatenate([np.full(len(training[s][1]), weights[s]) for s in kept]))


class GlobalModel:
    """A pipeline fitted on scaled rows from every source; `for_site` gives predictions in kW."""

    def __init__(self, algorithm, pipeline, sources):
        self.algorithm, self.pipeline, self.sources = algorithm, pipeline, sources

    @classmethod
    def fit(cls, training, algorithm, seed=0):
        """training: {source: (scaled_table, scaled targets)}."""
        import numpy as np

        table, targets, weights = stack(training)
        targets = targets - typical(table)
        pipeline = make_estimator(algorithm, seed)
        scaler, model = pipeline.named_steps["scaler"], pipeline.named_steps["model"]
        matrix = scaler.fit_transform(design(algorithm, table))
        model.fit(matrix, targets, sample_weight=weights)
        for _ in range(REFITS.get(algorithm, 0)):
            refit = weights / np.maximum(np.abs(targets - model.predict(matrix)), SMALLEST_ERROR)
            model.fit(matrix, targets, sample_weight=refit / refit.mean())
        return cls(algorithm, pipeline, {source: len(targets) for source, (_, targets) in training.items()})

    def predict_scaled(self, table):
        return self.pipeline.predict(design(self.algorithm, table)) + typical(table)

    def for_site(self):
        return SiteModel(self)


class SiteModel:
    """The global model with inputs and forecasts in kW; each row carries the site's level at the time."""

    def __init__(self, model):
        self.model, self.algorithm = model, model.algorithm

    def predict(self, rows):
        if not rows:
            return []
        scaled = self.model.predict_scaled(scaled_table(rows))
        return [float(value) * row["level_kw"] for value, row in zip(scaled, rows)]

    def contributions(self, features):
        """(average level, {input: kW}) split that adds up to the forecast: exact for Ridge, TreeSHAP
        for XGBoost; None for the neural network."""
        from .explain import linear_parts, tree_parts
        explain = {"ridge": linear_parts, "xgboost": tree_parts}.get(self.algorithm)
        if explain is None:
            return None
        table, level = scaled_table([features]), features["level_kw"]
        base, values = explain(self.model.pipeline, design(self.algorithm, table))
        parts = {}
        for name, value in zip(input_names(self.algorithm), values):
            parts[name] = parts.get(name, 0.0) + float(value) * level
        # The typical value is the mean of four inputs: each adds a quarter of its distance from the level.
        for name in TYPICAL:
            parts[name] += (float(table[0, COLUMNS.index(name)]) - 1) * level / len(TYPICAL)
        return (float(base) + 1) * level, parts


def default_bundle_path():
    import os
    from pathlib import Path
    return Path(os.environ.get("AZM_MODEL_PATH", "outputs/serving/azm_bundle.joblib"))


def load_served_model(path=None):
    """The served global model from the bundle built by scripts/train_combined_model.py."""
    import joblib
    path = path or default_bundle_path()
    if not path.is_file():
        raise ValueError("Combined model missing. Run scripts/train_combined_model.py, then retry.")
    bundle = joblib.load(path)
    return bundle["global_models"][bundle["served_algorithm"]]
