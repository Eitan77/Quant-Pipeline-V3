import gzip,zipfile,glob,orjson,numpy as np,datetime,os,collections,subprocess,shutil,tempfile
from concurrent.futures import ProcessPoolExecutor
root='/mnt/data/arb12/dec'; expiry='2026-12-07T06:00:00Z'; close=int(datetime.datetime.fromisoformat(expiry.replace('Z','+00:00')).timestamp()*1e9); start=close-900_000_000_000
cat={}
for p in glob.glob(root+'/catalog/*'):
 for l in gzip.open(p):
  d=orjson.loads(l)
  if d['close_time']==expiry:cat[d['ticker']]=d
names=sorted(cat); ids={t:i for i,t in enumerate(names)}
targets=[('KXBTC15M',glob.glob(root+'/split/*00341.zip')[0],'20261207T050803Z_9067616f'),('KXBTCD',glob.glob(root+'/split/*00013.zip')[0],'20261207T050803Z_afa1e26c'),('KXBTC',glob.glob(root+'/split/*range*00001.zip')[0],'20261207T050803Z_afa1e26c')]
def process(task):
 ser,p,session=task; rows=[];stats=collections.Counter();check=[];z=zipfile.ZipFile(p)
 for n in z.namelist():
  if session in n and '/checkpoints/' in n:
   t=int(os.path.basename(n).split('.')[0]);
   if t<close:check.append((t,n))
 t,n=max(x for x in check if x[0]<start);d=orjson.loads(gzip.decompress(z.read(n)));seed=d['last_recv_ns'];s0=d['sequences'].get('1',0);books={};
 def convert(book):
  return {(0,round(float(p)*1000)):round(float(q)*100) for p,q in book.get('bid',[])}|{(1,1000-round(float(p)*1000)):round(float(q)*100) for p,q in book.get('ask',[])}
 for ticker,book in d['books'].items():
  if ticker not in ids:continue
  i=ids[ticker];rows.append((seed,i,2,0,0));b=convert(book);books[ticker]=b
  for (s,p),q in b.items():rows.append((seed,i,s,p,q))
 # Extract raw to temp; 15m seek to checkpoint compressed member offset; split streams use time-filtered full decompression.
 if ser=='KXBTC15M':
  raw='/mnt/data/arb12_dec7_raw15.gz';off=d['raw_cursor']['next_member_offset_bytes'];f=open(raw,'rb');f.seek(off)
 else:
  raw='/mnt/data/arb12_dec7_'+ser+'.gz';member=next(n for n in z.namelist() if session in n and n.endswith('20261207T05_raw.jsonl.gz'))
  with z.open(member) as inp,open(raw,'wb') as out:shutil.copyfileobj(inp,out,1024*1024)
  f=open(raw,'rb')
 # use subprocess gzip rather than stdlib per-member overhead
 proc=subprocess.Popen(['gzip','-dc'],stdin=f,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL);last=s0
 checks=[]
 for tt,nn in sorted(x for x in check if x[0]>t):
  cd=orjson.loads(gzip.decompress(z.read(nn)));checks.append((cd['last_recv_ns'],cd['sequences'].get('1',0),{tk:convert(b) for tk,b in cd['books'].items() if tk in ids}))
 ci=0;bad=[];pat=('"market_ticker\\":\\"'+ser+'-').encode() # not used; fast bytes ticker prefix
 prefix=(ser+'-26DEC0701').encode() if ser!='KXBTC15M' else b'KXBTC15M-26DEC070100-00'
 for l in proc.stdout:
  if prefix not in l:continue
  obj=orjson.loads(l);ts=obj.get('recv_ns',0)
  if ts<=seed or ts>=close or not obj.get('raw'):continue
  m=orjson.loads(obj['raw']);msg=m.get('msg',{});ticker=msg.get('market_ticker');s=m.get('seq',-1)
  if ticker not in ids:continue
  while ci<len(checks) and (ts,s)>(checks[ci][0],checks[ci][1]):
   ct,cs,expected=checks[ci];diff=sum({x:q for x,q in books.get(tk,{}).items() if q} != {x:q for x,q in b.items() if q} for tk,b in expected.items());stats['checkpoint_comparisons']+=len(expected);stats['checkpoint_mismatches']+=diff
   if diff:bad.append((ct,diff))
   ci+=1
  typ=m.get('type');i=ids[ticker];stats[typ]+=1
  if typ=='orderbook_snapshot':
   rows.append((ts,i,2,0,0));b={};books[ticker]=b
   for side,k in enumerate(['yes_dollars_fp','no_dollars_fp']):
    for pr,q in msg.get(k,[]):
     pp=round(float(pr)*1000);qq=round(float(q)*100);b[side,pp]=qq;rows.append((ts,i,side,pp,qq))
  elif typ=='orderbook_delta' and ticker in books:
   side=0 if msg['side']=='yes' else 1;pp=round(float(msg['price_dollars'])*1000);qq=round(float(msg['delta_fp'])*100);b=books[ticker];b[side,pp]=b.get((side,pp),0)+qq;rows.append((ts,i,side,pp,qq))
 proc.stdout.close();proc.wait();f.close()
 print(ser,'seed',seed,'rows',len(rows),dict(stats),'bad',bad[:10],flush=True);np.save('/mnt/data/arb12_dec7_'+ser+'.npy',np.array(rows,dtype=np.int64));return dict(stats)
if __name__=='__main__':
 with ProcessPoolExecutor(3) as pool:result=list(pool.map(process,targets))
 a=np.concatenate([np.load('/mnt/data/arb12_dec7_'+s+'.npy') for s,_,_ in targets]);a=a[np.argsort(a[:,0],kind='stable')];np.savez('/mnt/data/arb12_dec7_events.npz',events=a,names=np.array(names),start=start,close=close);open('/mnt/data/arb12_dec7_catalog.json','wb').write(orjson.dumps(cat));print('events',len(a),'tickers',len(set(a[:,1])),result,flush=True)
