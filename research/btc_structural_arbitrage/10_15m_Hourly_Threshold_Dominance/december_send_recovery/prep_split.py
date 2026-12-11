import glob,zipfile,gzip,json,datetime as dt,re,sys,os,subprocess,shutil,pathlib,collections
# Use exact raw member index, reject missing pieces, exclude pre-production recorder duplicates.
base=pathlib.Path(__file__).resolve().parent
start=dt.datetime.strptime(sys.argv[1],'%Y%m%d%H').replace(tzinfo=dt.timezone.utc);end=dt.datetime.strptime(sys.argv[2],'%Y%m%d%H').replace(tzinfo=dt.timezone.utc);batch=base/sys.argv[3];batch.mkdir(exist_ok=True)
key=lambda t:t.strftime('%Y%m%d%H'); before=start-dt.timedelta(hours=1);after=end+dt.timedelta(hours=1)
meta_start=before; meta_end=after
index=json.load(open(base/'archive_detail_split.json'));members={}; expected={};zips={}
for h,entries in index.items():
 if not key(before)<=h<=key(after):continue
 for name,kind,session,member,size in entries:
  if kind not in ['15m','1h range','1h binary']:continue
  if '_raw.jsonl.gz' in member and h>key(end):continue
  if not ('_raw.jsonl.gz' in member or '_events.jsonl.gz' in member):continue
  if kind=='15m' and session<'20261206T182832':continue
  if h<'2026120618':continue
  if member in expected:
   if expected[member][1]!=size:raise RuntimeError('conflicting size '+member)
   # Prefer present zip if duplicate
   if (pathlib.Path('/mnt/data')/name).exists():expected[member]=(name,size,kind,h)
  else:expected[member]=(name,size,kind,h)
for member,(name,size,kind,h) in expected.items():
 if not (pathlib.Path('/mnt/data')/name).exists():print('MISSING',name,member,flush=True);continue
 z=zips.setdefault(name,zipfile.ZipFile('/mnt/data/'+name)) if name not in zips else zips[name]
 if member not in z.namelist():print('MEMBER ABSENT',name,member,flush=True);continue
 members[member]=(z,member,kind,h)
meta={};results={};raw=collections.defaultdict(list)
for member,(z,n,kind,h) in sorted(members.items(),key=lambda x:(x[1][3],x[0])):
 if '_raw.jsonl.gz' in n:
  raw[(kind,h,n.split('.part')[0])].append((z,n));continue
 if kind=='1h range':continue
 if '.part' in n:print('SPLIT METADATA UNSUPPORTED',n,flush=True);continue
 try:
  with gzip.GzipFile(fileobj=z.open(n)) as g:
   for l in g:
    e=json.loads(l)
    if e.get('event')!='metadata':continue
    for m in e['markets']:
     k=m['ticker'];s=m.get('floor_strike');cl=m.get('close_time','')
     if s is None or not (k.startswith('KXBTCD-') or (k.startswith('KXBTC15M-') and k.endswith('-00'))):continue
     try:expiry=dt.datetime.fromisoformat(cl.replace('Z','+00:00'))
     except:continue
     if not start+dt.timedelta(hours=1)<=expiry<=after:continue
     known=e['recv_ns']//1000000
     if k not in meta or known<meta[k][1]:meta[k]=(m,known)
     if m.get('result') in ['yes','no']:results[k]=m['result']
 except (EOFError,OSError,ValueError) as e:print('EVENT ERROR',n,e,flush=True)
for cp in glob.glob('/mnt/data/BTC250_catalog_*_2026-12.jsonl.gz'):
 with gzip.open(cp,'rt') as g:
  for l in g:
   m=json.loads(l);k=m.get('ticker');r=m.get('result')
   if k in meta and r in ('yes','no'):
    if k in results and results[k]!=r:raise RuntimeError('settlement mismatch '+k)
    results[k]=r
with open(batch/'targets.tsv','w') as f:
 for k,(m,known) in sorted(meta.items()):
  exp=int(dt.datetime.fromisoformat(m['close_time'].replace('Z','+00:00')).timestamp()*1000)
  f.write(f"{k}\t{exp}\t{m['floor_strike']}\t{known}\t{results.get(k,'')}\n")
print('targets',len(meta),'15m',sum(k.startswith('KXBTC15M') for k in meta),'settled',len(results),flush=True)
# only complete fragment sets
jobs=[]
for (kind,h,stem),parts in sorted(raw.items(),key=lambda x:(x[0][0],x[0][1],x[0][2])):
 parts=sorted(parts,key=lambda x:x[1]);match=re.search(r'\.part(\d+)-of-(\d+)$',parts[0][1]);need=int(match[2]) if match else 1
 if len(parts)!=need:print('INCOMPLETE',stem,len(parts),need,flush=True);continue
 jobs.append((kind,h,stem,[(z.filename,n) for z,n in parts]))
json.dump(jobs,open(batch/'jobs.json','w'),indent=2)
json.dump({k:v[0] for k,v in expected.items()},open(batch/'expected.json','w'),indent=2)
