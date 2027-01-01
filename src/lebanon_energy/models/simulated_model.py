"""Ridge, XGBoost and a neural network trained on simulated buildings only.

They forecast tomorrow's hourly net load from the recent-history inputs of
features/recent.py plus the timetable, the weather forecast and the
look-alike days of features/look_alike.py. They learn the difference from the
mean of the four look-alike values, all divided by the building's 28-day level.

These models are separate from the served model (global_model.py): the page
has no timetable or weather forecast to give them.
"""

from datetime import timedelta

import numpy as np

from ..data.simulated_year import NOISE, simulate
from ..features.look_alike import FIRST_DAY, FIRST_MEAN, KW, MEANS, building_inputs, latest_inputs
from ..features.recent import RecentInputs
from .global_model import ALGORITHMS, design, scaled_table

REFITS = {"ridge": 7, "neural_network": 3}
SMALLEST_ERROR = 0.02
SETTINGS = {
    "ridge": {"alpha": 1.0},
    "xgboost": {"objective": "reg:absoluteerror", "max_depth": 8, "n_estimators": 300, "learning_rate": 0.05,
                "min_child_weight": 50, "subsample": 0.6, "colsample_bytree": 0.6},
    "neural_network": {"hidden_layer_sizes": (64, 32), "alpha": 0.001, "early_stopping": True,
                       "validation_fraction": 0.1, "max_iter": 300, "warm_start": True},
}


def encode(seed, index, noise=NOISE, share=1.0, hour_ahead=False):
    """Rows of one simulated building. `share`: random part of the hours to keep (for training)."""
    b = simulate(seed, index, noise)
    return encode_building(b, np.random.default_rng([seed, index, 1]).random(len(b.load)) < share, hour_ahead)


def encode_building(b, chosen, hour_ahead=False):
    """Inputs, scaled target, level, hour number, month and the month's band limits, for the `chosen` hours.

    Band limits are the terciles of every reading before the calendar month began.
    `hour_ahead`: add the latest readings, for a forecast of the coming hour instead of the coming day.
    """
    hours = np.flatnonzero(b.known)
    recent = RecentInputs({b.start + timedelta(hours=int(h)): float(b.load[h]) for h in hours}, b.holidays)
    look_alike = building_inputs(b).reshape(len(b.load), -1)
    rows, kept, months, limits = [], [], [], []
    month = None
    for h in hours[hours >= 24 * FIRST_DAY]:
        stamp = b.start + timedelta(hours=int(h))
        if (stamp.year, stamp.month) != month:
            month, before = (stamp.year, stamp.month), np.sort(b.load[:h][b.known[:h]])
            limit = before[len(before) // 3], before[2 * len(before) // 3]
        if not chosen[h]:
            continue
        row, _ = recent.features(stamp)
        if row is not None:
            rows.append(row), kept.append(h), months.append(stamp.month), limits.append(limit)
    level = np.array([row["level_kw"] for row in rows])
    extra = look_alike[kept]
    extra[:, KW] /= level[:, None]
    if hour_ahead:
        extra = np.column_stack([extra, latest_inputs(b, look_alike)[kept] / level[:, None]])
    return {"family": b.family, "table": scaled_table(rows), "extra": extra.astype(np.float32),
            "target": b.load[kept] / level, "level": level, "hour": np.array(kept), "month": np.array(months),
            "limits": np.array(limits) / level[:, None]}


def typical(extra):
    return extra[:, FIRST_MEAN:FIRST_MEAN + len(MEANS)].mean(axis=1)


def matrix(algorithm, table, extra):
    """Model matrix; Ridge also gets hot and cold degrees and products, since it cannot form them itself."""
    parts = [design(algorithm, table), extra]
    if algorithm == "ridge":
        usual, temperature = typical(extra)[:, None], extra[:, :1]
        hot, cold = np.maximum(temperature - [21, 24, 27], 0), np.maximum([10, 13, 16] - temperature, 0)
        means = extra[:, FIRST_MEAN:FIRST_MEAN + len(MEANS)]
        parts += [hot, cold, hot * usual, cold * usual, usual * extra[:, 7:10], means - table[:, [1, 0, 8, 9]],
                  extra[:, 2:4] * usual]
    return np.column_stack(parts)


class SimulatedModel:
    def __init__(self, algorithm, scaler, model):
        self.algorithm, self.scaler, self.model = algorithm, scaler, model

    @classmethod
    def fit(cls, buildings, algorithm, seed=0, threads=6):
        from sklearn.linear_model import Ridge
        from sklearn.neural_network import MLPRegressor
        from sklearn.preprocessing import StandardScaler
        from xgboost import XGBRegressor

        table, extra, target = (np.concatenate([b[key] for b in buildings]) for key in ("table", "extra", "target"))
        model = {"ridge": lambda: Ridge(**SETTINGS["ridge"]),
                 "xgboost": lambda: XGBRegressor(tree_method="hist", n_jobs=threads, random_state=seed,
                                                 **SETTINGS["xgboost"]),
                 "neural_network": lambda: MLPRegressor(random_state=seed, **SETTINGS["neural_network"])}[algorithm]()
        scaler = StandardScaler()
        inputs, difference = scaler.fit_transform(matrix(algorithm, table, extra)), target - typical(extra)
        model.fit(inputs, difference)
        for _ in range(REFITS.get(algorithm, 0)):  # aim at the median, as global_model.py
            weight = 1 / np.maximum(np.abs(difference - model.predict(inputs)), SMALLEST_ERROR)
            model.fit(inputs, difference, sample_weight=weight / weight.mean())
        return cls(algorithm, scaler, model)

    def predict_scaled(self, building):
        inputs = self.scaler.transform(matrix(self.algorithm, building["table"], building["extra"]))
        return self.model.predict(inputs) + typical(building["extra"])


__all__ = ["ALGORITHMS", "SimulatedModel", "encode", "typical"]
