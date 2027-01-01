"""Day-ahead forecast and generator recommendation service.

One combined model serves every building: Ridge regression, XGBoost and a
neural network were each trained on all supplied datasets together, and the
one chosen on the validation months is served (models/global_model.py,
models/combined_training.py). There is no model per building.

For Azm, clients send a midnight issue time and whatever complete hourly readings
they have (kW, Lebanese local time). The service answers with 24 hourly
forecasts, an upper estimate of net load, the generator configuration that
covers it, and a plain statement of which inputs were missing.

Weather is not an input: forecast weather did not reduce the error in the
rolling-origin check (WEEK2_RESULTS.md), so a missing weather feed cannot
degrade this service. Missing meter history can, and each hour says which
fallback it used. The operator keeps the final decision.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone
import math
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..features.recent import RecentInputs
from ..generators.policy import Generator, hold_short_dips, recommend
from ..models.baselines import predict
from ..models.explain import describe
from ..models.walk_forward import recent_error_margin

DEFAULT_MODEL_PATH = 'outputs/serving/azm_bundle.joblib'
FALLBACK_REASONS = {'last_week': 'recent_meter_history_missing',
                    'weekday_average': 'recent_and_last_week_meter_history_missing',
                    'unavailable': 'history_and_profile_missing'}


class Reading(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    timestamp_local: datetime
    load_kw: float | None = Field(default=None, ge=0)
    pv_kw: float | None = Field(default=None, ge=0)

    @model_validator(mode='after')
    def check_hour(self):
        stamp = self.timestamp_local
        if stamp.tzinfo is not None or any((stamp.minute, stamp.second, stamp.microsecond)):
            raise ValueError('Use a whole hour in Lebanese local time without a UTC offset')
        if self.load_kw is None and self.pv_kw is None:
            raise ValueError('Provide load_kw or pv_kw')
        return self


class ForecastRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    issue_time_local: datetime
    readings: list[Reading] = Field(default_factory=list, max_length=20000)
    apply_fallbacks: bool = Field(default=True, description='False leaves hours without the main model empty '
                                  '(used only to measure what the fallbacks are worth)')
    known_schedule_change: bool = Field(default=False, description='Operator reports a closure, event or term change; generator advice requires handoff.')

    @model_validator(mode='after')
    def check_history(self):
        issue = self.issue_time_local
        if issue.tzinfo is not None or any((issue.hour, issue.minute, issue.second, issue.microsecond)):
            raise ValueError('Issue time must be midnight in Lebanese local time without a UTC offset')
        zone = ZoneInfo('Asia/Beirut')
        seen = set()
        for reading in self.readings:
            stamp = reading.timestamp_local
            if stamp in seen:
                raise ValueError('Duplicate reading timestamp')
            seen.add(stamp)
            if stamp + timedelta(hours=1) > issue:
                raise ValueError('All hourly readings must be completed by issue time')
            first, second = stamp.replace(tzinfo=zone, fold=0), stamp.replace(tzinfo=zone, fold=1)
            if first.utcoffset() != second.utcoffset():
                raise ValueError('Ambiguous or nonexistent DST reading hour requires clarification')
        # Ordinary 24-hour days only; the two clock-change days per year are refused.
        for hour in range(25):
            stamp = issue + timedelta(hours=hour)
            if stamp.replace(tzinfo=zone, fold=0).utcoffset() != stamp.replace(tzinfo=zone, fold=1).utcoffset():
                raise ValueError('DST transition forecast days are pending explicit clock handling')
        elapsed = ((issue + timedelta(days=1)).replace(tzinfo=zone).astimezone(timezone.utc)
                   - issue.replace(tzinfo=zone).astimezone(timezone.utc))
        if elapsed != timedelta(hours=24):
            raise ValueError('DST transition forecast days are not supported')
        return self


class SiteReading(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    timestamp_local: datetime
    net_kw: float


class SiteGenerator(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    generator_id: str = Field(min_length=1, max_length=40)
    usable_capacity_kw: float = Field(gt=0)


class SiteForecastRequest(BaseModel):
    """History and equipment of a site the service has no model for."""
    model_config = ConfigDict(extra='forbid')
    site_name: str = Field(default='New site', max_length=80)
    location: str = Field(default='', max_length=120, description='Free text; kept with the answer, not used by the model')
    use_lebanese_holidays: bool = Field(default=True, description='Treat Lebanese public holidays as days off; '
                                        'switch off for a site outside Lebanon')
    readings: list[SiteReading] = Field(min_length=1, max_length=60000)
    issue_time_local: datetime | None = Field(default=None, description='Midnight of the day to forecast; '
                                              'default is the day after the last reading')
    generators: list[SiteGenerator] = Field(default_factory=list, max_length=8)
    allow_parallel: bool = False
    reserve_margin_fraction: float = Field(default=0.1, ge=0, le=1)
    minimum_run_hours: int = Field(default=3, ge=1, le=24)

    @model_validator(mode='after')
    def check(self):
        seen = set()
        for reading in self.readings:
            stamp = reading.timestamp_local
            if stamp.tzinfo is not None or any((stamp.minute, stamp.second, stamp.microsecond)):
                raise ValueError('Readings must be whole hours in local time without a UTC offset')
            if stamp in seen:
                raise ValueError('Duplicate reading timestamp')
            seen.add(stamp)
        issue = self.issue_time_local
        if issue is not None and (issue.tzinfo is not None or any((issue.hour, issue.minute, issue.second, issue.microsecond))):
            raise ValueError('Issue time must be a midnight in local time without a UTC offset')
        if len({unit.generator_id for unit in self.generators}) != len(self.generators):
            raise ValueError('Generator names must be unique')
        issue = issue or (max(seen).replace(hour=0) + timedelta(days=1))
        if any(stamp + timedelta(hours=1) > issue for stamp in seen):
            raise ValueError('All readings must be completed before issue time; future readings are not silently ignored')
        if self.use_lebanese_holidays:
            zone = ZoneInfo('Asia/Beirut')
            for stamp in [*seen, *(issue + timedelta(hours=h) for h in range(25))]:
                if stamp.replace(tzinfo=zone, fold=0).utcoffset() != stamp.replace(tzinfo=zone, fold=1).utcoffset():
                    raise ValueError('Ambiguous or nonexistent Lebanese DST hour requires explicit clock handling')
        self.issue_time_local = issue
        return self


class ComingHourRequest(BaseModel):
    """Readings up to now; the answer is for the hour that follows the last one."""
    model_config = ConfigDict(extra='forbid')
    readings: list[SiteReading] = Field(min_length=1, max_length=60000)
    hour_local: datetime | None = Field(default=None, description='Start of the hour to forecast; '
                                        'default is the hour after the last reading')
    use_lebanese_holidays: bool = True
    use_azm_generators: bool = Field(default=False, description='Apply the stored Azm generator policy')
    generators: list[SiteGenerator] = Field(default_factory=list, max_length=8)
    allow_parallel: bool = False
    reserve_margin_fraction: float = Field(default=0.1, ge=0, le=1)

    @model_validator(mode='after')
    def check(self):
        stamps = [reading.timestamp_local for reading in self.readings]
        if self.hour_local is None and all(stamp.tzinfo is None for stamp in stamps):
            self.hour_local = max(stamps) + timedelta(hours=1)
        for stamp in [*stamps, self.hour_local]:
            if stamp is None or stamp.tzinfo is not None or any((stamp.minute, stamp.second, stamp.microsecond)):
                raise ValueError('Use whole hours in local time without a UTC offset')
        if len(set(stamps)) != len(stamps):
            raise ValueError('Duplicate reading timestamp')
        if max(stamps) >= self.hour_local:
            raise ValueError('All readings must be completed before the hour to forecast')
        if self.use_lebanese_holidays:
            zone = ZoneInfo('Asia/Beirut')
            for stamp in [*stamps, self.hour_local]:
                if stamp.replace(tzinfo=zone, fold=0).utcoffset() != stamp.replace(tzinfo=zone, fold=1).utcoffset():
                    raise ValueError('Ambiguous or nonexistent Lebanese DST hour requires explicit clock handling')
        if len({unit.generator_id for unit in self.generators}) != len(self.generators):
            raise ValueError('Generator names must be unique')
        return self


def coming_hour(request, models, policy=None):
    """Forecast of the coming hour, and the smallest unit that covers its upper estimate."""
    from itertools import combinations
    from ..models.coming_hour import forecast_coming_hour
    result = forecast_coming_hour({r.timestamp_local: r.net_kw for r in request.readings}, request.hour_local,
                                  _public_holidays() if request.use_lebanese_holidays else set(), models)
    if policy is not None:
        units = [Generator(item['generator_id'], float(item['usable_capacity_kw']), item.get('available', True))
                 for item in policy['generators']]
        allowed, reserve = policy['allowed_configurations'], float(policy['reserve_margin_fraction'])
    else:
        units = [Generator(u.generator_id, u.usable_capacity_kw) for u in request.generators]
        names = [u.generator_id for u in units]
        sizes = range(1, len(names) + 1) if request.allow_parallel else (1,)
        allowed = [list(c) for size in sizes for c in combinations(names, size)]
        reserve = request.reserve_margin_fraction
    result['generator'] = None
    if units and result['available'] and result['net_upper_kw'] is not None:
        choice = recommend(max(result['net_upper_kw'], 0.0), units, allowed_configurations=allowed,
                           reserve_margin_fraction=reserve)
        result['generator'] = {'status': choice['status'], 'configurations': choice['candidate_configurations'],
                               'capacity_kw': choice['selected_capacity_kw'],
                               'required_capacity_kw': choice['required_capacity_kw']}
    return {**result, 'units': 'kW',
            'model': {'label': 'Mean of Ridge, XGBoost and a neural network', 'training_data': 'simulated buildings only'},
            'operational_status': {'status': 'simulation_only', 'operational_use_allowed': False,
                                   'requires_operator_handoff': True,
                                   'message': 'Covers one hour only. The day-ahead plan is unchanged; the operator decides.'}}


def _public_holidays():
    """Lebanese public holidays if the list is available; an empty set otherwise."""
    from ..data.calendar_days import DEFAULT_PATH, load_public_holidays
    for path in (Path('config/lebanon_public_holidays.csv'), DEFAULT_PATH):
        if path.is_file():
            return set(load_public_holidays(path))
    return set()


def site_forecast(request, model):
    from ..models.site_forecast import forecast_site
    series = {reading.timestamp_local: reading.net_kw for reading in request.readings}
    issue = request.issue_time_local or (max(series) + timedelta(hours=1)).replace(hour=0)
    if issue.hour:
        issue = issue.replace(hour=0) + timedelta(days=1)
    result = forecast_site(series, issue, _public_holidays() if request.use_lebanese_holidays else set(),
                           [unit.model_dump() for unit in request.generators], allow_parallel=request.allow_parallel,
                           reserve_margin_fraction=request.reserve_margin_fraction,
                           minimum_run_hours=request.minimum_run_hours, model=model)
    return {'site_name': request.site_name, 'location': request.location,
            'operational_status': {'status': 'demonstration_only', 'operational_use_allowed': False,
                                   'requires_operator_handoff': True,
                                   'message': 'Uploaded equipment values and site performance are unverified; human review is required.'},
            'holiday_calendar': 'Lebanon' if request.use_lebanese_holidays else 'none', **result}


def _chain(series, inputs, model, profile, stamp, apply_fallbacks=True):
    """Main model, then last week's reading, then the stored weekday profile."""
    features, available = inputs.features(stamp)
    if features is not None:
        return float(model.predict([features])[0]), 'model', available
    if apply_fallbacks:
        for method in ('last_week', 'weekday_average'):
            result = predict(series, profile, stamp, method)
            if result is not None:
                return result[0], method, result[1]
    return None, 'unavailable', None


