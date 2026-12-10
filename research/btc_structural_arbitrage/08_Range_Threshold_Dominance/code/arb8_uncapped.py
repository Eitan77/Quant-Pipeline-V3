import os,glob,zipfile,gzip,collections,re,datetime as dt,orjson,numpy as np,math,concurrent.futures as cf,heapq,csv,json,sys
from numba import njit
from zoneinfo import ZoneInfo
ROOT='/mnt/data'; OUT=ROOT+'/arb8_uncapped';os.makedirs(OUT,exist_ok=True)
PAT=re.compile(r'^(KXBTCD?)-(26(?:SEP|OCT|NOV)\d{4})-([BT])([0-9.]+)\.jsonl\.gz$')
WIDTHS={r['expiry']:round(r['inferred_width_dollars']*100) for r in map(json.loads,open(ROOT+'/arb8_tape_corrected.jsonl'))};DELAYS=(0,10,25,50,100,250,500,1000);Z={};AGE=250
@njit(cache=True)
def signals(ts,mi,pn,py,typ,adj,deg):
 n=len(typ);last=np.full(n,-10**18,np.int64);prices=np.full((n,2),-1,np.int32);seen=np.full((n,n),-1,np.int64);ret=[];j=0
 while j<len(ts):
  t=ts[j];k=j+1
  while k<len(ts) and ts[k]==t:k+=1
  for z in range(j,k):
   i=mi[z];last[i]=t;prices[i,0]=pn[z];prices[i,1]=py[z]
  for z in range(j,k):
   i=mi[z]
   for a in range(deg[i]):
    other=adj[i,a,0];s=adj[i,a,1];ri=i if typ[i]==0 else other;ti=other if typ[i]==0 else i
    if t-last[other]>AGE or seen[ri,ti]==t:continue
    seen[ri,ti]=t;p=prices[ri,0];q=prices[ti,s]
    if p<0 or q<0:continue
    if 10000-p-q-.07*(p*(10000-p)+q*(10000-q))/10000>0:ret.append((t,ri,ti,s))
  j=k
 return ret

def index():
 ev=collections.defaultdict(lambda:collections.defaultdict(list));unusual=0
 for f in sorted(glob.glob(ROOT+'/*snapshots*.zip')):
  with zipfile.ZipFile(f) as z:
   for name in z.namelist():
    b=name.rsplit('/',1)[-1];m=PAT.match(b)
    if not m:
     if b.endswith('.gz'):unusual+=1
     continue
    series,e,kind,st=m.groups()
    if (series=='KXBTC' and kind!='B') or (series=='KXBTCD' and kind!='T'):continue
    ev[e][(series,float(st))].append((f,name))
 return {e:m for e,m in ev.items() if len(set(x[0] for x in m))==2},unusual

def lines(f,n):
 if f not in Z:Z[f]=zipfile.ZipFile(f)
 with gzip.GzipFile(fileobj=Z[f].open(n)) as gz:yield from gz

def top(line,side):
 k=line.find(side)
 if k<0:return -1
 k+=len(side)
 if line[k:k+1]==b']':return -1
 if line[k:k+10]!=b'{"price":"':
  a=orjson.loads(line);l=a['yes_bids' if side==b'"yes_bids":[' else 'yes_asks'];return round(float(l[0]['price'])*100) if l else -1
 k+=10;return round(float(line[k:line.find(b'"',k)])*100)
def timestamp(line):
 k=line.find(b'"timestamp":');return int(line[k+12:k+25])
def fr(x):return math.ceil(x/100-1e-10)*100
def fee(p,n):return .07*n*p*(10000-p)/10000

def plan(a,b):
 a=sorted((p,q) for p,q in a.items() if q>0);b=sorted((p,q) for p,q in b.items() if q>0)
 if not a or not b:return None
 i=j=n=ca=cb=0;fa=fb=0.;qa=a[0][1];qb=b[0][1];pa=pb=-1
 while i<len(a) and j<len(b):
  p=a[i][0];q=b[j][0];z=min(qa,qb)
  if 10000-p-q-fee(p,1)-fee(q,1)<=0:break
  n+=z;ca+=p*z;cb+=q*z;fa+=fee(p,z);fb+=fee(q,z);pa=p;pb=q;qa-=z;qb-=z
  if not qa:
   i+=1
   if i<len(a):qa=a[i][1]
  if not qb:
   j+=1
   if j<len(b):qb=b[j][1]
 cost=ca+cb+fr(fa)+fr(fb);net=10000*n-cost
 return (n,pa,pb,net,cost) if n>0 and net>0 else None

