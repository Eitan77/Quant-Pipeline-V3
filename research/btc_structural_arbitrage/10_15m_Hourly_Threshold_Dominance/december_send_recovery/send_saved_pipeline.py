import pathlib,glob,zipfile,gzip,json,os,sys,re,subprocess,datetime as dt,shutil,collections,concurrent.futures
base=pathlib.Path(__file__).resolve().parent;root=base.parent
start,end,batch=sys.argv[1:4];b=base/batch;b.mkdir(exist_ok=True)
fmt='%Y%m%d%H';st=dt.datetime.strptime(start,fmt).replace(tzinfo=dt.timezone.utc);en=dt.datetime.strptime(end,fmt).replace(tzinfo=dt.timezone.utc)
# Prep metadata for all expirations; raw jobs include warm but checkpoint lets us avoid warm re-extraction.
if len(sys.argv)>4:
 source=base/sys.argv[4]
 with open(b/'targets.tsv','w') as f:
  for line in open(source/'targets.tsv'):
   ex=int(line.split()[1]); t=dt.datetime.fromtimestamp(ex/1000,dt.timezone.utc)
   if st+dt.timedelta(hours=1)<=t<=en+dt.timedelta(hours=1):f.write(line)
 with open(b/'jobs.json','w') as f:json.dump([x for x in json.load(open(source/'jobs.json')) if start<=x[1]<=end],f)
 (b/'prep.log').write_text('Reusing recorded metadata and exact archive members from '+source.name+'\n')
else:
 with open(b/'prep.log','w') as f:subprocess.run([sys.executable,'prep_split.py',start,end,batch],cwd=base,stdout=f,stderr=f,check=True)

jobs=json.load(open(b/'jobs.json'));targets={}
for i,line in enumerate(open(b/'targets.tsv')):
 k,ex,strike,known,*res=line.split();targets[k]=(i,int(ex))
# Checkpoints are archived within the same UTC raw-hour file family, occasionally in following zip.
index=json.load(open(base/'archive_detail_split.json'));zips={};checkpoints=collections.defaultdict(list)
for file in sorted({name for h,entries in index.items() if (st-dt.timedelta(hours=1)).strftime(fmt)<=h<=(en+dt.timedelta(hours=1)).strftime(fmt) for name,*_ in entries if os.path.exists(root/name)}):
 z=zipfile.ZipFile(root/file);zips[file]=z
 for n in z.namelist():
  if '/checkpoints/' not in n or not n.endswith('.json.gz'):continue
  m=re.search(r'/checkpoints/(\d+)\.json\.gz$',n)
  if not m:continue
  t=int(m[1]);ts=dt.datetime.fromtimestamp(t/1e9,dt.timezone.utc)
  if not st<=ts<en+dt.timedelta(hours=1):continue
  kind='15m' if '15m_live' in file else ('1h binary' if 'binary_live' in file else '1h range')
  session=n.split('/')[-3];checkpoints[(kind,ts.strftime(fmt),session)].append((t,file,n))
raw=collections.defaultdict(dict)
for kind,h,stem,parts in jobs:
 if not start<=h<=end:continue
 raw[(h,stem.split('/')[-2])][kind]=(stem,parts)
# process one feed/hour/session. checkpoint chosen <= 44 min into hour and >= start of raw file.
def seed(kind,h,session,stem,parts,output):
 hour=dt.datetime.strptime(h,fmt).replace(tzinfo=dt.timezone.utc);cut=int((hour+dt.timedelta(minutes=44)).timestamp()*1e9);expiry=int((hour+dt.timedelta(hours=1)).timestamp()*1000)
 found=[]
 for t,fn,n in sorted(checkpoints.get((kind,h,session),[]),reverse=True):
  if t>cut:continue
  try:
   d=json.loads(gzip.decompress(zips[fn].read(n)));cpseq=d['sequences'].get('1',0);cursor=d['raw_cursor'];
   if cursor['file']!=stem.rsplit('/',1)[-1] or not cpseq:continue
   # checkpoints contain YES bid/ask prices. only initialized markets, no fake freshness.
   init=set(d['initialized_markets']);lines=[]
   for k,v in d['books'].items():
    if k not in targets or targets[k][1]!=expiry or k not in init:continue
    i=targets[k][0]
    if not v.get('bid') and not v.get('ask'): lines.append((i,0,0,0))
    for s,nm in enumerate(('bid','ask')):
     for p,q in v.get(nm,[]):
      p=round(float(p)*10000);q=float(q)
      if q>0:lines.append((i,s,10000-p if s else p,q))
   if not lines and kind!='15m':continue
   found=[d,sorted(lines),fn,n];break
  except Exception as e:print('CHECKPOINT_ERROR',kind,h,session,str(e),flush=True)
 with open(output,'w') as f:
  if found:
   d,lines,fn,n=found;f.write(f"{d['connection_id']} {d['sequences']['1']} {d['last_recv_ns']}\n");f.writelines(f'{i} {s} {p} {q}\n' for i,s,p,q in lines)
  else:f.write('none 0 0\n')
 return found

