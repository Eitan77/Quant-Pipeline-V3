import scan,glob,zipfile,gzip,orjson,os,datetime as dt,collections,json,concurrent.futures,subprocess,tempfile,shutil,time
ROOT=scan.ROOT;OUT=scan.OUT
r={(x['session'],x['utc_hour']):x for x in map(json.loads,open(OUT+'/metadata_audit.jsonl'))}
files={os.path.basename(p):p for p in glob.glob(ROOT+'/*1h_range_live*.zip')}
g=collections.defaultdict(list)
for k,v in r.items():
 for tr in v['wide_triples']:
  cl,op,*t=tr;g[cl].append((k,op,tuple(t)))
def task(x):
 close,items=x; keys=sorted({k for k,o,t in items},key=lambda k:(k[1],k[0]));tr=sorted({t for k,o,t in items});print('wide',close,keys,len(tr),flush=True)
 if len({k[0] for k in keys})!=1:raise RuntimeError('session discontinuity requires special replay')
 h0=int(dt.datetime.strptime(keys[0][1],'%Y%m%d%H').replace(tzinfo=dt.timezone.utc).timestamp());session=keys[0][0]
 if len(keys)!=int((close-h0)/3600):raise RuntimeError('non-contiguous recorded hours')
 with tempfile.TemporaryDirectory(dir=OUT) as tmp:
  met=tmp+'/triples';open(met,'w').write('\n'.join(' '.join(t) for t in tr)); cands=[]
  for a in set(a for a,n,b in scan.D[keys[0]]):
   with zipfile.ZipFile(files[a]) as z:
    for n in z.namelist():
     if f'/{session}/checkpoints/' not in n or not n.endswith('.json.gz'):continue
     ts=int(n.rsplit('/',1)[-1].split('.')[0]);
     if h0*10**9<=ts<(h0+3600)*10**9:cands.append((ts,a,n))
  seed='-'
  for ts,a,n in sorted(cands)[:5]:
   with zipfile.ZipFile(files[a]) as z:c=orjson.loads(gzip.decompress(z.read(n)))
   if c['raw_cursor']['file'].replace('_raw.jsonl.gz','').replace('T','')==keys[0][1] and c['raw_cursor']['line']<=10:seed=tmp+'/checkpoint.json';open(seed,'wb').write(orjson.dumps(c));break
  paths=[]
  for i,k in enumerate(keys):
   p=tmp+f'/raw{i}.gz';paths.append(p)
   with open(p,'wb') as fo:
    for a,n,b in sorted([x for x in scan.D[k] if '_raw' in x[1]],key=lambda x:x[1]):
     with zipfile.ZipFile(files[a]) as z,z.open(n) as f:shutil.copyfileobj(f,fo,1<<20)
  env=os.environ|{'WINDOW_SEC':str(close-h0)};v=subprocess.run([OUT+'/replay',str(close*10**9),str(2**31-1),'0',met,seed]+paths,env=env,capture_output=True,text=True)
  if v.returncode:raise RuntimeError(v.stderr)
  out=orjson.loads(v.stdout);out.update(close=close,keys=keys,window_hours=(close-h0)/3600);return out
with open(OUT+'/wide_results.jsonl','w',buffering=1) as f,concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
 for r in ex.map(task,sorted(g.items())):f.write(json.dumps(r)+'\n');print(r,flush=True)
