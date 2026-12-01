"""Tests for the Azm early-morning warning diagnostic."""
import sys
from datetime import date, datetime
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from lebanon_energy.evaluation.morning_shift import build_daily_rows, score_morning_warning


class MorningShiftTests(unittest.TestCase):
    def test_precision_recall_and_missed_days(self):
        rows = [
            {"uplift_kw": 25, "risk_day": True},
            {"uplift_kw": 22, "risk_day": False},
            {"uplift_kw": 5, "risk_day": True},
            {"uplift_kw": 2, "risk_day": False},
        ]
        result = score_morning_warning(rows, 20)
        self.assertEqual(result["true_positive_days"], 1)
        self.assertEqual(result["false_positive_days"], 1)
        self.assertEqual(result["missed_risk_days"], 1)
        self.assertEqual(result["precision_pct"], 50.0)
        self.assertEqual(result["recall_pct"], 50.0)

    def test_even_count_reference_uses_conventional_median(self):
        day = date(2026, 6, 1)  # Monday
        raw = {
            date(2026, 5, 4): (datetime(2026, 5, 4, 6, 3), 100.0),
            date(2026, 5, 11): (datetime(2026, 5, 11, 6, 3), 80.0),
            date(2026, 5, 18): (datetime(2026, 5, 18, 6, 3), 110.0),
            date(2026, 5, 25): (datetime(2026, 5, 25, 6, 3), 90.0),
            day: (datetime(2026, 6, 1, 6, 3), 115.0),
        }
        forecasts = {
            datetime(2026, 6, 1, 7): {"actual": 12.0, "upper": 11.0},
            datetime(2026, 6, 1, 8): {"actual": 10.0, "upper": 11.0},
            datetime(2026, 6, 1, 9): {"actual": 10.0, "upper": 11.0},
        }
        rows = build_daily_rows(raw, forecasts)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["uplift_kw"], 20.0)  # 115 - median(80,90,100,110)
        self.assertTrue(rows[0]["risk_day"])

    def test_empty_period_has_undefined_precision_and_recall(self):
        result = score_morning_warning([], 10)
        self.assertEqual(result["days"], 0)
        self.assertIsNone(result["precision_pct"])
        self.assertIsNone(result["recall_pct"])

    def test_negative_threshold_is_rejected(self):
        with self.assertRaises(ValueError):
            score_morning_warning([], -1)


if __name__ == "__main__":
    unittest.main()
