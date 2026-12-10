import glob,zipfile,gzip,collections,re,datetime as dt,orjson,numpy as np,math,concurrent.futures as cf
from numba import njit
from zoneinfo import ZoneInfo
ROOT='/mnt/data'; FILES=sorted(glob.glob(ROOT+'/*snapshots*.zip'))
PAT=re.compile(r'^(KXBTCD?)-(26(?:SEP|OCT|NOV)\d{4})-([BT])([0-9.]+)\.jsonl\.gz$')
SIZES=np.array([10,100,250],np.int64); AGES=np.array([250,2000],np.int64); MARGINS=np.array([1,3,6],np.int64); DELAYS=np.array([0,10,25,50,100,250,500,1000],np.int64)
# price unit 0.01 cent; cost and profit unit 1/10000 dollars.
FEE=np.zeros((3,10001),np.int64)
for k,n in enumerate(SIZES):
 for p in range(10001): FEE[k,p]=int(math.ceil(.07*n*(p/10000)*(1-p/10000)*100-1e-10))*100
@njit(cache=True)
def scan(ts,idx,p_no,p_yes,q_no,q_yes,typ,adj,degree,fee):
    nm=len(typ); last=np.full(nm,-10**18,np.int64); price=np.full((nm,2),-1,np.int64); size=np.zeros((nm,2),np.float64)
    # first [t, range ID, thresh ID, range limit, thresh limit, profit, quote age max]; initialize time -1
    first=np.full((2,3,2,3,7),-1,np.int64)
    # episode count: per timestamp when a valid changed pair is seen (not independent opportunities)
    hits=np.zeros((2,3,2,3),np.int64)
    j=0
    while j<len(ts):
        t=ts[j]; end=j+1
        while end<len(ts) and ts[end]==t:end+=1
        for z in range(j,end):
            i=idx[z];last[i]=t;price[i,0]=p_no[z];price[i,1]=p_yes[z];size[i,0]=q_no[z];size[i,1]=q_yes[z]
        best=np.full((2,3,2,3,6),-1,np.int64)
        for z in range(j,end):
            i=idx[z]
            for ai in range(degree[i]):
                other=adj[i,ai,0];d=adj[i,ai,1]; gap=t-last[other]
                if gap>AGES[1] or gap<0:continue
                ri=i if typ[i]==0 else other; ti=other if typ[i]==0 else i; s=1 if d==0 else 0
                p=price[ri,0]; op=price[ti,s]
                if p<0 or op<0:continue
                for k in range(3):
                    n=SIZES[k]
                    if size[ri,0]<n or size[ti,s]<n:break
                    prof=(10000-p-op)*n-fee[k,p]-fee[k,op]
                    if prof<100*n:continue
                    for a in range(2):
                        if gap>AGES[a]:continue
                        for m in range(3):
                            if prof<MARGINS[m]*100*n:break
                            if prof>best[d,k,a,m,4]:
                                b=best[d,k,a,m];b[0]=ri;b[1]=ti;b[2]=p;b[3]=op;b[4]=prof;b[5]=gap
        for d in range(2):
            for k in range(3):
                for a in range(2):
                    for m in range(3):
                        b=best[d,k,a,m]
                        if b[0]<0:continue
                        hits[d,k,a,m]+=1
                        if first[d,k,a,m,0]<0:
                            first[d,k,a,m,0]=t;first[d,k,a,m,1:]=b
        j=end
    return first,hits

def index_files():
    ev=collections.defaultdict(lambda:collections.defaultdict(list))
    for f in FILES:
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                b=n.rsplit('/',1)[-1]; m=PAT.match(b)
                if m:
                    series,e,kind,st=m.groups();
                    if (series=='KXBTC' and kind!='B') or (series=='KXBTCD' and kind!='T'):continue
                    
                    ev[e][(series,float(st))].append((f,n))
    return {e:m for e,m in ev.items() if len(set(x[0] for x in m))==2}
import json
WIDTHS={r['expiry']:round(r['inferred_width_dollars']*100) for r in map(json.loads,open(ROOT+'/arb8_tape_corrected.jsonl'))}
Z={}

