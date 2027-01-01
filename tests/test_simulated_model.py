"""Simulated-only models: no reading from the forecast day is used, seeds are separate, scores are right."""
from dataclasses import replace
import unittest

import numpy as np

from lebanon_energy.data.simulated_year import simulate
from lebanon_energy.evaluation.simulated_benchmark import TEST, TRAIN, TUNING, band_scores, bands, score
from lebanon_energy.features.look_alike import LATEST_NAMES, NAMES, building_inputs, latest_inputs
from lebanon_energy.models.simulated_model import ALGORITHMS, SimulatedModel, encode


class SimulatedModelTests(unittest.TestCase):
    def test_inputs_use_no_reading_or_observed_weather_from_the_forecast_day_on(self):
        b = simulate(1, 2)
        for day in (40, 100, 300):
            changed = {}
            for name in ("load", "temperature", "sun"):
                values = getattr(b, name).copy()
                values[day * 24:] = 9e5
                changed[name] = values
            known = b.known.copy()
            known[day * 24:] = False
            np.testing.assert_array_equal(building_inputs(b)[day], building_inputs(replace(b, known=known, **changed))[day])

    def test_coming_hour_inputs_stop_at_the_previous_hour(self):
        b = simulate(1, 3)
        hour = 24 * 60 + 14
        load, known = b.load.copy(), b.known.copy()
        load[hour:], known[hour:] = 9e5, True
        look_alike = building_inputs(b).reshape(len(b.load), -1)
        changed = replace(b, load=load, known=known)
        after = building_inputs(changed).reshape(len(b.load), -1)
        row = latest_inputs(b, look_alike)[hour]
        self.assertEqual(len(row), len(LATEST_NAMES))
        np.testing.assert_allclose(row, latest_inputs(changed, after)[hour], rtol=1e-6)
        usual = look_alike[:, 10:14].mean(axis=1)
        before = np.where(b.known, b.load, usual)
        self.assertAlmostEqual(row[0], before[hour - 1])
        self.assertAlmostEqual(row[4], (before - usual)[hour - 3:hour].mean())

    def test_real_timetable_ignores_readings_from_the_scored_months(self):
        from datetime import datetime, timedelta
        from lebanon_energy.data.building_record import real_building
        start = datetime(2026, 1, 5)
        series = {start + timedelta(hours=h): 10.0 if (start + timedelta(hours=h)).weekday() < 5 else 4.0
                  for h in range(24 * 70)}
        scored = start + timedelta(days=42)
        later = {s: v if s < scored else 999.0 for s, v in series.items()}
        plan = real_building(series, set(), scored).plan
        np.testing.assert_array_equal(plan, real_building(later, set(), scored).plan)
        self.assertAlmostEqual(plan[5], 0.4)

    def test_same_seed_same_building_and_sets_do_not_share_one(self):
        np.testing.assert_array_equal(simulate(3, 1).load, simulate(3, 1).load)
        self.assertFalse(np.array_equal(simulate(3, 1).load, simulate(4, 1).load))
        self.assertEqual(len({TRAIN[0], TUNING[0], TEST[0]}), 3)

    def test_more_noise_makes_last_week_worse(self):
        error = lambda noise: np.mean([r["nmae"] for i in range(4) for r in score(
            lambda b: b["table"][:, 0], [encode(5, i, noise)])])
        self.assertLess(error(0.1), error(1.0))

    def test_band_scores_by_hand(self):
        limits = np.tile([1.0, 2.0], (4, 1))
        actual, forecast = bands(np.array([0, 1.5, 3, 3]), limits), bands(np.array([0, 1.5, 1.5, 3]), limits)
        result = band_scores(actual, forecast)
        self.assertAlmostEqual(result["accuracy"], 0.75)
        self.assertAlmostEqual(result["precision"], (1 + 0.5 + 1) / 3)
        self.assertAlmostEqual(result["recall"], (1 + 1 + 0.5) / 3)

    def test_every_model_beats_last_week_on_an_unseen_building(self):
        training = [encode(6, i, share=0.1) for i in range(16)]
        unseen = [encode(7, i) for i in range(4)]
        self.assertEqual(training[0]["extra"].shape[1], len(NAMES))
        baseline = np.mean([r["nmae"] for r in score(lambda b: b["table"][:, 0], unseen)])
        for algorithm in ALGORITHMS:
            model = SimulatedModel.fit(training, algorithm)
            self.assertLess(np.mean([r["nmae"] for r in score(model.predict_scaled, unseen)]), baseline)


if __name__ == "__main__":
    unittest.main()
