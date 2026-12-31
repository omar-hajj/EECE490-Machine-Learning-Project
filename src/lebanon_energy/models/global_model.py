"""One forecasting model trained on every supplied dataset together.

There is no model per building. Ridge regression, XGBoost and a neural
network are each fitted once on the rows of all sources combined (see
data/combined.py), and every building, including a new upload, is forecast
by the same fitted model.

Buildings differ in size by a factor of a thousand (a 0.8 kW home, a 120 kW
campus), so each source's target and history inputs are divided by that
source's average absolute net load before fitting, and forecasts are
multiplied back. The scale is a property of the data, not a fitted model:
for a new building it is simply the mean of its uploaded history.

Inputs are the project's holiday-aware features (features/holidays.py):
hour of the week, the same hour yesterday and last week, and a
yesterday-was-a-holiday flag. Each source contributes the same total
weight, so the largest dataset (German homes) cannot dominate the fit. The
simulated buildings (data/simulation.py) together carry a fixed share.
"""

import math

ALGORITHMS = ("ridge", "xgboost", "neural_network")
LABELS = {"ridge": "Ridge regression", "xgboost": "XGBoost", "neural_network": "Neural network"}
SCALED_INPUTS = ("lag_24h", "lag_168h")
RIDGE_ALPHA = 1.0
XGBOOST = {"max_depth": 3, "n_estimators": 200, "learning_rate": 0.05}
SIMULATED = "Simulated buildings"
SIMULATED_SHARE = 0.4  # of the total weight; chosen on validation months (SIMULATED_DATA.md)
NETWORK = {"hidden_layer_sizes": (32, 16), "alpha": 0.001}


def site_scale(series, end=None):
    """Mean absolute value of a series before `end`: the divisor that puts every source on one scale."""
    values = [abs(value) for stamp, value in series.items() if end is None or stamp < end]
    scale = math.fsum(values) / len(values) if values else 0.0
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("A series needs non-zero history to be scaled")
    return scale


def scale_row(features, scale):
    row = dict(features)
    for name in SCALED_INPUTS:
        row[name] = row[name] / scale
    return row


def make_estimator(algorithm, seed=0):
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    if algorithm == "ridge":
        from sklearn.linear_model import Ridge
        final = ("ridge", Ridge(alpha=RIDGE_ALPHA, solver="cholesky"))
    elif algorithm == "xgboost":
        from xgboost import XGBRegressor
        final = ("model", XGBRegressor(objective="reg:squarederror", tree_method="hist", n_jobs=4,
                                       random_state=seed, **XGBOOST))
    elif algorithm == "neural_network":
        from sklearn.neural_network import MLPRegressor
        final = ("model", MLPRegressor(**NETWORK, early_stopping=True, validation_fraction=0.1, max_iter=300,
                                       random_state=seed))
    else:
        raise ValueError(f"Unknown algorithm {algorithm!r}")
    return Pipeline([("vectorizer", DictVectorizer(sparse=False)), ("scaler", StandardScaler()), final])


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


class GlobalModel:
    """A pipeline fitted on scaled rows from every source; `for_site` gives predictions in a site's units."""

    def __init__(self, algorithm, pipeline, sources):
        self.algorithm, self.pipeline, self.sources = algorithm, pipeline, sources

    @classmethod
    def fit(cls, training, algorithm, seed=0):
        """training: {source: (feature rows, targets)}, already divided by each source's scale."""
        import numpy as np

        weights = source_weights({source: len(targets) for source, (_, targets) in training.items()})
        rows, targets, sample_weight = [], [], []
        for source, (source_rows, source_targets) in training.items():
            rows += source_rows
            targets += source_targets
            sample_weight += [weights[source]] * len(source_targets)
        pipeline = make_estimator(algorithm, seed)
        last = pipeline.steps[-1][0]
        pipeline.fit(rows, np.asarray(targets, dtype=float), **{f"{last}__sample_weight": np.asarray(sample_weight)})
        return cls(algorithm, pipeline, {source: len(targets) for source, (_, targets) in training.items()})

    def predict_scaled(self, rows):
        return [float(value) for value in self.pipeline.predict(rows)] if rows else []

    def for_site(self, scale):
        return SiteModel(self, scale)


class SiteModel:
    """The global model applied to one site: inputs and outputs in that site's units."""

    def __init__(self, model, scale):
        self.model, self.scale = model, float(scale)
        self.algorithm = model.algorithm

    def predict(self, rows):
        return [value * self.scale for value in self.model.predict_scaled([scale_row(r, self.scale) for r in rows])]

    def contributions(self, features):
        """(level, {input: kW}) split that adds up to the forecast: exact for Ridge, TreeSHAP for
        XGBoost; None for the neural network."""
        from .explain import contributions, tree_contributions
        explain = {"ridge": contributions, "xgboost": tree_contributions}.get(self.algorithm)
        if explain is None:
            return None
        level, parts = explain(self.model.pipeline, scale_row(features, self.scale))
        return level * self.scale, {name: value * self.scale for name, value in parts.items()}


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
