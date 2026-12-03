"""Every supplied dataset as hourly net-load series (kW), for the one combined model.

Target everywhere: net load = load minus on-site solar, in kW, which is what
generators, the grid or a battery must supply. Where no solar is metered,
net load equals load. Each source keeps its own clock (Lebanese local time;
German sources converted from UTC to German local time) and its own
holiday calendar (Lebanese public holidays for Lebanese sources, none for
the German ones).

Sources:
- Azm campus, Tripoli (main data ZIP), 5-minute readings, complete hours only.
- Household 3, South Lebanon (main data ZIP), with its known meter freeze masked.
- Souraya building, Mount Lebanon (prepared Victron hourly CSV).
- Community sources: Household 1, Municipality, Industrial 1, 2, 3 (main data ZIP
  folder, Sami's loader and cleaning rules). Household 3 appears once only.
- Synthetic community data: Sami's moving-block bootstrap of the six-source
  community total (14-day blocks, weekday level multipliers, half as many
  rows as the real total, mild strength), regenerated from his functions.
  The multipliers are drawn from and applied to the community LOAD; the
  recorded solar is then subtracted (synthetic net = load x factor - PV).
  Applying them to net load, which sits near zero, gave factors in the
  hundreds (fixed December 3, found by the neural-network evaluation).
- German OPSD homes and industry (outside_data/data), hourly grid import
  minus export (import alone where nothing is exported), from the dataset
  Houssein used in the outside-data trials.

Known caveats travel with the data: Industrial 2 and 3 look like sub-meters,
Municipality has an unexplained level change, and the synthetic rows are
derived from the community data, not new measurements.
"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
import math
from pathlib import Path
import sys
import zipfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
LEBANON, GERMANY = "lebanon", "germany"
COMMUNITY_SOURCES = ("Household1", "Municipality", "Industrial 1", "Industrial 2", "Industrial 3")
SYNTHETIC_RATIO, SYNTHETIC_STRENGTH, SYNTHETIC_SEED = 0.5, 0.5, 4902026
GERMAN_SPIKE_FACTOR = 5


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _main_archive_series(archive, site_id, profile_key, end):
    from .preparation import _site_records, hourly_means, mask_frozen_readings

    protocol = json.loads((ROOT / "config/baseline.json").read_text(encoding="utf-8"))
    site = next(item for item in json.loads((ROOT / "config/sites.json").read_text(encoding="utf-8"))["sites"]
                if item["site_id"] == site_id)
    profile = {**protocol[profile_key], "validation_end_exclusive": end.isoformat()}
    counters = {"timestamp_interpretations": Counter(), "positive_intervals_seconds": Counter(),
                "reserved_or_later_rows_not_used": 0, "workbooks_read": 0, "reserved_workbooks_not_opened": []}
    with zipfile.ZipFile(archive) as source:
        records = list(_site_records(source, site, profile, counters))
    rule = protocol.get("frozen_readings")
    if rule and site_id in rule["site_ids"]:
        records, _ = mask_frozen_readings(records, targets=profile["targets"], sampling_minutes=profile["sampling_minutes"],
                                          minimum_consecutive_readings=rule["minimum_consecutive_readings"])
    hourly, _ = hourly_means(records, targets=profile["targets"], sampling_minutes=profile["sampling_minutes"], cutoff=end)
    return hourly


def azm_parts(archive, end=datetime(2026, 10, 1)):
    """{"load": {...}, "pv": {...}} in kW, nothing at or after `end`."""
    return _main_archive_series(archive, "azm", "azm", end)


def azm(archive, end=datetime(2026, 10, 1)):
    hourly = azm_parts(archive, end)
    return {stamp: hourly["load"][stamp] - hourly["pv"][stamp] for stamp in hourly["load"].keys() & hourly["pv"].keys()}


def household_3(archive, end=datetime(2025, 8, 1)):
    hourly = _main_archive_series(archive, "household_3", "other_sites", end)
    return {stamp: (hourly["load"][stamp] - hourly["pv"][stamp]) / 1000
            for stamp in hourly["load"].keys() & hourly["pv"].keys()}


def souraya(csv_path):
    from ..evaluation.new_site import read_site
    return read_site(csv_path)[0]["net"]


def community(data_dir):
    """{source: net kW} for the community sources, using Sami's loader and cleaning rules."""
    return {site: channels["net"] for site, channels in community_channels(data_dir).items()}


