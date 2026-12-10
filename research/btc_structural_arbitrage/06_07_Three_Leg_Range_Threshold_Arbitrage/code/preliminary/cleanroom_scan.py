import zipfile,glob,gzip,orjson,numpy as np,datetime as dt,collections,csv,sys,os
from zoneinfo import ZoneInfo
ROOT='/mnt/data'; groups=collections.defaultdict(list); zips=[]
for f in glob.glob(ROOT+'/BTC250*zip'):
 if 'backfill' in f or 'snapshots' in f:continue
 z=zipfile.ZipFile(f);zips.append(z)
 for n in z.namelist():
  if not n.endswith('.jsonl.gz'):continue
  try:
   s,e,b=n.split('/')[-1].removesuffix('.jsonl.gz').split('-');close=dt.datetime.strptime(e,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')); k=float(b[1:]);typ=b[0]
  except:continue
  if close.strftime('%b').upper()!=sys.argv[1] or typ not in ('B','T'):continue
  groups[e].append((z,n,s,k,typ))
print('events',len(groups),flush=True)
rows=[];cov=[];count=0;bad=[];stride=int(os.environ.get('STRIDE','1'))
for ei,(event,items) in enumerate(sorted(groups.items(),key=lambda x:dt.datetime.strptime(x[0],'%y%b%d%H'))[::stride]):
 close=dt.datetime.strptime(event,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')).timestamp();grid=np.arange(close-1800,close-9,5); data={}; ntr=0
 for z,n,s,k,typ in items:
  a=[[],[]];p=[[],[]];q=[[],[]]
  try: raw=gzip.decompress(z.read(n))
  except (gzip.BadGzipFile,EOFError,zipfile.BadZipFile) as exc:
   bad.append([event,n,str(exc)]);continue
  for line in raw.splitlines():
   try:
    d=orjson.loads(line);t=dt.datetime.fromisoformat(d['created_time']).timestamp();side=0 if d['taker_side']=='yes' else 1;price=float(d['yes_price_dollars'] if side==0 else d['no_price_dollars']);size=float(d['count_fp'])
    if d.get('is_block_trade') or not close-1835<=t<close or not 0<price<1:continue
    a[side].append(t);p[side].append(price);q[side].append(size);ntr+=1
   except (KeyError,ValueError):continue
  vals=[]
  for ts,ps,qs in zip(a,p,q):
   if not ts:vals.append((np.full(len(grid),np.inf),np.full(len(grid),np.inf),np.zeros(len(grid))));continue
   ts=np.array(ts);ps=np.array(ps);qs=np.array(qs);o=np.argsort(ts,kind='stable');ts,ps,qs=ts[o],ps[o],qs[o];idx=np.searchsorted(ts,grid-.5,side='right')-1;valid=idx>=0;idx=np.maximum(idx,0);vals.append((np.where(valid,ps[idx],np.inf),np.where(valid,grid-ts[idx],np.inf),np.where(valid,qs[idx],0)))
  data[s,k,typ]=vals
 count+=ntr;tkeys=sorted(k for s,k,typ in data if s=='KXBTCD' and typ=='T');bkeys=sorted(k for s,k,typ in data if s=='KXBTC' and typ=='B');cov.append([event,len(tkeys),len(bkeys),ntr]);
 for age in [2,10,30]:
  cost={}
  for key,vals in data.items():
   for side,(p,a,q) in enumerate(vals):
    pp=np.where((a<=age)&(q>=1),p,np.inf);safe=np.where(np.isfinite(pp),pp,0);cost[(*key,side)]=np.where(np.isfinite(pp),pp+np.ceil(.07*safe*(1-safe)*100-1e-10)/100,np.inf)
  best={};legsct={};bestleg={}
  def test(name,legs,payout):
   arr=payout-sum(cost[l] for l in legs)
   if name not in best:best[name]=np.full(len(grid),-np.inf);legsct[name]=len(legs);bestleg[name]=[None]*len(grid)
   ix=np.flatnonzero(arr>best[name]);best[name][ix]=arr[ix]
   for j in ix:bestleg[name][j]=legs
  if len(tkeys)>1:
   yes=np.array([cost['KXBTCD',k,'T',0] for k in tkeys]);no=np.array([cost['KXBTCD',k,'T',1] for k in tkeys]);best['threshold_dominance']=1-np.min(np.minimum.accumulate(yes,axis=0)[:-1]+no[1:],axis=0);legsct['threshold_dominance']=2
  if len(bkeys)>1:
   no=np.array([cost['KXBTC',k,'B',1] for k in bkeys]);pre=np.minimum.accumulate(no,axis=0);arr=np.full(len(grid),np.inf)
   for i,k in enumerate(bkeys):
    j=np.searchsorted(bkeys,k-200,side='right')-1
    if j>=0:arr=np.minimum(arr,no[i]+pre[j])
   best['range_no_pair']=1-arr;legsct['range_no_pair']=2
  ts=set(tkeys)
  for k in bkeys:
   lo=round(k-50-.01,2);hi=round(k+50-.01,2)
   if lo in ts and hi in ts:
    test('triangle_1',[('KXBTC',k,'B',0),('KXBTCD',lo,'T',1),('KXBTCD',hi,'T',0)],1)
    test('triangle_2',[('KXBTC',k,'B',1),('KXBTCD',lo,'T',0),('KXBTCD',hi,'T',1)],2)
  for name,arr in best.items():
   finite=np.isfinite(arr);j=int(np.argmax(arr));
   if finite.any():rows.append([event,age,name,int(finite.sum()),int((arr>1e-9).sum()),int((arr>=.02*legsct[name]-1e-9).sum()),float(arr[j]),float(close-grid[j]),str(bestleg[name][j]) if name in bestleg else ''])
 if ei%50==0:print(ei,event,'trades',count,flush=True)
with open(ROOT+'/cleanroom_scan_results_'+sys.argv[1]+('_sample'+str(stride) if stride>1 else '')+'.csv','w') as f:
 w=csv.writer(f);w.writerow(['event','age','structure','eligible_grid','positive_grid','buffer_grid','best_net','seconds_to_close','legs']);w.writerows(rows)
with open(ROOT+'/cleanroom_coverage_'+sys.argv[1]+('_sample'+str(stride) if stride>1 else '')+'.csv','w') as f:
 w=csv.writer(f);w.writerow(['event','threshold_markets','range_markets','trades_in_window']);w.writerows(cov)
print('done',len(rows),count,'bad gzip',len(bad),flush=True)
with open(ROOT+'/cleanroom_bad_'+sys.argv[1]+('_sample'+str(stride) if stride>1 else '')+'.csv','w') as f:csv.writer(f).writerows(bad)
