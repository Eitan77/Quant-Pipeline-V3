import os,glob,zipfile,gzip,orjson,datetime as dt,collections,re,math,json,sys,time
import numpy as np
from numba import njit
import native
from concurrent.futures import ProcessPoolExecutor,as_completed
from zoneinfo import ZoneInfo
ROOT='/mnt/data'; OUT=ROOT+'/triangle_any'; Z={}
@njit(cache=True)
def run(times,ids,starts,ends,prices,qty,tri,adj,age,edge,cap,close):
    m=adj.shape[0]; avail=np.zeros((m,100),np.int64); observed=np.zeros((m,100),np.int64); stamp=np.full(m,-10**15,np.int64); valid=np.zeros(m,np.bool_)
    totals=np.zeros((2,6),np.int64); i=0; n=len(times); changes=np.zeros(len(tri),np.int64); gen=0
    cur=np.zeros(100,np.int64)
    while i<n:
        t=times[i];gen+=1;j=i
        while j<n and times[j]==t:
            a=ids[j]; start=starts[j]; end=ends[j];stamp[a]=t
            if end==start or prices[start]==0:
                valid[a]=False
            else:
                valid[a]=True;cur[:]=0
                for r in range(start,end):
                    p=prices[r]
                    if 0<p<100:cur[p]+=qty[r]
                for p in range(1,100):
                    avail[a,p]=max(0,avail[a,p]+cur[p]-observed[a,p]); observed[a,p]=cur[p]
            for k in adj[a]:
                if k<0:break
                changes[k]=gen
            j+=1
        if t<close-9000:
            for k in range(len(tri)):
                if changes[k]!=gen:continue
                a,b,c,typ=tri[k]; target=100*(typ+1)
                if not(valid[a] and valid[b] and valid[c]):continue
                if t-stamp[a]>age or t-stamp[b]>age or t-stamp[c]>age:continue
                p1=1;p2=1;p3=1; count=0; cost=0; fees=0
                while count<cap:
                    while p1<100 and avail[a,p1]==0:p1+=1
                    while p2<100 and avail[b,p2]==0:p2+=1
                    while p3<100 and avail[c,p3]==0:p3+=1
                    if p1==100 or p2==100 or p3==100:break
                    unit=p1+p2+p3;f1=7*p1*(100-p1);f2=7*p2*(100-p2);f3=7*p3*(100-p3)
                    if (target-unit)*10000<=f1+f2+f3:break
                    q=min(avail[a,p1],avail[b,p2],avail[c,p3],cap-count)
                    f=(q*f1+9999)//10000+(q*f2+9999)//10000+(q*f3+9999)//10000
                    if q*(target-unit)<=f:break
                    avail[a,p1]-=q;avail[b,p2]-=q;avail[c,p3]-=q
                    count+=q;cost+=q*unit;fees+=f
                if count>0:
                    cost+=fees;profit=target*count-cost
                    totals[typ,0]+=count;totals[typ,1]+=1;totals[typ,2]+=cost;totals[typ,3]+=profit
                    totals[typ,4]=max(totals[typ,4],cost);totals[typ,5]=max(totals[typ,5],count)
        i=j
    return totals