def run_event(item):
    e,markets=item; mt=sorted(markets);n=len(mt);typ=np.array([int(x[0]=='KXBTCD') for x in mt]); strike=np.array([round(x[1]*100) for x in mt]);pairs=[[] for _ in mt]
    centers=np.unique(strike[typ==0]); width=WIDTHS.get(e, int(np.min(np.diff(centers))) if len(centers)>1 else 50000); half=width//2
    for i in np.where(typ==0)[0]:
      for j in np.where(typ==1)[0]:
        if strike[j]<strike[i]-half:d=0
        elif strike[j]>=strike[i]+half-1:d=1
        else:continue
        pairs[i].append((j,d));pairs[j].append((i,d))
    degree=np.array([len(p) for p in pairs],np.int64);adj=np.zeros((n,max(1,max(degree)),2),np.int64)
    for i,p in enumerate(pairs):
        if p:adj[i,:len(p)]=p
    close=int(dt.datetime.strptime(e,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')).timestamp()*1000)
    # mirror final 30 minute prior reports; exclude final 9s.
    begin=0;end=close-1
    raw=bad=invalid=dups=0;errors=[];books=[];rows=[];total_rows=0
    for i,key in enumerate(mt):
      records={}
      for f,name in markets[key]:
        try:
          if f not in Z:Z[f]=zipfile.ZipFile(f)
          with gzip.GzipFile(fileobj=Z[f].open(name)) as gz:
            for line in gz:
              raw+=1
              # parse timestamp cheaply before entire book
              try:
                mark=line.find(b'"timestamp":'); t=int(line[mark+12:mark+25]) if mark>=0 else -1
                if not begin<=t<=end:continue
                a=orjson.loads(line);t=int(a['timestamp']);seq=int(a.get('sequence') or 0)
                b=a.get('yes_bids') or [];s=a.get('yes_asks') or []
                bp=round(float(b[0]['price'])*100) if b else -1;ap=round(float(s[0]['price'])*100) if s else -1
                bq=float(b[0]['size']) if b else 0.;aq=float(s[0]['size']) if s else 0.
                # Reject locked or crossed snapshots; empty side remains unavailable.
                if bp>=0 and ap>=0 and bp>=ap:invalid+=1;bp=ap=-1;bq=aq=0.
                pn=10000-bp if bp>=0 else -1;py=ap
                if not (-1<=pn<=10000 and -1<=py<=10000):raise ValueError('price')
                old=records.get(t)
                if old is not None:dups+=1
                if old is None or seq>=old[0]:records[t]=(seq,pn,py,bq,aq)
              except Exception:bad+=1
        except Exception as ex:errors.append((name,str(ex)))
      b=sorted((t,*v[1:]) for t,v in records.items());arr=np.array(b,dtype=[('t','i8'),('pn','i4'),('py','i4'),('qn','f8'),('qy','f8')]);books.append(arr)
      total_rows+=len(arr)
      del records,b
    a=np.empty(total_rows,dtype=[('t','i8'),('i','i4'),('pn','i4'),('py','i4'),('qn','f8'),('qy','f8')]);offset=0
    for i,arr in enumerate(books):
      sl=a[offset:offset+len(arr)];sl['i']=i
      for field in ('t','pn','py','qn','qy'):sl[field]=arr[field]
      offset+=len(arr)
    a.sort(order='t',kind='stable')
    first,hits=scan(a['t'],a['i'],a['pn'],a['py'],a['qn'],a['qy'],typ,adj,degree,FEE)
    # first candidate per direction per parameter setting; check both order limits at decision+latency, no worse than trigger.
    # output status: 0 neither, 1 range only, 2 threshold only, 3 full. profit is conditional on both legs.
    fills=np.full((2,3,2,3,len(DELAYS),2),-1,np.int64)
    for d in range(2):
      for k,N in enumerate(SIZES):
       for ai,age in enumerate(AGES):
        for mi in range(3):
         t,ri,ti,rp,tp,profit,gap=first[d,k,ai,mi]
         if t<0:continue
         for di,delay in enumerate(DELAYS):
          now=t+delay;status=0;cost=0
          for i,side,limit,bit in [(ri,0,rp,1),(ti,1 if d==0 else 0,tp,2)]:
           ar=books[i]; pos=np.searchsorted(ar['t'],now,side='right')-1
           if pos<0 or now> end or now-ar['t'][pos]>age:continue
           p=ar['py' if side else 'pn'][pos];q=ar['qy' if side else 'qn'][pos]
           if p>=0 and p<=limit and q>=N:status|=bit;cost+=p*N+FEE[k,p]
          fills[d,k,ai,mi,di,0]=status; fills[d,k,ai,mi,di,1]=10000*N-cost if status==3 else 0
    # One first trigger per expiry, across the two orientations; attempt aggressive rescue or immediate offset.
    # Each simulated quote lookup uses only snapshots at or before decision/arrival.
    def quote(i,side,now,age,N):
        ar=books[i]; pos=np.searchsorted(ar['t'],now,side='right')-1
        if pos<0 or now>end or now-ar['t'][pos]>age:return None
        p=int(ar['py' if side else 'pn'][pos]);q=float(ar['qy' if side else 'qn'][pos])
        if p<0 or q<N:return None
        return p
    # results [size,age,margin,delay,recovery method, (initial fill status, recovery result, pnl floor)]
    # recovery codes 0 no trade; 1 original completed; 2 alternate completion; 3 offset; 4 residual worst-case.
    recovery=np.full((3,2,3,4,2,3),-1,np.int64)
    for k,N in enumerate(SIZES):
      for ai,age in enumerate(AGES):
       for mi in range(3):
        times=first[:,k,ai,mi,0];available=np.where(times>=0)[0]
        if not len(available):continue
        d=int(available[np.argmin(times[available])]);t,ri,ti,rp,tp,profit,gap=first[d,k,ai,mi]
        for li,delay in enumerate([10,25,50,100]):
         arr=t+delay;actual=[]
         for i,side,limit in [(ri,0,rp),(ti,1 if d==0 else 0,tp)]:
          p=quote(i,side,arr,age,N)
          if p is not None and p<=limit:actual.append((i,side,p*N+FEE[k,p]))
         for method in range(2):
          if len(actual)==0:recovery[k,ai,mi,li,method]=[0,0,0];continue
          if len(actual)==2:recovery[k,ai,mi,li,method]=[2,1,10000*N-sum(x[2] for x in actual)];continue
          i,side,cost=actual[0];initial=1; result=4;pnl=-cost
          # At acknowledgement time select the cheapest hedge or offset. Both are price-limited.
          now=t+2*delay; options=[]
          p=quote(i,1-side,now,age,N)
          if p is not None:options.append((10000*N-cost-p*N-FEE[k,p],i,1-side,p,3))
          if method==1:
           for other,dd in pairs[i]:
            if typ[i]==1 and side!=(1 if dd==0 else 0):continue
            os=0 if typ[i]==1 else (1 if dd==0 else 0)
            p=quote(other,os,now,age,N)
            if p is not None:options.append((10000*N-cost-p*N-FEE[k,p],other,os,p,2))
          if options:
           # maximize minimum payoff, even a small locked loss is preferable to open exposure
           _,other,os,limit,code=max(options,key=lambda v:v[0]);p=quote(other,os,t+3*delay,age,N)
           if p is not None and p<=limit:result=code;pnl=10000*N-cost-p*N-FEE[k,p]
          if result==4:
           p=quote(i,1-side,t+4*delay,age,N)
           if p is not None:
            p2=quote(i,1-side,t+5*delay,age,N)
            if p2 is not None and p2<=p:result=3;pnl=10000*N-cost-p2*N-FEE[k,p2]
          recovery[k,ai,mi,li,method]=[initial,result,pnl]
    return {'recovery':recovery.tolist(),'expiry':e,'raw':raw,'snapshots':total_rows,'invalid':invalid,'duplicates':dups,'bad':bad,'errors':errors,'market_count':n,'inferred_width_dollars':width/100,'active_ranges':sum(typ[i]==0 and len(b)>0 for i,b in enumerate(books)),'active_thresholds':sum(typ[i]==1 and len(b)>0 for i,b in enumerate(books)),'first':first.tolist(),'hits':hits.tolist(),'fills':fills.tolist()}
if __name__=='__main__':
    ev=index_files(); print('indexed',len(ev),collections.Counter(e[2:5] for e in ev),flush=True)
    scan(np.array([0],np.int64),np.array([0],np.int32),np.array([0],np.int32),np.array([0],np.int32),np.array([1.]),np.array([1.]),np.array([0]),np.zeros((1,1,2),np.int64),np.array([0]),FEE)
    import sys
    if "--wide-only" in sys.argv:
        ev={e:m for e,m in ev.items() if len([x for x in m if x[0]=="KXBTC"])>1 and min(np.diff(sorted(x[1] for x in m if x[0]=="KXBTC")))>100}
    month=sys.argv[1];order=sorted(e for e in ev if month in e)
    import os
    path=ROOT+'/arb8_full_'+month+'.jsonl'; done=set()
    if os.path.exists(path):
      for line in open(path,'rb'):
        try:done.add(orjson.loads(line)['expiry'])
        except Exception:pass
    order=[e for e in order if e not in done]; print('resume',len(done),'remaining',len(order),flush=True)
    with open(path,'ab') as out,cf.ProcessPoolExecutor(max_workers=3) as pool:
      tasks={pool.submit(run_event,(e,dict(ev[e]))):e for e in order}
      for count,future in enumerate(cf.as_completed(tasks),1):
        r=future.result();out.write(orjson.dumps(r,option=orjson.OPT_SERIALIZE_NUMPY)+b'\n');out.flush()
        if count%5==0 or count==len(order):print('processed',count+len(done),'/',len(order)+len(done),r['expiry'],flush=True)
