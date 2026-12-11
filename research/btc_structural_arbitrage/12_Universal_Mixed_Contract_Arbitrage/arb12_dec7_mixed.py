"""Mixed interval-payoff negative-cycle replay over reconstructed full depth.
Cycles are greedy, with exact integer-quantity fee checks; not a global integer optimum.
Receive-time execution proxy; one pending IOC bundle, residual market unwind at arrival.
"""
import numpy as np,json,math,time
from numba import njit
from arb12_dec_replay import take,sell,top,fee
from arb12_pilot import cycle
@njit
def weight(b,bt,valid,k,w):
 if not valid[k] or bt[k,0]+bt[k,1]>=1000:
  w[2*k:2*k+2]=1e6;return
 for s in range(2):
  p=1000-bt[k,1-s];v=p/1000
  w[2*k+s]=v+.07*v*(1-v)-s if 0<p<1000 else 1e6
@njit
def execute(b,bt,valid,es,ps,q,g,r,won,series,w):
 r[1]+=1;f=np.zeros(len(es),np.int64);cost=0.;matched=q;types=0;actualp=0
 for a in range(len(es)):
  e=es[a];k=e//2;s=e%2;types|=1<<series[k];actualp+=won[k] if s==0 else 1-won[k]
  if valid[k] and bt[k,0]+bt[k,1]<1000:
   z,c=take(b,bt,k,s,q,ps[a]);f[a]=z;cost+=c
  matched=min(matched,f[a])
 pnl=matched*g-cost;actual=(actualp-g)*matched
 if matched==q:r[2]+=1
 elif np.sum(f)>0:r[3]+=1
 else:r[4]+=1
 for a in range(len(es)):
  e=es[a];k=e//2;s=e%2;excess=f[a]-matched
  if excess>0:
   z,rev=sell(b,bt,k,s,excess) if valid[k] else (0,0.)
   pnl+=rev;actual+=(excess-z)*(won[k] if s==0 else 1-won[k]);r[8]+=excess-z
  weight(b,bt,valid,k,w)
 r[5]+=pnl;r[6]+=pnl+actual;r[7]+=matched
 if types==7:r[9]+=pnl;r[10]+=1
 if pnl<0:r[11]+=pnl
 r[12]=max(r[12],cost)
@njit
def replay(ev,n,start,close,meta,won,series,lat,src,dst,off,adj,N):
 b=np.zeros((n,2,1001),np.int64);obs=np.zeros_like(b);bt=np.zeros((n,2),np.int64);valid=np.zeros(n,np.bool_)
 w=np.full(len(src),1e6);w[2*n:]=0.;w[-2]=1.;w[-1]=-1.;pot=np.linspace(0.,1.,N)
 r=np.zeros(16);pending=False;due=0;es=np.empty(0,np.int64);ps=np.empty(0,np.int64);q=0;g=0;i=0
 while i<len(ev):
  t=ev[i,0];changed=False
  if pending and due<t:
   execute(b,bt,valid,es,ps,q,g,r,won,series,w);pending=False;changed=True;pot=np.linspace(0.,1.,N)
  while i<len(ev) and ev[i,0]==t:
   k,s,p,d=ev[i,1:]
   if s==2:
    b[k,:,:]=0;obs[k,:,:]=0;bt[k,:]=0;valid[k]=True;changed=True;weight(b,bt,valid,k,w)
   elif valid[k] and 0<p<1000:
    old=bt[k,s];oldq=b[k,s,old]//100 if old>0 else 0
    obs[k,s,p]+=d
    if obs[k,s,p]<0:
     valid[k]=False;b[k,:,:]=0;bt[k,:]=0;r[13]+=1;changed=True;weight(b,bt,valid,k,w)
    else:
     b[k,s,p]=min(obs[k,s,p],max(0,b[k,s,p]+d))
     if p>old and b[k,s,p]>=100:bt[k,s]=p
     elif p==old and b[k,s,p]<100:bt[k,s]=top(b,k,s)
     new=bt[k,s];newq=b[k,s,new]//100 if new>0 else 0
     if new!=old or oldq!=newq:changed=True;weight(b,bt,valid,k,w)
   i+=1
  if t<start:continue
  if pending and due<=t:
   execute(b,bt,valid,es,ps,q,g,r,won,series,w);pending=False;changed=True;pot=np.linspace(0.,1.,N)
  if not changed or pending or t+lat>=close:continue
  while True:
   r[14]+=1;cy=cycle(N,src,dst,w,off,adj,pot)
   if len(cy)==0:break
   es=cy[cy<2*n];ps=np.zeros(len(es),np.int64);q=10**15;pay=np.zeros(N-1,np.int64);cost=0.
   for a in range(len(es)):
    e=es[a];k=e//2;s=e%2;p=1000-bt[k,1-s];ps[a]=p;q=min(q,b[k,1-s,1000-p]//100)
    l,h=meta[k,0],meta[k,1]
    for j in range(N-1):pay[j]+=int((l<=j<h) if s==0 else not(l<=j<h))
   g=np.min(pay)
   if q<=0 or len(es)==0 or g<=0:r[15]+=1;pot=np.linspace(0.,1.,N);break
   for p in ps:cost+=p*q/1000+fee(p,q)
   if q*g-cost<=1e-8:r[15]+=1;pot=np.linspace(0.,1.,N);break
   r[0]+=1;pot=np.linspace(0.,1.,N)
   if lat==0:execute(b,bt,valid,es,ps,q,g,r,won,series,w)
   else:pending=True;due=t+lat;break
 if pending and due<close:execute(b,bt,valid,es,ps,q,g,r,won,series,w)
 return r
