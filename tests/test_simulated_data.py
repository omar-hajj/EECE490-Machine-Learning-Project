"""Simulated training buildings: repeatable, varied, realistic in size, and held to a fixed weight."""
import math
import unittest

import numpy as np

from lebanon_energy.data.simulation import FAMILIES, simulate_building, simulated_training
from lebanon_energy.evaluation.simulated_data import band, load_bands, scores
from lebanon_energy.models.global_model import SIMULATED, SIMULATED_SHARE, source_weights


class SimulatedDataTests(unittest.TestCase):
    def test_the_same_seed_gives_the_same_rows_and_another_seed_does_not(self):
        first, again, other = simulated_training(8, seed=5), simulated_training(8, seed=5), simulated_training(8, seed=6)
        for table, repeated in zip(first, again):
            np.testing.assert_array_equal(table, repeated)
        self.assertFalse(np.array_equal(first[1], other[1]))

    def test_adding_buildings_keeps_the_earlier_ones(self):
        few, more = simulated_training(2), simulated_training(3)
        np.testing.assert_array_equal(more[1][:len(few[1])], few[1])

    def test_every_family_gives_finite_varied_series(self):
        for number, family in enumerate(FAMILIES):
            shapes = []
            for index in range(3):
                series, _ = simulate_building(np.random.default_rng([number, index]), family)
                values = list(series.values())
                self.assertGreater(len(values), 24 * 55)
                self.assertTrue(all(math.isfinite(v) for v in values))
                scale = sum(map(abs, values)) / len(values)
                shapes.append([sum(v for s, v in series.items() if s.hour == h) / scale / len(values) for h in range(24)])
            self.assertGreater(np.abs(np.subtract(shapes[0], shapes[1])).max(), 0.001)
            self.assertGreater(np.abs(np.subtract(shapes[1], shapes[2])).max(), 0.001)

    def test_scaled_targets_stay_in_a_plausible_range(self):
        rows, targets = simulated_training(40)
        self.assertEqual(len(rows), len(targets))
        self.assertLess(max(map(abs, targets)), 40)
        self.assertTrue(0.6 < sum(map(abs, targets)) / len(targets) < 1.6)

    def test_simulated_buildings_carry_a_fixed_share_of_the_weight(self):
        counts = {"a": 100, "b": 900, SIMULATED: 5000}
        weights = source_weights(counts)
        totals = {name: weights[name] * count for name, count in counts.items()}
        self.assertAlmostEqual(totals[SIMULATED] / sum(totals.values()), SIMULATED_SHARE)
        self.assertAlmostEqual(totals["a"], totals["b"])
        self.assertAlmostEqual(sum(totals.values()), sum(counts.values()))

    def test_load_band_scores(self):
        cuts = load_bands(range(9))
        self.assertEqual(cuts, (3, 6))
        self.assertEqual([band(v, cuts) for v in (2.9, 3, 6)], ["low", "medium", "high"])
        perfect = scores([1, 4, 8], [1, 4, 8], cuts)
        self.assertEqual((perfect["band_precision"], perfect["band_recall"], perfect["band_f1"]), (1, 1, 1))
        self.assertLess(scores([1, 4, 8], [1, 1, 8], cuts)["band_f1"], 1)


if __name__ == "__main__":
    unittest.main()