@njit(cache=True)
def run_mapped(rec,prices,qty,offsets,tri,adj,age,edge,cap,close):
    m=adj.shape[0]; nm=m//2; avail=np.zeros((m,100),np.int64); observed=np.zeros((m,100),np.int64); stamp=np.full(m,-10**15,np.int64); valid=np.zeros(m,np.bool_)
    totals=np.zeros((2,6),np.int64); changes=np.zeros(len(tri),np.int64); gen=0;cur=np.zeros(100,np.int64)
    ix=offsets[:-1].copy(); ends=offsets[1:]; nxt=np.full(nm,10**18,np.int64)
    for k in range(nm):
        if ix[k]<ends[k]:nxt[k]=rec[ix[k],0]
    while True:
        t=nxt.min()
        if t==10**18:break
        gen+=1
        for k in range(nm):
            if nxt[k]!=t:continue
            i=ix[k]
            for side in range(2):
                a=k*2+side;start=rec[i,1+side];end=rec[i,2+side];stamp[a]=t
                if end==start or prices[start]==0:valid[a]=False
                else:
                    valid[a]=True;cur[:]=0
                    for r in range(start,end):
                        p=prices[r]
                        if 0<p<100:cur[p]+=qty[r]
                    for p in range(1,100):
                        avail[a,p]=max(0,avail[a,p]+cur[p]-observed[a,p]);observed[a,p]=cur[p]
                for z in adj[a]:
                    if z<0:break
                    changes[z]=gen
            ix[k]+=1
            nxt[k]=rec[ix[k],0] if ix[k]<ends[k] else 10**18
        if t<close-9000:
            for k in range(len(tri)):
                if changes[k]!=gen:continue
                a,b,c,typ=tri[k];target=100*(typ+1)
                if not(valid[a] and valid[b] and valid[c]):continue
                if t-stamp[a]>age or t-stamp[b]>age or t-stamp[c]>age:continue
                p1=1;p2=1;p3=1; count=0; cost=0; fees=0
                while count<cap:
                    while p1<100 and avail[a,p1]==0:p1+=1
                    while p2<100 and avail[b,p2]==0:p2+=1
                    while p3<100 and avail[c,p3]==0:p3+=1
                    if p1==100 or p2==100 or p3==100:break
                    unit=p1+p2+p3;f1=7*p1*(100-p1);f2=7*p2*(100-p2);f3=7*p3*(100-p3)
                    if (target-unit)*10000<=f1+f2+f3:break
                    q=min(avail[a,p1],avail[b,p2],avail[c,p3],cap-count)
                    f=(q*f1+9999)//10000+(q*f2+9999)//10000+(q*f3+9999)//10000
                    if q*(target-unit)<=f:break
                    avail[a,p1]-=q;avail[b,p2]-=q;avail[c,p3]-=q
                    count+=q;cost+=q*unit;fees+=f
                if count>0:
                    cost+=fees;profit=target*count-cost
                    totals[typ,0]+=count;totals[typ,1]+=1;totals[typ,2]+=cost;totals[typ,3]+=profit
                    totals[typ,4]=max(totals[typ,4],cost);totals[typ,5]=max(totals[typ,5],count)
    return totals

def index():
    groups=collections.defaultdict(lambda:collections.defaultdict(list)); files=sorted(glob.glob(ROOT+'/*snapshots*.zip'))
    for f in files:
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                if 'Full trading window' not in n or not n.endswith('.jsonl.gz'):continue
                m=re.fullmatch(r'(KXBTC|KXBTCD)-(26(?:SEP|OCT|NOV)\d{4})-([BT])([\d.]+)\.jsonl\.gz',n.rsplit('/',1)[-1])
                if not m:continue
                s,e,b,k=m.groups()
                if (s,b) not in [('KXBTC','B'),('KXBTCD','T')]:continue
                groups[e][s,int(round(float(k)*100))].append((f,n))
    return groups,files

def rows(src,close,full=False):
    count=bad=errors=0; out=[]; pp=[];qq=[];base=0
    for f,n in src:
        try:
            if f not in Z:Z[f]=zipfile.ZipFile(f)
            a,p,q,c,b,e=native.parse(Z[f].read(n),close,full)
            count+=c;bad+=b;errors+=e
            if not len(a):continue
            if full:
                a[:,1:]+=base;base+=len(p);pp.append(p);qq.append(q)
            out.append(a)
        except Exception:errors+=1
    a=np.concatenate(out) if out else np.empty((0,4 if full else 5),np.int64)
    a=a[np.argsort(a[:,0],kind='stable')]
    if len(a)>1:a=a[np.r_[a[1:,0]!=a[:-1,0],True]]
    if full:return (a,np.concatenate(pp) if pp else np.empty(0,np.int16),np.concatenate(qq) if qq else np.empty(0,np.int64)),count,bad,errors
    return a,count,bad,errors

def width(items):
    b=sorted(k for s,k in items if s=='KXBTC');return collections.Counter(y-x for x,y in zip(b,b[1:])).most_common(1)[0][0] if len(b)>1 else 10000

