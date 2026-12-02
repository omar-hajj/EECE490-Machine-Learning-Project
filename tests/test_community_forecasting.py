import importlib.util
import unittest
from datetime import datetime, timedelta
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_community_forecasting.py"
SPEC = importlib.util.spec_from_file_location("community_forecasting", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class CommunityForecastingTests(unittest.TestCase):
    def test_month_name_resolves_ambiguous_slash_timestamp(self):
        self.assertEqual(
            module.parse_timestamp("01/07/2025 00:00", expected_month=7),
            datetime(2025, 7, 1, 0, 0),
        )
        self.assertEqual(
            module.parse_timestamp("2/1/2025 0:00", expected_month=2),
            datetime(2025, 2, 1, 0, 0),
        )

    def test_aggregate_uses_common_timestamps_only(self):
        t0 = datetime(2025, 1, 1)
        a = {t0: 10.0, t0 + timedelta(hours=1): 20.0}
        b = {t0: 2.0}
        self.assertEqual(module.aggregate_series([a, b]), {t0: 12.0})

    def test_feature_requires_both_lags(self):
        t0 = datetime(2025, 1, 8)
        series = {
            t0 - timedelta(hours=24): 10.0,
            t0 - timedelta(hours=168): 7.0,
            t0: 12.0,
        }
        x = module.feature(t0, series)
        self.assertIsNotNone(x)
        self.assertEqual(x[168], 10.0)
        self.assertEqual(x[169], 7.0)
        self.assertIsNone(module.feature(t0 + timedelta(hours=1), series))

    def test_metrics_report_underforecast_bias_direction(self):
        result = module.metrics([10.0, 12.0], [9.0, 14.0])
        self.assertEqual(result["hours"], 2)
        self.assertEqual(result["mae_w"], 1.5)
        self.assertEqual(result["bias_w"], 0.5)
        self.assertEqual(result["underforecast_pct"], 50.0)


if __name__ == "__main__":
    unittest.main()
