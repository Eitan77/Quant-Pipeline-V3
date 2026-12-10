import zipfile,glob,gzip,orjson,numpy as np,datetime as dt,collections,csv,os,sys
from zoneinfo import ZoneInfo
ROOT='/mnt/data'; groups=collections.defaultdict(dict);zips=[];listed=collections.defaultdict(set)
for f in glob.glob(ROOT+'/BTC250*range_ticks_20260901*zip'):
 z=zipfile.ZipFile(f)
 for n in z.namelist():
  try:
   s,e,b=n.split('/')[-1].removesuffix('.jsonl.gz').split('-')
   if s=='KXBTC' and b.startswith('B'):listed[e].add(float(b[1:]))
  except:pass
for f in glob.glob(ROOT+'/*snapshots*zip'):
 z=zipfile.ZipFile(f);zips.append(z)
 for n in z.namelist():
  if 'Full trading window' not in n or not n.endswith('.gz'):continue
  try:s,e,b=n.split('/')[-1].removesuffix('.jsonl.gz').split('-'); k=float(b[1:]);typ=b[0]
  except:continue
  if s=='KXBTC' and typ=='B' and k in listed[e] or s=='KXBTCD' and typ=='T' and (round(k+50+.01,2) in listed[e] or round(k-50+.01,2) in listed[e]):groups[e][s,k]=(z,n)
rows=[];events=0;nsnap=0;bad=0;crossed=0
for event,items in sorted(groups.items()):
 bk=[k for s,k in items if s=='KXBTC' and ('KXBTCD',round(k-50-.01,2)) in items and ('KXBTCD',round(k+50-.01,2)) in items]
 if not bk:continue
 events+=1;close=dt.datetime.strptime(event,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')).timestamp()*1000;grid=np.arange(close-1800000,close-9000,5000);data={}
 need=set((s,k) for b in bk for s,k in [('KXBTC',b),('KXBTCD',round(b-50-.01,2)),('KXBTCD',round(b+50-.01,2))]);n=0
 for key in need:
  z,path=items[key];a=[]
  try:raw=gzip.decompress(z.read(path))
  except (gzip.BadGzipFile,EOFError,zipfile.BadZipFile):bad+=1;continue
  for line in raw.splitlines():
   try:
    d=orjson.loads(line);t=d['timestamp'];
    if not close-1835000<=t<close:continue
    yes=d['yes_asks'];no=d['yes_bids'];
    yp=float(yes[0]['price'])/100 if yes else np.inf;ys=float(yes[0]['size']) if yes else 0; np_=1-float(no[0]['price'])/100 if no else np.inf;ns=float(no[0]['size']) if no else 0
    if yp!=np.inf and np_!=np.inf and yp+np_<=1+1e-9:crossed+=1;yp=np.inf;np_=np.inf;ys=0;ns=0
    if yp<0 or yp>1:yp=np.inf;ys=0
    if np_<0 or np_>1:np_=np.inf;ns=0
    a.append((t,yp,ys,np_,ns));n+=1
   except (KeyError,ValueError,TypeError):continue
  if not a:continue
  a=np.array(a);a=a[np.argsort(a[:,0],kind='stable')];ts=a[:,0];ix=np.searchsorted(ts,grid,side='right')-1;jx=np.searchsorted(ts,grid+500,side='right')-1; kx=np.searchsorted(ts,grid+1000,side='right')-1; lx=np.searchsorted(ts,grid+2000,side='right')-1
  def get(i,at):
   valid=i>=0;i=np.maximum(i,0);return a[i],np.where(valid,at-ts[i],np.inf)
  data[key]=(get(ix,grid),get(jx,grid+500),get(kx,grid+1000),get(lx,grid+2000))
 nsnap+=n;print(event,'contracts',len(data),'snapshots',n,flush=True)
 for age in [1000,2000,5000]:
  for size in [1,10,100]:
   for typ in [1,2]:
    scores=[];future=[];future1=[];future2=[];legslist=[]
    for b in bk:
     legs=[(('KXBTC',b),0 if typ==1 else 1),(('KXBTCD',round(b-50-.01,2)),1 if typ==1 else 0),(('KXBTCD',round(b+50-.01,2)),0 if typ==1 else 1)]
     if any(k not in data for k,side in legs):continue
     def calc(j):
      cost=np.zeros(len(grid));valid=np.ones(len(grid),dtype=bool)
      for k,side in legs:
       arr,ag=data[k][j];p=arr[:,1+2*side];q=arr[:,2+2*side];v=(ag<=age)&(q>=size)&np.isfinite(p);safe=np.where(v,p,0);cost+=safe+np.ceil(.07*size*safe*(1-safe)*100-1e-10)/100/size;valid&=v
      return np.where(valid,typ-cost,-np.inf)
     scores.append(calc(0));future.append(calc(1));future1.append(calc(2));future2.append(calc(3));legslist.append(b)
    if not scores:continue
    ss=np.array(scores);ff=np.array(future);idx=np.argmax(ss,axis=0);g=np.arange(len(grid));best=ss[idx,g];fut=ff[idx,g];fut1=np.array(future1)[idx,g];fut2=np.array(future2)[idx,g];f=np.isfinite(best);pos=best>1e-9;buf=best>=.06-1e-9;surv=pos&(fut>1e-9);survbuf=buf&(fut>=.06-1e-9);j=np.argmax(best)
    rows.append([event,age,size,typ,int(f.sum()),int(pos.sum()),int(buf.sum()),int(surv.sum()),int(survbuf.sum()),int((buf&(fut1>=.06-1e-9)).sum()),int((buf&(fut2>=.06-1e-9)).sum()),float(best[j]),float(fut[j]),legslist[idx[j]],int((close-grid[j])/1000)])
with open(ROOT+'/cleanroom_l2_results.csv','w') as f:
 w=csv.writer(f);w.writerow(['event','max_age_ms','size','portfolio','eligible_grid','positive_grid','buffer_grid','positive_after_500ms','buffer_after_500ms','buffer_after_1000ms','buffer_after_2000ms','best_net','best_net_after_500ms','range_center','seconds_to_close']);w.writerows(rows)
print('done',events,nsnap,bad,'crossed',crossed,flush=True)
