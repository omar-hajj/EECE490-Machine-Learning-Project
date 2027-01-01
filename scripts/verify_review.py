"""Verify a fresh synthetic task, API outage recovery, UI workflow and recorded results.

Needs the model file outputs/serving/azm_bundle.joblib, not the data ZIP. --reproduce adds the existing September
record replay; it never opens a new final test or selects model settings.
"""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.parse
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from fastapi.testclient import TestClient
from threadpoolctl import threadpool_limits
from lebanon_energy.api.service import create_app
from lebanon_energy.data.upload import parse_history
from lebanon_energy.evaluation.final_test import compare


def matching_hours(first, second):
    if len(first) != len(second):return False
    return all(max(compare(a,b).values(),default=0.)<=1e-6 for a,b in zip(first,second))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reproduce', action='store_true')
    parser.add_argument('--archive', type=Path, default=Path('../Data for EECE 490 Project.zip'))
    parser.add_argument('--output-dir', type=Path, default=Path('outputs/review_verification'))
    args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    start=datetime(2026,5,1);stream=io.StringIO();writer=csv.writer(stream)
    writer.writerow(['timestamp','load_w','pv_w'])
    for h in range(40*48):
        stamp=start+timedelta(minutes=30*h)
        net=40. if 8<=stamp.hour<18 else 20.
        pv=5. if 7<=stamp.hour<19 else 0.
        writer.writerow([stamp.isoformat(),1000*(net+pv),1000*pv])
    content=stream.getvalue().encode();fixture=args.output_dir/'fresh_workshop.csv';fixture.write_bytes(content)
    net,note=parse_history(content,.001)
    assert len(net)==960 and min(net)==start and len({t.date() for t in net})==40
    client=TestClient(create_app())
    body={'site_name':'Review workshop','readings':[{'timestamp_local':t.isoformat(),'net_kw':v} for t,v in sorted(net.items())],
          'use_lebanese_holidays':False,'generators':[{'generator_id':'Small','usable_capacity_kw':30},
                                                   {'generator_id':'Large','usable_capacity_kw':60}]}
    with threadpool_limits(limits=1):
        response=client.post('/sites/forecast',json=body)
    assert response.status_code==200,response.text
    data=response.json();assert len(data['hourly'])==24
    assert data['issue_time_local']=='2026-06-10T00:00:00'
    for row in data['hourly']:
        hour=datetime.fromisoformat(row['timestamp_local']).hour
        expected=40. if 8<=hour<18 else 20.
        # Within 10%: the served combined XGBoost rounds a perfectly regular pattern to its
        # learned levels (about 19.7 kW for 20 kW); the per-building Ridge it replaced was exact.
        assert abs(row['net_kw']-expected)<.1*expected
        assert row['generator']['configurations']==[['Large' if 8<=hour<18 else 'Small']]
    # Invalid request and subsequent valid request on the same process.
    assert client.post('/sites/forecast',json={**body,'readings':body['readings'][:20]}).status_code==422
    with threadpool_limits(limits=1):
        repeated=client.post('/sites/forecast',json=body)
    assert repeated.status_code==200 and matching_hours(repeated.json()['hourly'],data['hourly'])
    print('Fresh CSV -> strict parser -> API -> 24-hour plan matched expected 20/40 kW (within 10%) and Small/Large schedule.',flush=True)

    from streamlit.testing.v1 import AppTest
    import os
    calls=[];offline=[True]
    def transport(request,timeout=120,**kwargs):
        if offline[0]:raise urllib.error.URLError('Deliberate API outage for recovery test')
        payload=json.loads(request.data.decode());calls.append(payload) if 'site_name' in payload else None
        result=client.post(urllib.parse.urlparse(request.full_url).path,json=payload)
        if result.status_code!=200:
            raise urllib.error.HTTPError(request.full_url,result.status_code,'refused',{},io.BytesIO(result.content))
        return io.BytesIO(result.content)
    with patch.dict(os.environ,{'AZM_HISTORY_CSV':'outputs/review_verification/not-present.csv'}), \
            patch('urllib.request.urlopen',side_effect=transport),threadpool_limits(limits=1):
        app=AppTest.from_file(str(Path('src/lebanon_energy/app/main.py').resolve()),default_timeout=60).run()
        assert not app.exception
        app.session_state['site_net']=net;app.session_state['site_note']=note
        app.session_state['site_units']=[{'Name':'Small','Capacity (kW)':30.},{'Name':'Large','Capacity (kW)':60.}]
        next(w for w in app.radio if w.label=='Sites').set_value('+ Add a site').run()
        next(w for w in app.text_input if w.label=='Site name').input('Review workshop')
        # Holidays are disabled for the synthetic fixture; it is not a Lebanese performance claim.
        for w in app.radio:
            if w.label=='Public holidays':w.set_value('None (site outside Lebanon)')
        app.run()
        next(w for w in app.button if w.label=='Add the site').click().run()
        assert not app.exception and not app.session_state['sites']
        assert 'Cannot reach' in app.session_state['site_error']
        offline[0]=False
        next(w for w in app.button if w.label=='Add the site').click().run(timeout=60)
        assert not app.exception and 'Review workshop' in app.session_state['sites']
        ui_data=app.session_state['sites']['Review workshop']['result']
        assert matching_hours(ui_data['hourly'],data['hourly']), json.dumps({
            'request':{k:v for k,v in calls[-1].items() if k!='readings'},
            'max_net_difference':max(abs(a['net_kw']-b['net_kw']) for a,b in zip(ui_data['hourly'],data['hourly']))})
        assert len(app.warning)>0  # Equipment/safety uncertainty cannot hide behind a green input banner.
        next(w for w in app.button if w.label=='Remove this site').click().run()
        assert not app.exception and 'Review workshop' not in app.session_state['sites']
    print('Streamlit page: API outage shown, retry succeeded, sidebar result matched API, removal recovered.',flush=True)
    result={'run_time_utc':datetime.now(timezone.utc).isoformat(),'fresh_synthetic_task':{
        'input_hours':960,'input_days':40,'issue_time':data['issue_time_local'],'expected_net_kw':'20 outside 08–18; 40 inside',
        'expected_plan':'Small 00–08, Large 08–18, Small 18–24; capacities 30/60 kW; reserve 10%',
        'max_forecast_error_kw':max(abs(r['net_kw']-(40 if 8<=datetime.fromisoformat(r['timestamp_local']).hour<18 else 20)) for r in data['hourly']),
        'passed':True,'limitation':'Synthetic functional contract, not real-world accuracy or safety evidence.'},
        'streamlit_integration':{'passed':True,'checks':['initial view','add site','outage refusal','retry recovery','24 outputs and schedule','sidebar persistence','simulation warning','remove site'],
            'transport':'In-process TestClient via intercepted urllib; no real network outage claimed.',
            'upload':'Parser tested on fixture bytes; Streamlit state receives parsed data because AppTest does not implement native file selection.'}}
    if args.reproduce:
        command=[sys.executable,'scripts/final_test.py','--archive',str(args.archive),'--verify-recorded',
                 '--output-dir',str(args.output_dir/'final_test')]
        completed=subprocess.run(command,text=True,capture_output=True)
        (args.output_dir/'reproduction.log').write_text(completed.stdout+'\n'+completed.stderr)
        if completed.returncode:raise RuntimeError('Recorded-result replay failed; inspect reproduction.log')
    repeated_file=args.output_dir/'final_test/results.json'
    if repeated_file.is_file():
        original=json.loads(Path('results/final_test_azm.json').read_text());repeat=json.loads(repeated_file.read_text())
        assert repeat['mode']=='verification_of_recorded_final_test'
        assert original['source_sha256']==repeat['source_sha256']
        differences=compare(original['summary'],repeat['summary'])
        largest=max(differences.values());assert largest<=1e-6
        result['recorded_test_reproduction']={'numeric_scores':len(differences),'largest_difference':largest,'tolerance':1e-6,'passed':True,
            'note':'Replay of already-used September record; not a new independent test month.'}
        import numpy as np
        from collections import defaultdict
        from lebanon_energy.models.walk_forward import POINT_METHODS, UPPER_METHODS
        days=defaultdict(list)
        with (repeated_file.parent/'predictions.csv').open(newline='') as f:
            for row in csv.DictReader(f):
                if all(row.get(k) not in ('',None) for k in ('actual',*POINT_METHODS,*UPPER_METHODS)):
                    actual=float(row['actual'])
                    delta=abs(float(row['ridge_holiday'])-actual)-abs(float(row['last_week'])-actual)
                    days[row['timestamp_local'][:10]].append(delta)
        blocks=list(days.values());assert sum(map(len,blocks))==617
        rng=np.random.default_rng(42);samples=[]
        for _ in range(5000):
            selected=[blocks[i] for i in rng.integers(0,len(blocks),len(blocks))]
            samples.append(sum(map(sum,selected))/sum(map(len,selected)))
        result['posthoc_day_block_uncertainty']={
            'hours':617,'days':len(blocks),'replicates':5000,
            'ridge_minus_weekly_mae_kw':sum(map(sum,blocks))/617,
            'percentile_95_interval_kw':np.quantile(samples,[.025,.975]).tolist(),
            'interpretation':'Negative favors Ridge. Descriptive post-hoc interval; days may remain dependent and this is one site/month.'}
    else:result['recorded_test_reproduction']={'passed':None,'reason':'Run with --reproduce and the private ZIP to verify.'}
    (args.output_dir/'checks.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
