"""Operator page: tomorrow's plan, why, how it did on past days, and where it failed.

Run with:  streamlit run src/lebanon_energy/app/main.py

The page holds no model. The Tomorrow view shows what the API returns; the
Backtest page and Failure gallery show logged results:
  AZM_HISTORY_CSV    prepared hourly meter data (a live feed would replace it)
  AZM_BACKTEST_CSV   scripts/build_backtest_table.py
  AZM_FAILURES_JSON  scripts/analyse_errors.py

Design rules: white navigation, neutral working surfaces, a restrained
green accent for forecast information, and amber/red only for warnings and
risk. The page keeps the operator workflow and forecasting logic unchanged.
"""

import csv
import hashlib
from datetime import date, datetime, timedelta
from html import escape
import json
import os
from pathlib import Path
import urllib.error
import urllib.request

import plotly.graph_objects as go
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
HISTORY_CSV = Path(os.environ.get("AZM_HISTORY_CSV", "outputs/baselines_confirmed_azm/hourly_data.csv"))
BACKTEST_CSV = Path(os.environ.get("AZM_BACKTEST_CSV", "outputs/dashboard/backtest.csv"))
FAILURES_JSON = Path(os.environ.get("AZM_FAILURES_JSON", "outputs/dashboard/error_analysis/results.json"))
HISTORY_DAYS_SENT = 60
COMING_HOUR_DAYS_SENT = 121
MISSING_OPTIONS = {"Nothing missing": 0, "Last 6 hours of meter data": 6,
                   "Last 24 hours of meter data": 24, "All meter history": None}

from lebanon_energy.app.theme import (
    INK, SECONDARY, MUTED, GROUND, SURFACE, EDGE, GRID,
    ACCENT, ACCENT_DEEP, ACCENT_PALE, WARM, FORECAST, BAND, ACTUAL, BASELINE,
    CAPACITY_STEPS, UNAVAILABLE, STATUS, NEGATIVE, OVER_FILL, OVER_TEXT,
    PLAIN, NO_TOOLBAR, LOGO, LOGO_URI, HERO_URI, CSS,
)