def community_channels(data_dir):
    """{source: {"net", "load", "pv": {hour: kW}}} for the community sources (complete half-hour pairs only)."""
    cf = _module("run_community_forecasting", ROOT / "community_forecasting/scripts/run_community_forecasting.py")
    records, _, _ = cf.load_all_sources(Path(data_dir))
    slots = defaultdict(lambda: defaultdict(dict))
    for record in records:
        stamp = record["timestamp"]
        if stamp.date() == cf.MAR30 or (record["site"] == "Household3" and cf.FREEZE_START <= stamp <= cf.FREEZE_END):
            continue
        if record["load_w"] is None or record["pv_w"] is None:
            continue
        hour = stamp.replace(minute=0, second=0, microsecond=0)
        slots[record["site"]][hour][stamp.minute] = (float(record["load_w"]), float(record["pv_w"]))
    series = {}
    for site, hours in slots.items():
        complete = sorted(hour for hour, values in hours.items() if set(values) == {0, 30})
        load = {hour: (hours[hour][0][0] + hours[hour][30][0]) / 2000 for hour in complete}
        pv = {hour: (hours[hour][0][1] + hours[hour][30][1]) / 2000 for hour in complete}
        series[site] = {"load": load, "pv": pv, "net": {hour: load[hour] - pv[hour] for hour in complete}}
    return series


def synthetic_community(load, pv, cutoff):
    """Synthetic 14-day blocks of the six-source community total, made only from data before `cutoff`.

    Returns a list of block series; within a block the first week supplies
    the lags and the second week the training targets, as in Sami's method.
    """
    import numpy as np

    augmentation = _module("run_synthetic_augmentation",
                           ROOT / "community_forecasting/synthetic_augmentation/scripts/run_synthetic_augmentation.py")
    # Sorted so the daily-factor pools, and so the blocks, are the same in every run.
    total = {stamp: load[stamp] for stamp in sorted(load.keys() & pv.keys()) if stamp < cutoff}
    starts = augmentation.candidate_block_starts(total, cutoff)
    if not starts:
        return []
    pools = augmentation.empirical_daily_factors(total, cutoff)
    rng = np.random.default_rng(SYNTHETIC_SEED)
    blocks_needed = math.ceil(len(total) * SYNTHETIC_RATIO / (7 * 24))
    blocks = []
    for _ in range(blocks_needed):
        start = starts[int(rng.integers(0, len(starts)))]
        factors = {}
        for offset in range(augmentation.BLOCK_DAYS):
            day = (start + timedelta(days=offset)).date()
            pool = pools[day.weekday()]
            factors[day] = max(0.05, 1.0 + SYNTHETIC_STRENGTH * (float(pool[int(rng.integers(0, len(pool)))]) - 1.0))
        stamps = [start + timedelta(hours=h) for h in range(augmentation.BLOCK_HOURS)]
        blocks.append({stamp: total[stamp] * factors[stamp.date()] - pv[stamp] for stamp in stamps})
    return blocks


