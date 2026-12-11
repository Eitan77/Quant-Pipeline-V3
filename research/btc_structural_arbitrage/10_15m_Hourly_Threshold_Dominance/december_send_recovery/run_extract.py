import pathlib,json,sys,zipfile,shutil,subprocess,os
base=pathlib.Path(__file__).resolve().parent;batch=base/sys.argv[1];kind=sys.argv[2];tag='15m' if kind=='15m' else 'hourly';jobs=json.load(open(batch/'jobs.json'))
with open(batch/(tag+'.bin'),'wb') as out:
 b=subprocess.Popen([str(base/'extract'),str(batch/'targets.tsv'),tag],stdin=subprocess.PIPE,stdout=out)
 for k,h,stem,parts in jobs:
  if k!=kind:continue
  print(k,h,stem,flush=True);tmp=batch/(tag+'.gz')
  with open(tmp,'wb') as f:
   for z,n in parts:
    with zipfile.ZipFile(z) as zz,zz.open(n) as g:shutil.copyfileobj(g,f,1024*1024)
  a=subprocess.Popen(['gzip','-dc',str(tmp)],stdout=subprocess.PIPE);shutil.copyfileobj(a.stdout,b.stdin,1024*1024);gz=a.wait();print('gzip status',gz,flush=True);tmp.unlink()
 b.stdin.close();print('extract status',b.wait(),flush=True)
