"""The one combined model: equal source weights, site scaling, and all three algorithms fit."""
import unittest

from model_fixtures import home, office, series, tiny_global_model
from lebanon_energy.features.holidays import holiday_aware_features
from lebanon_energy.models.global_model import ALGORITHMS, site_scale, source_weights


class GlobalModelTests(unittest.TestCase):
    def test_every_source_carries_the_same_total_weight(self):
        weights = source_weights({"big": 900, "small": 100})
        self.assertAlmostEqual(weights["big"] * 900, weights["small"] * 100)
        self.assertAlmostEqual((weights["big"] * 900 + weights["small"] * 100) / 1000, 1.0)

    def test_one_model_forecasts_sites_of_any_size_in_their_own_units(self):
        model = tiny_global_model()
        for factor in (0.01, 1.0, 50.0):
            values = series(office, factor=factor)
            stamp = max(values)
            features, _ = holiday_aware_features(values, stamp, set())
            forecast = model.for_site(site_scale(values)).predict([features])[0]
            self.assertAlmostEqual(forecast / values[stamp], 1.0, delta=0.1)

    def test_all_three_algorithms_fit_on_the_combined_rows(self):
        values = series(home, factor=2.0)
        stamp = max(values)
        features, _ = holiday_aware_features(values, stamp, set())
        for algorithm in ALGORITHMS:
            model = tiny_global_model(algorithm)
            self.assertEqual(model.algorithm, algorithm)
            self.assertEqual(set(model.sources), {"office", "office large", "home"})
            forecast = model.for_site(site_scale(values)).predict([features])[0]
            self.assertTrue(0 < forecast < 10)
        self.assertIsNone(tiny_global_model("neural_network").for_site(1.0).contributions(features))
        for algorithm in ("ridge", "xgboost"):
            site = tiny_global_model(algorithm).for_site(site_scale(values))
            level, parts = site.contributions(features)
            self.assertIn("lag_24h", parts)
            # The parts and the average level add up to the forecast.
            self.assertAlmostEqual(level + sum(parts.values()), site.predict([features])[0], places=3)


if __name__ == "__main__":
    unittest.main()
