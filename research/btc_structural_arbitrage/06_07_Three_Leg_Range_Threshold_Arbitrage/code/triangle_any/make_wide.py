from pathlib import Path
s=Path('replay.py').read_text()
# use exact replay trading loop, replacing sorted side rows with chronological merge of market streams
start=s.index('                p1=1;'); end=s.index('        i=j\n',start)
trade=s[start:end]
code='''@njit(cache=True)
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
'''+trade+'''    return totals
'''
s=s.replace('def index():',code+'\ndef index():')
a=s.index('    records=[]; ps=[];qs=[]; base=0');b=s.index("    info['elapsed']=time.time()-start;return info",a)
s=s[:a]+'''    import tempfile, gc, ctypes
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
'''+s[b:]
s=s.replace("if len(sys.argv)>3:subset=dict(list(sorted(subset.items()))[:int(sys.argv[3])])", "if len(sys.argv)>3:subset=dict(list(sorted(subset.items()))[:int(sys.argv[3])])")
# compile before workers using ordinary dummy run (mapped first worker compile is okay)
Path('replay_wide.py').write_text(s)