@st.cache_data(show_spinner=False)
def load_history(path, modified):
    """{target: {timestamp: kW}} for Azm from the prepared hourly file."""
    series = {"load": {}, "pv": {}}
    with open(path, encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["site_id"] == "azm":
                series[row["target"]][datetime.fromisoformat(row["timestamp_local_unverified"])] = float(
                    row["value_source_units"])
    return series


@st.cache_data(show_spinner=False)
def load_backtest(path, modified):
    """{date: [hourly rows]} from the logged backtest table; numbers are floats or None."""
    days = {}
    with open(path, encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            stamp = datetime.fromisoformat(row["timestamp_local"])
            entry = {key: (float(value) if value != "" else None) if key.endswith("_kw") else value
                     for key, value in row.items()}
            entry["stamp"] = stamp
            days.setdefault(stamp.date(), []).append(entry)
    return days


def request_forecast(issue, history, missing_hours, known_schedule_change=False):
    readings = []
    if missing_hours is not None:
        cutoff, start = issue - timedelta(hours=missing_hours), issue - timedelta(days=HISTORY_DAYS_SENT)
        for stamp in sorted(history["load"].keys() | history["pv"].keys()):
            if start <= stamp < cutoff:
                readings.append({"timestamp_local": stamp.isoformat(), "load_kw": history["load"].get(stamp),
                                 "pv_kw": history["pv"].get(stamp)})
    body = json.dumps({"issue_time_local": issue.isoformat(), "readings": readings,
                       "known_schedule_change": known_schedule_change}).encode("utf-8")
    call = urllib.request.Request(f"{API_URL}/forecast", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(call, timeout=30) as response:
        return json.load(response)


def request_coming_hour(net, hour, **options):
    """Forecast of the hour starting at `hour` from earlier readings. A failure never blocks the day-ahead plan."""
    start = hour - timedelta(days=COMING_HOUR_DAYS_SENT)
    readings = [{"timestamp_local": stamp.isoformat(), "net_kw": net[stamp]}
                for stamp in sorted(net) if start <= stamp < hour]
    failed = {"available": False, "hour_local": hour.isoformat()}
    if not readings:
        return {**failed, "reason": "No readings before this hour."}
    body = json.dumps({"hour_local": hour.isoformat(), "readings": readings, **options}).encode("utf-8")
    call = urllib.request.Request(f"{API_URL}/coming-hour", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(call, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        try:
            detail = json.loads(detail)["detail"]
            detail = detail if isinstance(detail, str) else "; ".join(item["msg"] for item in detail)
        except (ValueError, KeyError, TypeError):
            pass
        return {**failed, "reason": detail[:300]}
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return {**failed, "reason": f"Cannot reach the forecast service at {API_URL}."}


def configuration_label(row):
    options = row["generator"]["configurations"]
    if not options:
        return "none" if row["generator"]["status"] == "insufficient_available_capacity" else "?"
    return " or ".join("+".join(option) for option in options)


def switch_blocks(labels, hours):
    """Consecutive hours with the same recommendation, as [start, end (exclusive), label]."""
    blocks = []
    for label, hour in zip(labels, hours):
        if blocks and blocks[-1][2] == label:
            blocks[-1][1] = hour + timedelta(hours=1)
        else:
            blocks.append([hour, hour + timedelta(hours=1), label])
    return blocks


def day_scores(rows):
    scored = [row for row in rows if all(row.get(key) is not None
              for key in ('actual_kw', 'forecast_kw', 'baseline_kw'))]
    if not scored:
        return None
    count = len(scored)
    return {"model": sum(abs(row["actual_kw"] - row["forecast_kw"]) for row in scored) / count,
            "baseline": sum(abs(row["actual_kw"] - row["baseline_kw"]) for row in scored) / count,
            "comparison_hours": count,
            "peak": max(row["actual_kw"] for row in scored),
            "undersized": sum(row["verdict"] == "undersized" for row in rows),
            "oversized": sum(row["verdict"] == "oversized" for row in rows),
            "right": sum(row["verdict"] == "right-sized" for row in rows)}


SITE_LIBRARY = Path("outputs/dashboard/saved_sites.json")


def read_saved_sites():
    try:
        payload = json.loads(SITE_LIBRARY.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Invalid site library")
        return {name: item for name, item in payload.items()
                if isinstance(item, dict) and isinstance(item.get("result"), dict)
                and isinstance(item["result"].get("hourly"), list) and item["result"]["hourly"]}
    except FileNotFoundError:
        return {}
    except (ValueError, OSError):
        st.warning("Saved sites could not be loaded. Your file has been left unchanged.")
        return {}


def save_sites(sites):
    SITE_LIBRARY.parent.mkdir(parents=True, exist_ok=True)
    if SITE_LIBRARY.is_file():
        import shutil
        shutil.copy2(SITE_LIBRARY, SITE_LIBRARY.with_suffix(".backup.json"))
    temporary = SITE_LIBRARY.with_suffix(".tmp")
    temporary.write_text(json.dumps({n: {"result": v["result"], "saved": True} for n, v in sites.items() if v.get("saved")},
                                    allow_nan=False), encoding="utf-8")
    temporary.replace(SITE_LIBRARY)


def forecast_csv(rows):
    import io
    output = io.StringIO()
    columns = ["timestamp_local", "load_kw", "pv_kw", "net_kw", "net_upper_kw"]
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


# ---------- building blocks ----------

def header(title, finding, stamp="", status=None):
    """Title, the one finding under it, and on the right the input status and a freshness note."""
    st.title(title)
    pill = ""
    if status is not None:
        fill, text, edge, tag = STATUS[status["level"]]
        pill = f'<span class="pill" style="background:{fill};color:{text};border-color:{edge}">{tag}</span><br>'
    if stamp or pill:
        st.html(f'<div class="stamp" style="text-align:left">{pill}{escape(stamp)}</div>')
    if finding:
        st.html(f'<p class="finding">{finding}</p>')


def capacity_legend(policy, colours):
    """Swatch, unit names and capacity for every allowed configuration, smallest first."""
    items = sorted((sum(policy["capacities_kw"][unit] for unit in option), "+".join(sorted(option)))
                   for option in policy["allowed_configurations"])
    return '<div class="legend">' + "".join(
        f'<span><i style="background:{colours[capacity]}"></i>{escape(name)} <span class="dim">{capacity:.0f} kW</span></span>'
        for capacity, name in items) + "</div>"


def kpi_strip(items):
    """One divided strip of figures. items: (label, value, unit, note, style) with style '', 'lead' or 'bad'."""
    cells = "".join(
        f'<div class="{style}"><div class="label">{escape(label)}</div>'
        f'<div class="value">{escape(str(value))}<span class="unit">{escape(unit)}</span></div>'
        f'<div class="note">{escape(note) if note else "&nbsp;"}</div></div>'
        for label, value, unit, note, style in items)
    st.html(f'<div class="kpis" style="grid-template-columns: repeat({len(items)}, 1fr)">{cells}</div>')


def notice(level, message):
    fill, text, edge, tag = STATUS[level]
    st.html(f'<div class="notice" role="status" style="background:{fill};color:{text};border-color:{edge}">'
            f'<span class="tag">{tag}</span><span>{escape(message)}</span></div>')


def load_figure(hours, forecast, upper, actual=None, baseline=None, height=300):
    """Forecast line with a band up to the upper estimate; optional actual (ink) and baseline (grey)."""
    figure = go.Figure()
    figure.add_trace(go.Scatter(x=hours, y=forecast, mode="lines", name="Forecast",
                                line=dict(color=FORECAST, width=2), hovertemplate="%{y:.0f} kW"))
    figure.add_trace(go.Scatter(x=hours, y=upper, mode="lines", name="Upper estimate",
                                fill="tonexty", fillcolor=BAND, line=dict(color=FORECAST, width=1, dash="dot"),
                                hovertemplate="%{y:.0f} kW"))
    if baseline is not None:
        figure.add_trace(go.Scatter(x=hours, y=baseline, mode="lines", name="Baseline (last week)",
                                    line=dict(color=BASELINE, width=1.5, dash="dash"), hovertemplate="%{y:.0f} kW"))
    if actual is not None and any(value is not None for value in actual):
        figure.add_trace(go.Scatter(x=hours, y=actual, mode="lines", name="Actual",
                                    line=dict(color=ACTUAL, width=2), hovertemplate="%{y:.0f} kW"))
    figure.update_layout(height=height, margin=dict(l=56, r=12, t=34, b=28), hovermode="x unified",
                         legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, traceorder="normal",
                                     itemsizing="constant", font=dict(size=13, color=SECONDARY)),
                         hoverlabel=dict(bgcolor=SURFACE, bordercolor=EDGE, font=dict(color=INK, size=13)), **PLAIN)
    figure.update_xaxes(tickformat="%H:%M", nticks=9, showgrid=False, linecolor=GRID,
                        tickfont=dict(size=12, color=MUTED), range=[hours[0], hours[-1]])
    figure.update_yaxes(gridcolor=GRID, zeroline=True, zerolinecolor="#cfd2d6", rangemode="tozero", nticks=6,
                        tickfont=dict(size=12, color=MUTED), ticksuffix=" kW")
    return figure


def capacity_colours(capacities):
    ordered = sorted(capacities)
    last = len(CAPACITY_STEPS) - 1
    return {capacity: CAPACITY_STEPS[min(index * last // max(len(ordered) - 1, 1), last)]
            for index, capacity in enumerate(ordered)}


def capacity_lane(name, capacities, labels, hover, colours):
    fills = [colours.get(capacity, UNAVAILABLE) for capacity in capacities]
    return name, fills, labels, hover, ["#ffffff" if fill in CAPACITY_STEPS[2:] else INK for fill in fills]


def strip_figure(hours, lanes):
    """Hourly cells, one row per lane. lanes: (name, fills, labels, hover texts, text colours)."""
    figure = go.Figure()
    for name, fills, labels, hover, text_colours in lanes:
        figure.add_trace(go.Bar(
            y=[name] * len(hours), x=[3600 * 1000] * len(hours), base=list(hours), orientation="h",
            marker=dict(color=fills, line=dict(color=SURFACE, width=2)), text=labels, textposition="inside",
            insidetextanchor="middle", textangle=0, textfont=dict(color=text_colours, size=12),
            hovertext=hover, hoverinfo="text", showlegend=False))
    figure.update_layout(height=58 + 40 * len(lanes), margin=dict(l=56, r=12, t=2, b=26), barmode="overlay", bargap=0.16,
                         uniformtext=dict(minsize=11, mode="hide"),
                         hoverlabel=dict(bgcolor=SURFACE, bordercolor=EDGE, font=dict(color=INK, size=13)), **PLAIN)
    figure.update_xaxes(type="date", tickformat="%H:%M", nticks=9, showgrid=False,
                        tickfont=dict(size=12, color=MUTED), range=[hours[0], hours[-1] + timedelta(hours=1)])
    figure.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=13, color=SECONDARY))
    return figure


def card(name):
    """A flat white panel with a 1px edge (styled through its key in CSS)."""
    return st.container(border=True, key=f"card-{name}")


def card_title(title, note=""):
    st.subheader(title)
    if note:
        st.html(f'<p class="cardnote">{escape(note)}</p>')


def why_card(drivers):
    card_title("Why this peak")
    if not drivers.get("available"):
        st.html(f'<p class="cardnote">{escape(drivers.get("reason", "No explanation available."))}</p>')
        return
    hour = drivers["timestamp_local"][11:16]
    rows = [f'<tr><td class="dim">An average hour</td><td class="kw">{drivers["average_level_kw"]:.0f} kW</td></tr>']
    for driver in drivers["drivers"]:
        rows.append(f'<tr><td>{escape(driver["text"])}</td><td class="kw {"pos" if driver["effect_kw"] > 0 else "neg"}">{driver["effect_kw"]:+.0f} kW</td></tr>')
    rows.append(f'<tr class="total"><td>Forecast at {hour}</td><td class="kw">{drivers["forecast_kw"]:.0f} kW</td></tr>')
    rows.append(f'<tr><td>Safety margin: the upper range of recent errors at {hour}</td>'
                f'<td class="kw pos">+{drivers["margin_kw"]:.0f} kW</td></tr>')
    rows.append(f'<tr class="total"><td><b>Plan for</b></td><td class="kw">{drivers["upper_kw"]:.0f} kW</td></tr>')
    st.html(f'<table class="why">{"".join(rows)}</table>')
    note = ("Three largest model effects shown. The model combines its inputs, so each effect also depends "
            "on the others (TreeSHAP); together with the average they add up to the forecast."
            if drivers.get("method") == "treeshap" else "Three largest model effects shown.")
    st.html(f'<p class="cardnote">{note}</p>')


def coming_hour_card(data, plan_kw=None, actual=None):
    """The hour about to start, from every reading so far. It sits beside the day-ahead plan and never changes it."""
    start = datetime.fromisoformat(data["hour_local"])
    card_title("Coming hour", f"{start:%d %b, %H:%M}–{start + timedelta(hours=1):%H:%M} · uses every reading so far")
    if not data["available"]:
        st.html(f'<p class="cardnote">Not available. {escape(data["reason"])}</p>')
        return
    row = lambda label, value, style="": f'<tr class="{style}"><td>{escape(label)}</td><td class="kw">{escape(value)}</td></tr>'
    kw = lambda value: f"{value:.0f} kW" if abs(value) >= 10 else f"{value:.1f} kW"
    table = [row("Forecast", kw(data["net_kw"]), "total")]
    if data["net_upper_kw"] is not None:
        table.append(row("Upper estimate", kw(data["net_upper_kw"])))
    if data["generator"]:
        table.append(row("Smallest unit that covers it", configuration_label(data)))
    table.append(row("Latest reading", kw(data["latest_reading_kw"])))
    if plan_kw is not None:
        table.append(row("Day-ahead plan, same hour", kw(plan_kw)))
    if actual is not None:
        table.append(row("What happened", kw(actual)))
    st.html(f'<table class="why">{"".join(table)}</table>')
    check = data["recent_check"]
    if check:
        scores = (f"Last {check['days']} days: average error {kw(check['mae_kw'])}; repeating the latest reading "
                  f"gives {kw(check['latest_reading_mae_kw'])}.")
        if check["mae_kw"] >= check["latest_reading_mae_kw"]:
            notice("fallback", scores + " Repeating the latest reading did better here; prefer it.")
        else:
            st.html(f'<p class="cardnote">{escape(scores)}</p>')
    st.html('<p class="cardnote">One hour only; the plan is unchanged. Trained on simulated buildings, '
            'with seasonal average weather. The operator decides.</p>')


# ---------- views ----------

def tomorrow_page():
    if not HISTORY_CSV.is_file():
        st.title("Tomorrow's plan")
        notice("unavailable", f"Meter history not found at {HISTORY_CSV}. Run scripts/run_baselines.py first.")
        return
    history = load_history(str(HISTORY_CSV), HISTORY_CSV.stat().st_mtime)
    last_reading = max(history["load"])
    latest_issue = (last_reading + timedelta(hours=1)).replace(hour=0, minute=0)
    with st.sidebar:
        earliest = date.fromisoformat(os.environ.get("AZM_FIRST_ISSUE_DATE", "2026-08-01"))
        mode = st.radio("Forecast mode", ["Next day", "Replay an earlier date"],
                        help="Next day forecasts the day after the available meter history. Replay recreates an earlier forecast.")
        day = st.date_input("Plan for", value=latest_issue.date(), min_value=earliest, max_value=latest_issue.date(),
                            disabled=mode == "Next day",
                            help="The forecast is made at midnight. New meter data is needed to advance the next-day forecast.")
        if mode == "Next day":
            day = latest_issue.date()
        hour_now = 0
        if day < latest_issue.date():
            hour_now = st.slider("Time now", 0, 23, 8, format="%d:00",
                                 help="For the coming-hour forecast only: it uses the readings before this time. "
                                      "The day-ahead plan is always made at midnight.")
        elif mode != "Next day":
            st.caption("Choose an earlier date to move the clock for the coming-hour forecast.")
        with st.expander("Test missing inputs", expanded=False):
            missing_label = st.radio("Missing readings", list(MISSING_OPTIONS), index=0,
                                     help="Compare the fallback with the normal forecast. Missing before midnight "
                                          "for the plan, and before the time now for the coming hour.")
        show_actual = st.toggle("Show what actually happened", value=False,
                                help="Only for past days. Never shown to the model.")
        known_change = st.checkbox("Known closure, event or term change", value=False,
                                   help="Flags a required handoff to the operator; it does not claim to predict the event.")
    issue = datetime.combine(day, datetime.min.time())
    title = "Azm · Next-day forecast" if mode == "Next day" else f"Azm · Replay {day:%d %B %Y}"
    try:
        with st.spinner("Preparing your forecast…"):
            data = request_forecast(issue, history, MISSING_OPTIONS[missing_label], known_change)
            now, missing = issue + timedelta(hours=hour_now), MISSING_OPTIONS[missing_label]
            received = {} if missing is None else {
                stamp: history["load"][stamp] - history["pv"][stamp] for stamp in history["load"].keys() & history["pv"].keys()
                if stamp < now - timedelta(hours=missing)}
            next_hour = request_coming_hour(received, now, use_azm_generators=True)
    except urllib.error.HTTPError as error:
        st.title(title)
        notice("unavailable", f"The forecast service refused this request: {error.read().decode('utf-8', 'replace')[:300]}")
        return
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        st.title(title)
        notice("unavailable", f"Cannot reach the forecast service at {API_URL}. Start it, then reload this page.")
        if st.button("Try again"):
            st.rerun()
        return

    status, rows, policy = data["input_status"], data["hourly"], data["generator_policy"]
    st.warning("Simulation only. Equipment ratings are unconfirmed; September did not meet the proposed safety limit.")
    available = [row for row in rows if row["net_upper_kw"] is not None]
    stamp = f"Forecast for {day:%d %b %Y} · readings available through {last_reading:%d %b %Y, %H:%M}"
    if not available:
        header(title, "No plan could be produced for this day.", stamp)
        notice(status["level"], status["message"])
        return
    hours = [datetime.fromisoformat(row["timestamp_local"]) for row in rows]
    labels = [configuration_label(row) for row in rows]
    blocks = switch_blocks(labels, hours)
    peak = max(available, key=lambda row: row["net_upper_kw"])
    largest = max(available, key=lambda row: row["generator"]["capacity_kw"] or 0)
    largest_label = configuration_label(largest)
    largest_blocks = [block for block in blocks if block[2] == largest_label]
    spans = ", ".join(f"{start:%H:%M}–{end:%H:%M}" if end.date() == start.date() else f"{start:%H:%M}–24:00"
                      for start, end, _ in largest_blocks)
    others = sorted({block[2] for block in blocks if block[2] != largest_label})
    finding = (f"Simulated selection: <b>{escape(largest_label)}</b> {spans}" + (f", and {escape(' or '.join(others))} the rest of the day" if others else " all day")
               + f". The plan covers up to <b>{peak['net_upper_kw']:.0f} kW</b> at {peak['timestamp_local'][11:16]}.")
    header(title, "", stamp, status)
    st.caption("Recorded demo. Upload recent readings to forecast your own building.")
    if status["level"] != "full":
        notice(status["level"], status["message"])

    forecast_peak = max(available, key=lambda row: row["net_kw"])
    kpi_strip([
        ("Upper estimate", f"{peak['net_upper_kw']:.0f}", "kW", f"at {peak['timestamp_local'][11:16]}", "lead"),
        ("Forecast peak", f"{forecast_peak['net_kw']:.0f}", "kW", f"at {forecast_peak['timestamp_local'][11:16]}", ""),
        ("Simulated unit", largest_label, f"{largest['generator']['capacity_kw']:.0f} kW" if largest["generator"]["capacity_kw"] else "",
         f"{sum(label == largest_label for label in labels)} of 24 hours", ""),
        ("Scheduled changes", max(len(blocks) - 1, 0), "", "", ""),
    ])

    actual_net = [history["load"][stamp_] - history["pv"][stamp_]
                  if stamp_ in history["load"] and stamp_ in history["pv"] else None for stamp_ in hours]
    outlook, generators_tab, details = st.tabs(["Forecast", "Generator simulation", "Details"])
    with outlook:
        plan_side, hour_side = st.columns([5, 3], gap="medium")
        with hour_side, card("coming-hour"):
            coming_hour_card(next_hour, rows[now.hour]["net_kw"], actual_net[now.hour] if show_actual else None)
        with plan_side, card("load"):
            card_title("Net load", "Load minus solar · hourly average. Upper estimate targets 90% coverage; not guaranteed.")
            st.plotly_chart(load_figure(hours, [row["net_kw"] for row in rows], [row["net_upper_kw"] for row in rows],
                                        actual_net if show_actual else None, height=380), use_container_width=True, config=NO_TOOLBAR)
        with st.expander("Demand and solar"):
            fig = go.Figure()
            for key, label, colour in [("load_kw", "Electricity demand", FORECAST), ("pv_kw", "Solar production", WARM)]:
                fig.add_trace(go.Scatter(x=hours, y=[row.get(key) for row in rows], name=label,
                                         mode="lines", line=dict(color=colour, width=2.5), connectgaps=False))
            fig.update_layout(**PLAIN, height=320, margin=dict(l=45, r=15, t=30, b=35),
                              yaxis_title="kW", legend=dict(orientation="h", y=1.15))
            st.plotly_chart(fig, use_container_width=True, config=NO_TOOLBAR)
            st.caption("These component forecasts may differ from the independently fitted net-load forecast.")
        with st.expander("What does the upper estimate mean?"):
            st.write("An allowance based on recent prediction errors. It targets 90% hourly coverage, but cannot guarantee it.")
        if show_actual:
            paired = [(row["net_kw"], actual) for row, actual in zip(rows, actual_net)
                      if row["net_kw"] is not None and actual is not None]
            if paired:
                st.caption(f"Average absolute error: {sum(abs(f-a) for f,a in paired)/len(paired):.1f} kW across {len(paired)} available hours.")
            else:
                st.info("Actual readings are not available for this date. Choose an earlier date to compare.")
        st.download_button("Download forecast CSV", forecast_csv(rows), "azm_forecast.csv", "text/csv")
        with st.expander("Forecast explanation"):
            why_card(data["peak_drivers"])

    with generators_tab:
        st.caption("Provisional equipment capacities. Review the assumptions before interpreting this schedule.")
        colours = capacity_colours({sum(policy["capacities_kw"][unit] for unit in option)
                                    for option in policy["allowed_configurations"]})
        hover = [f"{row['timestamp_local'][11:16]}  Run {label}"
                 + (f" ({row['generator']['capacity_kw']:.0f} kW) to cover {row['generator']['required_capacity_kw']:.0f} kW"
                    if row["generator"]["capacity_kw"] else "") for row, label in zip(rows, labels)]
        strip, plan = st.columns([5, 3], gap="medium")
        with strip, card("strip"):
            card_title("Generator schedule", f"A dip shorter than {policy['minimum_run_hours']} hours "
                       "stays on the larger unit. Darker means larger.")
            st.plotly_chart(strip_figure(hours, [capacity_lane("Run", [row["generator"]["capacity_kw"] for row in rows],
                                                               labels, hover, colours)]),
                            use_container_width=True, config=NO_TOOLBAR)
            st.html(capacity_legend(policy, colours))
        with plan, card("plan"):
            card_title("Plan")
            capacity_of = {configuration_label(row): row["generator"]["capacity_kw"] for row in rows}
            body = "".join(
                f'<tr><td>{start:%H:%M} <span class="dim">to</span> {"24:00" if end.date() != start.date() else f"{end:%H:%M}"}</td>'
                f'<td class="run"><i style="background:{colours.get(capacity_of.get(label), UNAVAILABLE)}"></i>{escape(label)}</td>'
                f'<td class="num">{"" if not capacity_of.get(label) else f"{capacity_of[label]:.0f} kW"}</td>'
                f'<td class="num dim">{int((end - start).total_seconds() // 3600)} h</td></tr>'
                for start, end, label in blocks)
            st.html('<table class="plan"><tr><th>When</th><th>Run</th><th class="num">Capacity</th>'
                    f'<th class="num">For</th></tr>{body}</table>')

    with details:
        with st.expander("Data coverage and operating limits", expanded=True):
            st.write("Azm source: 16 April–30 September 2026. The demo uses history through 31 August; September is the recorded evaluation period.")
            st.write(data.get("operational_status", {}).get("message", "Equipment and operating assumptions remain unconfirmed."))
            st.caption("Other buildings have different date ranges. A full year for one building cannot extend another building's readings.")
        with st.expander("Hourly data"):
            st.dataframe([{"Hour": row["timestamp_local"][11:16],
                           "Net forecast (kW)": None if row["net_kw"] is None else round(row["net_kw"]),
                           "Upper estimate (kW)": None if row["net_upper_kw"] is None else round(row["net_upper_kw"]),
                           "Run": label, "Capacity (kW)": row["generator"]["capacity_kw"],
                           "Forecast method": row["net_method"],
                           **({"Actual net (kW)": None if actual is None else round(actual)} if show_actual else {})}
                          for row, label, actual in zip(rows, labels, actual_net)],
                         hide_index=True, use_container_width=True)
        with st.expander("Limitations"):
            for line in data["limitations"]:
                st.markdown(f"- {line}")
            st.markdown(f"- Reserve margin {policy['reserve_margin_fraction']:.0%}. {policy['rule']}")


def all_capacity_colours(days):
    """One colour per capacity across the whole table, so a unit keeps its colour on every day."""
    return capacity_colours({row[key] for rows in days.values() for row in rows
                             for key in ("picked_capacity_kw", "needed_capacity_kw") if row[key] is not None})


def backtest_day(rows, colours, height=290):
    """Forecast against actual, then what the rule picked, what was needed, and the verdict for each hour."""
    hours = [row["stamp"] for row in rows]
    st.plotly_chart(load_figure(hours, [row["forecast_kw"] for row in rows], [row["upper_kw"] for row in rows],
                                [row["actual_kw"] for row in rows], [row["baseline_kw"] for row in rows], height),
                    use_container_width=True, config=NO_TOOLBAR)

    def lane(name, key, label_key, note):
        return capacity_lane(name, [row[key] for row in rows], [row[label_key] for row in rows],
                             [f"{row['stamp']:%H:%M}  {note} {row[label_key] or 'nothing'}" for row in rows], colours)

    marks = {"undersized": (NEGATIVE, "under", "#ffffff"), "oversized": (OVER_FILL, "over", OVER_TEXT),
             "right-sized": (UNAVAILABLE, "", INK), "": (UNAVAILABLE, "", INK)}
    verdict = ("Result", [marks[row["verdict"]][0] for row in rows], [marks[row["verdict"]][1] for row in rows],
               [f"{row['stamp']:%H:%M}  {row['verdict'] or 'not scored'}" for row in rows],
               [marks[row["verdict"]][2] for row in rows])
    st.plotly_chart(strip_figure(hours, [lane("Picked", "picked_capacity_kw", "picked", "Rule picked"),
                                         lane("Needed", "needed_capacity_kw", "needed", "Load needed"), verdict]),
                    use_container_width=True, config=NO_TOOLBAR)
    st.html(f'<div class="legend"><span><i style="background:{OVER_FILL}"></i>over: a smaller unit would have done</span>'
            f'<span><i style="background:{NEGATIVE}"></i>under: the picked unit was below the load</span>'
            f'<span><i style="background:{UNAVAILABLE}"></i>right-sized</span></div>')


def day_strip(scores, lead_label="Model error"):
    kpi_strip([
        (lead_label, f"{scores['model']:.0f}", "kW", "average over the day", "lead"),
        ("Baseline error", f"{scores['baseline']:.0f}", "kW", "same hour last week", ""),
        ("Hours undersized", scores["undersized"], "", "picked unit below the load", "bad" if scores["undersized"] else ""),
        ("Hours oversized", scores["oversized"], "", "a smaller unit would have done", ""),
        ("Actual peak", f"{scores['peak']:.0f}", "kW", "highest hour", ""),
    ])


def backtest_page():
    if not BACKTEST_CSV.is_file():
        st.title("Past performance")
        notice("unavailable", f"Backtest table not found at {BACKTEST_CSV}. Run scripts/walk_forward.py, then "
               "scripts/build_backtest_table.py.")
        return
    days = load_backtest(str(BACKTEST_CSV), BACKTEST_CSV.stat().st_mtime)
    usable = sorted(day for day, rows in days.items() if day_scores(rows))
    if not usable:
        st.info("No complete comparison hours are available yet.")
        return
    st.warning("Historical evaluation. Generator choices use provisional capacities and remain simulations.")
    with st.expander("September overview", expanded=True):
        summary = [{"Date": d, "Model error (kW)": day_scores(days[d])["model"],
                    "Weekly baseline error (kW)": day_scores(days[d])["baseline"]} for d in usable]
        trend = go.Figure()
        for key, colour in [("Model error (kW)", FORECAST), ("Weekly baseline error (kW)", BASELINE)]:
            trend.add_trace(go.Scatter(x=[r["Date"] for r in summary], y=[r[key] for r in summary],
                                      name=key, mode="lines", line=dict(color=colour, width=2)))
        trend.update_layout(**PLAIN, height=250, margin=dict(l=45,r=15,t=30,b=35), yaxis_title="MAE (kW)",
                            legend=dict(orientation="h",y=1.2))
        st.plotly_chart(trend, use_container_width=True, config=NO_TOOLBAR)
        st.caption("September 2026 recorded evaluation. Gaps reflect missing comparison inputs; this is not a new test.")
    with st.sidebar:
        day = st.date_input("Past day", value=usable[-1], min_value=usable[0], max_value=usable[-1],
                            help="Each day was forecast at midnight by a model fitted on earlier data only.")
    stamp = f"Logged forecasts, {usable[0]:%d %b} to {usable[-1]:%d %b %Y}"
    if day not in days or not day_scores(days[day]):
        header(f"Past performance · {day:%d %B %Y}", "No logged forecast for this day: the meter data is incomplete.", stamp)
        return
    scores = day_scores(days[day])
    better = scores["model"] < scores["baseline"]
    finding = (f"The forecast was <b>{scores['model']:.0f} kW</b> off on average, "
               f"{'better' if better else 'worse'} than the baseline's {scores['baseline']:.0f} kW. "
               + (f"The rule picked too small a unit in <b>{scores['undersized']} hour{'s' if scores['undersized'] != 1 else ''}</b>."
                  if scores["undersized"] else "The rule never picked too small a unit."))
    header(f"Past performance · {day:%d %B %Y}", finding, stamp)
    day_strip(scores)
    with card("backtest"):
        card_title("Forecast against what happened", "Picked: what the rule would have run. Needed: the smallest "
                   "configuration that covers the actual load. Darker means larger.")
        backtest_day(days[day], all_capacity_colours(days))


def failure_page():
    if not FAILURES_JSON.is_file() or not BACKTEST_CSV.is_file():
        st.title("Where the forecast failed")
        notice("unavailable", "Run scripts/analyse_errors.py and scripts/build_backtest_table.py to build this view.")
        return
    st.warning("Recorded errors, not confirmed causes. Generator outcomes are simulations.")
    analysis = json.loads(FAILURES_JSON.read_text(encoding="utf-8"))["analysis"]
    days = load_backtest(str(BACKTEST_CSV), BACKTEST_CSV.stat().st_mtime)
    colours = all_capacity_colours(days)
    worst = analysis["worst_days"]
    under = sum("Under-forecast" in failure["explanation"] for failure in worst)
    header("Largest errors",
           f"The three worst days of {analysis['hours']:,} logged hours: <b>{under} under-forecast"
           f"{'s' if under != 1 else ''}</b> (the unsafe direction) and {len(worst) - under} over-forecast"
           f"{'s' if len(worst) - under != 1 else ''}. Explanations state what the data shows, not confirmed causes.",
           f"{analysis['first_hour'][:10]} to {analysis['last_hour'][:10]}")
    for failure in worst:
        day = date.fromisoformat(failure["date"])
        with card(f"failure-{failure['date']}"):
            card_title(f"{failure['weekday']} {day:%d %B %Y}", failure["explanation"])
            if day in days and day_scores(days[day]):
                day_strip(day_scores(days[day]))
                backtest_day(days[day], colours, height=250)


# ---------- new site ----------

TIME_COLUMNS = ("timestamp", "timestamp_local", "time", "datetime", "date")
LOAD_COLUMNS = ("load_kw", "load", "load power", "load_power", "demand", "consumption", "load power (w)", "load_w")
PV_COLUMNS = ("pv_kw", "pv", "solar", "production", "pv power (w)", "pv_w")
TIME_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M")
TEMPLATE = "timestamp,load_kw,pv_kw\n2026-08-01 00:00,82.4,0\n2026-08-01 01:00,80.9,0\n2026-08-01 02:00,79.6,0\n"


from lebanon_energy.data.upload import parse_history


def request_site_forecast(name, net, generators, parallel, reserve, minimum_run, location="", lebanese_holidays=True):
    body = json.dumps({"site_name": name or "New site", "location": location, "use_lebanese_holidays": lebanese_holidays,
                       "readings": [{"timestamp_local": stamp.isoformat(), "net_kw": value} for stamp, value in sorted(net.items())],
                       "generators": generators, "allow_parallel": parallel, "reserve_margin_fraction": reserve,
                       "minimum_run_hours": minimum_run}).encode("utf-8")
    call = urllib.request.Request(f"{API_URL}/sites/forecast", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(call, timeout=120) as response:
        return json.load(response)


def site_result(data, next_hour=None):
    st.warning("Demonstration forecast: uploaded equipment values and site performance are unverified. Human review is required; this is not automatic switching advice.")
    rows, policy, status = data["hourly"], data["generator_policy"], data["input_status"]
    hours = [datetime.fromisoformat(row["timestamp_local"]) for row in rows]
    available = [row for row in rows if row["net_upper_kw"] is not None]
    day = hours[0]
    if not available:
        notice("unavailable", status["message"])
        return
    peak = max(available, key=lambda row: row["net_upper_kw"])
    forecast_peak = max(available, key=lambda row: row["net_kw"])
    labels = [configuration_label(row) if policy else "" for row in rows]
    items = [("Upper estimate", f"{peak['net_upper_kw']:.0f}", "kW", f"at {peak['timestamp_local'][11:16]}", "lead"),
             ("Forecast peak", f"{forecast_peak['net_kw']:.0f}", "kW", f"at {forecast_peak['timestamp_local'][11:16]}", "")]
    if policy:
        largest = max(available, key=lambda row: row["generator"]["capacity_kw"] or 0)
        blocks = switch_blocks(labels, hours)
        short = any(row["generator"]["status"] == "insufficient_available_capacity" for row in rows)
        items += [("Simulated unit", configuration_label(largest),
                   f"{largest['generator']['capacity_kw']:.0f} kW" if largest["generator"]["capacity_kw"] else "",
                   "the generators entered cannot cover some hours" if short else "", "bad" if short else ""),
                  ("Scheduled changes", max(len(blocks) - 1, 0), "", "", "")]
    items.append(("History used", data["history_days"], "days", f"{data['history_hours']:,} hours", ""))
    notice(status["level"], status["message"])
    kpi_strip(items)
    if next_hour:
        plan_side, hour_side = st.columns([5, 3], gap="medium")
        with hour_side, card("site-coming-hour"):
            coming_hour_card(next_hour)
    else:
        plan_side = st.container()
    with plan_side, card("site-load"):
        card_title("Net load forecast", "Hourly average. The upper estimate targets 90% coverage; actual coverage varies.")
        st.plotly_chart(load_figure(hours, [row["net_kw"] for row in rows], [row["net_upper_kw"] for row in rows]),
                        use_container_width=True, config=NO_TOOLBAR)
    if policy:
        colours = capacity_colours({sum(policy["capacities_kw"][unit] for unit in option)
                                    for option in policy["allowed_configurations"]})
        hover = [f"{row['timestamp_local'][11:16]}  Run {label}" for row, label in zip(rows, labels)]
        strip, plan = st.columns([5, 3], gap="medium")
        with strip, card("site-strip"):
            card_title("Generator schedule", f"A dip shorter than {policy['minimum_run_hours']} hours stays on "
                       f"the larger unit. Reserve margin {policy['reserve_margin_fraction']:.0%}.")
            st.plotly_chart(strip_figure(hours, [capacity_lane("Run", [row["generator"]["capacity_kw"] for row in rows],
                                                               labels, hover, colours)]),
                            use_container_width=True, config=NO_TOOLBAR)
            st.html(capacity_legend(policy, colours))
        with plan, card("site-plan"):
            card_title("Plan")
            capacity_of = {configuration_label(row): row["generator"]["capacity_kw"] for row in rows}
            body = "".join(
                f'<tr><td>{start:%H:%M} <span class="dim">to</span> {"24:00" if end.date() != start.date() else f"{end:%H:%M}"}</td>'
                f'<td class="run"><i style="background:{colours.get(capacity_of.get(label), UNAVAILABLE)}"></i>{escape(label)}</td>'
                f'<td class="num">{"" if not capacity_of.get(label) else f"{capacity_of[label]:.0f} kW"}</td>'
                f'<td class="num dim">{int((end - start).total_seconds() // 3600)} h</td></tr>'
                for start, end, label in blocks)
            st.html('<table class="plan"><tr><th>When</th><th>Run</th><th class="num">Capacity</th>'
                    f'<th class="num">For</th></tr>{body}</table>')
    check = data["history_check"]
    if check:
        with card("site-check"):
            card_title("How the method did on this site's own history",
                       f"The last {check['days']} days, each forecast from earlier data only. This is the only evidence "
                       "for this site: it has not been tested on held-out data.")
            better = check["mae_kw"] < check["baseline_mae_kw"]
            coverage = check["upper_coverage"]
            kpi_strip([
                ("Forecast error", f"{check['mae_kw']:.1f}", "kW", "" if check["nmae"] is None else f"{check['nmae']:.0%} of the average load", "lead"),
                ("Baseline error", f"{check['baseline_mae_kw']:.1f}", "kW", "same hour last week", ""),
                ("Against the baseline", "better" if better else "worse", "", "the model should beat it to be worth using", "" if better else "bad"),
                ("Hours below the upper estimate", "–" if coverage is None else f"{coverage:.0%}", "", "target 90%",
                 "bad" if coverage is not None and coverage < 0.8 else ""),
            ])
    with st.expander("Hourly data"):
        st.dataframe([{"Hour": row["timestamp_local"][11:16],
                       "Forecast (kW)": None if row["net_kw"] is None else round(row["net_kw"], 1),
                       "Upper estimate (kW)": None if row["net_upper_kw"] is None else round(row["net_upper_kw"], 1),
                       **({"Run": label, "Capacity (kW)": row["generator"]["capacity_kw"]} if policy else {}),
                       "Method": row["net_method"]} for row, label in zip(rows, labels)],
                     hide_index=True, use_container_width=True)
    with st.expander("Limitations"):
        for line in data["limitations"]:
            st.markdown(f"- {line}")


def unique_site_name(name, existing):
    name = (name or "").strip() or f"Site {len(existing) + 1}"
    candidate, count = name, 2
    while candidate in existing or candidate in (HOME, AZM, ADD_SITE):
        candidate, count = f"{name} ({count})", count + 1
    return candidate


def new_site_page():
    header("Forecast a building", "Upload readings, review your data, then add equipment if needed.",
           "Minimum 14 days; 5+ weeks recommended")
    state = st.session_state
    left, review, right = st.tabs(["1. Upload readings", "2. Check data", "3. Equipment (optional)"])
    with left, card("site-history"):
        card_title("Site details", "CSV: local timestamp, load, optional solar. Complete hours only; invalid readings are reported.")
        name = st.text_input("Site name", value=state.get("site_name", ""), placeholder="For example: North campus")
        location = st.text_input("Location", value=state.get("site_location", ""), placeholder="Town, or latitude and longitude",
                                 help="Shown with the plan. The forecast itself is learned from the site's own readings; "
                                      "location only decides which public holidays apply.")
        holidays = st.radio("Public holidays", ["Lebanon", "None (site outside Lebanon)"], horizontal=True,
                            help="Holidays are treated as days off. Choose None for a site in another country.")
        upload = st.file_uploader("Hourly history (CSV)", type=["csv"])
        unit = st.radio("Power unit in the file", ["kW", "W"], horizontal=True)
        first, second = st.columns(2)
        first.download_button("Download a template", TEMPLATE, file_name="site_history_template.csv", mime="text/csv",
                              use_container_width=True)
        sample = Path(__file__).resolve().parents[3] / "samples" / "sample_building_readings_kw.csv"
        if sample.is_file():
            st.download_button("Download test CSV", sample.read_bytes(), "sample_building_readings_kw.csv", "text/csv",
                               help="Synthetic building readings, 29 October–2 December 2026, in kW. For testing the interface only.")
        example = second.button("Fill in an example", use_container_width=True,
                                help="Loads Azm's prepared history and its four generators as a second site, to see how this works.")
    if example and HISTORY_CSV.is_file():
        history = load_history(str(HISTORY_CSV), HISTORY_CSV.stat().st_mtime)
        state["site_net"] = {stamp: history["load"][stamp] - history["pv"][stamp]
                             for stamp in history["load"].keys() & history["pv"].keys()}
        state["site_note"] = "Example: Azm's prepared hourly history, net load = load minus PV."
        state["site_name"], state["site_location"] = "Example campus", "Tripoli, Lebanon"
        state["site_units"] = [{"Name": "G3", "Capacity (kW)": 146.1}, {"Name": "G2", "Capacity (kW)": 236.8},
                               {"Name": "G4", "Capacity (kW)": 315.0}, {"Name": "G1", "Capacity (kW)": 413.4}]
        st.rerun()
    if upload is not None and state.get("site_file") != (upload.name, hashlib.sha256(upload.getvalue()).hexdigest(), unit):
        try:
            state["site_net"], state["site_note"] = parse_history(upload.getvalue(), 0.001 if unit == "W" else 1.0)
            state["site_file"] = (upload.name, hashlib.sha256(upload.getvalue()).hexdigest(), unit)
        except (ValueError, UnicodeDecodeError) as error:
            state.pop("site_net", None)
            state.pop("site_file", None)
            state["site_note"] = None
            with left:
                notice("unavailable", str(error))
    if state.get("site_net") and state.get("site_note"):
        with review:
            st.html(f'<p class="cardnote">Read: {escape(state["site_note"])}</p>')
    with right, card("site-generators"):
        card_title("Equipment", "One row per generator. Optional for load-only forecasts.")
        units = st.data_editor(state.get("site_units", [{"Name": "", "Capacity (kW)": None}]), num_rows="dynamic",
                               use_container_width=True, key="site_units_editor",
                               column_config={"Name": st.column_config.TextColumn(width="medium"),
                                              "Capacity (kW)": st.column_config.NumberColumn(min_value=1, format="%.1f")})
        parallel = st.checkbox("Units can run in parallel", value=False,
                               help="Allows any combination of units to share the load.")
        first, second = st.columns(2)
        reserve = first.slider("Reserve margin", 0, 30, 10, format="%d%%") / 100
        minimum_run = second.number_input("Hold short dips (hours)", min_value=1, max_value=12, value=3,
                                          help="Keeps the larger configuration across short lower-load dips; this is not a full unit minimum-run constraint.")
    generators = [{"generator_id": str(row["Name"]).strip(), "usable_capacity_kw": float(row["Capacity (kW)"])}
                  for row in units if row.get("Name") and str(row["Name"]).strip() and row.get("Capacity (kW)")]
    if state.get("site_net"):
        with review:
            preview = sorted(state["site_net"].items())
            st.caption(f"{len(preview):,} complete hours · {preview[0][0]:%d %b %Y} to {preview[-1][0]:%d %b %Y}")
            st.caption("Preview: first 24 complete hours")
            st.dataframe([{"Local time": t, "Net load (kW)": v} for t,v in preview[:24]], hide_index=True, height=180)
    if not state.get("site_net"):
        with review:
            st.info("Upload a CSV in step 1 to review its dates and readings here.")
    else:
        with review:
            next_date = (max(state["site_net"]) + timedelta(days=1)).date()
            st.success(f"Forecast date: {next_date:%d %B %Y}. The model uses your uploaded readings only.")
    st.subheader("Generate your forecast")
    remember = st.checkbox("Save this site on this computer", value=False,
                           help="Stores the forecast result locally. Raw uploaded readings are not saved. Unchecked sites last for this session.")
    ready = bool(state.get("site_net"))
    if st.button("Add the site", type="primary", disabled=not ready):
        sites = state.setdefault("sites", {})
        site_name = unique_site_name(name, sites)
        try:
            with st.spinner("Fitting the model on this site's history"):
                result = request_site_forecast(site_name, state["site_net"], generators, parallel, reserve,
                                               int(minimum_run), location.strip(), holidays == "Lebanon")
                next_hour = request_coming_hour(
                    state["site_net"], max(state["site_net"]) + timedelta(hours=1), generators=generators,
                    allow_parallel=parallel, reserve_margin_fraction=reserve, use_lebanese_holidays=holidays == "Lebanon")
            # The coming hour is kept for this session only: it is out of date as soon as the next reading arrives.
            sites[site_name] = {"result": result, "coming_hour": next_hour, "saved": remember}
            if remember:
                try:
                    save_sites(sites)
                except OSError:
                    sites[site_name]["saved"] = False
                    state["save_notice"] = "The forecast is available for this session, but could not be saved on this computer."
            for key in ("site_net", "site_note", "site_file", "site_name", "site_location", "site_units", "site_error"):
                state.pop(key, None)
            state["pending_site"] = site_name
            st.rerun()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")
            try:
                detail = json.loads(detail).get("detail", detail)
            except ValueError:
                pass
            state["site_error"] = str(detail)[:400]
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            state["site_error"] = f"Cannot reach the forecast service at {API_URL}."
    if not ready:
        st.html('<p class="cardnote">Upload a history file, or fill in the example, to enable this.</p>')
    if state.get("site_error"):
        notice("unavailable", state["site_error"])


def added_site_page(name):
    data = st.session_state["sites"][name]["result"]
    rows = [row for row in data["hourly"] if row["net_upper_kw"] is not None]
    day = datetime.fromisoformat(data["hourly"][0]["timestamp_local"])
    if rows:
        peak = max(rows, key=lambda row: row["net_upper_kw"])
        finding = (f"Plan for <b>{day:%A %d %B %Y}</b>, the day after the last reading. It covers up to "
                   f"<b>{peak['net_upper_kw']:.0f} kW</b> at {peak['timestamp_local'][11:16]}.")
    else:
        finding = f"No plan could be produced for {day:%A %d %B %Y}."
    place = data.get("location") or "Location not given"
    header(name, finding, f"{place} · holidays: {data.get('holiday_calendar', 'Lebanon')} · {data['history_days']} days of history")
    with st.sidebar:
        if st.button("Remove this site", use_container_width=True):
            was_saved = st.session_state["sites"][name].get("saved", False)
            del st.session_state["sites"][name]
            if was_saved:
                try:
                    save_sites(st.session_state["sites"])
                except OSError:
                    state = st.session_state
                    state["save_notice"] = "Removed from this session. The saved copy could not be updated and may return after restarting."
            st.session_state["pending_site"] = AZM
            st.rerun()
    if st.session_state["sites"][name].get("saved"):
        st.caption("Saved forecast result. Add updated readings to generate a newer forecast.")
    st.download_button("Download forecast CSV", forecast_csv(data["hourly"]), "site_forecast.csv", "text/csv")
    site_result(data, st.session_state["sites"][name].get("coming_hour"))


def home_page():
    st.html(f'<section class="home-hero"><div class="hero-copy">'
            '<span class="hero-kicker">ENERGY PLANNING FOR LEBANESE BUILDINGS</span>'
            '<h1>Plan your building’s<br>next day.</h1>'
            '<p>Hourly electricity forecasts from your own meter readings. Understand demand, solar and the load left to supply.</p>'
            '<div class="hero-foot">24-hour outlook <span> / </span> Your building’s data</div></div>'
            f'<div class="hero-image"><img src="{HERO_URI}" alt="Illustration of rooftop solar and a generator in a Lebanese-style neighbourhood">'
            '<span>Concept illustration</span></div></section>')
    demo, upload = st.columns(2, gap="medium")
    with demo, st.container(border=True, key="home-demo"):
        st.html('<span class="entry-number">01 / EXPLORE</span>')
        st.subheader("See the forecast in action")
        st.write("Explore the Azm campus example, including its past performance.")
        st.caption("Recorded data. Forecast dates follow the available readings.")
        if st.button("Try the demo", use_container_width=True):
            st.session_state["pending_site"] = AZM
            st.rerun()
    with upload, st.container(border=True, key="home-upload"):
        st.html('<span class="entry-number">02 / YOUR BUILDING</span>')
        st.subheader("Create your own forecast")
        st.write("Upload a CSV, check the readings and review the next day’s outlook.")
        st.caption("14 days minimum. Five weeks or more recommended.")
        if st.button("Upload my data", type="primary", use_container_width=True):
            st.session_state["pending_site"] = ADD_SITE
            st.rerun()
    st.html('<div class="home-process"><div><strong>Bring your readings</strong><span>Load and optional solar, in W or kW.</span></div>'
            '<div><strong>Review the forecast</strong><span>Hourly demand with an upper estimate.</span></div>'
            '<div><strong>Make the decision</strong><span>Generator simulations stay under human review.</span></div></div>')



HOME, AZM, ADD_SITE = "Home", "Azm", "+ Add a site"
VIEWS = {"Tomorrow": tomorrow_page, "Backtest": backtest_page, "Failure gallery": failure_page}


def choose_workspace():
    if st.session_state.get("nav_choice") is not None:
        st.session_state["nav_site"] = st.session_state["nav_choice"]


def main():
    st.set_page_config(page_title="Lebanon Energy | Forecasting", page_icon=":material/electric_meter:", layout="wide")
    st.html(CSS)
    st.html(f'<header class="app-masthead"><div><img src="{LOGO_URI}" alt="Lebanon Energy" width="32" height="32">'
            '<span>Lebanon Energy</span></div><span class="masthead-note">Forecasting workspace</span></header>')
    state = st.session_state
    if "sites" not in state:
        state["sites"] = read_saved_sites()
    sites = state["sites"]
    if state.get("save_notice"):
        st.warning(state.pop("save_notice"))
    options = [HOME, AZM, *sites, ADD_SITE]
    if state.get("pending_site") in options:
        state["nav_site"] = state.pop("pending_site")
    if state.get("nav_site") not in options:
        state["nav_site"] = HOME
    with st.sidebar:
        st.html(f'<div class="brand">{LOGO}</div>')
        st.html('<div class="navhead">Workspace</div>')
        navigation = [HOME, *sites, ADD_SITE]
        state["nav_choice"] = state["nav_site"] if state["nav_site"] in navigation else None
        st.radio("Sites", navigation, key="nav_choice", index=None, label_visibility="collapsed",
                 on_change=choose_workspace,
                 format_func=lambda v: {HOME: "Overview", ADD_SITE: "+ New forecast"}.get(v, v))
        site = state["nav_site"]
        view = None
        if site == AZM:
            st.html('<div class="navhead">View</div>')
            view = st.radio("View", list(VIEWS), key="nav_view", label_visibility="collapsed",
                            format_func=lambda v: {"Tomorrow": "Forecast", "Backtest": "Past performance", "Failure gallery": "Largest errors"}[v])
        st.divider()
    if site == HOME:
        home_page()
    elif site == AZM:
        VIEWS[view]()
    elif site == ADD_SITE:
        new_site_page()
    else:
        added_site_page(site)

if __name__ == "__main__":
    main()
