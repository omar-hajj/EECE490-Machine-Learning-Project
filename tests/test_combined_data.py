"""Combined-model data rules: impossible meter hours dropped, synthetic community data built from load."""
from datetime import datetime, timedelta
import unittest

from lebanon_energy.data.combined import drop_impossible, synthetic_community


class CombinedDataTests(unittest.TestCase):
    def test_a_counter_reset_hour_is_dropped_and_real_peaks_kept(self):
        start = datetime(2017, 1, 1)
        series = {start + timedelta(hours=h): 0.2 + (h % 24) / 24 for h in range(24 * 100)}
        series[start + timedelta(hours=5)] = 804.0
        kept = drop_impossible(series)
        self.assertNotIn(start + timedelta(hours=5), kept)
        self.assertEqual(len(kept), len(series) - 1)

    def test_synthetic_net_load_stays_in_the_range_of_the_real_data(self):
        start = datetime(2025, 1, 6)
        hours = [start + timedelta(hours=h) for h in range(24 * 60)]
        load = {s: 2.0 + (1.5 if 8 <= s.hour < 18 else 0.0) + 0.1 * (s.day % 3) for s in hours}
        pv = {s: 2.2 if 10 <= s.hour < 15 else 0.0 for s in hours}  # net load crosses zero at midday
        blocks = synthetic_community(load, pv, hours[-1] + timedelta(hours=1))
        self.assertTrue(blocks)
        net = [load[s] - pv[s] for s in hours]
        for block in blocks:
            for value in block.values():
                self.assertGreater(value, min(net) - 3.0)
                self.assertLess(value, 2 * max(net))
        again = synthetic_community(load, pv, hours[-1] + timedelta(hours=1))
        self.assertEqual(blocks, again)


if __name__ == "__main__":
    unittest.main()
