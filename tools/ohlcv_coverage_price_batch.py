"""Vectorized equivalent of fixed research bar checks."""
import numpy as np
import torch

def checks(specs,q,m,s,prev,pp,directions,p,levels,session_minutes):
    fields=list(q);fi={f:i for i,f in enumerate(fields)};qt=torch.stack([q[f] for f in fields]);device=m.device;cont=(m>0)&(prev>=0)
    for start in range(0,len(specs),24):
        ds=specs[start:start+24];n=len(ds)
        a=qt[[fi[z['feature_a']] for z in ds]];b=torch.stack([q[z['feature_b']] if z['feature_b'] else torch.zeros_like(m,dtype=a.dtype) for z in ds]);r=torch.tensor([z['resolution'] for z in ds],device=device)[:,None]
        known=torch.isfinite(a)&torch.isfinite(b);tail=torch.tensor([z['tail_fraction'] is not None for z in ds],device=device)[:,None];fraction=torch.tensor([z['tail_fraction'] if z['tail_fraction'] is not None else 0 for z in ds],device=device)[:,None];lower=torch.tensor([z['tail_side']=='lower' for z in ds],device=device)[:,None]
        valid=known&torch.where(tail,torch.where(lower,a<=fraction,a>=1-fraction),True);ca=torch.where(tail,0,torch.minimum(torch.floor(a*r),r-1));cb=torch.minimum(torch.floor(b*r),r-1);hasb=torch.tensor([z['feature_b'] is not None for z in ds],device=device)[:,None];cell=torch.where(hasb,ca*r+cb,ca)
        d=torch.stack([directions[z['direction_column']] if z.get('direction_column') else torch.ones_like(m) for z in ds]);target=torch.tensor([z['cells'][0] for z in ds],device=device)[:,None];match=valid&(cell==target)&(d!=0);fresh=cont[None,:]&known[:,pp]&(~match[:,pp]|(d!=d[:,pp]));h=torch.tensor([z['horizon'] for z in ds],device=device)
        rr,ix=torch.nonzero(match&fresh&(m[None,:]+h[:,None]+2<=session_minutes-5),as_tuple=True)
        if not len(ix):continue
        mm=m[ix];ss=s[ix];hh=h[rr];side=torch.tensor([z['side'] for z in ds],device=device)[rr]*d[rr,ix];side=side.to(torch.float64);ref=p['close'][mm,ss]
        el=ref[:,None]*(1+side[:,None]*levels);tick=torch.where(el>=1,.01,.0001);el=torch.where(side[:,None]==1,torch.floor(el/tick+1e-8),torch.ceil(el/tick-1e-8))*tick
        low=p['low'][mm+1,ss,None];high=p['high'][mm+1,ss,None];ek=torch.isfinite(low)&torch.isfinite(high)&torch.isfinite(ref[:,None]);fill=torch.where(side[:,None]==1,low<=el,high>=el)&ek
        xr=p['close'][mm+hh,ss];xl=xr[:,None]*(1-side[:,None]*levels);tick=torch.where(xl>=1,.01,.0001);xl=torch.where(side[:,None]==-1,torch.floor(xl/tick+1e-8),torch.ceil(xl/tick-1e-8))*tick
        low=p['low'][mm+hh+1,ss,None];high=p['high'][mm+hh+1,ss,None];force=p['close'][mm+hh+1,ss,None];hit=torch.where(side[:,None]==1,high>=xl,low<=xl);xp=torch.where(hit,xl,force);ret=torch.where(fill,side[:,None]*(xp/el-1),0);good=ek.expand_as(fill)&(~fill|(torch.isfinite(xr[:,None])&torch.isfinite(low)&torch.isfinite(high)&torch.isfinite(force)))
        rc=rr.cpu().numpy();ic=ix.cpu().numpy();mc=mm.cpu().numpy();sc=ss.cpu().numpy();fc=fill.cpu().numpy();retc=ret.cpu().numpy();gc=good.cpu().numpy()
        for j in range(n):
            select=np.flatnonzero(rc==j)
            if len(select):yield start+j,ic[select],mc[select],sc[select],fc[select],retc[select],gc[select]
