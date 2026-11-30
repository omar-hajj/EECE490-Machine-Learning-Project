"""Victron export conversion (time weighting, gaps, repeated clock hour) and the new-site helpers."""
from datetime import date, datetime, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lebanon_energy.data import victron
from lebanon_energy.evaluation.new_site import daily_totals

START = datetime(2026, 6, 1)


def reading(stamp, load, pv=0.0, state="Stopped"):
    return stamp, {"load_w": load, "pv_w": pv, "generator_state": state, "active_input": "Disconnected"}


class HourlyTests(unittest.TestCase):
    def test_time_weighted_mean_not_row_mean(self):
        # 1000 W for 45 minutes, then 3000 W for 15 minutes: the hour averages 1500 W, not 2000.
        stream = [reading(START + timedelta(minutes=m), 1000 if m < 45 else 3000) for m in range(0, 61)]
        rows, backwards = victron.hourly(iter(stream))
        self.assertEqual(backwards, [])
        self.assertAlmostEqual(rows[0]["load_w"], 1500)
        self.assertTrue(rows[0]["complete"])

    def test_gap_longer_than_hold_makes_the_hour_incomplete(self):
        rows, _ = victron.hourly(iter([reading(START, 1000), reading(START + timedelta(minutes=50), 1000),
                                       reading(START + timedelta(hours=1, minutes=1), 1000)]))
        # Readings hold 5 minutes at most: 00:00-00:05 and 00:50-00:55 are covered, the rest is a gap.
        self.assertAlmostEqual(rows[0]["coverage"], 10 / 60, places=3)
        self.assertFalse(rows[0]["complete"])

    def test_state_shares_and_split_across_hours(self):
        rows, _ = victron.hourly(iter([reading(START + timedelta(minutes=58), 1000, state="Running"),
                                       reading(START + timedelta(hours=1, minutes=2), 1000, state="Stopped")]))
        self.assertEqual([r["timestamp_local"][11:16] for r in rows], ["00:00", "01:00"])
        self.assertEqual(rows[0]["generator_state=Running"], 1.0)
        self.assertEqual(rows[1]["generator_state=Running"], 1.0)

    def test_repeated_clock_hour_is_flagged_and_excluded(self):
        hour = datetime(2026, 10, 24, 23)
        stream = [reading(hour + timedelta(minutes=m), 1000) for m in range(0, 60, 2)]
        stream += [reading(hour + timedelta(minutes=m), 1000) for m in range(0, 61, 2)]  # the clock went back an hour
        rows, backwards = victron.hourly(iter(stream))
        self.assertEqual(len(backwards), 1)
        flagged = next(r for r in rows if r["timestamp_local"] == hour.isoformat())
        self.assertTrue(flagged["repeated_clock_hour"])
        self.assertFalse(flagged["complete"])

    def test_stream_rows_reads_only_the_needed_cells(self):
        sheet = ('<worksheet><sheetData>'
                 '<row r="2"><c r="A2" t="inlineStr"><is><t>Asia/Beirut</t></is></c>'
                 '<c r="EG2" t="inlineStr"><is><t>AC Consumption L1</t></is></c><c r="ZZ2"><v>9</v></c></row>'
                 '<row r="4"><c r="A4" t="inlineStr"><is><t>2026-06-01 00:00:00</t></is></c><c r="EG4"><v>1528</v></c></row>'
                 '</sheetData></worksheet>')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "book.xlsx"
            with zipfile.ZipFile(path, "w") as book:
                book.writestr("xl/worksheets/sheet1.xml", sheet)
            rows = list(victron.stream_rows(path, chunk_bytes=37))
        self.assertEqual(rows, [(2, {"A": "Asia/Beirut", "EG": "AC Consumption L1"}),
                                (4, {"A": "2026-06-01 00:00:00", "EG": "1528"})])


class NewSiteHelperTests(unittest.TestCase):
    def test_daily_totals_keep_only_full_days(self):
        values = {START + timedelta(hours=h): 1.0 for h in range(36)}
        self.assertEqual(daily_totals(values), {date(2026, 6, 1): 24.0})


if __name__ == "__main__":
    unittest.main()
