from pathlib import Path
import pandas as pd
import re
base=Path(__file__).resolve().parent
# Prefer original unfiltered data at disputed bonus hours, strict early results if usable, otherwise checkpoint-based filtered feed.
batches=['dec06','bonus1','bonus2','bonus3','redo07a','fasttest']+sorted(x.name for x in base.iterdir() if x.is_dir() and (re.fullmatch('fast0[789][a-d]|fast10a|send10[bcd]|send10gap|fix[0-9]+s?',x.name)))
frames=[]
for b in batches:
 for f in (base/b).glob('send_*_*.csv'):
  m=re.fullmatch(r'send_(\d+)_(full|primary)\.csv',f.name)
  if not m or not f.stat().st_size:continue
  d=pd.read_csv(f);d['batch']=b;d['config']=m[2];d['usable']=d.validboth_groups>0;d['source']= 'original_mixed' if b in ['dec06','bonus1','bonus2','bonus3'] else ('strict_merged' if b=='redo07a' else 'checkpoint_split');frames.append(d)
a=pd.concat(frames,ignore_index=True);a['priority']=a.source.map({'original_mixed':0,'strict_merged':1,'checkpoint_split':2});a['expiry_utc']=pd.to_datetime(a.expiry_ms,unit='ms',utc=True)
# Some original controls only ran a subset of latencies. Select same data source per hour when possible; report coverage per scenario.
a=a.sort_values(['usable','priority','validboth_groups'],ascending=[False,True,False]).drop_duplicates(['expiry_ms','delay_ms','config'])
a.to_csv(base/'send_hourly.csv',index=False)
start=pd.Timestamp('2026-12-06T19:00:00Z');end=pd.Timestamp('2026-12-11T00:00:00Z');hours=pd.date_range(start,end,freq='h')
summary=[]; daily=[];coverage=[]
for (c,l),g in a.groupby(['config','delay_ms']):
 v=g[g.usable];s={k:v[k].sum() for k in ['attempts','matched','one_leg','rescue_orders','rescue_contracts','residual','fees','pnl_floor','known_settled_pnl','unknown_held_qty']}; # known settlement column incomplete where unknown; do not mislabel as actual
 summary.append(dict(config=c,delay_ms=l,candidate_hours=len(hours),rows=len(g),usable_hours=len(v),positive_hours=sum(v.pnl_floor>0),negative_hours=sum(v.pnl_floor<0),flat_hours=sum(v.pnl_floor==0),strict_or_original=sum(v.source!='checkpoint_split'),**s))
 for day,z in v.groupby(v.expiry_utc.dt.strftime('%Y-%m-%d')):daily.append(dict(config=c,delay_ms=l,day=day,hours=len(z),pnl_floor=z.pnl_floor.sum(),unknown_held_qty=z.unknown_held_qty.sum(),known_settled_pnl=z.known_settled_pnl.sum()))
 if c=='full' and l==10:
  ix=g.set_index('expiry_utc')
  for t in hours:
   if t not in ix.index:coverage.append(dict(expiry_utc=t,status='no_target_metadata',batch=''))
   else:
    r=ix.loc[t];coverage.append(dict(expiry_utc=t,status='usable' if r.usable else 'no_valid_overlap',batch=r.batch,source=r.source,validboth_groups=r.validboth_groups,pnl_floor=r.pnl_floor))
s=pd.DataFrame(summary);s.to_csv(base/'send_summary.csv',index=False);pd.DataFrame(daily).to_csv(base/'send_daily.csv',index=False);pd.DataFrame(coverage).to_csv(base/'send_coverage.csv',index=False)
print(s.to_string(index=False));print('Nonusable:');print(pd.DataFrame(coverage).query('status != "usable"').to_string(index=False)); print('Daily 10ms:');print(pd.DataFrame(daily).query('delay_ms==10').to_string(index=False))
