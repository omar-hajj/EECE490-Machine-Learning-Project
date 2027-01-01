"""Coming-hour forecast: no future readings, clear refusals, and the day-ahead service left alone."""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import joblib
import numpy as np

from lebanon_energy.api.service import create_app
from lebanon_energy.features.look_alike import NAMES
from lebanon_energy.models.coming_hour import MINIMUM_DAYS, MODEL_FILE, TASK, forecast_coming_hour

NOW = datetime(2026, 8, 20, 14)


class SumOfInputs:
    """Changes when any input changes, so a leaked reading cannot go unnoticed."""

    def predict_scaled(self, rows):
        return rows["extra"][:, len(NAMES)] + 0.01 * rows["table"].sum(axis=1) + 0.01 * rows["extra"].sum(axis=1)


MODELS = {"test": SumOfInputs()}


def history(days=70, until=NOW):
    start = NOW.replace(hour=0) - timedelta(days=days)
    return {stamp: 50 + 10 * np.sin(h) + (20 if 8 <= stamp.hour < 18 else 0)
            for h in range(24 * (days + 1)) if (stamp := start + timedelta(hours=h)) < until}


def body(series, **extra):
    return {"readings": [{"timestamp_local": s.isoformat(), "net_kw": v} for s, v in series.items()], **extra}


class ComingHourTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app(coming_hour_models=MODELS))

    def test_later_readings_change_nothing(self):
        series = history()
        later = {**series, **{NOW + timedelta(hours=h): 9e5 for h in range(5)}}
        result = forecast_coming_hour(series, NOW, set(), MODELS)
        self.assertTrue(result["available"])
        self.assertEqual(result, forecast_coming_hour(later, NOW, set(), MODELS))
        self.assertEqual(result["latest_reading_kw"], series[NOW - timedelta(hours=1)])

    def test_earlier_hours_are_forecast_as_they_were_at_the_time(self):
        past = NOW - timedelta(hours=5)
        now = {r["timestamp_local"]: r for r in forecast_coming_hour(history(), NOW, set(), MODELS)["earlier_today"]}
        then = forecast_coming_hour(history(until=past), past, set(), MODELS)
        self.assertEqual(len(now), 14)
        self.assertAlmostEqual(now[past.isoformat()]["net_kw"], then["net_kw"], places=3)
        self.assertAlmostEqual(now[past.isoformat()]["net_upper_kw"], then["net_upper_kw"], places=3)

    def test_says_why_when_it_cannot_forecast(self):
        gap = history()
        del gap[NOW - timedelta(hours=1)]
        short = history(days=MINIMUM_DAYS - 1)
        for series, words in ((gap, "is missing"), (short, "Needs at least"), ({}, "No readings")):
            result = forecast_coming_hour(series, NOW, set(), MODELS)
            self.assertFalse(result["available"])
            self.assertIn(words, result["reason"])
        self.assertTrue(forecast_coming_hour(history(days=MINIMUM_DAYS), NOW, set(), MODELS)["available"])

    def test_endpoint_picks_the_smallest_sufficient_unit(self):
        units = [{"generator_id": "small", "usable_capacity_kw": 5}, {"generator_id": "large", "usable_capacity_kw": 900}]
        answer = self.client.post("/coming-hour", json=body(history(), generators=units))
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.json()["hour_local"], NOW.isoformat())
        self.assertEqual(answer.json()["generator"]["configurations"], [["large"]])
        self.assertFalse(answer.json()["operational_status"]["operational_use_allowed"])

    def test_endpoint_refuses_readings_from_the_hour_itself(self):
        late = body(history(), hour_local=(NOW - timedelta(hours=1)).isoformat())
        self.assertEqual(self.client.post("/coming-hour", json=late).status_code, 422)
        aware = {"readings": [{"timestamp_local": "2026-08-20T10:00:00+03:00", "net_kw": 1.0}]}
        self.assertEqual(self.client.post("/coming-hour", json=aware).status_code, 422)

    def test_missing_or_wrong_model_file_is_a_clear_503(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.dict(os.environ, {"AZM_MODEL_PATH": str(Path(folder) / "azm_bundle.joblib")}):
                client = TestClient(create_app())
                self.assertIn("missing", client.post("/coming-hour", json=body(history())).json()["detail"])
                joblib.dump({"task": "other", "models": MODELS}, Path(folder) / MODEL_FILE)
                self.assertEqual(client.post("/coming-hour", json=body(history())).status_code, 503)
                joblib.dump({"task": TASK, "models": MODELS}, Path(folder) / MODEL_FILE)
                self.assertEqual(client.post("/coming-hour", json=body(history())).status_code, 200)

    def test_saved_sites_hold_no_readings(self):
        from lebanon_energy.app import main
        with tempfile.TemporaryDirectory() as folder, patch.object(main, "SITE_LIBRARY", Path(folder) / "sites.json"):
            main.save_sites({"A": {"result": {"hourly": [{}]}, "coming_hour": {"earlier_today": [1]}, "saved": True}})
            self.assertEqual(json.loads(main.SITE_LIBRARY.read_text()), {"A": {"result": {"hourly": [{}]}, "saved": True}})


if __name__ == "__main__":
    unittest.main()
