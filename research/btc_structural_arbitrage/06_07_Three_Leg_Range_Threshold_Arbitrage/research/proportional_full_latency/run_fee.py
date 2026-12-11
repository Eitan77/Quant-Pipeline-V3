import json,datetime as dt,subprocess,time,os,sys
from pathlib import Path
root=Path(__file__).parent;cfg=json.loads((root/'fee_config.json').read_text());old=sorted([r for r in map(json.loads,open(root/'old.jsonl')) if r['status']=='done'],key=lambda r:(r['utc_hour'],r['first'],r['session']))
N=len(cfg);bank=[x['capital_usd']*10000 for x in cfg];locked=[0]*N;pending=[[] for _ in cfg];cum=[0]*N
out=root/'fee_results.jsonl';done=0
if out.exists():
 for line in out.open():
  r=json.loads(line);bank=r['account_bank'];locked=r['account_locked'];pending=r['account_pending'];cum=r['account_cum'];done+=1
for j,o in enumerate(old):
 if j<done:continue
 k=(o['session'],o['utc_hour']);p=root/'cache'/('_'.join(k));t0=time.time()
 while not p.with_suffix('.json').exists():time.sleep(.1)
 meta=json.loads(p.with_suffix('.json').read_text());assert meta['lines']==o['lines'] and meta['first']==o['first'] and meta['last']==o['last']
 close=int(dt.datetime.strptime(k[1],'%Y%m%d%H').replace(tzinfo=dt.timezone.utc).timestamp()+3600)*10**9;first=o['first'];ledger=root/'fee_ledger.txt'
 with ledger.open('w') as f:
  for v,c in enumerate(cfg):
   rr=[]
   for t,pay,l in sorted(pending[v]):
    if t<=first:bank[v]+=pay;locked[v]-=l
    else:rr.append([t,pay,l])
   pending[v]=rr;f.write(f'{bank[v]} {locked[v]} {len(rr)}\n');f.writelines(f'{t} {pay} {l}\n' for t,pay,l in rr)
 r=subprocess.run([str(root/'fee'),str(close),str(2**31-1),'0',str(p.with_suffix('.meta')),str(ledger),str(p.with_suffix('.bin'))],capture_output=True,text=True)
 if r.returncode:raise RuntimeError((k,r.returncode,r.stderr[:2000]))
 x=json.loads(r.stdout);x.update(meta)
 for v,c in enumerate(cfg):
  s=x['scenarios'][v];a=x['audit'][v];cum[v]+=s[2]
  if not c['capital_usd']:continue
  assert a[5]>=0 and a[3]<=c['capital_usd']*10000,(k,c,a)
  bank[v]=a[6]+s[1];locked[v]=a[7];pending[v]=pending[v][a[8]:];assert bank[v]>=0
  payout=s[2]-s[1];assert payout>=0;lock=max(0,-s[1]);locked[v]+=lock
  if payout or lock:pending[v].append([close+900*10**9,payout,lock]);pending[v].sort()
  assert bank[v]+sum(z[1] for z in pending[v])==c['capital_usd']*10000+cum[v]
 x.update(account_bank=bank,account_locked=locked,account_pending=pending,account_cum=cum)
 with out.open('a') as f:f.write(json.dumps(x)+'\n')
 for ext in ['.json','.bin','.meta']:p.with_suffix(ext).unlink()
 print(j+1,k,'elapsed',round(time.time()-t0,2),'100usd by latency', [round(cum[v]/10000,2) for v in range(1,N,11)],flush=True)