def german(archive=ROOT / "outside_data/data/opsd-household_data-2020-04-15.zip"):
    """{source: net kW}: hourly grid import minus export of OPSD homes and industry, German local time."""
    zone = ZoneInfo("Europe/Berlin")
    with zipfile.ZipFile(archive) as source:
        meta = json.loads(source.read(next(n for n in source.namelist() if n.endswith("datapackage.json"))))
        fields = [f["name"] for f in meta["schemas"]["60min"]["fields"] if f.get("unit")]
        definitions = {}
        for site in [f"residential{i}" for i in range(1, 7)] + [f"industrial{i}" for i in range(1, 4)]:
            prefix = f"DE_KN_{site}_"
            if prefix + "grid_import" not in fields:
                continue
            if prefix + "grid_export" in fields:
                definitions[site] = ([prefix + "grid_import", prefix + "grid_export"], [1, -1])
            else:  # nothing exported: what the grid supplies is the net load
                definitions[site] = ([prefix + "grid_import"], [1])
        utc = {site: {} for site in definitions}
        previous = None
        import csv
        name = next(n for n in source.namelist() if n.endswith("60min_singleindex.csv"))
        for row in csv.DictReader(io.TextIOWrapper(source.open(name), encoding="utf-8")):
            stamp = datetime.fromisoformat(row["utc_timestamp"].replace("Z", "+00:00"))
            if previous and stamp - previous[0] == timedelta(hours=1):
                old = previous[1]
                flags = (row.get("interpolated", "") + ";" + old.get("interpolated", "")).lower()
                for site, (columns, signs) in definitions.items():
                    if all(row[c] and old[c] and c.lower() not in flags for c in columns):
                        delta = [float(row[c]) - float(old[c]) for c in columns]
                        if all(math.isfinite(v) and v >= 0 for v in delta):
                            # Cumulative kWh over the hour ending at `stamp`: the average kW of the hour before it.
                            utc[site][stamp - timedelta(hours=1)] = sum(a * b for a, b in zip(delta, signs))
            previous = stamp, row
    series = {}
    for site, values in utc.items():
        local, seen = {}, Counter()
        for stamp, value in values.items():
            naive = stamp.astimezone(zone).replace(tzinfo=None)
            seen[naive] += 1
            local[naive] = value
        kept = {stamp: value for stamp, value in sorted(local.items()) if seen[stamp] == 1}
        series[f"Germany {site}"] = drop_impossible(kept)
    return {site: values for site, values in series.items() if len(values) >= 24 * 60}


def drop_impossible(series, factor=GERMAN_SPIKE_FACTOR):
    """Drop hours above `factor` times the site's 99.9th percentile of |kW|.

    A meter-counter reset makes one hourly difference enormous (Germany
    residential3, 8 July 2017 17:00: 804 kW at a home whose median is
    0.23 kW). Such an hour is not a reading, and it also inflated the site's
    scale. Real peaks sit well below the threshold.
    """
    values = sorted(abs(v) for v in series.values())
    if not values:
        return series
    limit = factor * values[min(len(values) - 1, int(0.999 * len(values)))]
    return {stamp: value for stamp, value in series.items() if abs(value) <= limit or limit == 0}


def load_everything(archive, data_dir, souraya_csv, german_archive=None):
    """{source: (series in kW, calendar)} for every real source."""
    sources = {"Azm": (azm(archive), LEBANON), "Household 3": (household_3(archive), LEBANON),
               "Souraya": (souraya(souraya_csv), LEBANON)}
    channels = community_channels(data_dir)
    for site in COMMUNITY_SOURCES:
        if site in channels:
            sources[f"Community {site}"] = (channels[site]["net"], LEBANON)
    # The six-source community totals (Household 3 from the community loader), used only for the synthetic data.
    six = [channels[site] for site in COMMUNITY_SOURCES + ("Household3",) if site in channels]
    common = sorted(set.intersection(*(set(c["net"]) for c in six)))
    for channel in ("load", "pv"):
        sources[f"_community_{channel}"] = ({s: math.fsum(c[channel][s] for c in six) for s in common}, LEBANON)
    for site, values in german(german_archive or ROOT / "outside_data/data/opsd-household_data-2020-04-15.zip").items():
        sources[site] = (values, GERMANY)
    # Time order everywhere, so nothing downstream depends on set iteration order.
    return {name: (dict(sorted(values.items())), calendar) for name, (values, calendar) in sources.items()}


def community_totals(sources):
    """(load, pv) of the six-source community total, in kW, for the synthetic data."""
    return sources["_community_load"][0], sources["_community_pv"][0]
