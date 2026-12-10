import zipfile,glob,gzip,orjson,numpy as np,datetime as dt,collections,csv
from zoneinfo import ZoneInfo
R='/mnt/data';groups=collections.defaultdict(dict);tapes={}
for f in glob.glob(R+'/*snapshots*zip')+glob.glob(R+'/*ticks_20261004*zip')+glob.glob(R+'/*range_ticks_20260901*zip'):
 z=zipfile.ZipFile(f)
 for n in z.namelist():
  if not n.endswith('.jsonl.gz'):continue
  try:s,e,b=n.split('/')[-1].removesuffix('.jsonl.gz').split('-');k=float(b[1:])
  except:continue
  if b[0] not in 'BT':continue
  if 'snapshots' in f and 'Full trading window' in n:groups[e][s,k]=z,n
  elif 'snapshots' not in f:tapes[e,s,k]=z,n

def load(src,close,trade=False):
 if src is None:return np.empty((0,4 if trade else 5))
 z,n=src;a=[]
 try:raw=gzip.decompress(z.read(n))
 except:return np.empty((0,4 if trade else 5))
 for l in raw.splitlines():
  try:
   d=orjson.loads(l);t=dt.datetime.fromisoformat(d['created_time']).timestamp()*1000 if trade else d['timestamp']
   if not close-1802000<=t<close:continue
   if trade:
    if d.get('is_block_trade'):continue
    s=int(d['taker_side']=='no');a.append((t,s,float(d['no_price_dollars'] if s else d['yes_price_dollars']),float(d['count_fp'])));continue
   y=d['yes_asks'];b=d['yes_bids'];p=float(y[0]['price'])/100 if y else np.inf;q=1-float(b[0]['price'])/100 if b else np.inf
   if p+q<=1+1e-9 or not (p>0 and q>0):p=q=np.inf
   a.append((t,p,float(y[0]['size']) if y else 0,q,float(b[0]['size']) if b else 0))
  except:continue
 if not a:return np.empty((0,4 if trade else 5))
 a=np.array(a);return a[np.argsort(a[:,0],kind='stable')]
def score(a,sides,t,age,size,typ):
 cost=np.zeros(len(t));valid=np.ones(len(t),bool);prices=[]
 for x,s in zip(a,sides):
  i=np.searchsorted(x[:,0],t,side='right')-1;j=np.maximum(i,0);p=x[j,1+2*s];q=x[j,2+2*s];v=(i>=0)&(t-x[j,0]<=age)&(q>=size)&np.isfinite(p);safe=np.where(v,p,0);cost+=safe+np.ceil(.07*size*safe*(1-safe)*100-1e-10)/100/size;valid&=v;prices.append(p)
 return np.where(valid,typ-cost,-np.inf),np.array(prices)
rows=[];matches=[];follow=[];evs=ns=0
for e,items in sorted(groups.items()):
 bs=[k for s,k in items if s=='KXBTC' and ('KXBTCD',round(k-50-.01,2)) in items and ('KXBTCD',round(k+50-.01,2)) in items and (e,s,k) in tapes]
 if not bs:continue
 close=dt.datetime.strptime(e,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')).timestamp()*1000
 keys={x for b in bs for x in [('KXBTC',b),('KXBTCD',round(b-50-.01,2)),('KXBTCD',round(b+50-.01,2))]};data={k:load(items[k],close) for k in keys};ns+=sum(map(len,data.values()));evs+=1;td={}
 for b in bs:
  ks=[('KXBTC',b),('KXBTCD',round(b-50-.01,2)),('KXBTCD',round(b+50-.01,2))];a=[data[k] for k in ks]
  if not all(map(len,a)):continue
  t=np.unique(np.concatenate([v[:,0] for v in a]));t=t[(t>=close-1800000)&(t<close-9000)]
  for k in ks:
   if k not in td:td[k]=load(tapes.get((e,*k)),close,True)
  for typ,sides in [(1,[0,1,0]),(2,[1,0,1])]:
   aa=[td[k][td[k][:,1]==s][:,[0,2,3]] for k,s in zip(ks,sides)]
   if all(map(len,aa)):
    tt=np.unique(np.concatenate([v[:,0] for v in aa]));idx=[np.searchsorted(v[:,0],tt,side='right')-1 for v in aa];v=[x[np.maximum(i,0)] for x,i in zip(aa,idx)];span=tt-np.stack([x[:,0] for x in v]).min(0);p=np.stack([x[:,1] for x in v]);q=np.stack([x[:,2] for x in v]);net=typ-(p+.07*p*(1-p)).sum(0);good=(np.min(idx,axis=0)>=0)&(span<=500)&(net>=.01)&(q.min(0)>=1)
    for j in np.flatnonzero(good):matches.append([e,b,typ,tt[j],span[j],net[j],*p[:,j],*q[:,j],int(np.ptp(q[:,j])<1e-7)])
   for age in [250,1000,2000]:
    for size in [1,10,100]:
     net,ps=score(a,sides,t,age,size,typ)
     for edge in [.01,.06]:
      ix=np.flatnonzero(net>=edge-1e-9)
      if not len(ix):continue
      st=ix[np.r_[True,(np.diff(ix)>1)|(np.diff(t[ix])>age)]]
      surv=[int((score(a,sides,t[st]+d,age,size,typ)[0]>=edge-1e-9).sum()) for d in [0,10,25,50,100,250,500,1000]]
      rows.append([e,b,typ,age,size,edge,len(ix),len(st),*surv,float(net[ix].max())])
      if age==2000 and size==100 and edge==.06:
       for j in st:
        tm=t[j];p=ps[:,j];sel=[v[(v[:,0]>=tm-1)&(v[:,0]<=tm+2000)&(v[:,1]<=pp+1e-8)] for v,pp in zip(aa,p)];follow.append([e,b,typ,tm,float(net[j]),*p,*[float(v[:,2].sum()) for v in sel],*[float(v[0,0]-tm) if len(v) else None for v in sel]])
 print(e,len(bs),sum(map(len,data.values())),len(rows),len(matches),flush=True)
for name,header,rr in [('fast_opportunities',['event','center','type','age','size','edge','positive_updates','episodes','0ms','10ms','25ms','50ms','100ms','250ms','500ms','1000ms','best_net'],rows),('fast_trade_clusters',['event','center','type','last_trade_ms','span_ms','net_before_rounding','p0','p1','p2','q0','q1','q2','equal_size'],matches),('fast_quote_followup',['event','center','type','timestamp_ms','net','p0','p1','p2','volume0','volume1','volume2','delay0','delay1','delay2'],follow)]:
 with open(R+'/'+name+'.csv','w') as f:w=csv.writer(f);w.writerow(header);w.writerows(rr)
print('DONE',evs,ns,flush=True)
