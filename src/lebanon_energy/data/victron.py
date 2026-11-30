"""Hourly data from a Victron VRM "data export" workbook (the Souraya building log).

The export is one very large worksheet: three header rows (device, quantity,
unit), then one row per logged moment with every value the system reports.
Rows arrive at irregular intervals (about 1 to 60 seconds), so an hourly
average is time-weighted: each reading holds until the next one, for at most
MAX_HOLD_SECONDS. An hour is kept only when readings cover at least
MIN_COVERAGE of it; a gap in the logger is never filled.

The worksheet XML is about 4 GB, too large for a spreadsheet library, so it
is read as a stream and only the needed columns are parsed.

Quantities kept (column letters of this export, checked against its header):
  load_w   AC consumption L1 + L2 + L3 (EG, EH, EI): what the building used
  pv_w     PV AC-coupled on output L1 + L2 + L3 (ED, EE, EF)
  input_w  inverter input power 1 + 2 + 3 (AU, AV, AW): grid or generator
  battery_w  battery power (EP), positive = charging
  soc_pct  battery state of charge (ER)
  share of the hour on each active input (BJ) and with the generator running (FU)
  victron_day_forecast_wh  the system's own day-ahead consumption forecast (AH)
"""

import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import zipfile

MAX_HOLD_SECONDS = 300
MIN_COVERAGE = 0.95
COLUMNS = {
    "A": "timestamp", "EG": "load_l1", "EH": "load_l2", "EI": "load_l3",
    "ED": "pv_l1", "EE": "pv_l2", "EF": "pv_l3", "AU": "input_1", "AV": "input_2", "AW": "input_3",
    "EP": "battery_w", "ER": "soc_pct", "BJ": "active_input", "FU": "generator_state", "AH": "victron_day_forecast_wh",
}
EXPECTED_HEADER = {"EG": "AC Consumption L1", "EH": "AC Consumption L2", "EI": "AC Consumption L3",
                   "ED": "PV - AC-coupled on output L1", "AU": "Input power 1", "EP": "Battery Power",
                   "ER": "Battery SOC", "BJ": "Active input", "FU": "Generator state",
                   "AH": "Total (day-ahead) forecasted consumption"}
SUMS = {"load_w": ("load_l1", "load_l2", "load_l3"), "pv_w": ("pv_l1", "pv_l2", "pv_l3"),
        "input_w": ("input_1", "input_2", "input_3")}
AVERAGED = ("load_w", "pv_w", "input_w", "battery_w", "soc_pct")
CELL = re.compile(rb'<c r="(' + b"|".join(k.encode() for k in COLUMNS) + rb')(\d+)"[^>]*>(?:<is>)?<[tv][^>]*>([^<]*)<')
ROW_END = b"</row>"


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def inner_workbook(archive, cache_dir):
    """Extract the single .xlsx from the export ZIP once, into cache_dir (left untouched afterwards)."""
    with zipfile.ZipFile(archive) as outer:
        members = [m for m in outer.infolist() if m.filename.lower().endswith(".xlsx")]
        if len(members) != 1:
            raise ValueError("Expected exactly one workbook in the export archive")
        target = Path(cache_dir) / Path(members[0].filename).name
        if not target.is_file() or target.stat().st_size != members[0].file_size:
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            with outer.open(members[0]) as source, open(target, "wb") as sink:
                shutil.copyfileobj(source, sink, 1 << 22)
    return target


def stream_rows(workbook, chunk_bytes=1 << 26):
    """Yield {column letter: text} for each worksheet row, header rows included, in file order."""
    with zipfile.ZipFile(workbook) as book, book.open("xl/worksheets/sheet1.xml") as sheet:
        tail, current, values = b"", None, {}
        while True:
            chunk = sheet.read(chunk_bytes)
            data = tail + chunk
            cut = data.rfind(ROW_END) + len(ROW_END) if chunk else len(data)
            if cut < len(ROW_END) and chunk:
                tail = data
                continue
            for match in CELL.finditer(data, 0, cut):
                row = int(match.group(2))
                if row != current:
                    if current is not None:
                        yield current, values
                    current, values = row, {}
                values[match.group(1).decode()] = match.group(3).decode("utf-8", "replace")
            tail = data[cut:]
            if not chunk:
                break
        if current is not None:
            yield current, values


