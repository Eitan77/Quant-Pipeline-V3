"""Conditional pilot: one expiry, every available final-15m snapshot timestamp.
Assumed historical $100 ranges, cents-grid settlement, strict threshold >.99,
15m UP >= 83260.23; these are not individually verified official terms.
Top-of-book negative-cycle screen, not simulated fills or total executable P&L.
"""
import glob,gzip,zipfile,orjson,os,math,datetime,json
import numpy as np
from numba import njit
from decimal import Decimal
EXP='26OCT1322'; ROOT='/mnt/data/arb12'; CLOSE=int(datetime.datetime(2026,10,14,2,tzinfo=datetime.timezone.utc).timestamp()*1000); START=CLOSE-900000

def load():
 rows={}; intervals={}; errors=[]; total=0; members=0
 for path in glob.glob(ROOT+'/*snapshots*'):
  with zipfile.ZipFile(path) as z:
   for name in z.namelist():
    t=os.path.basename(name).removesuffix('.jsonl.gz')
    if t.startswith('KXBTC15M-'):
     if t!='KXBTC15M-'+EXP+'00-00':continue
     lo,hi=8326023,10**12
    elif '-'+EXP+'-' in t:
     k=t.split('-')[-1]; v=int(Decimal(k[1:])*100)
     if k[0]=='B' and t.startswith('KXBTC-'):lo,hi=v-5000,v+5000
     elif k[0]=='T' and k.endswith('.99'):lo,hi=v+1,10**12
     elif k[0]=='T' and '.' not in k:lo,hi=-10**12,v
     else:continue
    else:continue
    intervals[t]=(lo,hi); members+=1
    try:
     with gzip.GzipFile(fileobj=z.open(name)) as g:
      for line in g:
       d=orjson.loads(line); ts=d['timestamp'];total+=1
       if not START-2000<=ts<CLOSE:continue
       bs=d.get('yes_bids',[]); a=d.get('yes_asks',[])
       b=float(bs[0]['price'])/100 if bs else 0.; ask=float(a[0]['price'])/100 if a else 1.
       # A crossed or locked snapshot invalidates current quotes rather than keeping the old book.
       row=(ts,t,b,ask,float(bs[0]['size']) if bs and b<ask else 0.,float(a[0]['size']) if a and b<ask else 0.)
       rows[(ts,t,d.get('sequence',0))]=row
    except Exception as e:errors.append((t,str(e)))
 return sorted(rows.values()),intervals,errors,total,members

@njit
def cycle(n,src,dst,w,off,adj,p):
 q=np.empty(n+1,np.int64);inq=np.zeros(n,np.uint8);length=np.zeros(n,np.int64);pred=np.full(n,-1,np.int64);head=0;tail=0
 for e in range(len(w)):
  u=src[e];v=dst[e]
  if p[v]>p[u]+w[e]+1e-10:
   p[v]=p[u]+w[e];pred[v]=e;length[v]=length[u]+1
   if not inq[v]:q[tail]=v;tail=(tail+1)%(n+1);inq[v]=1
 while head!=tail:
  u=q[head];head=(head+1)%(n+1);inq[u]=0
  for j in range(off[u],off[u+1]):
   e=adj[j];v=dst[e]
   if p[v]>p[u]+w[e]+1e-10:
    p[v]=p[u]+w[e];pred[v]=e;length[v]=length[u]+1
    if length[v]>=n:
     a=v;ok=True
     for _ in range(n):
      if pred[a]<0:ok=False;break
      a=src[pred[a]]
     if ok:
      out=np.empty(n+1,np.int64);k=0;b=a
      while k<=n:
       e=pred[b]
       if e<0:break
       out[k]=e;k+=1;b=src[e]
       if b==a:
        s=0.
        for h in range(k):s+=w[out[h]]
        if s< -1e-9:return out[:k]
        break
     length[v]=0
    if not inq[v]:q[tail]=v;tail=(tail+1)%(n+1);inq[v]=1
 return np.empty(0,np.int64)

