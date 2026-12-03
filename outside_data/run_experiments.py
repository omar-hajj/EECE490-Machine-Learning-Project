"""Recreate OPSD groups/weights and lagged NASA trials, isolated from the app."""
import csv,io,json,math,zipfile,hashlib
from pathlib import Path
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
import numpy as np
from threadpoolctl import threadpool_limits
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
OUT=HERE/'outputs';OUT.mkdir(exist_ok=True)
JUNE,JULY,AUG=[datetime(2026,m,1) for m in (6,7,8)]
local={'load':{},'pv':{}}
source=ROOT/'outputs/baselines_confirmed_azm/hourly_data.csv'
for r in csv.DictReader(source.open()):
 t=datetime.fromisoformat(r['timestamp_local_unverified'])
 if r['site_id']=='azm' and t<AUG:local[r['target']][t]=float(r['value_source_units'])
local['net']={t:local['load'][t]-local['pv'][t] for t in local['load'].keys()&local['pv'].keys()}
archive=HERE/'data/opsd-household_data-2020-04-15.zip'
foreign={}
with zipfile.ZipFile(archive) as z:
 meta=json.loads(z.read(next(n for n in z.namelist() if n.endswith('datapackage.json'))))
 fields=[f['name'] for f in meta['schemas']['60min']['fields'] if f.get('unit')]
 definitions={}
 for site in ['residential'+str(i) for i in range(1,7)]+['industrial'+str(i) for i in range(1,4)]:
  prefix='DE_KN_'+site+'_';pv=[c for c in fields if c.startswith(prefix) and (c[len(prefix):]=='pv' or c[len(prefix):].startswith('pv_'))]
  if pv:definitions[(site,'pv')]=(pv,[1]*len(pv))
  if prefix+'grid_export' in fields:definitions[(site,'net')]=([prefix+'grid_import',prefix+'grid_export'],[1,-1])
 foreign={key:{} for key in definitions};previous=None
 for r in csv.DictReader(io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.endswith('60min_singleindex.csv'))))):
  t=datetime.fromisoformat(r['utc_timestamp'].replace('Z','+00:00')).replace(tzinfo=None)
  if previous and t-previous[0]==timedelta(hours=1):
   old=previous[1];flags=(r.get('interpolated','')+';'+old.get('interpolated','')).lower()
   for key,(columns,signs) in definitions.items():
    if all(r[c] and old[c] and c.lower() not in flags for c in columns):
     delta=[float(r[c])-float(old[c]) for c in columns]
     if all(math.isfinite(v) and v>=0 for v in delta):foreign[key][t]=sum(a*b for a,b in zip(delta,signs))
  previous=t,r
nasa=next((HERE/'data').glob('POWER*.csv'));lines=nasa.read_text().splitlines();weather={}
for r in csv.DictReader(lines[lines.index('-END HEADER-')+1:]):
 t=datetime(*(int(r[k]) for k in ('YEAR','MO','DY','HR')),tzinfo=timezone.utc).astimezone(ZoneInfo('Asia/Beirut')).replace(tzinfo=None)
 v={k:float(r[k]) for k in ('T2M','ALLSKY_SFC_SW_DWN','RH2M','WS10M')}
 if all(math.isfinite(x) and x!=-999 for x in v.values()):weather[t]=v

def rows(series,cutoff,site,weather_required=False):
 scale=np.mean([abs(v) for t,v in series.items() if t<cutoff]);out=[]
 for t,y in sorted(series.items()):
  stamps=[t-timedelta(hours=h) for h in (24,168)]
  if not all(s in series for s in stamps) or weather_required and stamps[1] not in weather:continue
  assert all(s+timedelta(hours=1)<=t.replace(hour=0) for s in stamps)
  out.append((t,{'site':site,'hour_of_week':str(t.weekday()*24+t.hour),
                'lag24':series[stamps[0]]/scale,'lag168':series[stamps[1]]/scale},y/scale,y))
 return out,scale

