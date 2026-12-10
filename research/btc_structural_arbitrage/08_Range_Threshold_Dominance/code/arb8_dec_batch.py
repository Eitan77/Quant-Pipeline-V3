import sys,glob,zipfile,os,collections,concurrent.futures as cf
from arb8_dec_replay import run
zips=glob.glob('/mnt/data/*range_live*.zip');raw=collections.defaultdict(list);cp={}
for f in sorted(zips):
 z=zipfile.ZipFile(f)
 for n in z.namelist():
  if '_raw.jsonl.gz' in n:
   base=n.split('.part')[0];raw[base].append((f,n))
  if '/checkpoints/' in n:cp[n.split('/checkpoints/')[0]]=cp.get(n.split('/checkpoints/')[0],[])+[f]
args=[]
for n,parts in raw.items():
 label=n.split('/')[-1].split('_')[0]
 if not label.startswith('20261210') or (os.path.isfile('/mnt/data/arb8_dec_'+label+'.json') and label=='20261210T20'):continue
 parts.sort(key=lambda x:x[1]);complete=len(parts)==1 and parts[0][1]==n or len(parts)>1 and len(parts)==int(parts[0][1].split('-of-')[-1]);
 if not complete:continue
 pfx=n.rsplit('/',1)[0];a=parts[-1][0];args.append((a,None,parts,n))
print('jobs',[(x[3].split('/')[-1],len(x[2])) for x in args],flush=True)
with cf.ProcessPoolExecutor(max_workers=4) as ex:
 fs={ex.submit(run,*x):x[3] for x in args}
 for f in cf.as_completed(fs):
  try:f.result()
  except Exception as e:print('ERROR',fs[f],repr(e),flush=True)
