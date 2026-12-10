import scan,glob,zipfile,gzip,orjson,os,datetime as dt,collections,json,concurrent.futures
ROOT=scan.ROOT; OUT=scan.OUT
p=OUT+'/metadata_audit.jsonl';done={}
if os.path.exists(p):
 for l in open(p):
  x=json.loads(l);done[(x['session'],x['utc_hour'])]=x
files={os.path.basename(p):p for p in glob.glob(ROOT+'/*1h_range_live*.zip')}
def task(k):
 session,hour=k;h=int(dt.datetime.strptime(hour,'%Y%m%d%H').replace(tzinfo=dt.timezone.utc).timestamp()); mm={};partial=False
 for a,n,_ in scan.D[k]:
  if '_events' not in n:continue
  with zipfile.ZipFile(files[a]) as z:
   try:
    for l in gzip.GzipFile(fileobj=z.open(n)):
     x=orjson.loads(l)
     if x['event']=='metadata':
      for m in x['markets']:mm[m['ticker']]=m
   except (EOFError,orjson.JSONDecodeError):partial=True
 counts=collections.Counter();triples=[]
 def good(m):return m.get('custom_strike',{}).get('round_digits')=='2' and m.get('price_level_structure')=='linear_cent' and 'Bitcoin Real-Time Index (BRTI)' in m.get('rules_primary','') and m.get('close_time') and m.get('open_time')
 def strikes(m):return round(float(m['floor_strike'])*100)
 th={(m['close_time'],strikes(m)):m for t,m in mm.items() if t.startswith('KXBTCD-') and m.get('strike_type')=='greater' and good(m) and m.get('floor_strike') is not None}
 for t,m in mm.items():
  if not t.startswith('KXBTC-') or m.get('strike_type')!='between' or not good(m) or m.get('floor_strike') is None or m.get('cap_strike') is None:continue
  a=th.get((m['close_time'],strikes(m)-1));b=th.get((m['close_time'],round(m['cap_strike']*100)))
  if not(a and b and m['rules_secondary']==a['rules_secondary']==b['rules_secondary']):continue
  op=max(int(dt.datetime.fromisoformat(i['open_time'].replace('Z','+00:00')).timestamp()) for i in (m,a,b));cl=int(dt.datetime.fromisoformat(m['close_time'].replace('Z','+00:00')).timestamp());
  if cl>h and op<h+3600:
   counts[(cl,op)]+=1
   if cl-op>3600:triples.append((cl,op,t,a['ticker'],b['ticker']))
 return {'session':session,'utc_hour':hour,'partial':partial,'all_open_pairs':[[k[0],k[1],v] for k,v in counts.items()],'wide_triples':triples}
keys=[k for k,v in scan.D.items() if k not in done and any('_events' in n for a,n,b in v) and all(a in files for a,n,b in v if '_events' in n)]
print('available',len(keys),flush=True)
with open(p,'a',buffering=1) as f,concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
 for r in ex.map(task,keys):
  f.write(json.dumps(r)+'\n');print(r['utc_hour'],len(r['wide_triples']),r['all_open_pairs'],flush=True)
