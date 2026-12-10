import glob,zipfile,gzip,collections,re,datetime as dt,orjson,numpy as np,math,concurrent.futures as cf,sys
from numba import njit
ROOT='/mnt/data'; FILES=sorted(glob.glob(ROOT+'/*ticks*.zip'))
PAT=re.compile(r'^(KXBTCD?)-(26(?:SEP|OCT|NOV)\d{4})-([BT])([0-9.]+)\.jsonl\.gz$')
SIZES=np.array([1,10,100],np.int64); AGES=np.array([10000,250000,2000000],np.int64); MARGINS=np.array([1,3,6],np.int64)
@njit(cache=True)
def scan(ts,idx,side,pr,qty,typ,adj,degree,fee):
    nm=len(typ); last=np.full((nm,2,2,3),-10**18,np.int64); prices=np.zeros((nm,2,2,3),np.int64)
    out=np.zeros((2,4,3,3,3,6),np.int64)
    for j in range(len(ts)):
        i=idx[j]; s=side[j]; p=pr[j]; t=ts[j]
        for role in range(2):
            ss=s if role==0 else 1-s; pp=p if role==0 else 10000-p
            if typ[i]==0 and ss!=0: continue
            for k in range(3):
                n=SIZES[k]
                if qty[j]<n: break
                last[i,ss,role,k]=t; prices[i,ss,role,k]=pp
                c1=pp*n+fee[role,k,pp]
                for ai in range(degree[i]):
                    other=adj[i,ai,0]; d=adj[i,ai,1]; oside=adj[i,ai,2]
                    if typ[i]==1 and ss!=(1 if d==0 else 0): continue
                    for r2 in range(2):
                        # mixed maker/taker modes only when the maker-side print is first
                        if role==1 and r2==0: continue
                        gap=t-last[other,oside,r2,k]
                        if gap>AGES[2] or gap<0: continue
                        op=prices[other,oside,r2,k]; prof=10000*n-c1-op*n-fee[r2,k,op]
                        if prof<100*n: continue
                        mode=role+2*r2 if typ[i]==0 else r2+2*role
                        for a in range(3):
                            if gap>AGES[a]: continue
                            for m in range(3):
                                if prof<MARGINS[m]*100*n: break
                                v=out[d,mode,k,a,m]
                                if v[0]==0:v[1]=prof;v[3]=t;v[4]=pp*n+op*n;v[5]=gap
                                v[0]+=1
                                if prof>v[2]:v[2]=prof
    return out

def index_files():
    ev=collections.defaultdict(lambda:collections.defaultdict(list)); unmatched=[]
    for f in FILES:
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                b=n.rsplit('/',1)[-1]; m=PAT.match(b)
                if m:
                    series,e,kind,st=m.groups();
                    if (series=='KXBTC' and kind!='B') or (series=='KXBTCD' and kind!='T'):continue
                    ev[e][(series,float(st))].append((f,n))
                elif b.endswith('.jsonl.gz') and re.search(r'26(?:SEP|OCT|NOV)',b): unmatched.append(b)
    return ev,unmatched
Z={}; FEE=np.zeros((2,3,10001),np.int64)
for k,n in enumerate(SIZES):
 for p in range(10001): FEE[0,k,p]=int(math.ceil(.07*n*(p/10000)*(1-p/10000)*100-1e-10))*100

def run_event(item):
    e,markets=item; mt=sorted(markets); n=len(mt); typ=np.array([int(x[0]=='KXBTCD') for x in mt]); strike=np.array([round(x[1]*100) for x in mt]); pairs=[[] for _ in mt]
    centers=np.unique(strike[typ==0]); width=int(np.min(np.diff(centers))) if len(centers)>1 else 50000; half=width//2
    for i in np.where(typ==0)[0]:
      for j in np.where(typ==1)[0]:
        if strike[j]<strike[i]-half: d=0
        elif strike[j]>=strike[i]+half-1: d=1
        else: continue
        pairs[i].append((j,d,1 if d==0 else 0)); pairs[j].append((i,d,0))
    degree=np.array([len(p) for p in pairs],np.int64); adj=np.zeros((n,max(1,max(degree)),3),np.int64)
    for i,p in enumerate(pairs):
        if p:adj[i,:len(p)]=p
    raw=bad=dup=blocks=0; rows=[]; errors=[]
    for i,key in enumerate(mt):
      seen=set() if len(markets[key])>1 else None
      for f,name in markets[key]:
        try:
          if f not in Z:Z[f]=zipfile.ZipFile(f)
          with gzip.GzipFile(fileobj=Z[f].open(name)) as gz:
            for line in gz:
              raw+=1
              try:
                a=orjson.loads(line)
                if a.get('is_block_trade'):blocks+=1;continue
                if seen is not None:
                    tid=a['trade_id']
                    if tid in seen:dup+=1;continue
                    seen.add(tid)
                q=float(a['count_fp']);
                if q<1:continue
                s=a.get('taker_outcome_side') or a.get('taker_side')
                if s not in ('yes','no'):raise ValueError('side')
                pp=round(float(a[s+'_price_dollars'])*10000)
                if not 0<=pp<=10000:raise ValueError('price')
                t=int(dt.datetime.fromisoformat(a['created_time'].replace('Z','+00:00')).timestamp()*1e6+.5)
                rows.append((t,i,int(s=='yes'),pp,q))
              except Exception:bad+=1
        except Exception as ex:errors.append((name,str(ex)))
    if rows and typ.min()!=typ.max():
      a=np.array(rows,dtype=[('t','i8'),('i','i4'),('s','i1'),('p','i4'),('q','f8')]);a.sort(order='t',kind='stable'); out=scan(a['t'],a['i'],a['s'],a['p'],a['q'],typ,adj,degree,FEE)
    else:out=np.zeros((2,4,3,3,3,6),np.int64)
    return {'expiry':e,'raw':raw,'bad':bad,'duplicates':dup,'blocks':blocks,'size_ge_1':len(rows),'range_markets':int((typ==0).sum()),'threshold_markets':int((typ==1).sum()),'pairs':int(degree.sum()//2),'inferred_width_dollars':width/100,'errors':errors,'result':out.tolist()}
if __name__=='__main__':
    ev,unmatched=index_files(); print('indexed',len(ev),'unmatched',len(unmatched),unmatched[:20],flush=True)
    scan(np.array([0],np.int64),np.array([0],np.int32),np.array([0],np.int8),np.array([0],np.int32),np.array([1.]),np.array([0]),np.zeros((1,1,3),np.int64),np.array([0]),FEE)
    import sys
    if "--wide-only" in sys.argv:
        ev={e:m for e,m in ev.items() if len([x for x in m if x[0]=="KXBTC"])>1 and min(np.diff(sorted(x[1] for x in m if x[0]=="KXBTC")))>100}
    order=sorted(ev,key=lambda e: (0 if 'OCT' in e else 1 if 'SEP' in e else 2,e))
    with open(ROOT+'/arb8_tape_wide.jsonl','wb') as out,cf.ProcessPoolExecutor(max_workers=2) as pool:
      for count,r in enumerate(pool.map(run_event,((e,dict(ev[e])) for e in order),chunksize=2),1):
        out.write(orjson.dumps(r)+b'\n');out.flush()
        if count%25==0 or count==len(order):print('processed',count,'/',len(order),r['expiry'],flush=True)
