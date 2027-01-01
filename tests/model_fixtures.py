"""A small combined model trained on synthetic series, for tests that need a real fitted model."""
from datetime import datetime, timedelta

from lebanon_energy.models.combined_training import feature_rows, scaled
from lebanon_energy.models.global_model import GlobalModel

START = datetime(2026, 1, 5)


def office(stamp):
    return 60.0 + 4 * stamp.hour + (40 if stamp.weekday() < 5 and 8 <= stamp.hour < 17 else 0)


def home(stamp):
    return 1.0 + (1.5 if 17 <= stamp.hour < 23 else 0.0) + 0.05 * stamp.weekday()


def series(shape, days=60, factor=1.0, start=START):
    return {start + timedelta(hours=h): factor * shape(start + timedelta(hours=h)) for h in range(days * 24)}


def training_rows(values):
    return scaled([(features, actual) for _, features, actual in feature_rows(values, set())])


def tiny_global_model(algorithm="ridge", extra=None):
    sources = {"office": series(office), "office large": series(office, factor=3.0),
               "home": series(home), **(extra or {})}
    return GlobalModel.fit({name: training_rows(values) for name, values in sources.items()}, algorithm)


def site_bundle(algorithm="ridge"):
    return {"global_models": {algorithm: tiny_global_model(algorithm)}, "served_algorithm": algorithm}