def copy(parts,path,offset=0):
 with open(path,'wb') as f:
  for fn,n in parts:
   with zipfile.ZipFile(fn) as z:
    sz=z.getinfo(n).file_size
    if offset>=sz:offset-=sz;continue
    with z.open(n) as g:
     if offset:g.seek(offset);offset=0
     shutil.copyfileobj(g,f,1<<20)
 if offset:raise ValueError('offset beyond file')
 # exact gzip header check
 with open(path,'rb') as f:
  if f.read(2)!=b'\x1f\x8b':raise ValueError('not gzip at cursor')

def process(feed):
 out=b/(feed+'.bin');out.unlink(missing_ok=True)
 log=open(b/(feed+'_extract.log'),'w',buffering=1)
 for (h,sess),d in sorted(raw.items()):
  if feed=='15m':
   if '15m' not in d:continue
   kind='15m'
  else:
   if '1h binary' not in d:continue
   kind='1h binary'
  stem,parts=d[kind];p=b/(feed+'_seed.tsv');c=seed(kind,h,sess,stem,parts,p)
  tmp=b/(feed+'_a.gz');tmp2=b/(feed+'_b.gz');off=0
  if c and feed=='15m':off=int(c[0]['raw_cursor']['next_member_offset_bytes'])
  try:copy(parts,tmp,off)
  except Exception as e:
   print('OFFSET_FAIL',feed,h,sess,off,str(e),file=log);copy(parts,tmp,0);p.write_text('none 0 0\n');c=[]
  # merge range sequence where available; gold filtered gaps only in the mixed-gold epoch; report any omitted sequence counts.
  use_range=feed=='hourly' and '1h range' in d
  if use_range:copy(d['1h range'][1],tmp2)
  filtered=int(feed=='hourly' and (sess>='20261207T050803' or not use_range))
  print('BEGIN',feed,h,sess,'checkpoint',c[3] if c else 'NONE','offset',off,'range',use_range,'filtered',filtered,file=log)
  q=subprocess.run([str(base/'fast_extract_seedfix'),str(b/'targets.tsv'),str(p),str(tmp),str(tmp2) if use_range else '-',str(out),str(filtered)],stdout=log,stderr=log)
  print('STATUS',q.returncode,file=log)
  if q.returncode:raise RuntimeError('extract failed')
  tmp.unlink();tmp2.unlink(missing_ok=True)
 log.close()
 # ensure files exist even if no source available
 out.touch(exist_ok=True)
 # maintain monotonic timestamps across hour/session boundaries (small resets from source)
 import numpy as np
 dtype=np.dtype([('event','<i8'),('send','<i8'),('id','<i4'),('kind','<i4'),('side','<i4'),('p','<i4'),('q','<f8')]);mm=np.memmap(out,mode='r+',dtype=dtype) if out.stat().st_size else None
 if mm is not None:
  for field in ('event','send'):np.maximum.accumulate(mm[field],out=mm[field]);mm.flush()
  del mm
with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(process,['15m','hourly']))
# use both frozen primary and all-positive/full-depth; no artificial additional feed delay.
configs=[('primary','.02','.5'),('full','0','1')]
scenarios=[(c,m,f,k,l) for c,m,f in configs for k in ['send'] for l in [0,1,5,10,25,50]]
def replay(job):
 c,m,f,k,l=job
 with open(b/f'{k}_{l}_{c}.csv','w') as out,open(b/f'{k}_{l}_{c}.log','w') as err:subprocess.run([str(base/'replay_seed'),str(l),k,'250',m,f],cwd=b,stdout=out,stderr=err,check=True)
with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(replay,scenarios))
print('DONE',batch,flush=True)
for fn in ['15m.bin','hourly.bin']:(b/fn).unlink(missing_ok=True)
