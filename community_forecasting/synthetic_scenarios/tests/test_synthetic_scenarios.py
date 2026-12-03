import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_synthetic_scenarios as ss

class SyntheticScenarioTests(unittest.TestCase):
    def make_series(self, days=70):
        start = datetime(2025, 1, 1)
        out = {}
        for h in range(days * 24):
            ts = start + timedelta(hours=h)
            shape = 1 + .25 * np.exp(-((ts.hour - 8) / 2.2) ** 2) + .12 * np.exp(-((ts.hour - 19) / 3) ** 2)
            out[ts] = float((500 + 1.5 * ts.timetuple().tm_yday) * shape)
        return out

    def test_calibration_uses_only_pre_cutoff_values(self):
        series = self.make_series()
        cutoff = datetime(2025, 3, 1)
        before = ss.historical_uplift_factor(series, cutoff, "morning_surge", 1.0)
        changed = dict(series)
        for ts in changed:
            if ts >= cutoff:
                changed[ts] = 9_999_999
        after = ss.historical_uplift_factor(changed, cutoff, "morning_surge", 1.0)
        self.assertEqual(before, after)

    def test_scenario_changes_only_selected_hours(self):
        actual = np.arange(1.0, 25.0)
        hours = ss.SCENARIOS["morning_surge"]["hours"]
        changed = ss.apply_scenario(actual, hours, 1.2)
        self.assertEqual(set(np.where(~np.isclose(actual, changed))[0]), set(range(6, 11)))
        np.testing.assert_allclose(changed[:6], actual[:6])
        np.testing.assert_allclose(changed[11:], actual[11:])

    def test_upper_tail_strength_is_not_weaker_than_moderate(self):
        series = self.make_series()
        cutoff = datetime(2025, 3, 1)
        moderate = ss.historical_uplift_factor(series, cutoff, "morning_surge", .5)
        upper = ss.historical_uplift_factor(series, cutoff, "morning_surge", 1.0)
        self.assertGreaterEqual(upper["multiplier"], moderate["multiplier"])
        self.assertGreaterEqual(moderate["multiplier"], 1.0)
        self.assertGreaterEqual(moderate["historical_days"], ss.MIN_HISTORY_DAYS)

    def test_bad_input_rejected(self):
        with self.assertRaises(ValueError):
            ss.apply_scenario(np.ones(23), tuple(range(6, 11)), 1.2)

if __name__ == "__main__":
    unittest.main()
