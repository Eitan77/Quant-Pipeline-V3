import glob,zipfile,gzip,orjson,os,re,collections,datetime as dt,subprocess,json,tempfile,sys,concurrent.futures,time,shutil
ROOT='/mnt/data'; OUT=ROOT+'/dec_latency'; D=collections.defaultdict(list)
for p in glob.glob(ROOT+'/*member_manifest*.zip'):
 with zipfile.ZipFile(p) as z:
  for n in z.namelist():
   if '1h_range_live' not in n:continue
   x=orjson.loads(z.read(n))
   for m in x['members']:
    if '_raw.jsonl.gz' in m['source'] or '_events.jsonl.gz' in m['source']:D[(m['session'],m['date_key'])].append((x['name'],m['member'],m['bytes']))
# Include the new Drive increment; its member inventory is derived from all 29 ZIP central directories.
for p in sorted(glob.glob(ROOT+'/*1h_range_live_increment*.zip')):
 with zipfile.ZipFile(p) as z:
  for n in z.namelist():
   if not re.search(r'_(raw|events)\.jsonl\.gz',n):continue
   session=n.split('/')[-2];hour=n.split('/')[-1].split('_')[0].replace('T','')
   D[(session,hour)].append((os.path.basename(p),n,z.getinfo(n).file_size))
def task(k):
 session,hour=k; start=time.time(); out={'session':session,'utc_hour':hour}; h=int(dt.datetime.strptime(hour,'%Y%m%d%H').replace(tzinfo=dt.timezone.utc).timestamp());close=(h+3600)*10**9
 files={p.rsplit('/',1)[-1]:p for p in glob.glob(ROOT+'/*1h_range_live*.zip')}; members=D[k]; raw=[x for x in members if '_raw' in x[1]]; ev=[x for x in members if '_events' in x[1]]
 if not raw or not ev or any(a not in files for a,_,_ in raw+ev):return None
 mm={}
 for a,n,_ in ev:
  with zipfile.ZipFile(files[a]) as z:
   try:
    for l in gzip.GzipFile(fileobj=z.open(n)):
     x=orjson.loads(l)
     if x['event']=='metadata':
      for m in x['markets']:mm[m['ticker']]=m
   except (EOFError,orjson.JSONDecodeError):out['metadata_truncated']=True
 out['metadata_markets']=len(mm);out['range_markets']=sum(t.startswith('KXBTC-') for t in mm);out['threshold_markets']=sum(t.startswith('KXBTCD-') for t in mm)
 def strikes(m):return round(float(m['floor_strike'])*100)
 def good(m):return m.get('custom_strike',{}).get('round_digits')=='2' and m.get('price_level_structure')=='linear_cent' and 'Bitcoin Real-Time Index (BRTI)' in m.get('rules_primary','') and m.get('close_time') and int(dt.datetime.fromisoformat(m['close_time'].replace('Z','+00:00')).timestamp())==h+3600
 th={(m['close_time'],strikes(m)):m for t,m in mm.items() if t.startswith('KXBTCD-') and m.get('strike_type')=='greater' and good(m) and m.get('floor_strike') is not None}
 triples=[]
 for t,m in mm.items():
  if not t.startswith('KXBTC-') or m.get('strike_type')!='between' or not good(m) or m.get('floor_strike') is None or m.get('cap_strike') is None:continue
  a=th.get((m['close_time'],strikes(m)-1));b=th.get((m['close_time'],round(m['cap_strike']*100)))
  if a and b and m['rules_secondary']==a['rules_secondary']==b['rules_secondary']:triples.append((t,a['ticker'],b['ticker']))
 out['metadata_triples']=len(triples)
 if not triples:out['status']='no_matching_metadata';return out
 with tempfile.TemporaryDirectory(dir=OUT) as tmp:
  met=tmp+'/triples';open(met,'w').write('\n'.join(' '.join(t) for t in sorted(triples)))
  cands=[]
  for a in set(x[0] for x in raw+ev):
   with zipfile.ZipFile(files[a]) as z:
    for n in z.namelist():
     if f'/{session}/checkpoints/' not in n or not n.endswith('.json.gz'):continue
     ts=int(n.rsplit('/',1)[-1].split('.')[0]);
     if h*10**9<=ts<close:cands.append((ts,a,n))
  seed='-'
  for ts,a,n in sorted(cands)[:5]:
   with zipfile.ZipFile(files[a]) as z:x=orjson.loads(gzip.decompress(z.read(n)))
   if x['raw_cursor']['file'].replace('_raw.jsonl.gz','').replace('T','')!=hour:continue
   if x['raw_cursor']['line']<=10:
    seed=tmp+'/checkpoint.json';open(seed,'wb').write(orjson.dumps(x));out['seed_line']=x['raw_cursor']['line'];break
  path=tmp+'/raw.gz'
  with open(path,'wb') as fo:
   for a,n,_ in sorted(raw,key=lambda x:x[1]):
    with zipfile.ZipFile(files[a]) as z,z.open(n) as f:shutil.copyfileobj(f,fo,1<<20)
  r=subprocess.run([OUT+'/replay',str(close),str(2**31-1),'0',met,seed,path],capture_output=True,text=True)
  if r.returncode:out.update(status='error',error=r.stderr[:500]);return out
  out.update(orjson.loads(r.stdout));out['elapsed']=time.time()-start;out['status']='done';return out
if __name__=='__main__':
 p=OUT+'/results.jsonl'; done=set()
 if os.path.exists(p):
  for l in open(p):
   try:
    x=json.loads(l)
    if x['status']!='error':done.add((x['session'],x['utc_hour']))
   except:pass
 files={p.rsplit('/',1)[-1] for p in glob.glob(ROOT+'/*1h_range_live*.zip')}; keys=[k for k,v in sorted(D.items()) if k not in done and any('_raw' in x[1] for x in v) and any('_events' in x[1] for x in v) and all(a in files for a,_,_ in v)]
 print('eligible downloaded hours',len(keys),keys,flush=True)
 with open(p,'a',buffering=1) as f,concurrent.futures.ProcessPoolExecutor(max_workers=4) as ex:
  for fut in concurrent.futures.as_completed([ex.submit(task,k) for k in keys]):
   try:
    r=fut.result();print(r,flush=True)
    if r:f.write(json.dumps(r)+'\n')
   except Exception as e: print('ERROR',repr(e),flush=True)
