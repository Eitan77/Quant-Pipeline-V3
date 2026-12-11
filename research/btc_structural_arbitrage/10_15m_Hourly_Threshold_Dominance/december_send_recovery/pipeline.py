import json,os,sys,pathlib,subprocess,datetime as dt,concurrent.futures,glob
base=pathlib.Path(__file__).resolve().parent
start,end,batch=sys.argv[1:4];p=base/batch;p.mkdir(exist_ok=True)
with open(p/'prep.log','w') as f:subprocess.run([sys.executable,'prep_split.py',start,end,batch],cwd=base,stdout=f,stderr=f,check=True)
# use new seq merger; separate files, check every return code
with concurrent.futures.ThreadPoolExecutor(2) as pool:
 def run(script,*args):
  with open(p/(script+'.log'),'w') as f:subprocess.run([sys.executable,script,batch,*args],cwd=base,stdout=f,stderr=f,check=True)
 a=pool.submit(run,'run_extract.py','15m');b=pool.submit(run,'run_merge.py');a.result();b.result()
with open(p/'replay.log','w') as f:subprocess.run(['bash','run_all.sh',batch],cwd=base,stdout=f,stderr=f,check=True)
print('DONE',batch,flush=True)
for fn in ['15m.bin','hourly.bin']:
 (p/fn).unlink(missing_ok=True)