def _recent_errors(bundle, net, inputs, issue):
    """Errors of the served model on the days before the issue time.

    Days before the training cutoff use the stored out-of-sample errors;
    later days are computed from the readings in the request. Every error
    belongs to an hour that finished before midnight.
    """
    errors = dict(bundle['stored_model_errors_kw'])
    rows, stamps = [], []
    for back in range(1, bundle['recent_error_window_days'] + 1):
        for hour in range(24):
            stamp = issue - timedelta(days=back) + timedelta(hours=hour)
            if stamp < bundle['training_end_exclusive'] or stamp not in net:
                continue
            features, _ = inputs.features(stamp)
            if features is not None:
                rows.append(features)
                stamps.append(stamp)
    if rows:
        for stamp, value in zip(stamps, bundle['models']['net'].predict(rows)):
            errors[stamp] = net[stamp] - float(value)
    return errors


def _peak_drivers(bundle, inputs, hourly, holidays):
    """Why the highest hour of the plan is what it is: input contributions that add up to the forecast
    (exact for Ridge, TreeSHAP for XGBoost; none for the neural network)."""
    planned = [row for row in hourly if row['net_upper_kw'] is not None]
    if not planned:
        return {'available': False, 'reason': 'No forecast was produced.'}
    peak = max(planned, key=lambda row: row['net_upper_kw'])
    if peak['net_method'] != 'model':
        return {'available': False, 'timestamp_local': peak['timestamp_local'],
                'reason': 'The peak hour uses a fallback, which has no input-by-input explanation.'}
    stamp = datetime.fromisoformat(peak['timestamp_local'])
    features, _ = inputs.features(stamp)
    explained = bundle['models']['net'].contributions(features)
    if explained is None:
        return {'available': False, 'timestamp_local': peak['timestamp_local'],
                'reason': 'The served neural network has no input-by-input explanation.'}
    level, parts = explained
    return {'available': True, 'method': 'linear' if bundle['models']['net'].algorithm == 'ridge' else 'treeshap',
            'timestamp_local': peak['timestamp_local'], 'forecast_kw': peak['net_kw'],
            'upper_kw': peak['net_upper_kw'], 'margin_kw': peak['margin_kw'], 'average_level_kw': level,
            'is_public_holiday': stamp.date() in holidays,
            'drivers': describe(features, parts, stamp, limit=3, holiday=stamp.date() in holidays)}


