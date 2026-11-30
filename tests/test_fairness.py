"""Fair-baseline helpers: the holiday-aware baseline and the served margin rule applied to it."""
from datetime import date, datetime, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lebanon_energy.evaluation.fairness import last_week_holiday_aware, with_margin

START = datetime(2026, 6, 1)  # a Monday


def series(days=40):
    return {START + timedelta(hours=h): float(h % 24 + 10 * ((h // 24) % 7)) for h in range(days * 24)}


class FairnessTests(unittest.TestCase):
    def test_holiday_aware_baseline_follows_the_model_rule(self):
        net = series()
        stamp = datetime(2026, 6, 24, 9)  # Wednesday; the Wednesday before is a holiday
        holidays = {date(2026, 6, 17)}
        self.assertEqual(last_week_holiday_aware(net, stamp, holidays), net[stamp - timedelta(days=14)])
        holiday = datetime(2026, 6, 17, 9)
        self.assertEqual(last_week_holiday_aware(net, holiday, holidays), net[datetime(2026, 6, 14, 9)])  # last Sunday
        self.assertEqual(last_week_holiday_aware(net, stamp, set()), net[stamp - timedelta(days=7)])

    def test_margin_uses_only_errors_known_at_midnight(self):
        net = series()
        point = {s: v - 5.0 for s, v in net.items()}  # always 5 below
        upper = with_margin(net, point, START + timedelta(days=8), START + timedelta(days=20), window_days=28, minimum_days=7)
        first = min(upper)
        self.assertEqual(first, START + timedelta(days=15))  # seven earlier days of errors are needed
        self.assertAlmostEqual(upper[first], net[first])      # margin = the 5 below, learned from the past
        self.assertNotIn(START + timedelta(days=14, hours=23), upper)


if __name__ == "__main__":
    unittest.main()
