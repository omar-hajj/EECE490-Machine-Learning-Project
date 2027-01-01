"""Inputs of the combined model: nothing after midnight is used, gaps are filled, the level follows the building."""
from datetime import datetime, timedelta
import unittest

from lebanon_energy.features.recent import FLAGS, KW_INPUTS, RecentInputs

START = datetime(2026, 1, 5)  # a Monday


def hourly(days, value):
    return {START + timedelta(hours=h): value(START + timedelta(hours=h)) for h in range(24 * days)}


class RecentInputsTests(unittest.TestCase):
    def test_no_input_uses_the_forecast_day_or_later(self):
        series = hourly(50, lambda s: 10 + s.hour + (s.day * 7) % 5)
        holidays = {(START + timedelta(days=16)).date()}
        for day in (8, 9, 16, 17, 23, 30, 40):
            issue = START + timedelta(days=day)
            past = {s: v for s, v in series.items() if s < issue}
            for hour in range(24):
                full, known = RecentInputs(series, holidays).features(issue + timedelta(hours=hour))
                only_past, _ = RecentInputs(past, holidays).features(issue + timedelta(hours=hour))
                self.assertEqual(full, only_past)
                self.assertLessEqual(known, issue)

    def test_every_model_input_is_present_even_with_gaps(self):
        series = hourly(12, lambda s: 5.0 + s.hour)
        for h in range(24):
            del series[START + timedelta(days=9, hours=h)]
        row, _ = RecentInputs(series, set()).features(START + timedelta(days=11, hours=6))
        self.assertTrue(set(KW_INPUTS) | set(FLAGS) | {"level_kw", "hour_of_week"} <= row.keys())
        self.assertEqual(row["lag_48h"], row["lag_24h"])  # two days ago is missing: yesterday stands in

    def test_no_row_without_yesterday(self):
        series = hourly(12, lambda s: 5.0)
        del series[START + timedelta(days=10, hours=6)]
        self.assertEqual(RecentInputs(series, set()).features(START + timedelta(days=11, hours=6)), (None, None))

    def test_similar_day_skips_the_weekend(self):
        series = hourly(22, lambda s: 100.0 if s.weekday() < 5 else 20.0)
        monday = START + timedelta(days=21, hours=9)
        row, _ = RecentInputs(series, set()).features(monday)
        self.assertEqual((row["lag_24h"], row["similar_day_1"]), (20.0, 100.0))

    def test_level_follows_a_lasting_change_and_has_a_floor(self):
        rise = hourly(80, lambda s: 10.0 if s < START + timedelta(days=40) else 30.0)
        row, _ = RecentInputs(rise, set()).features(START + timedelta(days=75))
        self.assertAlmostEqual(row["level_kw"], 30.0)
        closed = hourly(80, lambda s: 100.0 if s < START + timedelta(days=40) else 0.0)
        row, _ = RecentInputs(closed, set()).features(START + timedelta(days=75))
        self.assertGreater(row["level_kw"], 10.0)


if __name__ == "__main__":
    unittest.main()