def readings(workbook):
    """(timestamp, values) for each data row, after checking the header names the expected quantities."""
    checked = False
    for row, values in stream_rows(workbook):
        if (values.get("A") or "").startswith("Asia/"):
            wrong = {k: values.get(k) for k, name in EXPECTED_HEADER.items() if not (values.get(k) or "").startswith(name)}
            if wrong:
                raise ValueError(f"Unexpected export layout: {wrong}")
            checked = True
            continue
        try:
            stamp = datetime.fromisoformat(values["A"])
        except (KeyError, ValueError):
            continue
        if not checked:
            raise ValueError("The quantity header row was not found before the data")
        parsed = {}
        for letter, name in COLUMNS.items():
            if letter == "A" or letter not in values:
                continue
            text = values[letter]
            if name in ("active_input", "generator_state"):
                parsed[name] = text
            else:
                try:
                    number = float(text)
                    if math.isfinite(number):
                        parsed[name] = number
                except ValueError:
                    pass
        for total, parts in SUMS.items():
            if all(part in parsed for part in parts):
                parsed[total] = math.fsum(parsed[part] for part in parts)
        yield stamp, parsed


def hourly(stream):
    """Time-weighted hourly means, coverage, state shares and clock checks from (timestamp, values) in file order."""
    buckets, backwards, previous = {}, [], None
    for stamp, values in stream:
        if previous is not None:
            step = (stamp - previous[0]).total_seconds()
            if step < 0:
                backwards.append((previous[0].isoformat(), stamp.isoformat()))
            elif step > 0:
                held = min(step, MAX_HOLD_SECONDS)
                start, remaining = previous[0], held
                while remaining > 0:
                    hour = start.replace(minute=0, second=0, microsecond=0)
                    part = min(remaining, (hour + timedelta(hours=1) - start).total_seconds())
                    entry = buckets.setdefault(hour, {"seconds": 0.0, "sums": {}, "weights": {}, "states": {}, "last": {}})
                    entry["seconds"] += part
                    for name in AVERAGED:
                        if name in previous[1]:
                            entry["sums"][name] = entry["sums"].get(name, 0.0) + previous[1][name] * part
                            entry["weights"][name] = entry["weights"].get(name, 0.0) + part
                    for name in ("active_input", "generator_state"):
                        if name in previous[1]:
                            key = (name, previous[1][name])
                            entry["states"][key] = entry["states"].get(key, 0.0) + part
                    if "victron_day_forecast_wh" in previous[1]:
                        entry["last"]["victron_day_forecast_wh"] = previous[1]["victron_day_forecast_wh"]
                    start, remaining = start + timedelta(seconds=part), remaining - part
        previous = (stamp, values)
    rows = []
    for hour, entry in sorted(buckets.items()):
        coverage = min(entry["seconds"] / 3600, 1.0)
        # More than an hour of readings in one clock hour means the clock repeated it (end of summer time).
        repeated = entry["seconds"] > 3600 * 1.02
        row = {"timestamp_local": hour.isoformat(), "coverage": round(coverage, 4),
               "complete": coverage >= MIN_COVERAGE and not repeated, "repeated_clock_hour": repeated}
        for name in AVERAGED:
            weight = entry["weights"].get(name, 0.0)
            row[name] = entry["sums"][name] / weight if weight >= 0.5 * entry["seconds"] and weight > 0 else None
        total = entry["seconds"] or 1.0
        for (name, state), seconds in entry["states"].items():
            row[f"{name}={state}"] = round(seconds / total, 4)
        row["victron_day_forecast_wh"] = entry["last"].get("victron_day_forecast_wh")
        rows.append(row)
    return rows, backwards


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, required=True, help="Building_log_....zip from the VRM portal")
    parser.add_argument("--site-id", default="souraya")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/new_sites"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    source_sha = file_sha256(args.archive)
    workbook = inner_workbook(args.archive, args.output_dir / "cache")
    rows, backwards = hourly(readings(workbook))
    columns = list(dict.fromkeys(key for row in rows for key in row))
    path = args.output_dir / f"{args.site_id}_hourly.csv"
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    complete = [row for row in rows if row["complete"]]
    report = {"site_id": args.site_id, "source_archive": args.archive.name, "source_sha256": source_sha,
              "hours": len(rows), "complete_hours": len(complete),
              "first_hour": rows[0]["timestamp_local"] if rows else None, "last_hour": rows[-1]["timestamp_local"] if rows else None,
              "max_hold_seconds": MAX_HOLD_SECONDS, "min_coverage": MIN_COVERAGE,
              "clock_went_backwards": backwards, "columns": columns,
              "source_unchanged": file_sha256(args.archive) == source_sha}
    (args.output_dir / f"{args.site_id}_hourly.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "columns"}, indent=2))


if __name__ == "__main__":
    main()
