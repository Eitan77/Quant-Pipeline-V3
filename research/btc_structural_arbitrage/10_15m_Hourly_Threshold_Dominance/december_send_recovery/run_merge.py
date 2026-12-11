import pathlib,json,sys,zipfile,shutil,subprocess,os,collections
base=pathlib.Path(__file__).resolve().parent;batch=base/sys.argv[1];jobs=json.load(open(batch/'jobs.json'));hourly=collections.defaultdict(dict)
for k,h,stem,parts in jobs:
 if k=='15m':continue
 # shared original session id and UTC raw file hour
 session=stem.split('/')[-2];hourly[(h,session)][k]=parts
with open(batch/'hourly.bin','wb') as out:
 b=subprocess.Popen([str(base/'extract'),str(batch/'targets.tsv'),'hourly_merged'],stdin=subprocess.PIPE,stdout=out)
 for (h,session),d in sorted(hourly.items()):
  print(h,session,list(d),flush=True)
  if set(d)!= {'1h binary','1h range'}:print('MISSING SERIES VIEW',h,session,flush=True);continue
  paths=[]
  for kind in ['1h binary','1h range']:
   tmp=batch/(kind.replace(' ','_')+'.gz');paths.append(tmp)
   with open(tmp,'wb') as f:
    for z,n in d[kind]:
     with zipfile.ZipFile(z) as zz,zz.open(n) as g:shutil.copyfileobj(g,f,1024*1024)
  import shlex
  cmd=f'{shlex.quote(str(base/"merge"))} <(gzip -dc {shlex.quote(str(paths[0]))}) <(gzip -dc {shlex.quote(str(paths[1]))})'
  a=subprocess.Popen(['bash','-c',cmd],stdout=subprocess.PIPE);shutil.copyfileobj(a.stdout,b.stdin,1024*1024);print('merge status',a.wait(),flush=True)
  for tmp in paths:tmp.unlink()
 b.stdin.close();print('extract status',b.wait(),flush=True)
