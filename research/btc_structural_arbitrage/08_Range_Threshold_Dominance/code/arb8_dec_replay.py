import sys,zipfile,gzip,orjson,re,collections as C,heapq,math,datetime as dt,json,csv,time,bisect,subprocess
from zoneinfo import ZoneInfo
D=(0,10,25,50,100,250,500,1000); P=re.compile(r'^(KXBTC|KXBTCD)-(26DEC\d{4})-([BT])([0-9.]+)$')
def pnum(x):return round(float(x)*10000)
def qnum(x):return round(float(x)*100)
def fee(p,n):return .07*n*p*(10000-p)/10000
def rnd(v):return math.ceil(v/100-1e-10)*100
def plan(a,b):
 a=sorted((10000-p,q//100) for p,q in a.items() if q>=100);b=sorted((10000-p,q//100) for p,q in b.items() if q>=100)
 if not a or not b:return
 i=j=n=cost=0;fa=fb=0.;qa=a[0][1];qb=b[0][1]
 while i<len(a) and j<len(b):
  p,q=a[i][0],b[j][0];z=min(qa,qb)
  if 10000-p-q-fee(p,1)-fee(q,1)<=0:break
  n+=z;cost+=(p+q)*z;fa+=fee(p,z);fb+=fee(q,z);pa,pb=p,q;qa-=z;qb-=z
  if not qa:
   i+=1
   if i<len(a):qa=a[i][1]
  if not qb:
   j+=1
   if j<len(b):qb=b[j][1]
 net=n*10000-cost-rnd(fa)-rnd(fb)
 if n and net>0:return n,pa,pb,net
class R:
 def __init__(self,w):
  self.w=w;self.B={};self.info={};self.G=C.defaultdict(set);self.T={};self.H=C.defaultdict(list);self.I=C.defaultdict(list);self.W={};self.C=C.Counter();self.S={d:C.Counter() for d in D};self.sh={d:{} for d in D};self.L={d:set() for d in D};self.Q=[];self.serial=0;self.last=None;self.first=None;self.conn=None;self.seq={};self.overlap=set();self.lags=[]
 def reg(self,t):
  if t in self.info:return self.info[t]
  m=P.match(t)
  if not m:return
  series,e,k,s=m.groups();typ=series=='KXBTCD'
  if k!=('T' if typ else 'B'):return
  close=int(dt.datetime.strptime(e,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')).timestamp())*10**9
  self.info[t]=(typ,e,round(float(s)*100),close);self.G[e,typ].add(t);self.W.pop(e,None);return self.info[t]
 def pair(self,r,t,s):
  _,e,a,_=self.info[r];_,_,b,_=self.info[t]
  if e not in self.W:
   x=sorted(self.info[t][2] for t in self.G[e,False]);self.W[e]=min((b-a for a,b in zip(x,x[1:]) if b>a),default=10000)
  h=self.W[e]//2
  return b<a-h if s else b>=a+h-1
 def top(self,k,v):
  if v!=self.T.get(k,0):
   t,s=k;typ,e,_,_=self.info[t];idx=self.I[e,typ,s];old=self.T.get(k,0)
   if old:idx.pop(bisect.bisect_left(idx,(old,t)))
   if v:bisect.insort(idx,(v,t))
   self.T[k]=v;heapq.heappush(self.H[e,typ,s],(-v,k))
 def maxg(self,g):
  h=self.H[g]
  while h and -h[0][0]!=self.T.get(h[0][1],0):heapq.heappop(h)
  return -h[0][0] if h else 0
 def upd(self,k,p,old,new):
  for d in D:
   z=self.sh[d].get(k)
   if z is not None and p in z:
    z[p]=max(0,min(new,z[p]+new-old))
    if z[p]==new:z.pop(p)
    if not z:self.sh[d].pop(k,None)
 def setbook(self,k,b):
  old=self.B.get(k,{})
  for p in set().union(*(self.sh[d].get(k,{}).keys() for d in D)):self.upd(k,p,old.get(p,0),b.get(p,0))
  self.B[k]=b;self.top(k,max((p for p,q in b.items() if q>=100),default=0))
 def delta(self,k,p,q):
  if k not in self.B:return False
  b=self.B[k];old=b.get(p,0);new=old+q
  if new<0:self.C['negative_delta']+=1;self.B.pop(k);self.top(k,0);return False
  self.upd(k,p,old,new)
  if new:b[p]=new
  else:b.pop(p,None)
  v=self.T.get(k,0)
  if p>v and new>=100:self.top(k,p)
  elif p==v and new<100:self.top(k,max((p for p,q in b.items() if q>=100),default=0))
  return True
 def av(self,d,k):
  b=self.B.get(k,{});z=self.sh[d].get(k)
  return b if not z else {p:z.get(p,q) for p,q in b.items()}
 def consume(self,d,k,n,limit):
  got=cost=0;f=0.;b=self.av(d,k);z=self.sh[d].setdefault(k,{})
  for p in sorted(b,reverse=True):
   c=10000-p
   if c>limit or got>=n:break
   q=min(n-got,b[p]//100)
   if q<=0:continue
   z[p]=b[p]-q*100;got+=q;cost+=q*c;f+=fee(c,q)
  return got,cost+rnd(f)
 def arrivals(self,now):
  while self.Q and self.Q[0][0]<=now:
   ar,_,d,t,r,h,s,n,pa,pb,net=heapq.heappop(self.Q);a,b=(r,0),(h,s);self.L[d].discard(a);self.L[d].discard(b);st=self.S[d]
   if ar>=self.info[r][3]:x=y=ca=cb=0
   else:x,ca=self.consume(d,a,n,pa);y,cb=self.consume(d,b,n,pb)
   m=min(x,y);floor=10000*m-ca-cb;status='full' if m==n else 'partial' if x or y else 'none';st[status]+=1;st['matched']+=m;st['unmatched']+=abs(x-y);st['floor_units']+=floor;st['cost_units']+=ca+cb
   if status=='full':st['conditional_units']+=floor
   self.w.writerow(['attempt',d,t,ar,r,h,s,n,pa,pb,net,x,y,floor,status])
 def clear(self):
  for _,__,d,*x in self.Q:self.S[d]['unobserved']+=1
  self.Q.clear();self.B.clear();self.T.clear();self.H.clear();self.I.clear();self.sh={d:{} for d in D};self.L={d:set() for d in D}
 def seed(self,cp):
  self.clear();self.conn=cp['connection_id'];self.seq={int(k):v for k,v in cp['sequences'].items()};self.last=cp['last_recv_ns']
  for t,b in cp['books'].items():
   if self.reg(t):self.setbook((t,0),{pnum(p):qnum(q) for p,q in b['bid']});self.setbook((t,1),{10000-pnum(p):qnum(q) for p,q in b['ask']})
  self.C['seeded']+=1
 def check(self,k,now):
  t,s=k;typ,e,_,close=self.info[t];v=self.T.get(k,0)
  if now>=close or not v or (not typ and s):return
  cand=[]
  if typ:
   if v+self.maxg((e,False,0))<=10000:return
   idx=self.I[e,False,0];cand=[(r,t,s) for _,r in idx[bisect.bisect_right(idx,(10000-v,chr(0x10ffff))):] if self.pair(r,t,s)]
  else:
   for side in (0,1):
    if v+self.maxg((e,True,side))<=10000:continue
    idx=self.I[e,True,side];cand.extend((t,h,side) for _,h in idx[bisect.bisect_right(idx,(10000-v,chr(0x10ffff))):] if self.pair(t,h,side))
  valid=[]
  for r,h,s in cand:
   if self.T.get((r,0),0)+self.T.get((r,1),0)>=10000 or self.T.get((h,0),0)+self.T.get((h,1),0)>=10000:continue
   z=plan(self.B[r,0],self.B[h,s])
   if z:
    n,pa,pb,net=z;self.C['raw_signals']+=1;self.w.writerow(['signal','',now,'',r,h,s,n,pa,pb,net,'','','','']);valid.append((net/n,net,r,h,s))
  for _,__,r,h,s in sorted(valid,reverse=True):
   a,b=(r,0),(h,s)
   for d in D:
    if a in self.L[d] or b in self.L[d]:continue
    z=plan(self.av(d,a),self.av(d,b))
    if not z:continue
    n,pa,pb,net=z;self.S[d]['attempts']+=1;self.S[d]['requested']+=n;self.L[d].update((a,b));self.serial+=1;heapq.heappush(self.Q,(now+d*1000000,self.serial,d,now,r,h,s,n,pa,pb,net))
   self.arrivals(now)
 def row(self,a,m):
  now=a['recv_ns'];conn=a['connection_id'];kind=m.get('type');sid=m.get('sid');seq=m.get('seq')
  if self.last is not None and now<self.last:self.C['out_of_order']+=1;return
  if self.first is None:self.first=now
  self.last=now;self.C['records']+=1
  if conn!=self.conn:self.clear();self.conn=conn;self.seq={};self.C['connection_changes']+=1
  if sid is not None and seq is not None:
   prev=self.seq.get(sid)
   if prev is not None and seq<=prev:self.C['duplicate_sequence']+=1;return
   if prev is not None and seq!=prev+1:self.C['sequence_gap']+=1;self.clear()
   self.seq[sid]=seq
  self.arrivals(now)
  if kind not in ('orderbook_snapshot','orderbook_delta'):return
  msg=m.get('msg',{});t=msg.get('market_ticker','');info=self.reg(t)
  if not info:return
  typ,e,_,close=info
  if now>=close:return
  self.C['threshold_updates' if typ else 'range_updates']+=1
  if self.C['records']%1000==0 and isinstance(a.get('sending_lag_ms'),(int,float)):self.lags.append(a['sending_lag_ms'])
  if kind=='orderbook_snapshot':
   for s,side in [(0,'yes'),(1,'no')]:self.setbook((t,s),{pnum(p):qnum(q) for p,q in msg.get(side+'_dollars_fp',[])})
   for s in (0,1):self.check((t,s),now)
  else:
   s=int(msg['side']=='no');k=(t,s)
   if self.delta(k,pnum(msg['price_dollars']),qnum(msg['delta_fp'])):self.check(k,now)
   else:self.C['uninitialized_or_invalid_delta']+=1
  if self.G[e,False] and self.G[e,True]:self.overlap.add(e)
def run(f,limit=None,rawparts=None,member=None):
 archive=f;z=zipfile.ZipFile(f);n=member or next(n for n in z.namelist() if n.endswith('_raw.jsonl.gz'));label=n.split('/')[-1].split('_')[0];o='/mnt/data/arb8_dec_'+label;cp=None
 for x in sorted(y for y in z.namelist() if '/checkpoints/' in y and y.endswith('.json.gz')):
  c=orjson.loads(gzip.GzipFile(fileobj=z.open(x)).read())
  if c['raw_cursor']['file']==n.split('/')[-1]:cp=c;break
 with open(o+'.csv','w',newline='') as f:
  w=csv.writer(f);w.writerow(['type','delay_ms','decision_ns','arrival_ns','range','threshold','threshold_side_yes','requested','range_limit_units','threshold_limit_units','signal_net_units','range_filled','threshold_filled','floor_units','status']);r=R(w);start=0
  if cp:r.seed(cp);start=cp['raw_cursor']['line']
  import shlex
  command='; '.join('unzip -p '+shlex.quote(a)+' '+shlex.quote(m) for a,m in (rawparts or [(archive,n)]))
  p1=subprocess.Popen(['bash','-o','pipefail','-c',command],stdout=subprocess.PIPE);p2=subprocess.Popen(['gzip','-dc'],stdin=p1.stdout,stdout=subprocess.PIPE);p1.stdout.close()
  with p2.stdout as raw:
   for i,line in enumerate(raw,1):
    if i<=start:continue
    a=orjson.loads(line);m=orjson.loads(a['raw']);r.row(a,m)
    if limit and i>=limit:break
    if i%1000000==0:print(label,i,r.C['raw_signals'],flush=True)
  if limit:p2.terminate();p1.terminate()
  else:
   assert p2.wait()==0 and p1.wait()==0
  for _,__,d,*x in r.Q:r.S[d]['unobserved']+=1
  lag=sorted(r.lags);out=dict(raw_member=n,first=r.first,last=r.last,seed_line=start,counters=dict(r.C),stats=r.S,overlap_expiries=sorted(r.overlap),lag_ms_median=lag[len(lag)//2] if lag else None,limited=bool(limit));open(o+'.json','w').write(json.dumps(out,indent=2));print(json.dumps(out),flush=True)
if __name__=='__main__':run(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else None)
