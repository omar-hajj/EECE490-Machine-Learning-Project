"""Strict CSV import for the local dashboard; no silent filling or clock shifts."""
import csv
import io
import math
from datetime import datetime

TIME_COLUMNS = ('timestamp', 'timestamp_local', 'time', 'datetime', 'date')
LOAD_COLUMNS = ('load_kw', 'load', 'load power', 'load_power', 'demand', 'consumption', 'load power (w)', 'load_w')
PV_COLUMNS = ('pv_kw', 'pv', 'solar', 'production', 'pv power (w)', 'pv_w')


def parse_history(content, scale):
    """Accept ISO or DD/MM/YYYY HH:MM local times and regular minute samples.

    Each sample represents the interval starting at its timestamp. Incomplete
    hours are excluded and counted. Bad rows, duplicates and missing PV in a
    supplied PV column reject the file instead of inventing zero production.
    """
    if scale not in (1., .001):
        raise ValueError('Choose power units kW or W.')
    reader = csv.DictReader(io.StringIO(content.decode('utf-8-sig')))
    if not reader.fieldnames or any(name is None for name in reader.fieldnames):
        raise ValueError('The CSV needs a header.')
    names = {name.strip().lower(): name for name in reader.fieldnames}
    if len(names) != len(reader.fieldnames):
        raise ValueError('Duplicate CSV column names.')
    pick = lambda options: next((names[key] for key in options if key in names), None)
    tc, lc, pc = pick(TIME_COLUMNS), pick(LOAD_COLUMNS), pick(PV_COLUMNS)
    if tc is None or lc is None:
        raise ValueError("The file needs 'timestamp' and 'load_kw' (or load_w) columns.")
    stamps = {}
    for number, row in enumerate(reader, 2):
        try:
            if None in row:
                raise ValueError('extra CSV fields')
            text = row[tc].strip()
            if '/' in text:
                # The bundled W-format example explicitly uses day/month/year.
                t = datetime.strptime(text, '%d/%m/%Y %H:%M')
            else:
                t = datetime.fromisoformat(text.replace('Z', '+00:00'))
            load = float(row[lc])
            pv = float(row[pc]) if pc else 0.
            if t.tzinfo is not None:
                raise ValueError('use local timestamps without UTC offsets; convert the clock explicitly first')
            if t.second or t.microsecond:
                raise ValueError('timestamps must be on minute boundaries')
            if not all(math.isfinite(v) and v >= 0 for v in (load, pv)):
                raise ValueError('load and PV must be finite nonnegative power values')
            if t in stamps:
                raise ValueError('duplicate timestamp')
            stamps[t] = (load - pv) * scale
        except (ValueError, TypeError, AttributeError) as error:
            raise ValueError(f'CSV row {number}: {error}. No rows were imported.') from error
    if len(stamps) < 2:
        raise ValueError('At least two readings are needed.')
    times = sorted(stamps)
    minutes = min((b - a).total_seconds() / 60 for a, b in zip(times, times[1:]))
    if minutes not in (1, 5, 10, 15, 20, 30, 60):
        raise ValueError('Use regular 1, 5, 10, 15, 20, 30 or 60-minute readings.')
    step = int(minutes)
    if any(t.minute % step for t in times):
        raise ValueError('Readings do not align with the detected sampling interval.')
    buckets = {}
    for t in times:
        buckets.setdefault(t.replace(minute=0), []).append(stamps[t])
    net = {t: math.fsum(values) / len(values) for t, values in buckets.items() if len(values) == 60 // step}
    if not net:
        raise ValueError('No complete hours; missing readings are not filled.')
    omitted = len(buckets) - len(net)
    note = (f'{len(net):,} hours over {len({t.date() for t in net})} days, '
            f'{min(net):%d %b %Y} to {max(net):%d %b %Y}. '
            + ('Net load = load minus PV. ' if pc else 'No PV column: the load itself is forecast. ')
            + f'{omitted} incomplete hours excluded; {step}-minute samples. Timestamp is interval start.')
    return net, note
