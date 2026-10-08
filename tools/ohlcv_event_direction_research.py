"""Causal event orientation: normalized states require directional trading labels."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from ohlcv_discovery_research import ROOT, OUT

DEST=OUT/'event_direction';H=[1,2,3,5,10,15]

def prior_window(x,n,op):
    out=torch.full_like(x,float('nan'))
    window=x[:-1].unfold(0,n,1)
    value=window.amax(-1) if op=='max' else window.amin(-1) if op=='min' else window.mean(-1)
    out[n:]=value
    return out

def orientations(p):
    c=p['execution_close'];o=p['execution_open'];hi=p['execution_high'];lo=p['execution_low']
    valid=torch.isfinite(c)&torch.isfinite(o)&torch.isfinite(hi)&torch.isfinite(lo)&(o>0)&(c>0)&(lo>0)&(hi>=torch.maximum(o,c))&(lo<=torch.minimum(o,c))
    c=torch.where(valid,c,float('nan'));hi=torch.where(valid,hi,float('nan'));lo=torch.where(valid,lo,float('nan'))
    previous=torch.cat([torch.full_like(c[:1],float('nan')),c[:-1]])
    r=torch.log(c/previous);med=torch.full_like(c,float('nan'));scale=med.clone();w=r[:-1].unfold(0,30,1)
    center=torch.quantile(w,.5,dim=-1);med[30:]=center;scale[30:]=1.4826*torch.quantile(abs(w-center[...,None]),.5,dim=-1)
    shock=((abs(r-med)>3*scale)&(scale>0)&(r!=0)).cpu().numpy();rr=r.cpu().numpy();cc=c.cpu().numpy();vv=valid.cpu().numpy()
    output={};anchors={};ns=c.shape[1]
    for limit in [10,30]:
        d=np.zeros(c.shape,np.int8);a=np.full(ns,-1,int);e=np.full(c.shape,-1,np.int16)
        for t in range(390):
            if t:
                new=shock[t-1]&vv[t]&vv[t-1];a[new]=t-1
            a[~vv[t]]=-1;active=(a>=1)&(t-a<=limit);d[t,active]=np.sign(rr[a[active],np.flatnonzero(active)]).astype(np.int8);e[t,active]=a[active]
        output[f'shock_{limit}']=d;anchors[f'shock_{limit}']=e
    tr=torch.maximum(hi-lo,torch.maximum(abs(hi-previous),abs(lo-previous)));tr[0]=hi[0]-lo[0];atr=prior_window(tr,30,'mean').cpu().numpy()
    for n in [20,60]:
        upper=prior_window(hi,n,'max').cpu().numpy();lower=prior_window(lo,n,'min').cpu().numpy();prev=previous.cpu().numpy()
        up=(cc>upper)&(prev<=upper);down=(cc<lower)&(prev>=lower);a=np.full(ns,-1,int);direction=np.zeros(ns,np.int8);d=np.zeros(c.shape,np.int8);e=np.full(c.shape,-1,np.int16);level=np.full(ns,np.nan);frozen=np.full(c.shape,np.nan)
        for t in range(390):
            if t:
                expired=(a<0)|(t-a>30);new=expired&(up[t-1]|down[t-1])&vv[t]&np.isfinite(atr[t-1]);a[new]=t-1;direction[new]=np.where(up[t-1,new],1,-1);level[new]=np.where(up[t-1,new],upper[t-1,new],lower[t-1,new])
            a[~vv[t]]=-1;active=(a>=0)&(t-a<=30);d[t,active]=direction[active];e[t,active]=a[active];frozen[t,active]=level[active]
        output[f'break_{n}']=d;anchors[f'break_{n}']=e;anchors[f'level_{n}']=frozen
    return output,anchors

def definitions():
    rows=[]
    for n in [10,30]:
        for stem in ['shock_retention','shock_counterbody','shock_vol_contraction','shock_participation','typical_anchor_accept']:
            for tail,cells in [('low',[0]),('high',[4])]:
                rows.append(dict(id=f'shock_{n}_{stem}_{tail}',feature_a=f'{stem}_{n}m',feature_b=None,resolution=5,cells=cells,direction_column=f'shock_{n}',family='shock_'+stem))
    for n in [20,60]:
        for stem in ['frozen_break_accept','frozen_break_dwell','frozen_retest_distance','frozen_break_reject','frozen_break_participation']:
            for tail,cells in [('low',[0]),('high',[4])]:
                rows.append(dict(id=f'break_{n}_{stem}_{tail}',feature_a=f'{stem}_{n}m',feature_b=None,resolution=5,cells=cells,direction_column=f'break_{n}',family='break_'+stem))
    return rows

def main():
    DEST.mkdir(exist_ok=True);(DEST/'directions').mkdir(exist_ok=True)
    axis=json.loads((OUT/'bar_arrays/axes.json').read_text());days=axis['days'];sidmap={s:i for i,s in enumerate(axis['security_ids'])};defs=definitions();features=sorted({z['feature_a'] for z in defs})
    (DEST/'MECHANISM_CONTRACT.json').write_text(json.dumps({'question':'Do direction-normalized shock/break states forecast continuation or reversal relative to the causally observed event?','conditions':'Fixed top/bottom r5 bins, no threshold tuning','directions':'Latest observed shock from the production 3*MAD rule, or frozen 20/60-minute boundary-cross event; at least one aftermath bar','candidate_conditions':len(defs),'horizons':H,'labels':'event_direction * unchanged raw and benchmark-excess targets; derived research labels, not new pipeline results','internal_holdouts':False,'sealed_access':False},indent=2))
    prices={k:np.load(OUT/'bar_arrays'/f'{k}.npy',mmap_mode='r') for k in ['execution_open','execution_high','execution_low','execution_close']}
    rows=[];audits=[];dev='cuda:0';security=torch.arange(len(sidmap),device=dev)
    for di,day in enumerate(days):
        p={k:torch.tensor(np.array(v[di]),device=dev) for k,v in prices.items()};directions,anchors=orientations(p)
        np.savez_compressed(DEST/'directions'/f'{day}.npz',**directions)
        f=pd.read_parquet(ROOT/'observations'/f'{day}.parquet',columns=['security_id','minute']+['q_'+v for v in features]+[f'fwd_raw_{h}m' for h in H]+[f'fwd_benchmark_excess_{h}m' for h in H])
        sid=f.security_id.map(sidmap).to_numpy();minute=f.minute.to_numpy();y=torch.tensor(f[[f'fwd_raw_{h}m' for h in H]].to_numpy(),device=dev);excess=torch.tensor(f[[f'fwd_benchmark_excess_{h}m' for h in H]].to_numpy(),device=dev)
        # Exact feature reconstruction checks orientation/anchor semantics on real production values.
        values=pd.read_parquet(ROOT/'feature_values'/f'{day}.parquet',columns=['shock_retention_10m','shock_retention_30m','frozen_break_accept_20m','frozen_break_accept_60m'])
        close=p['execution_close'].cpu().numpy()
        for n in [10,30]:
            e=anchors[f'shock_{n}'][minute,sid];d=directions[f'shock_{n}'][minute,sid];good=(e>=1)&np.isfinite(values[f'shock_retention_{n}m'].to_numpy())
            ix=np.flatnonzero(good)[::max(1,int(good.sum()/200))];ee=e[ix];ss=sid[ix];mm=minute[ix]
            raw=d[ix]*np.log(close[mm,ss]/close[ee-1,ss])/abs(np.log(close[ee,ss]/close[ee-1,ss]));stored=values[f'shock_retention_{n}m'].to_numpy()[ix]
            err=float(np.nanmax(abs(raw-stored))) if len(ix) else 0.;audits.append({'session':day,'event':f'shock_{n}','checks':len(ix),'max_error':err});assert err<1e-6,(day,n,err)
        for spec in defs:
            q=torch.tensor(f['q_'+spec['feature_a']].to_numpy(),device=dev);cell=torch.floor(q*5).clamp(max=4);d=torch.tensor(directions[spec['direction_column']][minute,sid],device=dev,dtype=torch.float64);mask=torch.isfinite(q)&(cell==spec['cells'][0])&(d!=0)
            target=y[mask]*d[mask,None];extra=excess[mask]*d[mask,None];finite=torch.isfinite(target);count=finite.sum(0);sums=torch.where(finite,target,0).sum(0)*1e4;esum=torch.where(torch.isfinite(extra),extra,0).sum(0)*1e4
            for k,h in enumerate(H):rows.append({'condition':spec['id'],'feature':spec['feature_a'],'direction_column':spec['direction_column'],'family':spec['family'],'cell':spec['cells'][0],'horizon':h,'month':day[:7],'day':day,'observations':int(count[k].item()),'signed_sum_bps':float(sums[k].item()),'benchmark_excess_sum_bps':float(esum[k].item())})
        if (di+1)%25==0:print('EVENT_ORIENTATION_SESSIONS',di+1,len(days),flush=True)
    daily=pd.DataFrame(rows);daily.to_parquet(DEST/'directional_daily_moments.parquet',index=False);keys=['condition','feature','direction_column','family','cell','horizon'];monthly=daily.groupby(keys+['month'],as_index=False)[['observations','signed_sum_bps','benchmark_excess_sum_bps']].sum();monthly.to_parquet(DEST/'directional_monthly_moments.parquet',index=False)
    total=monthly.groupby(keys,as_index=False)[['observations','signed_sum_bps','benchmark_excess_sum_bps']].sum();total['orientation']=np.where(total.signed_sum_bps>=0,1,-1);total['mean_bps']=total.orientation*total.signed_sum_bps/total.observations;total['benchmark_excess_bps']=total.orientation*total.benchmark_excess_sum_bps/total.observations
    m=monthly.merge(total[keys+['orientation']],on=keys);m['positive']=m.signed_sum_bps*m.orientation>0;temporal=m.groupby(keys,as_index=False).positive.sum().rename(columns={'positive':'positive_months'});total=total.merge(temporal,on=keys);total['opportunity_score']=total.mean_bps*total.observations/total.horizon;total.to_parquet(DEST/'directional_screen.parquet',index=False)
    eligible=total[(total.observations>=5000)&(total.positive_months>=8)&(total.benchmark_excess_bps>0)];selected=[]
    for _,g in eligible.groupby('family'):
        selected.append(g.nlargest(1,'opportunity_score'));selected.append(g.nlargest(1,'mean_bps'))
    nominations=pd.concat(selected).drop_duplicates(['condition','horizon']) if selected else eligible;specs=[];lookup={s['id']:s for s in defs}
    for i,r in enumerate(nominations.itertuples()):
        base=lookup[r.condition];specs.append(dict(name=f'D{i:03d}',surface_id=r.condition,feature_a=r.feature,feature_b=None,resolution=5,cells=[int(r.cell)],side=int(r.orientation),horizon=int(r.horizon),tail_fraction=None,tail_side=None,family=r.family,direction_column=r.direction_column,exit_anchor='signal',tick_rounded=True,nomination_mean_bps=float(r.mean_bps),positive_months=int(r.positive_months)))
    (DEST/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2));(DEST/'DIRECTION_AUDIT.json').write_text(json.dumps({'status':'passed','checks':sum(x['checks'] for x in audits),'max_shock_reconstruction_error':max(x['max_error'] for x in audits),'event_receipts':audits},indent=2));(DEST/'DIRECTION_SCREEN_COMPLETE.json').write_text(json.dumps({'conditions':len(defs),'condition_horizons':len(total),'selected_rules':len(specs),'sealed_access':False},indent=2))
    print(total.sort_values('mean_bps',ascending=False)[['condition','horizon','orientation','mean_bps','benchmark_excess_bps','observations','positive_months']].head(20).to_string(index=False),flush=True);print('DIRECTIONAL_RULES',len(specs),flush=True)

if __name__=='__main__':main()
