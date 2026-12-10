import csv,gzip,glob,os,json,collections,datetime as dt,zipfile
from zoneinfo import ZoneInfo
ROOT='/mnt/data';D=ROOT+'/arb8_uncapped';R=sorted([json.load(open(f)) for f in glob.glob(D+'/*.json')],key=lambda x:(['SEP','OCT','NOV'].index(x['expiry'][2:5]),x['expiry']))
assert len(R)==1024
months=['SEP','OCT','NOV']; delays=[0,10,25,50,100,250,500,1000]
metrics=collections.defaultdict(lambda:dict(attempts=0,full=0,partial=0,none=0,requested=0,matched=0,conditional=0,floor=0,max_order_cost=0,max_order_size=0,gross_cost=0,positive_attempts=0,peak_unsettled_gross=0))
cash_events=collections.defaultdict(list);nraw=nexec=0
fields=['month','expiry','type','latency_ms','decision_utc','arrival_utc','range_ticker','threshold_ticker','threshold_side','requested_bundles','range_limit_cents','threshold_limit_cents','signal_net_payoff_floor_usd','range_filled','threshold_filled','matched_bundles','fill_status','executed_net_payoff_floor_usd','gross_acquisition_cost_usd']
def iso(x):return dt.datetime.fromtimestamp(int(x)/1000,dt.timezone.utc).isoformat(timespec='milliseconds') if x else ''
def dollars(x):return f'{int(x)/10000:.4f}' if x else ''
def cents(x):return f'{int(x)/100:.2f}' if x else ''
def tk(x):return x[:-2] if x.endswith('.0') else x
with open(ROOT+'/arb8_all_signals.csv','w',newline='') as f1,open(ROOT+'/arb8_all_execution_attempts.csv','w',newline='') as f2:
 w1=csv.DictWriter(f1,fieldnames=fields);w2=csv.DictWriter(f2,fieldnames=fields);w1.writeheader();w2.writeheader()
 for r in R:
  e=r['expiry'];m=e[2:5];close=int(dt.datetime.strptime(e,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')).timestamp()*1000)
  with gzip.open(D+'/'+e+'.csv.gz','rt') as gz:
   for x in csv.DictReader(gz):
    raw=x['type']=='signal';q=int(x['requested']);a=int(x['range_filled']) if not raw else None;b=int(x['threshold_filled']) if not raw else None
    st='' if raw else 'FULL' if min(a,b)==q else 'PARTIAL' if max(a,b)>0 else 'NO_FILL'
    out=dict(month=m,expiry=e,type=x['type'],latency_ms=x['delay_ms'],decision_utc=iso(x['decision_ms']),arrival_utc=iso(x['arrival_ms']),range_ticker=tk(x['range_ticker']),threshold_ticker=tk(x['threshold_ticker']),threshold_side=x['threshold_side'],requested_bundles=q,range_limit_cents=cents(x['range_limit']),threshold_limit_cents=cents(x['threshold_limit']),signal_net_payoff_floor_usd=dollars(x['signal_net_floor_units']),range_filled=a,threshold_filled=b,matched_bundles=min(a,b) if not raw else '',fill_status=st,executed_net_payoff_floor_usd=dollars(x['net_floor_units']),gross_acquisition_cost_usd=dollars(x['order_cost_units']))
    if raw:w1.writerow(out);nraw+=1;continue
    w2.writerow(out);nexec+=1;d=int(x['delay_ms']);k=(m,d);v=metrics[k];cost=int(x['order_cost_units']);net=int(x['net_floor_units']);v['attempts']+=1;v[st.lower() if st!='NO_FILL' else 'none']+=1;v['requested']+=q;v['matched']+=min(a,b);v['floor']+=net;v['conditional']+=net if st=='FULL' else 0;v['max_order_cost']=max(cost,v['max_order_cost']);v['max_order_size']=max(v['max_order_size'],q);v['gross_cost']+=cost;v['positive_attempts']+=net>0
    if cost:cash_events[k].extend([(int(x['arrival_ms']),cost),(close,-cost)])
for k,events in cash_events.items():
 s=peak=0
 for t,c in sorted(events):s+=c;peak=max(peak,s)
 metrics[k]['peak_unsettled_gross']=peak
keys=['attempts','full','partial','none','requested','matched','conditional','floor','max_order_cost','max_order_size','gross_cost','positive_attempts','peak_unsettled_gross'];money={'conditional','floor','max_order_cost','gross_cost','peak_unsettled_gross'}
with open(ROOT+'/arb8_uncapped_monthly.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['month','latency_ms','overlap_expiries','raw_snapshots','qualified_signals','signal_hours']+[x+'_usd' if x in money else x for x in keys]);
 for m in months:
  rows=[r for r in R if r['expiry'][2:5]==m]
  for d in delays:
   v=metrics[(m,d)]
   for k in ['attempts','full','partial','none','requested','matched','conditional','floor','max_order_cost']:
    assert v[k]==(max(r['stats'][str(d)][k] for r in rows) if k=='max_order_cost' else sum(r['stats'][str(d)][k] for r in rows)),(m,d,k,v[k])
   w.writerow([m,d,len(rows),sum(r['raw'] for r in rows),sum(r['raw_signals'] for r in rows),sum(r['raw_signals']>0 for r in rows)]+[f'{v[k]/10000:.4f}' if k in money else v[k] for k in keys])
with open(ROOT+'/arb8_uncapped_coverage.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['expiry','raw_snapshots','unique_preclose_snapshots','crossed_or_locked','duplicate_timestamps','bad_rows','corrupted_members','market_count','inferred_width_usd','top_candidate_observations','qualified_signals','overlapping_signal_sum_usd','zero_delay_attempts','zero_delay_profit_usd']);
 for r in R:w.writerow([r['expiry'],r['raw'],r['snapshots'],r['invalid'],r['duplicates'],r['bad'],len(r['errors']),r['market_count'],r['width'],r['top_candidate_observations'],r['raw_signals'],r['raw_signal_sum_units']/1e4,r['stats']['0']['attempts'],r['stats']['0']['floor']/1e4])
assert nraw==sum(r['raw_signals'] for r in R);assert nexec==sum(v['attempts'] for v in metrics.values());print('raw signals',nraw,'execution rows',nexec)
for m in months:
 v=metrics[(m,0)];print(m,'max qty',v['max_order_size'],'max order capital',v['max_order_cost']/1e4,'peak gross unsettled',v['peak_unsettled_gross']/1e4,'gross turnover',v['gross_cost']/1e4)
print('total raw observations',sum(r['top_candidate_observations'] for r in R))
print('max trades/hour',max(r['stats']['0']['attempts'] for r in R))
