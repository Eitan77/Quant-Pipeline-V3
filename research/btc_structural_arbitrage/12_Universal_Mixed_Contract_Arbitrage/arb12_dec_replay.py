"""Exact delta reconstruction, threshold dominance slice. No arbitrary quantity caps.
Only 15m + hourly binary in the Dec 6 19 UTC expiry. Not the full mixed optimizer.
Counterfactual receive-time IOC model with depth depletion, fee rounding, immediate unwind.
"""
import numpy as np, json, math, time
from numba import njit
@njit
def fee(p,q):
 return math.ceil(7.0*p*(1000-p)*q/1000000.0-1e-9)/100.
@njit
def top(b,k,s):
 for p in range(999,0,-1):
  if b[k,s,p]>=100:return p
 return 0
@njit
def take(b,bt,k,s,qty,limit):
 # buy side s, hit opposite side bids at 1-p
 o=1-s;filled=0;cost=0.
 for p in range(bt[k,o],max(0,1000-limit)-1,-1):
  if p<=0:break
  q=min(qty-filled,b[k,o,p]//100)
  if q>0:
   b[k,o,p]-=q*100;filled+=q;cost+=q*(1000-p)/1000+fee(1000-p,q)
  if filled==qty:break
 bt[k,o]=top(b,k,o)
 return filled,cost
@njit
def sell(b,bt,k,s,qty):
 filled=0;cash=0.
 for p in range(bt[k,s],0,-1):
  q=min(qty-filled,b[k,s,p]//100)
  if q>0:
   b[k,s,p]-=q*100;filled+=q;cash+=q*p/1000-fee(p,q)
  if filled==qty:break
 bt[k,s]=top(b,k,s)
 return filled,cash
@njit
def execute(b,bt,valid,a,c,q,pa,pc,results,won,series):
 results[1]+=1
 fa,ca=0,0.;fc,cc=0,0.
 if valid[a] and bt[a,0]+bt[a,1]<1000:fa,ca=take(b,bt,a,0,q,pa)
 if valid[c] and bt[c,0]+bt[c,1]<1000:fc,cc=take(b,bt,c,1,q,pc)
 matched=min(fa,fc);pnl=matched-ca-cc; actual=matched*((won[a]+1-won[c])-1)
 if fa==q and fc==q:results[2]+=1
 elif fa or fc:results[3]+=1
 else:results[4]+=1
 if fa>matched:
  z,rev=sell(b,bt,a,0,fa-matched) if valid[a] else (0,0.)
  pnl+=rev;actual+=(fa-matched-z)*won[a];results[8]+=fa-matched-z
 if fc>matched:
  z,rev=sell(b,bt,c,1,fc-matched) if valid[c] else (0,0.)
  pnl+=rev;actual+=(fc-matched-z)*(1-won[c]);results[8]+=fc-matched-z
 results[5]+=pnl;results[6]+=pnl+actual;results[7]+=matched
 if series[a]!=series[c]:results[9]+=pnl;results[10]+=1
 if pnl<0:results[11]+=pnl
 results[12]=max(results[12],ca+cc)
@njit
def replay(ev,n,start,close,order,cut,won,series,lat):
 b=np.zeros((n,2,1001),np.int64); obs=np.zeros_like(b);bt=np.zeros((n,2),np.int64);valid=np.zeros(n,np.bool_);last=np.full(n,-1,np.int64)
 r=np.zeros(14);pending=False;due=0;aa=0;cc=0;qq=0;pa=0;pc=0;i=0
 while i<len(ev):
  t=ev[i,0]
  if pending and due<t:
   execute(b,bt,valid,aa,cc,qq,pa,pc,r,won,series);pending=False
  changed=False
  while i<len(ev) and ev[i,0]==t:
   k,s,p,d=ev[i,1:]
   if k<0:
    for j in range(n):
     if (k==-2)==(series[j]==2):valid[j]=False;bt[j,:]=0;b[j,:,:]=0;obs[j,:,:]=0
    changed=True
   elif s==2:
    b[k,:,:]=0;obs[k,:,:]=0;bt[k,:]=0;valid[k]=True;last[k]=t;changed=True
   elif valid[k] and 0<p<1000:
    old=bt[k,s];oldq=b[k,s,old]//100 if old>0 else 0
    obs[k,s,p]+=d
    if obs[k,s,p]<0:
     valid[k]=False;b[k,:,:]=0;bt[k,:]=0;r[13]+=1;changed=True
    else:
     b[k,s,p]=min(obs[k,s,p],max(0,b[k,s,p]+d))
     if p>old and b[k,s,p]>=100:bt[k,s]=p
     elif p==old and b[k,s,p]<100:bt[k,s]=top(b,k,s)
     new=bt[k,s];newq=b[k,s,new]//100 if new>0 else 0
     if new!=old or oldq!=newq:changed=True
     last[k]=t
   i+=1
  if t<start:continue
  if pending and due<=t:
   execute(b,bt,valid,aa,cc,qq,pa,pc,r,won,series);pending=False;changed=True
  if not changed or pending or t+lat>=close:continue
  # For upper-set YES events, every sure-payoff portfolio decomposes into matched YES lower/NO higher pairs.
  # Search all valid cut pairs in increasing cut order, choosing cheapest fee-inclusive YES.
  # Quotes are persistent on a sequence-contiguous feed; no stale snapshot assumption.
  while True:
   best=2.;a=-1;c=-1;bp=0;cp=0;edge=0.
   for j in order:
    if not valid[j] or bt[j,0]+bt[j,1]>=1000:continue
    if bt[j,1]>0:
     p=1000-bt[j,1];v=p/1000+0.07*(p/1000)*(1-p/1000)
     if v<best:best=v;a=j;bp=p
    if a>=0 and bt[j,0]>0:
     p=1000-bt[j,0];v=1-best-p/1000-.07*(p/1000)*(1-p/1000)
     if v>edge+1e-12:edge=v;aa=a;c=j;pa=bp;cp=p
   if c<0:break
   cc=c;pc=cp;qq=min(b[aa,1,1000-pa]//100,b[cc,0,1000-pc]//100)
   if qq<=0:break
   if qq*(1-(pa+pc)/1000)-fee(pa,qq)-fee(pc,qq)<=1e-9:break
   r[0]+=1
   if lat==0:execute(b,bt,valid,aa,cc,qq,pa,pc,r,won,series)
   else:pending=True;due=t+lat;break
 if pending and due<close:execute(b,bt,valid,aa,cc,qq,pa,pc,r,won,series)
 return r
if __name__=='__main__':
 d=np.load('/mnt/data/arb12_dec_events.npz');ev=d['events'];names=d['names'];cat=json.load(open('/mnt/data/arb12_dec_catalog.json'))
 seen=set(ev[:,1]);keep=[i for i in sorted(seen) if i>=0];remap=np.full(len(names),-1);remap[keep]=np.arange(len(keep));mask=ev[:,1]>=0;ev[mask,1]=remap[ev[mask,1]];names=names[keep];series=np.array([2 if t.startswith('KXBTC15M') else 1 for t in names]);won=np.array([int(cat[t]['result']=='yes') for t in names]);
 # conservative unrounded price cutoff: hourly strict > strike, 15m rounded >= opening (half-cent cutoff).
 # order by thresholds in half-cent units, strict comparisons as a secondary integer bit.
 cut=np.array([round(cat[t]['floor_strike']*200)*2+1 if series[i]==1 else round(cat[t]['floor_strike']*200)*2-2 for i,t in enumerate(names)]);order=np.argsort(cut)
 out={};keys=['signals','attempts','full','partial','none','conservative_pnl','actual_settlement_pnl','matched_contracts','unliquidated_contracts','cross_series_pnl','cross_series_attempts','negative_attempt_pnl','max_bundle_cost','invalid_negative_levels']
 for ms in [0,10,25,50,100,250,500,1000]:
  now=time.time();r=replay(ev,len(names),int(d['start']),int(d['close']),order,cut,won,series,ms*1000000);out[str(ms)]=dict(zip(keys,r.tolist()));print(ms,out[str(ms)],'seconds',round(time.time()-now,2),flush=True);json.dump(out,open('/mnt/data/arb12_dec_latency_pilot.json','w'),indent=2)
