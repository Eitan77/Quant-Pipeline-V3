import scan_cache as scan,concurrent.futures as cf,os,json,time,sys
from pathlib import Path
root=Path(__file__).parent;scan.OUT=str(root)
old=sorted([r for r in map(json.loads,open(root/'old.jsonl')) if r['status']=='done'],key=lambda r:(r['utc_hour'],r['first'],r['session']))
keys=[(r['session'],r['utc_hour']) for r in old]
print('keys',len(keys),'available',sum(k in scan.D for k in keys),flush=True)
with cf.ProcessPoolExecutor(max_workers=3) as ex:
 pending={};n=0
 while n<len(keys) or pending:
  live=len(list((root/'cache').glob('*.bin')))+len(list((root/'cache').glob('*.tmp')))
  while n<len(keys) and len(pending)<3 and live<3:
   k=keys[n];n+=1;f=ex.submit(scan.task,k);pending[f]=k;live+=1
  if not pending:time.sleep(.25);continue
  done,_=cf.wait(pending,timeout=.25,return_when=cf.FIRST_COMPLETED)
  for f in done:
   k=pending.pop(f);r=f.result();assert r and r['status']=='done',r
   path=root/'cache'/('_'.join(k)+'.json');tmp=path.with_suffix('.json.tmp');tmp.write_text(json.dumps({x:y for x,y in r.items() if x not in ('scenarios','audit','positions','routes')}));tmp.rename(path)
   print('parsed',k,r['lines'],round(r['elapsed'],2),(root/'cache'/('_'.join(k)+'.bin')).stat().st_size,flush=True)
