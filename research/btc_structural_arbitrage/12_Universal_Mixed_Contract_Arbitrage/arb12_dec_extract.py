import gzip,zipfile,glob,orjson,numpy as np,datetime,os,collections,sys
from concurrent.futures import ProcessPoolExecutor
root='/mnt/data/arb12/dec'; expiry='2026-12-06T19:00:00Z'; close=int(datetime.datetime.fromisoformat(expiry.replace('Z','+00:00')).timestamp()*1e9); start=close-900_000_000_000
cat={}
for p in glob.glob(root+'/catalog/*'):
 for l in gzip.open(p):
  d=orjson.loads(l)
  if d['close_time']==expiry:cat[d['ticker']]=d
names=sorted(cat); ids={t:i for i,t in enumerate(names)}
tasks=[]
for p in glob.glob(root+'/raw/*'):
 with zipfile.ZipFile(p) as z:
  for n in z.namelist():
   if os.path.basename(n)=='20261206T18_raw.jsonl.gz' and '20261206T182832Z' in n:tasks.append((p,n))
def extract(task):
 p,n=task;rows=[]; stats=collections.Counter(); con=None; seq={}
 with zipfile.ZipFile(p) as z,gzip.GzipFile(fileobj=z.open(n)) as f:
  for l in f:
   stats['raw']+=1
   d=orjson.loads(l);r=d.get('raw');ts=d.get('recv_ns',0)
   if ts>=close:break
   if not r:continue
   m=orjson.loads(r);typ=m.get('type'); msg=m.get('msg',{});ticker=msg.get('market_ticker'); sid=m.get('sid'); s=m.get('seq'); c=d.get('connection_id')
   if c!=con:seq={};con=c;rows.append((ts,-1,0,0,0))
   if s is not None:
    if sid in seq and s!=seq[sid]+1:stats['seq_gap']+=1;rows.append((ts,-1,0,0,0))
    seq[sid]=s
   if ticker not in ids:continue
   i=ids[ticker]; stats[typ]+=1
   if typ=='orderbook_snapshot':
    rows.append((ts,i,2,0,0))
    for side,k in enumerate(['yes_dollars_fp','no_dollars_fp']):
     for p,q in msg.get(k,[]):rows.append((ts,i,side,round(float(p)*1000),round(float(q)*100)))
   elif typ=='orderbook_delta':rows.append((ts,i,0 if msg['side']=='yes' else 1,round(float(msg['price_dollars'])*1000),round(float(msg['delta_fp'])*100)))
 print(n,dict(stats),len(rows),flush=True);return np.array(rows,dtype=np.int64),dict(stats)
if __name__=='__main__':
 print(tasks,flush=True)
 with ProcessPoolExecutor(2) as pool: res=list(pool.map(extract,tasks))
 arrays=[]
 for task,(a,stats) in zip(tasks,res):
  a[a[:,1]==-1,1]=-2 if 'kalshi_updown' in task[1] else -1;arrays.append(a)
 a=np.concatenate(arrays);a=a[np.argsort(a[:,0],kind='stable')];np.savez('/mnt/data/arb12_dec_events.npz',events=a,names=np.array(names),start=start,close=close);open('/mnt/data/arb12_dec_catalog.json','wb').write(orjson.dumps(cat));print('events',len(a),'tickers',len(set(a[:,1])), 'start',start,flush=True)
