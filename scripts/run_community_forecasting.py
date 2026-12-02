#!/usr/bin/env python3
"""Run the side experiment for mixed-consumer load forecasting in Lebanon.

Reads six private source ZIPs containing monthly XLSX files. The XLSX files are
parsed with Python's standard library (zipfile + XML); no raw measurements are
written to the tracked results. Only aggregate audits and forecast scores are
exported. Inputs remain private and must not be committed without permission.

Example:
  python community_forecasting/scripts/run_community_forecasting.py \
      --data-dir "data/community_private"
"""
from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import io
import json
import math
import posixpath
import re
import statistics
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

EXCEL_ORIGIN = datetime(1899, 12, 30)
MAR30 = date(2025, 3, 30)
FREEZE_START = datetime(2025, 4, 4, 19, 30)
FREEZE_END = datetime(2025, 4, 5, 4, 0)
TUNE_ALPHAS = [0.1, 1, 10, 100, 300, 1000]

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}

SITES = {
    "Household1": {"category": "residential", "archive_key": "household1data"},
    "Household3": {"category": "residential", "archive_key": "household3data"},
    "Industrial 1": {"category": "industrial", "archive_key": "industrial1data"},
    "Industrial 2": {"category": "industrial", "archive_key": "industrial2data"},
    "Industrial 3": {"category": "industrial", "archive_key": "industrial3data"},
    "Municipality": {"category": "municipality", "archive_key": "municipalitydata"},
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def excel_month_from_filename(filename: str) -> int | None:
    months = {m.lower(): i for i, m in enumerate(
        ["", "January", "February", "March", "April", "May", "June",
         "July", "August", "September", "October", "November", "December"]
    ) if m}
    low = filename.lower()
    for name, number in months.items():
        if re.search(rf"\b{re.escape(name)}\s+202[45]\b", low):
            return number
    return None


def parse_timestamp(value: str | float | int, expected_month: int | None) -> datetime:
    if isinstance(value, (int, float)):
        return EXCEL_ORIGIN + timedelta(days=float(value))
    s = str(value).strip()
    try:
        return EXCEL_ORIGIN + timedelta(days=float(s))
    except ValueError:
        pass
    formats = [
        "%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M",
        "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S",
        "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
    ]
    candidates = []
    for fmt in formats:
        try:
            candidates.append(datetime.strptime(s, fmt))
        except ValueError:
            continue
    if expected_month is not None:
        matching = [x for x in candidates if x.month == expected_month]
        if matching:
            return matching[0]
    if candidates:
        return candidates[0]
    raise ValueError(f"Unsupported timestamp value: {value!r}")


def _first_sheet_path(xlsx: zipfile.ZipFile) -> str:
    workbook = ET.fromstring(xlsx.read("xl/workbook.xml"))
    sheet = workbook.find("m:sheets/m:sheet", NS)
    if sheet is None:
        return "xl/worksheets/sheet1.xml"
    rel_id = sheet.attrib.get("{" + NS["r"] + "}id")
    rels = ET.fromstring(xlsx.read("xl/_rels/workbook.xml.rels"))
    for relation in rels.findall("rel:Relationship", NS):
        if relation.attrib.get("Id") == rel_id:
            return posixpath.normpath(posixpath.join("xl", relation.attrib["Target"]))
    return "xl/worksheets/sheet1.xml"


def _shared_strings(xlsx: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in xlsx.namelist():
        return []
    root = ET.fromstring(xlsx.read("xl/sharedStrings.xml"))
    return ["".join(t.text or "" for t in item.findall(".//m:t", NS))
            for item in root.findall("m:si", NS)]


def _column_number(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha())
    value = 0
    for ch in letters.upper():
        value = value * 26 + ord(ch) - 64
    return value


def read_xlsx_bytes(data: bytes, inner_filename: str) -> tuple[list[str], list[tuple[datetime, list[float | None]]]]:
    """Read the first worksheet's five source columns without third-party XLSX libs."""
    with zipfile.ZipFile(io.BytesIO(data)) as xlsx:
        shared = _shared_strings(xlsx)
        sheet_path = _first_sheet_path(xlsx)
        root = ET.fromstring(xlsx.read(sheet_path))
        raw_rows: list[list[str | None]] = []
        for row in root.findall(".//m:sheetData/m:row", NS):
            cells: dict[int, str | None] = {}
            for cell in row.findall("m:c", NS):
                col = _column_number(cell.attrib.get("r", ""))
                if col < 1 or col > 5:
                    continue
                typ = cell.attrib.get("t")
                if typ == "inlineStr":
                    value = "".join(t.text or "" for t in cell.findall(".//m:t", NS))
                else:
                    node = cell.find("m:v", NS)
                    value = node.text if node is not None else None
                    if typ == "s" and value is not None:
                        value = shared[int(value)]
                cells[col] = value
            raw_rows.append([cells.get(i) for i in range(1, 6)])
    if not raw_rows:
        return [], []
    header = [str(x or "") for x in raw_rows[0]]
    expected_month = excel_month_from_filename(inner_filename)
    output = []
    for row_num, row in enumerate(raw_rows[1:], start=2):
        if not row or row[0] in (None, ""):
            continue
        ts = parse_timestamp(row[0], expected_month)
        nums: list[float | None] = []
        for cell in row[1:5]:
            if cell in (None, ""):
                nums.append(None)
            else:
                try:
                    nums.append(float(cell))
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Non-numeric source value in {inner_filename}, row {row_num}") from exc
        while len(nums) < 4:
            nums.append(None)
        output.append((ts, nums))
    return header, output


def locate_archives(data_dir: Path) -> dict[str, Path]:
    candidates = [p for p in data_dir.glob("*.zip") if p.is_file()]
    normalized = {p: re.sub(r"[^a-z0-9]", "", p.stem.lower()) for p in candidates}
    result = {}
    for site, spec in SITES.items():
        matches = [p for p, n in normalized.items() if n.startswith(spec["archive_key"])]
        if len(matches) != 1:
            raise FileNotFoundError(
                f"Expected exactly one ZIP matching {spec['archive_key']} in {data_dir}; found: "
                + ", ".join(p.name for p in matches)
            )
        result[site] = matches[0]
    return result


def load_all_sources(data_dir: Path):
    archives = locate_archives(data_dir)
    records: list[dict] = []
    workbook_audit: list[dict] = []
    input_hashes = {}
    for site, archive_path in archives.items():
        input_hashes[site] = {"filename": archive_path.name, "sha256": sha256_file(archive_path)}
        with zipfile.ZipFile(archive_path) as archive:
            xlsx_names = sorted(n for n in archive.namelist() if n.lower().endswith(".xlsx"))
            if not xlsx_names:
                raise ValueError(f"No XLSX files found in {archive_path.name}")
            for name in xlsx_names:
                header, rows = read_xlsx_bytes(archive.read(name), name)
                expected_header = ["Time", "Load power (w)", "Grid power (w)", "PV power (w)", "Battery power (w)"]
                if header != expected_header:
                    raise ValueError(f"Unexpected columns in {name}: {header!r}")
                stamps = [t for t, _ in rows]
                diffs = [int((stamps[i] - stamps[i-1]).total_seconds() / 60)
                         for i in range(1, len(stamps))]
                miss = [sum(v[i] is None for _, v in rows) for i in range(4)]
                workbook_audit.append({
                    "site": site, "category": SITES[site]["category"],
                    "workbook": Path(name).name, "rows": len(rows),
                    "first_timestamp": min(stamps).isoformat() if stamps else "",
                    "last_timestamp": max(stamps).isoformat() if stamps else "",
                    "duplicate_timestamps": len(stamps) - len(set(stamps)),
                    "missing_load": miss[0], "missing_grid": miss[1],
                    "missing_pv": miss[2], "missing_battery": miss[3],
                    "intervals_minutes": dict(Counter(diffs)),
                    "headers": header,
                })
                for ts, values in rows:
                    records.append({
                        "site": site, "category": SITES[site]["category"],
                        "timestamp": ts, "load_w": values[0],
                        "grid_w": values[1], "pv_w": values[2], "battery_w": values[3],
                    })
    return records, workbook_audit, input_hashes


def hourly_series(records: list[dict]):
    half_hour: dict[str, dict[datetime, float]] = defaultdict(dict)
    for r in records:
        ts = r["timestamp"]
        # Drop the DST-transition date for every source. The municipality logger
        # changes clock at a different local time from the other five sources.
        if ts.date() == MAR30:
            continue
        if r["site"] == "Household3" and FREEZE_START <= ts <= FREEZE_END:
            continue
        if r["load_w"] is not None:
            half_hour[r["site"]][ts] = float(r["load_w"])
    hourly: dict[str, dict[datetime, float]] = {}
    for site, source in half_hour.items():
        by_hour: dict[datetime, dict[int, float]] = defaultdict(dict)
        for ts, load in source.items():
            start = ts.replace(minute=0, second=0, microsecond=0)
            by_hour[start][ts.minute] = load
        hourly[site] = {}
        for start, slots in by_hour.items():
            if set(slots) == {0, 30}:
                hourly[site][start] = (slots[0] + slots[30]) / 2.0
    return hourly


def restrict(series: dict[datetime, float], start=datetime(2025, 1, 1), end=datetime(2025, 6, 1)):
    return {t: v for t, v in series.items() if start <= t < end}


def aggregate_series(series_list: list[dict[datetime, float]]):
    common = set.intersection(*(set(s) for s in series_list))
    return {t: sum(s[t] for s in series_list) for t in common}


def feature(ts: datetime, series: dict[datetime, float]):
    lag24 = ts - timedelta(hours=24)
    lag168 = ts - timedelta(hours=168)
    if lag24 not in series or lag168 not in series:
        return None
    x = np.zeros(170, dtype=float)
    x[ts.weekday() * 24 + ts.hour] = 1.0
    x[168] = series[lag24]
    x[169] = series[lag168]
    return x


_FEATURE_CACHE = {}
_PREDICTION_CACHE = {}

def _cached_features(series: dict[datetime, float]):
    key = id(series)
    cached = _FEATURE_CACHE.get(key)
    if cached is not None and cached[0] is series:
        return cached[1], cached[2], cached[3]
    valid_times = []
    xs, ys = [], []
    for ts in sorted(series):
        x = feature(ts, series)
        if x is not None:
            valid_times.append(ts)
            xs.append(x)
            ys.append(series[ts])
    X_all = np.vstack(xs) if xs else np.empty((0, 170))
    y_all = np.asarray(ys, dtype=float)
    _FEATURE_CACHE[key] = (series, valid_times, X_all, y_all)
    return valid_times, X_all, y_all


def training_rows(series: dict[datetime, float], cutoff: datetime):
    valid_times, X_all, y_all = _cached_features(series)
    stop = bisect.bisect_left(valid_times, cutoff)
    return X_all[:stop], y_all[:stop]


def forecast_day(series: dict[datetime, float], target_day: date, alpha: float):
    cache_key = (id(series), target_day, float(alpha))
    if cache_key in _PREDICTION_CACHE:
        return _PREDICTION_CACHE[cache_key]
    target_times = [datetime.combine(target_day, time(hour=h)) for h in range(24)]
    if any(ts not in series for ts in target_times):
        _PREDICTION_CACHE[cache_key] = None
        return None
    valid_times, X_all, y_all = _cached_features(series)
    index = {t: i for i, t in enumerate(valid_times)}
    try:
        X_test = np.vstack([X_all[index[t]] for t in target_times])
    except KeyError:
        _PREDICTION_CACHE[cache_key] = None
        return None
    X_train, y_train = training_rows(series, datetime.combine(target_day, time.min))
    if len(y_train) < 168:
        _PREDICTION_CACHE[cache_key] = None
        return None
    model = make_pipeline(StandardScaler(), Ridge(alpha=alpha))
    model.fit(X_train, y_train)
    ridge = model.predict(X_test)
    actual = np.asarray([series[t] for t in target_times], dtype=float)
    baseline = np.asarray([series[t - timedelta(hours=168)] for t in target_times], dtype=float)
    result = {"actual": actual, "ridge": ridge, "baseline": baseline}
    _PREDICTION_CACHE[cache_key] = result
    return result


def month_forecasts(series: dict[datetime, float], month: int, alpha: float):
    days = sorted({t.date() for t in series if t.year == 2025 and t.month == month})
    out = []
    for day in days:
        result = forecast_day(series, day, alpha)
        if result is not None:
            out.append((day, result))
    return out


def flat(data, key):
    return np.concatenate([row[key] for _, row in data]) if data else np.array([], dtype=float)


def metrics(actual, prediction):
    actual = np.asarray(actual, dtype=float)
    prediction = np.asarray(prediction, dtype=float)
    error = prediction - actual
    mae = float(np.mean(np.abs(error)))
    return {
        "hours": int(len(actual)),
        "mae_w": mae,
        "rmse_w": float(np.sqrt(np.mean(error ** 2))),
        "wape_pct": float(np.sum(np.abs(error)) / np.sum(np.abs(actual)) * 100),
        "bias_w": float(np.mean(error)),
        "underforecast_pct": float(np.mean(prediction < actual) * 100),
    }


def tune_alpha(series: dict[datetime, float]):
    scores = {}
    for alpha in TUNE_ALPHAS:
        april = month_forecasts(series, 4, alpha)
        actual = flat(april, "actual")
        prediction = flat(april, "ridge")
        baseline = flat(april, "baseline")
        score = metrics(actual, prediction)
        score["days"] = len(april)
        score["baseline_wape_pct"] = metrics(actual, baseline)["wape_pct"]
        scores[str(alpha)] = score
    chosen = min(TUNE_ALPHAS, key=lambda a: scores[str(a)]["wape_pct"])
    return float(chosen), scores


def summarize_forecasts(april, may):
    apr_actual = flat(april, "actual")
    apr_ridge = flat(april, "ridge")
    apr_baseline = flat(april, "baseline")
    margin = max(0.0, float(np.quantile(apr_actual - apr_ridge, 0.90)))
    may_actual = flat(may, "actual")
    may_ridge = flat(may, "ridge")
    may_baseline = flat(may, "baseline")
    return {
        "validation": {
            "days": len(april), "hours": int(len(apr_actual)),
            "ridge": metrics(apr_actual, apr_ridge),
            "baseline": metrics(apr_actual, apr_baseline),
            "calibrated_margin_p90_w": margin,
            "upper_coverage_pct": float(np.mean(apr_actual <= apr_ridge + margin) * 100),
        },
        "test": {
            "days": len(may), "hours": int(len(may_actual)),
            "ridge": metrics(may_actual, may_ridge),
            "baseline": metrics(may_actual, may_baseline),
            "calibrated_margin_from_april_w": margin,
            "ridge_upper_coverage_pct": float(np.mean(may_actual <= may_ridge + margin) * 100),
        },
    }


def bottom_up_day(site_series, target_day, alpha):
    components = [forecast_day(s, target_day, alpha) for s in site_series]
    if any(p is None for p in components):
        return None
    return {
        "actual": sum((p["actual"] for p in components), np.zeros(24)),
        "ridge": sum((p["ridge"] for p in components), np.zeros(24)),
        "baseline": sum((p["baseline"] for p in components), np.zeros(24)),
    }


def month_bottom_up(site_series, month, alpha):
    total = aggregate_series(site_series)
    days = sorted({t.date() for t in total if t.year == 2025 and t.month == month})
    results = []
    for day in days:
        p = bottom_up_day(site_series, day, alpha)
        if p is not None:
            results.append((day, p))
    return results


def series_monthly_mean(series, month):
    values = [v for t, v in series.items() if t.year == 2025 and t.month == month]
    return float(np.mean(values)) if values else None


def percentile(values, q):
    return float(np.quantile(np.asarray(values, dtype=float), q)) if values else None


def write_csv(path: Path, headers: list[str], rows: list[list]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)


def run(data_dir: Path, output_dir: Path):
    records, workbook_audit, input_hashes = load_all_sources(data_dir)
    hourly = hourly_series(records)
    site_names = list(SITES)

    # Site-level summary: source data are W. Keep only summary statistics in
    # tracked results; never export individual timestamps/readings.
    audit_rows = []
    site_summary = {}
    for site in site_names:
        raw = [r["load_w"] for r in records if r["site"] == site and r["load_w"] is not None]
        raw_sorted = sorted(raw)
        flags = []
        if site == "Household1":
            flags.append("project data-provenance notes Feb/Mar 2025 duplicate Household 2; Household 2 is not in this experiment")
        if site in ("Industrial 2", "Industrial 3"):
            flags.append("low typical readings and strong correlation with other industrial traces; included in full six-source total but possible submeter/overlap sensitivity")
        if site == "Municipality":
            flags.append("DST clock transition occurs at a different local time; March 30 excluded")
            flags.append("large monthly level shifts; interpret cautiously")
        if site == "Household3":
            flags.append("known frozen interval masked; 10 hourly bins become incomplete")
        months = sorted({(r["timestamp"].year, r["timestamp"].month)
                         for r in records if r["site"] == site})
        ts = [r["timestamp"] for r in records if r["site"] == site]
        audit = {
            "category": SITES[site]["category"], "raw_rows": len(raw),
            "months": len(months), "first": min(ts).isoformat(), "last": max(ts).isoformat(),
            "min_w": min(raw_sorted), "p01_w": percentile(raw_sorted, .01),
            "median_w": percentile(raw_sorted, .50), "mean_w": float(np.mean(raw)),
            "p99_w": percentile(raw_sorted, .99), "max_w": max(raw_sorted),
            "zero_pct": float(np.mean(np.asarray(raw) == 0) * 100),
            "under_1w_pct": float(np.mean(np.asarray(raw) < 1) * 100),
            "under_10w_pct": float(np.mean(np.asarray(raw) < 10) * 100),
            "hourly_complete_after_rules": len(hourly[site]),
            "flags": "; ".join(flags),
        }
        site_summary[site] = audit
        audit_rows.append([site, audit["category"], audit["raw_rows"], audit["months"],
                           audit["first"], audit["last"], audit["min_w"], audit["p01_w"],
                           audit["median_w"], audit["mean_w"], audit["p99_w"], audit["max_w"],
                           audit["zero_pct"], audit["under_1w_pct"], audit["under_10w_pct"],
                           audit["hourly_complete_after_rules"], audit["flags"]])

    # Workbook audit contains only counts and time boundaries, not readings.
    workbook_rows = []
    for a in workbook_audit:
        workbook_rows.append([a["site"], a["workbook"], a["rows"], a["first_timestamp"],
                              a["last_timestamp"], a["duplicate_timestamps"], a["missing_load"],
                              a["missing_grid"], a["missing_pv"], a["missing_battery"],
                              json.dumps(a["intervals_minutes"], sort_keys=True)])

    # Prepare common Jan-May model series.
    restricted = {s: restrict(hourly[s]) for s in site_names}
    screened_sites = ["Household1", "Household3", "Industrial 1", "Municipality"]
    no_municipality_sites = ["Household1", "Household3", "Industrial 1"]
    residential = aggregate_series([restricted["Household1"], restricted["Household3"]])
    industrial_all = aggregate_series([restricted["Industrial 1"], restricted["Industrial 2"],
                                       restricted["Industrial 3"]])
    industrial1 = restricted["Industrial 1"]
    municipality = restricted["Municipality"]
    all_category_series = [residential, industrial_all, municipality]
    screened_category_series = [residential, industrial1, municipality]
    screened_total = aggregate_series([restricted[s] for s in screened_sites])
    screened_no_municipality = aggregate_series([restricted[s] for s in no_municipality_sites])
    all_six_total = aggregate_series([restricted[s] for s in site_names])

    # Tune separately on each aggregate target using April only. The full
    # six-source aggregate is the primary community definition; screened sets
    # are sensitivity analyses. May remains held out for every comparison.
    chosen_alpha_all, tuning_all = tune_alpha(all_six_total)
    chosen_alpha_screened, tuning_screened = tune_alpha(screened_total)
    chosen_alpha_three, tuning_three = tune_alpha(screened_no_municipality)

    def direct_result(series, alpha):
        return summarize_forecasts(month_forecasts(series, 4, alpha),
                                   month_forecasts(series, 5, alpha))

    def bottom_result(components, alpha):
        return summarize_forecasts(month_bottom_up(components, 4, alpha),
                                   month_bottom_up(components, 5, alpha))

    forecast_results = {
        "all_six_sources_direct": direct_result(all_six_total, chosen_alpha_all),
        "all_six_sources_bottom_up": bottom_result([restricted[s] for s in site_names], chosen_alpha_all),
        "all_six_category_level_sum": bottom_result(all_category_series, chosen_alpha_all),
        "screened_four_source_direct": direct_result(screened_total, chosen_alpha_screened),
        "screened_four_source_bottom_up": bottom_result([restricted[s] for s in screened_sites], chosen_alpha_screened),
        "screened_four_source_category_level_sum": bottom_result(screened_category_series, chosen_alpha_screened),
        "three_source_without_municipality_direct": direct_result(screened_no_municipality, chosen_alpha_three),
        "three_source_without_municipality_bottom_up": bottom_result(
            [restricted[s] for s in no_municipality_sites], chosen_alpha_three),
        "residential_category": direct_result(residential, chosen_alpha_all),
        "industrial_category_all_three": direct_result(industrial_all, chosen_alpha_all),
        "industrial1_category": direct_result(industrial1, chosen_alpha_all),
        "industrial2_sensitivity": direct_result(restricted["Industrial 2"], chosen_alpha_all),
        "industrial3_sensitivity": direct_result(restricted["Industrial 3"], chosen_alpha_all),
        "municipality_category": direct_result(municipality, chosen_alpha_all),
        "household1": direct_result(restricted["Household1"], chosen_alpha_all),
        "household3": direct_result(restricted["Household3"], chosen_alpha_all),
    }

    # Industrial meter overlap diagnostic (Jan-May hourly values).
    corr = {}
    for left, right in [("Industrial 1", "Industrial 2"),
                        ("Industrial 1", "Industrial 3"),
                        ("Industrial 2", "Industrial 3")]:
        common = sorted(set(restricted[left]) & set(restricted[right]))
        x = np.asarray([restricted[left][t] for t in common])
        y = np.asarray([restricted[right][t] for t in common])
        corr[f"{left} vs {right}"] = {
            "pearson_correlation": float(np.corrcoef(x, y)[0, 1]),
            "hours": int(len(common)),
            "right_median_w": float(np.median(y)),
            "right_under_1w_pct": float(np.mean(y < 1) * 100),
            "right_under_10w_pct": float(np.mean(y < 10) * 100),
        }

    monthly_means = {}
    monthly_rows = []
    for site in site_names:
        monthly_means[site] = {}
        for m in range(1, 6):
            value = series_monthly_mean(hourly[site], m)
            monthly_means[site][f"2025-{m:02d}"] = value
            monthly_rows.append([site, SITES[site]["category"], f"2025-{m:02d}", value])
    monthly_means["Residential category total"] = {
        f"2025-{m:02d}": series_monthly_mean(residential, m) for m in range(1, 6)
    }
    monthly_means["Industrial category total (all three)"] = {
        f"2025-{m:02d}": series_monthly_mean(industrial_all, m) for m in range(1, 6)
    }
    monthly_means["Screened four-source total"] = {
        f"2025-{m:02d}": series_monthly_mean(screened_total, m) for m in range(1, 6)
    }
    monthly_means["All six sources total"] = {
        f"2025-{m:02d}": series_monthly_mean(all_six_total, m) for m in range(1, 6)
    }
    for name in ["Residential category total", "Industrial category total (all three)",
                 "Screened four-source total", "All six sources total"]:
        for month, value in monthly_means[name].items():
            monthly_rows.append([name, "aggregate", month, value])

    # The May test period is a held-out month inside this side experiment. It is
    # not a newly collected cohort and overlaps with prior project-wide data use.
    mar_gaps = {}
    for site in site_names:
        dts = sorted(r["timestamp"] for r in records if r["site"] == site)
        mar_gaps[site] = [
            {"from": dts[i-1].isoformat(), "to": dts[i].isoformat(),
             "gap_minutes": (dts[i]-dts[i-1]).total_seconds()/60}
            for i in range(1, len(dts))
            if dts[i].date() == MAR30 and (dts[i]-dts[i-1]).total_seconds() > 1800
        ]

    summary = {
        "experiment": "Community-level mixed-consumer aggregate forecasting (side experiment)",
        "community_definition": "Per user confirmation, the six supplied consumer datasets belong to the same community. The source workbooks do not contain feeder/topology identifiers, so this grouping is attributed to the user's confirmation rather than independently inferred from the measurements.",
        "raw_sources": site_names,
        "categories": {s: SITES[s]["category"] for s in site_names},
        "source_rows": len(records),
        "source_workbooks": len(workbook_audit),
        "input_archives": input_hashes,
        "source_units": "W (source headers); forecast target is load power, not energy and not net load",
        "sampling": "30-minute source readings; hourly target is mean of the two half-hour readings; incomplete hours excluded",
        "time_window": {"development": "2025-01-01 through 2025-03-31",
                        "validation": "2025-04-01 through 2025-04-30",
                        "test": "2025-05-01 through 2025-05-31"},
        "test_caveat": "May is held out within this side experiment, but the source data have been used elsewhere in the wider project; this is not a fresh independent cohort.",
        "method": {
            "baseline": "same hour previous week (lag 168 hours)",
            "model": "Ridge regression; 168 hour-of-week indicators plus lag 24h and lag 168h",
            "alpha_grid": TUNE_ALPHAS,
            "selected_alpha": chosen_alpha_all,
            "selection": "lowest April rolling-origin WAPE on the full six-source aggregate; separate April-only selections are also made for screened sensitivity aggregates",
            "forecast_protocol": "rolling next-day forecasts; refit at each issue date using data through the previous day",
            "upper_estimate": "nonnegative 90th percentile of April actual-minus-forecast residuals, then applied unchanged to May",
        },
        "cleaning": {
            "dst": "Entire 2025-03-30 excluded for all sites because source clock transitions occur at different local times (the five non-municipality sites jump near midnight; municipality jumps at 06:00).",
            "household3_freeze": "Household3 readings from 2025-04-04 19:30 through 2025-04-05 04:00 masked as a known meter freeze; incomplete hours excluded.",
            "suspicious_industrial_sites": "Industrial 2 and Industrial 3 retained for a six-source sensitivity only; not counted as independent sites in the screened total due implausibly low medians and high correlation with Industrial 1 / each other.",
        },
        "site_quality": site_summary,
        "industrial_overlap": corr,
        "dst_transition_gaps": mar_gaps,
        "monthly_mean_load_w": monthly_means,
        "alpha_tuning": {
            "all_six_sources": {"selected_alpha": chosen_alpha_all, "scores": tuning_all},
            "screened_four_source": {"selected_alpha": chosen_alpha_screened, "scores": tuning_screened},
            "three_source_without_municipality": {"selected_alpha": chosen_alpha_three, "scores": tuning_three},
        },
        "forecast_results": forecast_results,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "community_forecasting_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    write_csv(output_dir / "site_audit_summary.csv",
              ["site", "category", "raw_rows", "months", "first", "last", "min_w", "p01_w",
               "median_w", "mean_w", "p99_w", "max_w", "zero_pct", "under_1w_pct",
               "under_10w_pct", "hourly_complete_after_rules", "flags"], audit_rows)
    write_csv(output_dir / "workbook_audit_counts.csv",
              ["site", "workbook", "rows", "first_timestamp", "last_timestamp", "duplicate_timestamps",
               "missing_load", "missing_grid", "missing_pv", "missing_battery", "intervals_minutes"],
              workbook_rows)
    write_csv(output_dir / "monthly_mean_load_w.csv",
              ["site_or_aggregate", "category", "month", "mean_load_w"], monthly_rows)
    tuning_rows = []
    for target_name, tuning_result in [("all_six_sources", tuning_all),
                                       ("screened_four_source", tuning_screened),
                                       ("three_source_without_municipality", tuning_three)]:
        for alpha, result in tuning_result.items():
            tuning_rows.append([target_name, alpha, result["days"], result["hours"], result["mae_w"],
                                result["wape_pct"], result["baseline_wape_pct"]])
    write_csv(output_dir / "alpha_tuning.csv",
              ["target", "alpha", "validation_days", "validation_hours", "ridge_mae_w",
               "ridge_wape_pct", "baseline_wape_pct"], tuning_rows)

    score_rows = []
    for analysis_name, result in forecast_results.items():
        for phase in ("validation", "test"):
            p = result[phase]
            for model_name in ("ridge", "baseline"):
                m = p[model_name]
                score_rows.append([analysis_name, phase, model_name, p.get("days"), m["hours"],
                                   m["mae_w"], m["rmse_w"], m["wape_pct"], m["bias_w"],
                                   m["underforecast_pct"],
                                   p.get("calibrated_margin_p90_w", p.get("calibrated_margin_from_april_w")),
                                   p.get("ridge_upper_coverage_pct", p.get("upper_coverage_pct"))
                                   if model_name == "ridge" else ""])
    write_csv(output_dir / "forecast_scores.csv",
              ["analysis", "period", "model", "days", "hours", "mae_w", "rmse_w", "wape_pct",
               "bias_w", "underforecast_pct", "ridge_calibration_margin_w", "ridge_upper_coverage_pct"],
              score_rows)

    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True,
                        help="Folder containing the six private dataset ZIPs")
    parser.add_argument("--output-dir", type=Path,
                        default=Path("community_forecasting/results"),
                        help="Folder for summary-only results (default: community_forecasting/results)")
    args = parser.parse_args()
    summary = run(args.data_dir, args.output_dir)
    print("Community forecasting experiment complete.")
    print(f"Source workbooks: {summary['source_workbooks']}; rows: {summary['source_rows']}")
    print(f"Ridge alpha selected on April validation: {summary['method']['selected_alpha']}")
    result = summary["forecast_results"]["all_six_sources_direct"]
    ridge = result["test"]["ridge"]
    baseline = result["test"]["baseline"]
    print(f"May all-six community WAPE: Ridge {ridge['wape_pct']:.2f}% vs baseline {baseline['wape_pct']:.2f}%")
    print(f"May upper-estimate coverage: {result['test']['ridge_upper_coverage_pct']:.1f}%")
    print(f"Summary written to: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