@njit
def screen(times,ids,bid,ask,bd,ad,src,dst,off,adj,meta,n,age):
 m=len(meta);w=np.full(len(src),1e6);w[2*m:]=0.;w[-2]=1.;w[-1]=-1.;p=np.linspace(0.,1.,n)
 current=np.full(m,-10**15,np.int64);prices=np.ones(2*m);depth=np.zeros(2*m);valid=np.zeros(m,np.uint8)
 counts=np.zeros(4,np.int64);best=0.;best_i=-1;best_es=np.empty(0,np.int64);best_q=0;best_prices=np.empty(0);best_cost=0.;best_g=0
 i=0
 while i<len(times):
  t=times[i];j=i
  while j<len(times) and times[j]==t:
   k=ids[j];current[k]=t;valid[k]=1;prices[2*k]=ask[j];prices[2*k+1]=1-bid[j];depth[2*k]=ad[j];depth[2*k+1]=bd[j]
   for e in range(2*k,2*k+2):
    pr=prices[e];w[e]=pr+.07*pr*(1-pr)-(e%2) if depth[e]>=1 and 0<pr<1 else 1e6
   j+=1
  for k in range(m):
   if valid[k] and t-current[k]>age:w[2*k]=1e6;w[2*k+1]=1e6;valid[k]=0
  es=cycle(n,src,dst,w,off,adj,p);counts[0]+=1
  if len(es):
   counts[1]+=1;q=10**9;pay=np.zeros(n-1,np.int64);cost=0.;types=0
   for e in es:
    if e>=2*m:continue
    q=min(q,int(depth[e]));k=e//2;lo=meta[k,0];hi=meta[k,1];types|=1<<meta[k,2]
    for h in range(n-1):
     yes=lo<=h<hi;pay[h]+=int(yes if e%2==0 else not yes)
   g=np.min(pay)
   for e in es:
    if e>=2*m:continue
    pr=prices[e];cost+=pr*q+math.ceil(100*.07*pr*(1-pr)*q-1e-10)/100
   profit=g*q-cost
   if profit>1e-8:
    counts[2]+=1
    if types==7:
     counts[3]+=1
     if profit>best:best=profit;best_i=i;best_es=es.copy();best_q=q;best_prices=prices.copy();best_cost=cost;best_g=g
   p=np.linspace(0.,1.,n)
  i=j
 return counts,best,best_i,best_es,best_q,best_prices,best_cost,best_g

def main():
 rows,intervals,errors,total,members=load();print('loaded',len(rows),total,members,len(errors),flush=True)
 tickers=sorted(intervals);cuts=sorted(set(x for v in intervals.values() for x in v));ii={x:i for i,x in enumerate(cuts)};ti={x:i for i,x in enumerate(tickers)}
 meta=np.array([(ii[intervals[t][0]],ii[intervals[t][1]],2 if t.startswith('KXBTC15M') else 1 if t.startswith('KXBTCD') else 0) for t in tickers],np.int64);n=len(cuts)
 src=[];dst=[]
 for l,h,_ in meta:src.extend((l,h));dst.extend((h,l))
 for j in range(n-1):src.append(j+1);dst.append(j)
 src.extend((0,n-1));dst.extend((n-1,0));src=np.array(src,np.int64);dst=np.array(dst,np.int64);adj=np.argsort(src).astype(np.int64);off=np.r_[0,np.cumsum(np.bincount(src,minlength=n))].astype(np.int64)
 times=np.array([r[0] for r in rows],np.int64);ids=np.array([ti[r[1]] for r in rows],np.int64);bid,ask,bd,ad=np.array([r[2:] for r in rows],np.float64).T
 result={'expiry':EXP,'contract_count':len(tickers),'states':n-1,'source_rows':total,'selected_rows':len(rows),'members':members,'errors':errors,'scenario':'provisional cent-grid metadata; top-of-book one negative cycle per timestamp; not exhaustive or realized fills','results':{}}
 for age in [250,2000]:
  counts,best,i,es,q,prices,cost,g=screen(times,ids,bid,ask,bd,ad,src,dst,off,adj,meta,n,age)
  r=dict(zip(['timestamps','negative_cycle_timestamps','profitable_cycle_timestamps','three_series_cycle_timestamps'],map(int,counts)));r['largest_three_series_cycle']={'profit':best,'quantity':q,'cost':cost,'payout':q*g,'timestamp':int(times[i]) if i>=0 else None,'legs':[{'ticker':tickers[e//2],'side':'NO' if e%2 else 'YES','price':float(prices[e])} for e in es if e<2*len(tickers)]};result['results'][str(age)]=r;print(age,r,flush=True)
  with open('/mnt/data/arb12_pilot_results.json','w') as f:json.dump(result,f,indent=2)
if __name__=='__main__':main()
