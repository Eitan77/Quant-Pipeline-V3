import glob,zipfile,gzip,os,re,collections,datetime as dt,subprocess,json,tempfile,sys,concurrent.futures,time,shutil
ROOT='/mnt/data'; OUT=ROOT+'/dec_margin'
D=collections.defaultdict(list); checkpoints=collections.defaultdict(list)
for p in sorted(glob.glob(ROOT+'/*1h_range_live*.zip')):
 if 'series_split' in os.path.basename(p):continue
 try:
  with zipfile.ZipFile(p) as z:
   for n in z.namelist():
    if re.search(r'_(raw|events)\.jsonl\.gz',n):
     session=n.split('/')[-2];hour=n.split('/')[-1].split('_')[0].replace('T','');D[(session,hour)].append((p,n,z.getinfo(n).file_size))
    elif '/checkpoints/' in n and n.endswith('.json.gz'):
     try:ts=int(n.rsplit('/',1)[-1].split('.')[0]);session=n.split('/')[-3];checkpoints[session].append((ts,p,n))
     except ValueError:pass
 except zipfile.BadZipFile: print('BAD ZIP',p,flush=True)
def complete(m):
 if not m:return False
 a=[x[1].rsplit('/',1)[-1] for x in m];parts=[re.search(r'\.part(\d+)-of-(\d+)$',n) for n in a];parts=[p for p in parts if p]
 return (len(a)==1 and not parts) or (len(parts)==len(a) and len(set(int(p[1]) for p in parts))==int(parts[0][2]) and set(int(p[1]) for p in parts)==set(range(1,int(parts[0][2])+1)))
def task(k):
 session,hour=k;start=time.time();out={'session':session,'utc_hour':hour};h=int(dt.datetime.strptime(hour,'%Y%m%d%H').replace(tzinfo=dt.timezone.utc).timestamp());close=(h+3600)*10**9
 members=D[k];raw=[x for x in members if '_raw' in x[1]];ev=[x for x in members if '_events' in x[1]]
 if not complete(raw) or not complete(ev):return None
 mm={}
 with tempfile.TemporaryDirectory(dir=OUT) as tmp:
  ep=tmp+'/events.gz';rp=tmp+'/raw.gz'
  for items,fn in [(ev,ep)]:
   with open(fn,'wb') as fo:
    for a,n,_ in sorted(items,key=lambda x:x[1]):
     with zipfile.ZipFile(a) as z,z.open(n) as f:shutil.copyfileobj(f,fo,1<<20)
  try:
   for l in gzip.open(ep,'rb'):
    x=json.loads(l)
    if x['event']=='metadata':
     for m in x['markets']:mm[m['ticker']]=m
  except (EOFError,json.JSONDecodeError):out['metadata_truncated']=True
  out['metadata_markets']=len(mm)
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
  met=tmp+'/triples';open(met,'w').write('\n'.join(' '.join(t) for t in sorted(triples)))
  seed='-'
  for ts,a,n in sorted(t for t in checkpoints[session] if h*10**9<=t[0]<close)[:5]:
   with zipfile.ZipFile(a) as z:x=json.loads(gzip.decompress(z.read(n)))
   if x['raw_cursor']['file'].replace('_raw.jsonl.gz','').replace('T','')!=hour:continue
   if x['raw_cursor']['line']<=10:
    seed=tmp+'/checkpoint.json';open(seed,'w').write(json.dumps(x));out['seed_line']=x['raw_cursor']['line'];break
  cache=os.path.join(OUT,'cache',session+'_'+hour)
  shutil.copyfile(met,cache+'.meta')
  env=dict(os.environ,CACHEFILE=cache+'.tmp',EXCHANGE_CLOCK='1')
  r=subprocess.Popen([OUT+'/parser' ,str(close),str(2**31-1),'0',met,seed,'/dev/stdin'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
  try:
   for a,n,_ in sorted(raw,key=lambda x:x[1]):
    with zipfile.ZipFile(a) as z,z.open(n) as f:shutil.copyfileobj(f,r.stdin,1<<20)
  except BrokenPipeError:pass
  r.stdin.close();r.stdin=None;stdout,stderr=r.communicate()
  if r.returncode:out.update(status='error',error=stderr.decode(errors='replace')[:500]);return out
  os.rename(cache+'.tmp',cache+'.bin');out.update(json.loads(stdout));out['elapsed']=time.time()-start;out['status']='done';return out
if __name__=='__main__':
 p=OUT+'/results.jsonl';done=set()
 if os.path.exists(p):
  for l in open(p):
   x=json.loads(l)
   if x['status']!='error':done.add((x['session'],x['utc_hour']))
 keys=[k for k,m in sorted(D.items()) if k not in done and complete([x for x in m if '_raw' in x[1]]) and complete([x for x in m if '_events' in x[1]])]
 print('complete downloaded segments',len(keys),keys,flush=True)
 with open(p,'a',buffering=1) as f,concurrent.futures.ProcessPoolExecutor(max_workers=4) as ex:
  for fut in concurrent.futures.as_completed([ex.submit(task,k) for k in keys]):
   try:
    r=fut.result();print(r,flush=True)
    if r:f.write(json.dumps(r)+'\n')
   except Exception as e:print('ERROR',repr(e),flush=True)