def matched(items):
    w=width(items);return [k for s,k in items if s=='KXBTC' and ('KXBTCD',k-w//2-1) in items and ('KXBTCD',k+w//2-1) in items]

def event(args):
    e,items=args; start=time.time();close=int(dt.datetime.strptime(e,'%y%b%d%H').replace(tzinfo=ZoneInfo('America/New_York')).timestamp()*1000)
    w=width(items);bs=matched(items)
    keys=sorted({k for b in bs for k in [('KXBTC',b),('KXBTCD',b-w//2-1),('KXBTCD',b+w//2-1)]})
    data={};raw=bad=errors=0
    for k in keys:
        a,c,b,er=rows(items[k],close);data[k]=a;raw+=c;bad+=b;errors+=er
    picks=[]; active=set()
    for b in bs:
        kk=[('KXBTC',b),('KXBTCD',b-w//2-1),('KXBTCD',b+w//2-1)]; a=[data[k] for k in kk]
        if not all(map(len,a)):continue
        tt=np.unique(np.concatenate([x[:,0] for x in a]));tt=tt[tt<close-9000]
        ix=[np.searchsorted(x[:,0],tt,side='right')-1 for x in a]; vv=[x[np.maximum(i,0)] for x,i in zip(a,ix)]; good=(np.minimum.reduce(ix)>=0)&(tt-np.minimum.reduce([v[:,0] for v in vv])<=250)
        for typ,sides in [(0,[0,1,0]),(1,[1,0,1])]:
            pp=[v[:,1+2*s] for v,s in zip(vv,sides)];qq=[v[:,2+2*s] for v,s in zip(vv,sides)]; p=np.stack(pp);q=np.stack(qq)
            net=100*(typ+1)-p.sum(0)-(.0007*p*(100-p)).sum(0)
            if np.any(good&(p.min(0)>0)&(p.max(0)<100)&(q.min(0)>=1)&(net>1e-9)):
                picks.append((kk,sides,typ));active.update(kk)
    info={'event':e,'triples':len(bs),'raw':raw,'bad':bad,'errors':errors,'active':len(active),'elapsed':0,'results':[]}
    if not picks:info['elapsed']=time.time()-start;return info
    del data
    active=sorted(active); mid={k:i for i,k in enumerate(active)}; tri=np.array([[2*mid[k]+s for k,s in zip(kk,ss)]+[typ] for kk,ss,typ in picks],np.int64)
    ad=[[] for _ in range(len(active)*2)]
    for i,tr in enumerate(tri):
        for a in tr[:3]:ad[a].append(i)
    adj=np.full((len(ad),max(map(len,ad))),-1,np.int64)
    for i,v in enumerate(ad):adj[i,:len(v)]=v
    import tempfile, gc, ctypes
    base=0; offsets=[0]
    with tempfile.TemporaryDirectory(prefix='wide_'+e+'_',dir=OUT) as td:
        with open(td+'/rows','wb') as rr,open(td+'/p','wb') as fp,open(td+'/q','wb') as fq:
            for k in active:
                (aa,p,q),_,_,er=rows(items[k],close,True);info['errors']+=er
                if len(aa):
                    aa[:,1:]+=base;aa.tofile(rr);p.tofile(fp);q.tofile(fq);base+=len(p)
                offsets.append(offsets[-1]+len(aa))
                del aa,p,q
                gc.collect();ctypes.CDLL('libc.so.6').malloc_trim(0)
        rec=np.memmap(td+'/rows',dtype=np.int64,mode='r',shape=(offsets[-1],4));p=np.memmap(td+'/p',dtype=np.int16,mode='r');q=np.memmap(td+'/q',dtype=np.int64,mode='r')
        for age,edge,cap in [(250,0,10**9)]:
            tot=run_mapped(rec,p,q,np.array(offsets,np.int64),tri,adj,age,edge,cap,close)
            for typ,v in enumerate(tot):info['results'].append([age,edge,cap,typ+6,*map(int,v)])
        del rec,p,q
    info['elapsed']=time.time()-start;return info

def main():
    groups,files=index(); subset={e:dict(items) for e,items in groups.items() if matched(items)}
    tag=sys.argv[1] if len(sys.argv)>1 else 'run'; path=OUT+'/'+tag+'.jsonl'; done=set()
    if os.path.exists(path):
        for l in open(path):
            try:done.add(json.loads(l)['event'])
            except:pass
    print('archives',len(files),'paired events',len(subset),'remaining',len(set(subset)-done),flush=True)
    if len(sys.argv)>2:subset={e:v for e,v in subset.items() if sys.argv[2] in e or sys.argv[2] in ('standard','wide') and (e.endswith('17')==(sys.argv[2]=='wide'))}
    if len(sys.argv)>3:subset=dict(list(sorted(subset.items()))[:int(sys.argv[3])])
    run(np.array([1],np.int64),np.array([0],np.int64),np.array([0],np.int64),np.array([1],np.int64),np.array([100],np.int16),np.array([0],np.int64),np.array([[0,0,0,0]],np.int64),np.array([[0]],np.int64),250,1,100,10000)
    with open(path,'a',buffering=1) as out,ProcessPoolExecutor(max_workers=int(os.getenv("WORKERS", "4"))) as pool:
        fut={pool.submit(event,(e,v)):e for e,v in sorted(subset.items()) if e not in done}
        for i,f in enumerate(as_completed(fut)):
            try:r=f.result();out.write(json.dumps(r)+'\n'); print(i+1,'/',len(fut),r['event'],r['raw'],r['active'],round(r['elapsed'],2),flush=True)
            except Exception as ex:print('ERROR',fut[f],repr(ex),flush=True)
if __name__=='__main__':main()
