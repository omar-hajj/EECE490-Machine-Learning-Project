"""A small combined model trained on synthetic series, for tests that need a real fitted model."""
from datetime import datetime, timedelta

from lebanon_energy.features.holidays import holiday_aware_features
from lebanon_energy.models.global_model import GlobalModel, scale_row, site_scale

START = datetime(2026, 1, 5)


def office(stamp):
    return 60.0 + 4 * stamp.hour + (40 if stamp.weekday() < 5 and 8 <= stamp.hour < 17 else 0)


def home(stamp):
    return 1.0 + (1.5 if 17 <= stamp.hour < 23 else 0.0) + 0.05 * stamp.weekday()


def series(shape, days=60, factor=1.0, start=START):
    return {start + timedelta(hours=h): factor * shape(start + timedelta(hours=h)) for h in range(days * 24)}


def training_rows(values):
    scale = site_scale(values)
    rows, targets = [], []
    for stamp, value in values.items():
        features, _ = holiday_aware_features(values, stamp, set())
        if features is not None:
            rows.append(scale_row(features, scale))
            targets.append(value / scale)
    return rows, targets


def tiny_global_model(algorithm="ridge", extra=None):
    sources = {"office": series(office), "office large": series(office, factor=3.0),
               "home": series(home), **(extra or {})}
    return GlobalModel.fit({name: training_rows(values) for name, values in sources.items()}, algorithm)


def site_bundle(algorithm="ridge"):
    return {"global_models": {algorithm: tiny_global_model(algorithm)}, "served_algorithm": algorithm}
