import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
import run_synthetic_augmentation as sa


class SyntheticAugmentationTests(unittest.TestCase):
    def make_series(self, days=42):
        start = datetime(2025, 1, 1)
        result = {}
        for h in range(days * 24):
            ts = start + timedelta(hours=h)
            # Positive, deterministic diurnal + day-to-day profile.
            result[ts] = 400 + 80 * np.sin(2 * np.pi * ts.hour / 24) + 2 * ts.day
        return result

    def test_daily_factors_do_not_use_future_values(self):
        series = self.make_series()
        cutoff = datetime(2025, 2, 5)
        before = sa.empirical_daily_factors(series, cutoff)
        mutated = dict(series)
        for ts in list(mutated):
            if ts >= cutoff:
                mutated[ts] = 1_000_000
        after = sa.empirical_daily_factors(mutated, cutoff)
        self.assertEqual(before, after)

    def test_candidate_blocks_end_before_cutoff(self):
        series = self.make_series()
        cutoff = datetime(2025, 2, 5)
        starts = sa.candidate_block_starts(series, cutoff)
        self.assertTrue(starts)
        for start in starts:
            self.assertLess(start + timedelta(hours=sa.BLOCK_HOURS - 1), cutoff)

    def test_synthetic_rows_are_reproducible_and_correct_shape(self):
        series = self.make_series()
        cutoff = datetime(2025, 2, 5)
        a = sa.make_synthetic_rows(series, cutoff, 120, 0.5, np.random.default_rng(7))
        b = sa.make_synthetic_rows(series, cutoff, 120, 0.5, np.random.default_rng(7))
        self.assertEqual(a[0].shape, (120, 170))
        self.assertEqual(a[1].shape, (120,))
        np.testing.assert_allclose(a[0], b[0])
        np.testing.assert_allclose(a[1], b[1])
        self.assertTrue(np.all(a[1] >= 0))
        self.assertEqual(a[2]["rows"], 120)


if __name__ == "__main__":
    unittest.main()
