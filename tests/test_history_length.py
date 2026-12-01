"""Tests for the history-window comparison metrics."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lebanon_energy.evaluation.history_length import common_hours, score_history_window


class HistoryLengthMetricsTests(unittest.TestCase):
    def test_missing_upper_estimates_are_reported_as_unavailable(self):
        rows = {
            1: {"actual": 10.0, "point": 9.0, "upper": 11.0, "baseline": 8.0, "method": "ridge"},
            2: {"actual": 12.0, "point": 10.0, "upper": None, "baseline": 11.0, "method": "ridge"},
        }
        result = score_history_window(rows)
        self.assertEqual(result["point_hours"], 2)
        self.assertEqual(result["upper_hours"], 1)
        self.assertEqual(result["eligible_hours"], 2)
        self.assertEqual(result["upper_availability_fraction"], 0.5)
        self.assertEqual(result["upper_coverage_pct_when_available"], 100.0)

    def test_mae_and_baseline_improvement_use_same_available_points(self):
        rows = {
            1: {"actual": 10.0, "point": 9.0, "upper": 11.0, "baseline": 8.0, "method": "ridge"},
            2: {"actual": 20.0, "point": 18.0, "upper": 22.0, "baseline": 16.0, "method": "fallback"},
        }
        result = score_history_window(rows)
        self.assertEqual(result["mae_kw"], 1.5)
        self.assertEqual(result["baseline_mae_kw_same_available_hours"], 3.0)
        self.assertEqual(result["relative_mae_improvement_vs_baseline_pct"], 50.0)
        self.assertEqual(result["fallback_hours"], 1)

    def test_model_and_baseline_mae_use_identical_available_rows(self):
        rows = {
            1: {"actual": 10.0, "point": 8.0, "upper": 12.0, "baseline": None, "method": "ridge"},
            2: {"actual": 20.0, "point": None, "upper": None, "baseline": 18.0, "method": "unavailable"},
            3: {"actual": 30.0, "point": 27.0, "upper": 32.0, "baseline": 25.0, "method": "ridge"},
        }
        result = score_history_window(rows)
        self.assertEqual(result["point_hours"], 2)
        self.assertEqual(result["mae_kw"], 2.5)
        self.assertEqual(result["baseline_comparison_hours"], 1)
        self.assertEqual(result["point_mae_kw_same_baseline_hours"], 3.0)
        self.assertEqual(result["baseline_mae_kw_same_available_hours"], 5.0)
        self.assertEqual(result["relative_mae_improvement_vs_baseline_pct"], 40.0)
        self.assertEqual(result["point_nmae_pct_same_baseline_hours"], 10.0)
        self.assertEqual(result["baseline_nmae_pct_same_available_hours"], 100.0 / 6.0)

    def test_common_hours_intersects_available_timestamps(self):
        first = {1: {"point": 1}, 2: {"point": None}, 3: {"point": 3}}
        second = {1: {"point": 1}, 2: {"point": 2}, 3: {"point": None}}
        self.assertEqual(common_hours({14: first, 21: second}, (14, 21), "point"), {1})

    def test_non_finite_values_are_rejected(self):
        with self.assertRaises(ValueError):
            score_history_window({1: {"actual": 1.0, "point": float("nan")}})


if __name__ == "__main__":
    unittest.main()
