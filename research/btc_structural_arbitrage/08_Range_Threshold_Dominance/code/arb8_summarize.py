import json, numpy as np, os, zipfile, csv, collections
from pathlib import Path
P=Path('/mnt/data')
def load(n):return {r['expiry']:r for r in map(json.loads,open(P/n))}
t=load('arb8_results_bounded.jsonl');t.update(load('arb8_tape_wide.jsonl'));l=load('arb8_l2_bounded.jsonl');l.update(load('arb8_l2_wide.jsonl'));sp=load('arb8_special_events.jsonl')
assert len(t)==2132 and len(l)==99 and len(sp)==2
for k,v in t.items():v.setdefault('inferred_width_dollars',100)
for k,v in l.items():v.setdefault('inferred_width_dollars',100)
for obj, name in [(t,'arb8_tape_corrected.jsonl'),(l,'arb8_l2_corrected.jsonl')]:
 with open(P/name,'w') as f:
  for k in sorted(obj):f.write(json.dumps(obj[k],separators=(',',':'))+'\n')
print('tape total',sum(x['raw'] for x in t.values()),'pairs',sum(x['pairs'] for x in t.values()),'duplicates',sum(x['duplicates'] for x in t.values()),'bad',sum(x['bad'] for x in t.values()),'errors',sum(len(x['errors']) for x in t.values()),'sizege1',sum(x['size_ge_1'] for x in t.values()))
print('l2 total',sum(x['raw'] for x in l.values()),'filtered',sum(x['snapshots'] for x in l.values()),'errors',sum(len(x['errors']) for x in l.values()),'invalid',sum(x['invalid'] for x in l.values()),'duplicates',sum(x['duplicates'] for x in l.values()))
months=['SEP','OCT','NOV']; tbl=[]; mode=[]; cap=[]; execution=[]; recovery=[]
for m in months+['ALL']:
 tr=[v for k,v in t.items() if m=='ALL' or m in k];a=np.array([x['result'] for x in tr]); lr=[v for k,v in l.items() if m=='ALL' or m in k]; b=np.array([x['fills'] for x in lr]);f=np.array([x['first'] for x in lr]); rec=np.array([x['recovery'] for x in lr]);
 counts=(a[:,:,0,2,1,:,0]>0).any(axis=1).sum(axis=0); tbl.append([m,len(tr),sum(x['raw'] for x in tr),sum(x['pairs'] for x in tr),*map(int,counts)]); mode.append([m,*map(int,(a[:,:,:,2,1,2,0]>0).any(axis=1).sum(axis=0))]); print('T',tbl[-1],'mode',mode[-1]);
 for k,n in enumerate([10,100,250]):
  for ageidx,age in enumerate([250,2000]):
   for maridx,mar in enumerate([1,3,6]):
    selected=[]
    for j,r in enumerate(lr):
     times=f[j,:,k,ageidx,maridx,0]; valid=np.where(times>=0)[0]
     if len(valid):selected.append(b[j,int(valid[np.argmin(times[valid])]),k,ageidx,maridx])
    if not selected:continue
    x=np.array(selected)
    for di,delay in enumerate([0,10,25,50,100,250,500,1000]):
     st=x[:,di,0]; execution.append([m,n,age,mar,delay,len(x),int(sum(st==3)),int(sum((st==1)|(st==2))),int(sum(st==0)),round(x[:,di,1].sum()/1e4,2)])
    for di,delay in enumerate([10,25,50,100]):
     for method in [0,1]:
      v=rec[:,k,ageidx,maridx,di,method];v=v[v[:,0]>=0];st=v[:,0];code=v[:,1]; pnl=v[:,2]/1e4
      recovery.append([m,n,age,mar,delay,method,len(v),int(sum(st==2)),int(sum(st==1)),int(sum(st==0)),int(sum(code==2)),int(sum(code==3)),int(sum(code==4)),round(sum(pnl),2),int(sum(pnl>0)),int(sum(pnl<0))])
for row in execution:
 if row[0]=='ALL' and row[1:4]==[100,250,6]:print('EXEC',row)
for row in recovery:
 if row[0]=='ALL' and row[1:4]==[100,250,6]:print('REC',row)
for row in recovery:
 if row[0]=='ALL' and row[1]==100 and row[2]==250 and row[5]==1:print('REC2',row)
for name, header, rows in [('arb8_tape_summary.csv',['month','regular_events','raw_records','eligible_pairs','hours_1c','hours_3c','hours_6c'],tbl),('arb8_tape_modes.csv',['month','both_taker','range_maker_first','threshold_maker_first','both_maker'],mode),('arb8_l2_execution.csv',['month','contracts_per_leg','max_quote_age_ms','minimum_net_edge_cents','delay_ms','attempts','full','partial','neither','conditional_full_profit_dollars'],execution),('arb8_l2_recovery.csv',['month','contracts_per_leg','max_quote_age_ms','minimum_net_edge_cents','delay_ms','method_0_offset_1_adaptive','attempts','full_initial','partial_initial','neither','alternate_completion','offset','unresolved_worst_case','modeled_payoff_floor_dollars','positive_attempts','negative_attempts'],recovery)]:
 with open(P/name,'w') as f: w=csv.writer(f);w.writerow(header);w.writerows(rows)