from sklearn.pipeline import make_pipeline
from sklearn.feature_extraction import DictVectorizer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor
results=[];search=[];predictions=[]
def trial(target,mode,sites=(),weight=1.,nasa_mode=False,add_weather=False,families=('ridge','xgboost')):
 for family in families:
  selected=None
  for cutoff,end,label in ((JUNE,JULY,'selection_june'),(JULY,AUG,'exploratory_july')):
   data,scale=rows(local[target],cutoff,'azm',nasa_mode)
   if add_weather:
    data=[(t,{**x,**{'nasa_week_old_'+k:v for k,v in weather[t-timedelta(hours=168)].items()}},y,a) for t,x,y,a in data]
   train=[r for r in data if r[0]<cutoff];ev=[r for r in data if cutoff<=r[0]<end];n=len(train);weights=[1.]*n
   extras=[rows(foreign[(site,target)],datetime(2020,1,1),site)[0] for site in sites]
   for extra in extras:train+=extra;weights += [weight*n/(len(extras)*len(extra))]*len(extra)
   choices=(1.,10.,100.,1000.) if family=='ridge' else (None,)
   if label=='exploratory_july':choices=(selected,)
   logs=[]
   for alpha in choices:
    estimator=Ridge(alpha=alpha,solver='cholesky') if family=='ridge' else XGBRegressor(n_estimators=200,max_depth=2,learning_rate=.05,n_jobs=1,random_state=42,tree_method='hist',min_child_weight=5)
    model=make_pipeline(DictVectorizer(sparse=False),StandardScaler(),estimator)
    model.fit([r[1] for r in train],[r[2] for r in train],**{model.steps[-1][0]+'__sample_weight':weights})
    p=model.predict([r[1] for r in ev])*scale;y=np.array([r[3] for r in ev]);mae=float(np.mean(abs(p-y)))
    entry={'target':target,'mode':mode,'model':family,'alpha':alpha,'mae_kw':mae,'rmse_kw':float(np.sqrt(np.mean((p-y)**2))),'normalized_mae':mae/float(np.mean(abs(y))),'hours':len(ev),'foreign_sites':list(sites),'foreign_weight':weight if sites else 0}
    logs.append(entry)
    if label=='selection_june':search.append(entry)
    else:
     results.append(entry);predictions.extend({'target':target,'mode':mode,'model':family,'timestamp':r[0].isoformat(),'actual_kw':r[3],'prediction_kw':float(v)} for r,v in zip(ev,p))
   if label=='selection_june':selected=min(logs,key=lambda e:e['mae_kw'])['alpha']
  print(target,mode,family,round(results[-1]['mae_kw'],4),flush=True)

with threadpool_limits(limits=1):
 for target in ('net','pv'):
  trial(target,'local_only')
  trial(target,'residential4',('residential4',))
  homes=tuple(s for s,k in foreign if k==target and s.startswith('residential'))
  trial(target,'homes',homes)
  if target=='pv':
   industry=tuple(s for s,k in foreign if k==target and s.startswith('industrial'))
   trial(target,'industry',industry);trial(target,'homes_and_industry',homes+industry)
   for group in [(s,) for s in industry]+[industry]:
    for weight in (.1,.25,.5,1.):trial(target,'refined_'+'_'.join(group)+'@'+str(weight),group,weight,families=('ridge',))
 for target in ('load','pv','net'):
  trial(target,'nasa_control',nasa_mode=True)
  trial(target,'nasa_week_old',nasa_mode=True,add_weather=True)
report={'status':'exploratory_previously_examined_july','results':results,'june_selection_search':search,
 'sources':{'opsd_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'nasa_sha256':hashlib.sha256(nasa.read_bytes()).hexdigest(),'prepared_data_sha256':hashlib.sha256(source.read_bytes()).hexdigest()},
 'limitations':['Corrected OPSD last-counter hourly differencing indexed at current hour; minute-boundary approximation remains.','Germany uses UTC calendar; Lebanon uses recorded local calendar.','Interpolation flags excluded at both endpoints; absent flags do not guarantee raw readings.','Net exchange differs across systems; industrial net omitted without export.','NASA uses seven-day-old historical weather, not target-day forecasts; publication timing unverified.','June selects settings; July already examined. No new final-test claim.','EIA and ENTSO-E were never downloaded or trained.']}
refined=[r for r in search if r['mode'].startswith('refined_') or r['mode']=='local_only' and r['target']=='pv' and r['model']=='ridge']
best=min(refined,key=lambda r:r['mae_kw'])
report['refinement_selected_on_june']=best
report['refinement_selected_july_result']=next(r for r in results if (r['mode'],r['model'],r['alpha'],r['target'])==(best['mode'],best['model'],best['alpha'],best['target']))
(OUT/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
with (OUT/'predictions.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(predictions[0]));w.writeheader();w.writerows(predictions)
for e in results:
 group=[r for r in predictions if (r['target'],r['mode'],r['model'])==(e['target'],e['mode'],e['model'])]
 assert len(group)==e['hours'] and abs(math.fsum(abs(r['actual_kw']-r['prediction_kw']) for r in group)/len(group)-e['mae_kw'])<1e-8
print('Verified',len(results),'comparisons. Results:',OUT,flush=True)