def book(line):
 a=orjson.loads(line);b=a.get('yes_bids') or [];s=a.get('yes_asks') or []
 if b and s and float(b[0]['price'])>=float(s[0]['price']):return ({},{})
 return ({10000-round(float(x['price'])*100):max(0,math.floor(float(x['size'])+1e-7)) for x in b},{round(float(x['price'])*100):max(0,math.floor(float(x['size'])+1e-7)) for x in s})
def consume(av,qty,limit):
 got=cost=0;f=0.
 for p in sorted(av):
  if p>limit or got>=qty:break
  q=min(qty-got,av[p]);av[p]-=q;got+=q;cost+=p*q;f+=fee(p,q)
 return got,cost+fr(f)
class Shadow:
 def __init__(self):self.last={};self.vis={};self.av={}
 def update(self,k,stamp,b):
  if self.last.get(k)==stamp:return self.av[k]
  if stamp<self.last.get(k,-1):raise RuntimeError('noncausal')
  old=self.vis.get(k,{});av=self.av.get(k,{})
  avail={p:max(0,min(q,av.get(p,0)+q-old.get(p,0))) for p,q in b.items() if q>0}
  self.last[k]=stamp;self.vis[k]=b;self.av[k]=avail;return avail

def run(item):
 e,markets=item;mt=sorted(markets);n=len(mt);typ=np.array([int(x[0]=='KXBTCD') for x in mt]);strike=np.array([round(x[1]*100) for x in mt]);pairs=[[] for _ in mt]
 centers=np.unique(strike[typ==0]);width=WIDTHS.get(e,int(np.min(np.diff(centers))) if len(centers)>1 else 50000);half=width//2
 for i in np.where(typ==0)[0]:
  for j in np.where(typ==1)[0]:
   if strike[j]<strike[i]-half:s=1
   elif strike[j]>=strike[i]+half-1:s=0
   else:continue
   pairs[i].append((j,s));pairs[j].append((i,s))
 deg=np.array([len(p) for p in pairs],np.int64);adj=np.zeros((n,max(1,max(deg)),2),np.int64)
 for i,p in enumerate(pairs):
  if p:adj[i,:len(p)]=p
 close=int(dt.datetime.strptime(e,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')).timestamp()*1000)
 raw=bad=invalid=dups=0;errors=[];books=[];arrays=[]
 for i,key in enumerate(mt):
  rec={}
  for f,name in markets[key]:
   try:
    for line in lines(f,name):
     raw+=1
     try:
      t=timestamp(line)
      if t>=close:continue
      bp=top(line,b'"yes_bids":[');ap=top(line,b'"yes_asks":[')
      if bp>=0 and ap>=0 and bp>=ap:invalid+=1;bp=ap=-1
      pn=10000-bp if bp>=0 else -1
      if t in rec:dups+=1
      rec[t]=(pn,ap)
     except Exception:bad+=1
   except Exception as ex:errors.append((name,str(ex)))
  arr=np.array([(t,*p) for t,p in sorted(rec.items())],dtype=[('t','i8'),('pn','i4'),('py','i4')]);books.append(arr['t'].copy());aa=np.empty(len(arr),dtype=[('t','i8'),('i','i4'),('pn','i4'),('py','i4')]);aa['i']=i
  for col in ('t','pn','py'):aa[col]=arr[col]
  arrays.append(aa)
 arr=np.concatenate(arrays);del arrays;arr.sort(order='t',kind='stable');opp=np.asarray(signals(arr['t'],arr['i'],arr['pn'],arr['py'],typ,adj,deg),dtype=np.int64).reshape(-1,4);count=len(opp);snaps=len(arr);del arr
 targets=[set() for _ in mt];indexes={}
 if count:
  for i in range(n):
   tt=np.unique(opp[(opp[:,1]==i)|(opp[:,2]==i),0]);ar=books[i]
   if not len(tt) or not len(ar):continue
   query=np.unique((tt[:,None]+np.array(DELAYS)[None,:]).ravel());pos=np.searchsorted(ar,query,side='right')-1;good=np.where((pos>=0)&(query<close))[0];good=good[query[good]-ar[pos[good]]<=AGE]
   indexes[i]={int(query[j]):int(ar[pos[j]]) for j in good};targets[i]=set(indexes[i].values())
 depth=[{} for _ in mt]
 for i,key in enumerate(mt):
  if not targets[i]:continue
  for f,name in markets[key]:
   try:
    for line in lines(f,name):
     try:
      t=timestamp(line)
      if t in targets[i]:depth[i][t]=book(line)
     except Exception:pass
   except Exception:pass
 def get(i,s,t):
  stamp=indexes.get(i,{}).get(t)
  if stamp is None or stamp not in depth[i]:return None
  return stamp,depth[i][stamp][s]
 groups=collections.defaultdict(list);raw_signals=[];stats={str(d):dict(attempts=0,requested=0,matched=0,full=0,partial=0,none=0,conditional=0,floor=0,max_order_cost=0) for d in DELAYS}
 for t,ri,ti,s in opp:
  t,ri,ti,s=map(int,(t,ri,ti,s));a=get(ri,0,t);b=get(ti,s,t)
  if a is None or b is None:continue
  v=plan(a[1],b[1])
  if v is None:continue
  rec=(t,ri,ti,s,*v);raw_signals.append(rec);groups[t].append(rec)
 tmp=OUT+'/'+e+'.csv.gz.tmp';path=OUT+'/'+e+'.csv.gz'
 with gzip.open(tmp,'wt',compresslevel=3,newline='') as gz:
  w=csv.writer(gz);w.writerow(['type','delay_ms','decision_ms','arrival_ms','range_ticker','threshold_ticker','threshold_side','requested','range_limit','threshold_limit','signal_net_floor_units','range_filled','threshold_filled','net_floor_units','order_cost_units'])
  def ticker(i):return mt[i][0]+'-'+e+'-'+('B' if typ[i]==0 else 'T')+str(mt[i][1])
  for t,ri,ti,s,q,pa,pb,net,cost in raw_signals:w.writerow(['signal','',t,'',ticker(ri),ticker(ti),'YES' if s else 'NO',q,pa,pb,net,'','','',cost])
  for delay in DELAYS:
   sh=Shadow();pending=[];locked=set();st=stats[str(delay)]
   def arrive(until):
    while pending and pending[0][0]<=until:
     ar,t,ri,ti,s,qty,pa,pb,net=heapq.heappop(pending);cost=0;fill=[]
     for i,side,limit in [(ri,0,pa),(ti,s,pb)]:
      a=get(i,side,ar);got=c=0
      if a is not None:got,c=consume(sh.update((i,side),*a),qty,limit)
      fill.append(got);cost+=c;locked.discard((i,side))
     matched=min(fill);pnl=10000*matched-cost;st['matched']+=matched;st['floor']+=pnl;st['max_order_cost']=max(st['max_order_cost'],cost)
     if matched==qty:st['full']+=1;st['conditional']+=pnl
     elif max(fill)>0:st['partial']+=1
     else:st['none']+=1
     w.writerow(['attempt',delay,t,ar,ticker(ri),ticker(ti),'YES' if s else 'NO',qty,pa,pb,net,*fill,pnl,cost])
   for t,group in groups.items():
    arrive(t)
    for rec in sorted(group,key=lambda r:(r[7]/r[4],r[7]),reverse=True):
     _,ri,ti,s,*_=rec;k1=(ri,0);k2=(ti,s)
     if k1 in locked or k2 in locked:continue
     a=get(ri,0,t);b=get(ti,s,t)
     if a is None or b is None:continue
     v=plan(sh.update(k1,*a),sh.update(k2,*b))
     if v is None:continue
     qty,pa,pb,net,cost=v;st['attempts']+=1;st['requested']+=qty;locked.update((k1,k2));heapq.heappush(pending,(t+delay,t,ri,ti,s,qty,pa,pb,net))
     if delay==0:arrive(t)
   arrive(10**20)
 os.replace(tmp,path);r=dict(expiry=e,raw=raw,snapshots=snaps,bad=bad,invalid=invalid,duplicates=dups,errors=errors,market_count=n,width=width/100,top_candidate_observations=count,raw_signals=len(raw_signals),raw_signal_sum_units=sum(r[7] for r in raw_signals),stats=stats)
 with open(OUT+'/'+e+'.json.tmp','wb') as f:f.write(orjson.dumps(r))
 os.replace(OUT+'/'+e+'.json.tmp',OUT+'/'+e+'.json');return r
if __name__=='__main__':
 ev,u=index();print('index',len(ev),collections.Counter(e[2:5] for e in ev),'unparsed members',u,flush=True)
 signals(np.array([0],np.int64),np.array([0],np.int32),np.array([0],np.int32),np.array([0],np.int32),np.array([0]),np.zeros((1,1,2),np.int64),np.array([0]))
 from itertools import zip_longest
 ms=[sorted(e for e in ev if m in e and not os.path.exists(OUT+'/'+e+'.json')) for m in ['OCT','SEP','NOV']];order=[e for group in zip_longest(*ms) for e in group if e is not None]
 with cf.ProcessPoolExecutor(max_workers=4) as pool:
  fut={pool.submit(run,(e,dict(ev[e]))):e for e in order}
  for k,f in enumerate(cf.as_completed(fut),1):
   try:r=f.result();print(k,len(order),r['expiry'],r['raw'],r['raw_signals'],r['stats']['0']['floor']/10000,flush=True)
   except Exception as ex:print('ERROR',fut[f],repr(ex),flush=True)