def _input_status(methods, margin_basis, holiday_known):
    counts = Counter(methods)
    notes = []
    if counts['unavailable']:
        level = 'unavailable'
        notes.append(f"No forecast for {counts['unavailable']} of 24 hours: no usable history or profile.")
    elif counts['model'] == 24:
        level = 'full'
        notes.append('Full inputs: every hour uses the main model.')
    else:
        level = 'fallback'
        notes.append(f"Meter history incomplete: {24 - counts['model']} of 24 hours use a simpler fallback "
                     f"({counts['last_week']} last week's reading, {counts['weekday_average']} weekday average).")
    if not holiday_known:
        notes.append('Public-holiday calendar does not cover this date; it is treated as a normal day.')
        level = 'fallback' if level == 'full' else level
    if level != 'unavailable' and margin_basis.count('stored_errors'):
        notes.append('Safety margin uses stored errors for some hours because recent history is too short.')
    return {'level': level, 'message': ' '.join(notes), 'net_hours_by_method': dict(counts),
            'weather_required': False, 'holiday_calendar_known': holiday_known}


def forecast(bundle, request):
    issue = request.issue_time_local
    if issue < bundle['training_end_exclusive']:
        raise ValueError('Issue time precedes the model training cutoff')
    holidays = set(bundle['holidays'])
    holiday_known = any(start <= issue.date() <= end for start, end in bundle['holiday_covered_periods'])
    load = {r.timestamp_local: r.load_kw for r in request.readings if r.load_kw is not None}
    pv = {r.timestamp_local: r.pv_kw for r in request.readings if r.pv_kw is not None}
    net = {stamp: load[stamp] - pv[stamp] for stamp in load.keys() & pv.keys()}
    policy = bundle['generator_policy']
    generators = [Generator(item['generator_id'], float(item['usable_capacity_kw']), item.get('available', True))
                  for item in policy['generators']]
    reserve = float(policy['reserve_margin_fraction'])
    inputs = RecentInputs(net, holidays)
    errors = _recent_errors(bundle, net, inputs, issue)
    hourly, methods, basis = [], [], []
    for hour in range(24):
        stamp = issue + timedelta(hours=hour)
        solar_result = predict(pv, bundle['profiles']['pv'], stamp, 'weekday_average')
        solar = solar_result[0] if solar_result else None
        net_value, method, available = _chain(net, inputs, bundle['models']['net'], bundle['profiles']['net'],
                                              stamp, request.apply_fallbacks)
        # Demand = net load + solar: the combined model forecasts net load only.
        demand = net_value + solar if net_value is not None and solar is not None else None
        load_method = method if demand is not None else 'unavailable'
        margin, margin_basis = None, None
        if method == 'model':
            margin = recent_error_margin(errors, issue, hour, quantile=bundle['quantile'],
                                         window_days=bundle['recent_error_window_days'],
                                         minimum_days=bundle['recent_error_minimum_days'])
            margin_basis = 'recent_errors'
        if margin is None and method != 'unavailable':
            margin, margin_basis = bundle['stored_margins_kw'].get(method, {}).get(hour), 'stored_errors'
        upper = net_value + margin if net_value is not None and margin is not None else None
        if any(value is not None and not math.isfinite(value) for value in (demand, solar, net_value, upper)):
            raise ValueError('Model produced a nonfinite value')
        if upper is None:
            advice = {'status': 'unavailable', 'configurations': [], 'capacity_kw': None, 'required_capacity_kw': None}
        else:
            choice = recommend(max(upper, 0.0), generators, allowed_configurations=policy['allowed_configurations'],
                               reserve_margin_fraction=reserve)
            advice = {'status': choice['status'], 'configurations': choice['candidate_configurations'],
                      'capacity_kw': choice['selected_capacity_kw'], 'required_capacity_kw': choice['required_capacity_kw']}
        methods.append(method)
        basis.append(margin_basis)
        hourly.append({'timestamp_local': stamp.isoformat(), 'load_kw': demand, 'pv_kw': solar,
                       'net_kw': net_value, 'net_upper_kw': upper, 'load_method': load_method,
                       'net_method': method, 'net_fallback_reason': FALLBACK_REASONS.get(method),
                       'margin_kw': margin, 'margin_basis': margin_basis,
                       'net_latest_input_available_at_local': available.isoformat() if available else None,
                       'negative_load_prediction': demand is not None and demand < 0,
                       'generator': advice})
    # Hold the larger configuration through dips shorter than the minimum run (capacity only goes up).
    minimum_run = int(policy.get('minimum_run_hours', 1))
    by_capacity = {}
    for configuration in policy['allowed_configurations']:
        capacity = math.fsum(g.usable_capacity_kw for g in generators if g.generator_id in configuration)
        by_capacity.setdefault(capacity, []).append(sorted(configuration))
    held = hold_short_dips([row['generator']['capacity_kw'] for row in hourly], minimum_run)
    for row, capacity in zip(hourly, held):
        row['generator']['held_through_short_dip'] = capacity != row['generator']['capacity_kw']
        if row['generator']['held_through_short_dip']:
            row['generator'].update(capacity_kw=capacity, configurations=by_capacity[capacity])
    operational = {'status': 'simulation_only', 'operational_use_allowed': False,
        'message': 'Simulation only: generator ratings, permitted combinations and operating policy are unconfirmed. '
                   'September failed the proposed safety condition. Input completeness is not a safety approval.',
        'requires_operator_handoff': True, 'known_schedule_change': request.known_schedule_change}
    if request.known_schedule_change:
        operational['message'] += ' A schedule change was reported: use the established operator procedure.'
    return {'site_id': 'azm', 'timezone': 'Asia/Beirut', 'units': 'kW', 'issue_time_local': issue.isoformat(),
            'model': _model_card(bundle),
            'operational_status': operational,
            'peak_drivers': _peak_drivers(bundle, inputs, hourly, holidays),
            'status': 'development_not_final_tested',
            'model_training_end_exclusive': bundle['training_end_exclusive'].isoformat(),
            'source_sha256': bundle['source_sha256'],
            'input_status': _input_status(methods, basis, holiday_known),
            'upper_estimate': {'target_quantile': bundle['quantile'],
                               'basis': 'point forecast plus the upper range of its errors on recent days',
                               'window_days': bundle['recent_error_window_days']},
            'generator_policy': {'status': policy['status'], 'reserve_margin_fraction': reserve,
                                 'rule': policy['selection_rule'],
                                 'minimum_run_hours': minimum_run,
                                 'capacities_kw': {g.generator_id: g.usable_capacity_kw for g in generators},
                                 'allowed_configurations': policy['allowed_configurations']},
            'limitations': ['Advice is hourly-average sizing: it does not cover instantaneous peaks, '
                            'switching limits or fuel optimality.',
                            'Capacities are the highest outputs observed in the data, not confirmed ratings.',
                            'The upper estimate is empirical (about 9 hours in 10), not a guarantee.',
                            'The operator keeps the final decision.'],
            'hourly': hourly}


