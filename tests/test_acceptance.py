"""Acceptance check (advice against the operator) and the comparison used by --verify-recorded."""
from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lebanon_energy.evaluation.acceptance import operator_table, outcome, verdict
from lebanon_energy.evaluation.final_test import compare

START = datetime(2026, 8, 3, 8)
CAPACITY = {"small": 100.0, "large": 300.0}


def hour(actual, needed, verdict_text):
    return {"actual_kw": str(actual), "needed_capacity_kw": str(needed), "verdict": verdict_text}


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.hours = [START + timedelta(hours=h) for h in range(4)]
        self.backtest = dict(zip(self.hours, [hour(80, 100, "right-sized"), hour(90, 100, "oversized"),
                                              hour(250, 300, "undersized"), hour(60, 100, "right-sized")]))
        self.operator = dict(zip(self.hours, ["large", "large", "large", "small"]))

    def test_rule_and_operator_shares_on_the_same_hours(self):
        result = outcome(self.backtest, self.hours, CAPACITY, self.operator)
        self.assertEqual((result["rule"]["undersized"], result["rule"]["oversized"]), (1, 1))
        # The operator ran 300 kW where 100 kW would do in three hours; never below the load.
        self.assertEqual((result["operator"]["undersized"], result["operator"]["oversized"]), (0, 2))
        self.assertAlmostEqual(result["operator"]["oversized_share"], 0.5)

    def test_verdict_needs_all_three_conditions(self):
        result = outcome(self.backtest, self.hours, CAPACITY, self.operator)
        failed = verdict(result, continuity=True)
        self.assertFalse(failed["A_undersized_at_most_1pct"])   # 1 of 4 hours undersized
        self.assertTrue(failed["B_less_oversizing_than_operator"])
        self.assertFalse(failed["passes"])
        safe = {h: v for h, v in self.backtest.items() if v["verdict"] != "undersized"}
        result = outcome(safe, list(safe), CAPACITY, self.operator)
        self.assertTrue(verdict(result, continuity=True)["passes"])
        self.assertFalse(verdict(result, continuity=False)["passes"])

    def test_operator_table_drops_mixed_and_idle_hours(self):
        rows = [{"timestamp_local": "2026-09-01T07:00:00", "configuration": "G1"},
                {"timestamp_local": "2026-09-01T08:00:00", "configuration": "mixed"},
                {"timestamp_local": "2026-09-01T09:00:00", "configuration": "none"}]
        self.assertEqual(operator_table(rows), {datetime(2026, 9, 1, 7): "G1"})


class VerifyComparisonTests(unittest.TestCase):
    def test_compare_reports_all_numbers_and_rejects_partial_structure(self):
        recorded = {"hours": 617, "point": {"ridge": {"nmae": 0.20, "name": "x"}}, "flag": True}
        repeated = {"hours": 617, "point": {"ridge": {"nmae": 0.21, "name": "x"}, "extra": {"nmae": 1}}, "flag": True}
        with self.assertRaises(ValueError):
            compare(recorded, repeated)
        del repeated['point']['extra']
        differences = compare(recorded, repeated)
        self.assertEqual(set(differences), {"/hours", "/point/ridge/nmae"})
        self.assertAlmostEqual(differences["/point/ridge/nmae"], 0.01)


if __name__ == "__main__":
    unittest.main()
