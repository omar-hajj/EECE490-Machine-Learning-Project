"""Consequential input corruption, refusal/recovery, and operational handoff."""
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from lebanon_energy.api.service import create_app
from lebanon_energy.data.upload import parse_history
import test_api as api_fixtures
import model_fixtures


def content(rows):
    return ('timestamp,load_kw,pv_kw\n'+'\n'.join(','.join(map(str,row)) for row in rows)).encode()


class UploadReliabilityTests(unittest.TestCase):
    def test_dashboard_errors_use_identical_eligible_hours(self):
        from lebanon_energy.app.main import day_scores
        rows=[{'actual_kw':10.,'forecast_kw':11.,'baseline_kw':12.,'verdict':'right-sized'},
              {'actual_kw':100.,'forecast_kw':0.,'baseline_kw':None,'verdict':'undersized'}]
        scores=day_scores(rows)
        self.assertEqual(scores['comparison_hours'],1)
        self.assertEqual(scores['model'],1.)
        self.assertEqual(scores['baseline'],2.)
        self.assertEqual(scores['undersized'],1) # Outcomes remain counted; only error comparison is paired.

    def test_partial_hours_are_excluded_not_silently_averaged(self):
        rows=[('2026-06-01 00:00',10,1),('2026-06-01 00:30',20,3),('2026-06-01 01:00',100,0)]
        net,note=parse_history(content(rows),1.)
        self.assertEqual(net,{datetime(2026,6,1):13.})
        self.assertIn('1 incomplete hours excluded',note)

    def test_bad_row_rejects_whole_upload(self):
        valid=[('2026-06-01 00:00',10,0),('2026-06-01 01:00',11,0)]
        for invalid in [('2026-06-01 00:00',2,0),('2026-06-01 02:00','NaN',0),
                        ('2026-06-01 02:00',2,''),('2026-06-01 02:00+03:00',2,0),
                        ('2026-06-01 02:00',-1,0),('bad',2,0)]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                parse_history(content(valid+[invalid]),1.)

    def test_bundled_example_converts_watts_and_has_complete_hours(self):
        net,_=parse_history(Path('docs/example_site_history.csv').read_bytes(),.001)
        self.assertEqual(len(net),1008)
        self.assertEqual(min(net),datetime(2026,3,2))
        self.assertTrue(all(abs(v)<100 for v in net.values()))


class ServiceRecoveryTests(unittest.TestCase):
    def test_profile_error_replay_never_uses_later_readings(self):
        from lebanon_energy.models.site_forecast import historical_profile_residuals
        start=datetime(2026,6,1)
        history={start+timedelta(hours=h):20. for h in range(35*24)}
        a=historical_profile_residuals(history,start+timedelta(days=14))
        last=max(history);history[last]=99999.
        b=historical_profile_residuals(history,start+timedelta(days=14))
        self.assertEqual({t:v for t,v in a.items() if t<last},{t:v for t,v in b.items() if t<last})
        self.assertAlmostEqual(b[last],99979.)

    def test_record_verification_rejects_missing_or_nonfinite_scores(self):
        from lebanon_energy.evaluation.final_test import compare
        for other in ({}, {'mae':float('nan')}):
            with self.assertRaises(ValueError):compare({'mae':1.},other)

    def test_corrupt_missing_and_repaired_model_in_same_process(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bundle.joblib'
            with patch.dict('os.environ',{'AZM_MODEL_PATH':str(path)}):
                client=TestClient(create_app())
                body={'issue_time_local':'2026-08-10T00:00:00'}
                self.assertEqual(client.post('/forecast',json=body).status_code,503)
                path.write_bytes(b'not a joblib model')
                self.assertEqual(client.get('/health').json()['status'],'model_unreadable')
                self.assertEqual(client.post('/forecast',json=body).status_code,503)
                # Restoring a valid artifact must recover without restarting the API.
                import joblib
                fixture=api_fixtures.ApiTests();fixture.setUp()
                joblib.dump(fixture.bundle,path)
                self.assertEqual(client.post('/forecast',json=body).status_code,200)
                self.assertEqual(client.get('/health').json()['status'],'ready')

    def test_complete_inputs_do_not_imply_operational_approval(self):
        fixture=api_fixtures.ApiTests();fixture.setUp()
        readings=[fixture.reading(lag,hour) for hour in range(24) for lag in (24,168)]
        response=fixture.request(readings,known_schedule_change=True).json()
        self.assertEqual(response['input_status']['level'],'full')
        self.assertFalse(response['operational_status']['operational_use_allowed'])
        self.assertTrue(response['operational_status']['requires_operator_handoff'])
        self.assertTrue(response['operational_status']['known_schedule_change'])

    def test_new_site_rejects_future_data_then_recovers_with_valid_request(self):
        client=TestClient(create_app(model_fixtures.site_bundle()))
        readings=[{'timestamp_local':(datetime(2026,6,1)+timedelta(hours=h)).isoformat(),'net_kw':20.}
                  for h in range(35*24)]
        bad={'readings':readings,'issue_time_local':'2026-06-10T00:00:00'}
        self.assertEqual(client.post('/sites/forecast',json=bad).status_code,422)
        good=client.post('/sites/forecast',json={'readings':readings})
        self.assertEqual(good.status_code,200,good.text)
        self.assertEqual(len(good.json()['hourly']),24)


if __name__=='__main__':unittest.main()