def _model_card(bundle):
    """Which combined model answered, and what it was trained on."""
    from ..models.global_model import LABELS
    served = bundle.get('served_algorithm')
    return {'served_algorithm': served, 'label': LABELS.get(served, served),
            'trained_algorithms': sorted(bundle.get('global_models', {})),
            'training_sources': bundle.get('training_sources', {}),
            'one_model_for_every_building': True}


def create_app(bundle=None, coming_hour_models=None):
    app = FastAPI(title='Day-ahead forecast and generator advice (one combined model)', version='0.3.0')

    def model_path():
        return Path(os.environ.get('AZM_MODEL_PATH', DEFAULT_MODEL_PATH))

    def load_bundle():
        nonlocal bundle
        if bundle is not None:
            return bundle
        if not model_path().is_file():
            raise HTTPException(503, 'Model missing. Run scripts/build_serving_bundle.py, then retry.')
        import joblib

        from ..models.serving import INPUTS
        try:
            loaded = joblib.load(model_path())
            required = {'models', 'global_models', 'served_algorithm', 'profiles', 'generator_policy',
                        'training_end_exclusive', 'stored_margins_kw', 'stored_model_errors_kw', 'quantile', 'recent_error_window_days', 'recent_error_minimum_days',
                        'holidays', 'holiday_covered_periods', 'source_sha256'}
            if not isinstance(loaded, dict) or not required <= loaded.keys():
                raise ValueError('Incompatible model bundle')
            if not hasattr(loaded['models']['net'], 'predict') or loaded['served_algorithm'] not in loaded['global_models']:
                raise ValueError('Missing prediction model')
            if loaded.get('inputs') != INPUTS:
                raise ValueError('Model built for older inputs')
            bundle = loaded
        except Exception as error:
            # Local administrator-owned artifacts only; never deserialize uploaded models.
            raise HTTPException(503, 'Model unreadable or incompatible. Rebuild the local bundle and retry; '
                                'no forecast was issued.') from error
        return bundle

    def load_coming_hour():
        nonlocal coming_hour_models
        if coming_hour_models is None:
            from ..models.coming_hour import MODEL_FILE, TASK
            path = model_path().with_name(MODEL_FILE)
            if not path.is_file():
                raise HTTPException(503, 'Coming-hour model missing. Run scripts/evaluate_hour_ahead.py, then retry. '
                                    'The day-ahead plan does not need it.')
            import joblib
            try:
                loaded = joblib.load(path)
                if loaded['task'] != TASK or not loaded['models']:
                    raise ValueError('Not a coming-hour model')
                coming_hour_models = loaded['models']
            except Exception as error:
                raise HTTPException(503, 'Coming-hour model unreadable. Run scripts/evaluate_hour_ahead.py, '
                                    'then retry.') from error
        return coming_hour_models

    @app.get('/health')
    def health():
        try:
            load_bundle()
            return {'status': 'ready', 'operational_use_allowed': False}
        except HTTPException:
            return {'status': 'model_missing' if not model_path().is_file() else 'model_unreadable',
                    'operational_use_allowed': False}

    @app.post('/forecast')
    def endpoint(request: ForecastRequest):
        active = load_bundle()
        try:
            return forecast(active, request)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    @app.post('/sites/forecast')
    def new_site(request: SiteForecastRequest):
        """Forecast a site from its uploaded history with the one combined model."""
        active = load_bundle()
        try:
            return {**site_forecast(request, active['global_models'][active['served_algorithm']]),
                    'model': _model_card(active)}
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.post('/coming-hour')
    def coming_hour_endpoint(request: ComingHourRequest):
        """Forecast the hour after the last reading. Does not change the day-ahead plan."""
        models = load_coming_hour()
        policy = load_bundle()['generator_policy'] if request.use_azm_generators else None
        try:
            return coming_hour(request, models, policy)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    return app


app = create_app()