if __name__=='__main__':
 d=np.load('/mnt/data/arb12_dec7_events.npz');ev=d['events'];names=d['names'];cat=json.load(open('/mnt/data/arb12_dec7_catalog.json'))
 seen=set(ev[:,1]);keep=sorted(seen);remap=np.full(len(names),-1);remap[keep]=np.arange(len(keep));ev[:,1]=remap[ev[:,1]];names=names[keep];series=np.array([2 if t.startswith('KXBTC15M') else 1 if t.startswith('KXBTCD') else 0 for t in names]);won=np.array([int(cat[t]['result']=='yes') for t in names]);ranges=[]
 # Continuous price atoms: exact equality and immediately-above are distinct. Rounding 15m cut uses half-cent.
 for i,t in enumerate(names):
  x=cat[t];typ=x['strike_type'];lo=round(x['floor_strike']*400) if x.get('floor_strike') is not None else -10**12;hi=round(x['cap_strike']*400) if x.get('cap_strike') is not None else 10**12
  if typ=='greater':lo+=1
  elif typ=='greater_or_equal' and series[i]==2:lo-=2
  elif typ=='between':hi+=1
  elif typ=='less':pass
  else:raise ValueError(typ)
  ranges.append((lo,hi))
 cuts=sorted(set(v for a in ranges for v in a));ix={v:i for i,v in enumerate(cuts)};meta=np.array([(ix[l],ix[h]) for l,h in ranges]);N=len(cuts);src=[];dst=[]
 for l,h in meta:src.extend([l,h]);dst.extend([h,l])
 for j in range(N-1):src.append(j+1);dst.append(j)
 src.extend([0,N-1]);dst.extend([N-1,0]);src=np.array(src,np.int64);dst=np.array(dst,np.int64);adj=np.argsort(src).astype(np.int64);off=np.r_[0,np.cumsum(np.bincount(src,minlength=N))].astype(np.int64)
 print('contracts',len(names),'states',N-1,'updates',len(ev),'series',np.bincount(series),flush=True)
 out={};keys=['signals','attempts','full','partial','none','conservative_pnl','actual_settlement_pnl','matched_contracts','unliquidated_contracts','three_series_pnl','three_series_attempts','negative_attempt_pnl','max_bundle_cost','invalid_negative_levels','cycle_searches','rejected_cycles']
 for ms in [0,10,25,50,100,250,500,1000]:
  now=time.time();r=replay(ev,len(names),int(d['start']),int(d['close']),meta,won,series,ms*1000000,src,dst,off,adj,N);out[str(ms)]=dict(zip(keys,r.tolist()));print(ms,out[str(ms)],'seconds',round(time.time()-now,2),flush=True);json.dump(out,open('/mnt/data/arb12_dec7_mixed_latency.json','w'),indent=2)
