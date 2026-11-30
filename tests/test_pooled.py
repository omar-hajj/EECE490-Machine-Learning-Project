"""Pooled model: per-site scaling and strict timing across sites."""
from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lebanon_energy.models import pooled

START = datetime(2026, 3, 2)


def site(level, days=30, start=START):
    return {start + timedelta(hours=h): level * (1 + 0.5 * ((h % 24) in range(8, 18))) for h in range(days * 24)}


class PooledTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(pooled.TEST_START)
        pooled.TEST_START.update({"big": START + timedelta(days=25), "small": START + timedelta(days=25)})

    def tearDown(self):
        pooled.TEST_START.clear()
        pooled.TEST_START.update(self.saved)

    def test_inputs_and_target_are_scaled_by_each_site(self):
        rows = pooled.feature_table({"big": site(100.0), "small": site(2.0)}, set())
        by_site = {}
        for name, stamp, values, target, scale in rows:
            by_site.setdefault(name, (values, target, scale))
        big, small = by_site["big"], by_site["small"]
        self.assertAlmostEqual(big[1], small[1])                  # same shape, so same scaled target
        self.assertAlmostEqual(big[0]["lag_24h"], small[0]["lag_24h"])
        self.assertAlmostEqual(big[2] / small[2], 50.0)          # scales differ by the size ratio
        self.assertEqual(big[0]["site"], "big")

    def test_pooled_forecast_never_learns_from_later_rows(self):
        series = {"big": site(100.0), "small": site(2.0, days=40, start=START - timedelta(days=10))}
        table = pooled.Table(pooled.feature_table(series, set()))
        seen = []

        class Recorder:
            def fit(self, matrix, target):
                seen.append(len(target))
                return self

            def predict(self, matrix):
                return [1.0] * len(matrix)

        day = START + timedelta(days=20)
        forecasts = table.forecast("big", day, day + timedelta(days=1), Recorder, pooled=True)
        cutoff = day.timestamp()
        allowed = int(((table.times < cutoff) & table.observed).sum())
        self.assertEqual(seen, [allowed])
        self.assertEqual(len(forecasts), 24)
        self.assertAlmostEqual(forecasts[day + timedelta(hours=12)], table.scale[table.sites == "big"][0])
        own = table.forecast("big", day, day + timedelta(days=1), Recorder, pooled=False)
        self.assertLess(seen[-1], allowed)                     # the per-site model sees only its own rows
        self.assertEqual(set(own), set(forecasts))


if __name__ == "__main__":
    unittest.main()
