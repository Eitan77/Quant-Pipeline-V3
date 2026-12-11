import gzip,zipfile,glob,orjson,numpy as np,datetime,os,collections,heapq,shutil
from concurrent.futures import ProcessPoolExecutor
root='/mnt/data/arb12/dec'; expiry='2026-12-07T06:00:00Z'; close=int(datetime.datetime.fromisoformat(expiry.replace('Z','+00:00')).timestamp()*1e9); start=close-900_000_000_000
cat={}
for p in glob.glob(root+'/catalog/*'):
 for l in gzip.open(p):
  d=orjson.loads(l)
  if d['close_time']==expiry:cat[d['ticker']]=d
names=sorted(cat); ids={t:i for i,t in enumerate(names)}
tasks=[];parts=[]
for p in glob.glob(root+'/split/*'):
 with zipfile.ZipFile(p) as z:
  for n in z.namelist():
   if '20261207T050803Z' in n and '20261207T05_raw.jsonl.gz' in n:
    if '15m_live' in p:parts.append((p,n))
    else:tasks.append((p,n))
raw15='/mnt/data/arb12_dec7_raw15.gz'
with open(raw15,'wb') as out:
 for p,n in sorted(parts,key=lambda x:x[1]):
  with zipfile.ZipFile(p) as z,z.open(n) as f:shutil.copyfileobj(f,out,1024*1024)
print('tasks',tasks,parts,flush=True)
def stream(p,n):
 if n is None: f=gzip.open(p)
 else:z=zipfile.ZipFile(p);f=gzip.GzipFile(fileobj=z.open(n))
 with f:
  for l in f:
   d=orjson.loads(l);r=d.get('raw');ts=d.get('recv_ns',0)
   if ts>=close:break
   if not r:continue
   m=orjson.loads(r);s=m.get('seq',-1);yield ts,s,d.get('connection_id'),m

def extract(task):
 hourly=task=='hourly';rows=[]; stats=collections.Counter();con=None;seq={};prev=None
 it=heapq.merge(*(stream(p,n) for p,n in tasks),key=lambda v:(v[0],v[1])) if hourly else stream(raw15,None)
 for ts,s,c,m in it:
  # Shared controls duplicated in split files; all book sequence IDs are original.
  key=(ts,s,c,m.get('type'),m.get('id'))
  if hourly and key==prev:stats['duplicate']+=1;continue
  prev=key;stats['raw']+=1;typ=m.get('type');msg=m.get('msg',{});ticker=msg.get('market_ticker');sid=m.get('sid')
  if c!=con:seq={};con=c;rows.append((ts,-1 if hourly else -2,0,0,0))
  if s>=0:
   if sid in seq and s!=seq[sid]+1:stats['seq_gap']+=1;rows.append((ts,-1 if hourly else -2,0,0,0))
   seq[sid]=s
  if ticker not in ids:continue
  i=ids[ticker];stats[typ]+=1
  if typ=='orderbook_snapshot':
   rows.append((ts,i,2,0,0))
   for side,k in enumerate(['yes_dollars_fp','no_dollars_fp']):
    for p,q in msg.get(k,[]):rows.append((ts,i,side,round(float(p)*1000),round(float(q)*100)))
  elif typ=='orderbook_delta':rows.append((ts,i,0 if msg['side']=='yes' else 1,round(float(msg['price_dollars'])*1000),round(float(msg['delta_fp'])*100)))
 print(task,dict(stats),len(rows),flush=True);return np.array(rows,dtype=np.int64),dict(stats)
if __name__=='__main__':
 with ProcessPoolExecutor(2) as pool:res=list(pool.map(extract,['hourly','15m']))
 a=np.concatenate([r[0] for r in res]);a=a[np.argsort(a[:,0],kind='stable')];np.savez('/mnt/data/arb12_dec7_events.npz',events=a,names=np.array(names),start=start,close=close);open('/mnt/data/arb12_dec7_catalog.json','wb').write(orjson.dumps(cat));print('events',len(a),'tickers',len(set(a[:,1])),flush=True)
