"""GPU marginal condition census for every ordinary single/pair in the new run."""
import json,time
import numpy as np
import pandas as pd
import torch
from new_intraday_research import ROOT,OUT
from quant_pipeline.alpha_discovery.data.calendar import schedule

D=OUT/'broad_completion';H=[1,3,5,10,15,30]
TARGETS=[f'fwd_{basis}_{h}m' for basis in ['raw','beta_resid','factor_resid'] for h in H]
# Missing conditioning fields have a separate category and remain in 'all'.
CUBE=256;CELLS=25;BATCH=12
def conditions():
    z=np.arange(CUBE);t=z//64;l=z//16%4;v=z//4%4;m=z%4
    return {'all':np.ones(CUBE,bool),'opening30':t==0,'morning30_120':t==1,'midday120_300':t==2,'late300plus':t==3,
      'liquidity_top30':l==2,'liquidity_bottom30':l==0,'volume_top30':v==2,'volume_bottom30':v==0,
      'market_middle40':m==1,'market_lower30':m==0,'market_upper30':m==2,
      'liquid_normal_market':(l==2)&(m==1),'liquid_high_volume':(l==2)&(v==2),'normal_market_high_volume':(m==1)&(v==2)}

def bucket(x):
    return torch.where(torch.isfinite(x),torch.where(x<.3,0,torch.where(x<.7,1,2)),3)

def main():
    D.mkdir(exist_ok=True);(D/'monthly').mkdir(exist_ok=True)
    marker=json.loads((ROOT/'EVIDENCE_COMPLETE.json').read_text());assert marker['status']=='complete' and not marker['replication_accessed'] and not marker['final_holdout_accessed']
    x=pd.read_parquet(OUT/'global_screen.parquet')
    surfaces=x[(x.resolution==5)&x.tail_fraction.isna()].drop_duplicates('surface_id').sort_values('surface_id').reset_index(drop=True)
    assert len(surfaces)==422
    surfaces[['surface_id','feature_a','feature_b']].to_csv(D/'SURFACE_LEDGER.csv',index=False)
    features=sorted(set(surfaces.feature_a)|set(surfaces.feature_b.dropna())|{'volume_tod_tail_1m','market_tod_tail_1m'})
    lookup={v:i for i,v in enumerate(features)};ai=[lookup[v] for v in surfaces.feature_a];bi=[lookup[v] if pd.notna(v) else -1 for v in surfaces.feature_b]
    masks=conditions();names=list(masks)
    (D/'CENSUS_CONTRACT.json').write_text(json.dumps({'surfaces':422,'single_features':117,'pairs':305,'resolution':5,'conditions':names,'condition_categories':'time 4; liquidity/volume/market ranks <.3, [.3,.7), >=.7, missing','targets':TARGETS,'discovery_only':True,'purpose':'all-family broad conditional coverage; screening only, no executed P&L','joint_cube':'used solely to derive predeclared marginals and three two-condition gates; no unrestricted joint-cell optimization'},indent=2))
    cal=schedule('2025-05-01','2026-04-30');minutes={str(r.session_date)[:10]:int((r.market_close-r.market_open).total_seconds()/60) for r in cal.itertuples()}
    device='cuda:0';shape=(422,CELLS,CUBE,len(TARGETS));sums=torch.zeros(shape,device=device,dtype=torch.float64);counts=torch.zeros_like(sums)
    groups=[];started=time.monotonic();month=None;completed=0
    def flush(label):
        records=[]
        for name,mask in masks.items():
            ix=torch.tensor(np.flatnonzero(mask),device=device)
            ss=sums.index_select(2,ix).sum(2).cpu().numpy();nn=counts.index_select(2,ix).sum(2).cpu().numpy()
            si,cell,ti=np.nonzero(nn>0)
            records.append(pd.DataFrame({'surface_index':si.astype('int16'),'cell':cell.astype('int8'),'target_index':ti.astype('int8'),'condition':name,'observations':nn[si,cell,ti].astype('int64'),'return_sum':ss[si,cell,ti]}))
        f=pd.concat(records,ignore_index=True);f['month']=label;f.to_parquet(D/'monthly'/f'{label}.parquet',index=False)
        sums.zero_();counts.zero_();print('MONTH_COMMITTED',label,len(f),flush=True)
    days=sorted((ROOT/'observations').glob('*.parquet'))
    import sys
    if '--benchmark' in sys.argv:days=days[:1]
    for path in days:
        current=path.stem[:7]
        if month is not None and current!=month:flush(month)
        month=current
        f=pd.read_parquet(path,columns=['security_id','minute']+['q_'+v for v in features]+TARGETS)
        prior=pd.read_parquet(ROOT/'feature_values'/path.name,columns=['security_id','minute','liquidity_rank_20d'])
        assert np.array_equal(f.security_id.to_numpy(),prior.security_id.to_numpy()) and np.array_equal(f.minute.to_numpy(),prior.minute.to_numpy())
        q=torch.tensor(f[['q_'+v for v in features]].to_numpy(),device=device,dtype=torch.float64)
        mins=torch.tensor(f.minute.to_numpy(),device=device)
        timebin=torch.where(mins<30,0,torch.where(mins<120,1,torch.where(mins<300,2,3)))
        liq=bucket(torch.tensor(prior.liquidity_rank_20d.to_numpy(),device=device));vol=bucket(q[:,lookup['volume_tod_tail_1m']]);market=bucket(q[:,lookup['market_tod_tail_1m']])
        cube=timebin*64+liq*16+vol*4+market
        y=torch.tensor(f[TARGETS].to_numpy(),device=device,dtype=torch.float64)
        valid=torch.isfinite(y)&(mins[:,None]+torch.tensor(H*3,device=device)[None,:]+1<minutes[path.stem])
        y=torch.where(valid,y,0);weight=valid.to(torch.float64)
        bins=torch.floor(q*5).clamp(0,4).to(torch.int64);known=torch.isfinite(q)
        for start in range(0,len(surfaces),BATCH):
            end=min(start+BATCH,len(surfaces));a=torch.tensor(ai[start:end],device=device);b=torch.tensor(bi[start:end],device=device)
            ca=bins[:,a].T;okay=known[:,a].T;dual=b>=0;cb=bins[:,b.clamp(min=0)].T
            cells=torch.where(dual[:,None],ca*5+cb,ca);okay=okay&torch.where(dual[:,None],known[:,b.clamp(min=0)].T,True)
            ids=torch.arange(end-start,device=device)[:,None]*CELLS*CUBE+cells*CUBE+cube[None,:]
            ids=torch.where(okay,ids,0).flatten()
            vv=(y[None,:,:]*okay[:,:,None]).reshape(-1,len(TARGETS));ww=(weight[None,:,:]*okay[:,:,None]).reshape(-1,len(TARGETS))
            sums[start:end].view(-1,len(TARGETS)).index_add_(0,ids,vv)
            counts[start:end].view(-1,len(TARGETS)).index_add_(0,ids,ww)
        completed+=1
        if completed%10==0 or '--benchmark' in sys.argv:
            torch.cuda.synchronize();print('SESSIONS',completed,len(days),'SECONDS',round(time.monotonic()-started,2),flush=True)
            (D/'PROGRESS.json').write_text(json.dumps({'sessions':completed,'expected':len(days),'status':'active','committed_months':len(list((D/'monthly').glob('*.parquet'))),'elapsed_seconds':time.monotonic()-started},indent=2))
    if '--benchmark' in sys.argv:
        print('BENCHMARK_ONLY no monthly evidence committed',flush=True);return
    flush(month)
    m=pd.concat([pd.read_parquet(p) for p in sorted((D/'monthly').glob('*.parquet'))],ignore_index=True)
    keys=['surface_index','cell','condition','target_index'];g=m.groupby(keys).agg(observations=('observations','sum'),return_sum=('return_sum','sum')).reset_index();g['mean_bps']=g.return_sum/g.observations*10000
    side=g.set_index(keys).mean_bps.ge(0).map({True:1,False:-1});m=m.merge(side.rename('side'),on=keys);m['signed_mean_bps']=m.return_sum/m.observations*10000*m.side
    temporal=m.groupby(keys).agg(months=('month','size'),positive_months=('signed_mean_bps',lambda z:int((z>0).sum())),worst_month_bps=('signed_mean_bps','min')).reset_index()
    g=g.merge(temporal,on=keys).merge(surfaces[['surface_id','feature_a','feature_b']].reset_index(names='surface_index'),on='surface_index');g['target']=g.target_index.map(dict(enumerate(TARGETS)))
    g.to_parquet(D/'ALL_CONDITIONAL_CELLS.parquet',index=False)
    raw=g[g.target_index<6].copy();raw['horizon']=raw.target_index.map(dict(enumerate(H)));raw['side']=np.where(raw.mean_bps>=0,1,-1);raw['edge_bps']=abs(raw.mean_bps)
    for basis,offset in [('beta_resid',6),('factor_resid',12)]:
        b=g[(g.target_index>=offset)&(g.target_index<offset+6)][['surface_index','cell','condition','target_index','mean_bps']].copy();b['target_index']-=offset
        raw=raw.merge(b.rename(columns={'mean_bps':basis+'_bps'}),on=keys,how='left')
    raw['minimum_basis_bps']=np.minimum(raw.edge_bps,np.minimum(raw.side*raw.beta_resid_bps,raw.side*raw.factor_resid_bps));raw['weighted_edge']=raw.edge_bps*raw.observations/45404726
    raw.to_parquet(D/'RAW_CONDITIONAL_SCREEN.parquet',index=False)
    # Both payoff and frequency nominations; don't discard a weak pooled family.
    eligible=raw[(raw.observations>=2000)&(raw.positive_months>=9)&(raw.months==12)]
    picks=pd.concat([eligible.nlargest(120,'minimum_basis_bps'),eligible.nlargest(120,'weighted_edge')]).drop_duplicates(keys)
    picks.to_csv(D/'NOMINEES.csv',index=False)
    ledger=surfaces[['surface_id','feature_a','feature_b']].copy();ledger['status']='all broad conditions and six fixed horizons screened; execution follow-up selective';ledger.to_csv(D/'SURFACE_LEDGER.csv',index=False)
    (D/'CENSUS_COMPLETE.json').write_text(json.dumps({'status':'complete','sessions':completed,'surfaces':422,'conditions':len(names),'raw_conditional_cells':len(raw),'all_basis_cells':len(g),'nominees':len(picks),'execution_replay_exhaustive':False,'sealed_access':False},indent=2))
    print('CENSUS_COMPLETE',len(raw),'raw conditional cells',len(picks),'nominees',flush=True)
    print(picks.sort_values('minimum_basis_bps',ascending=False)[['surface_id','condition','cell','horizon','observations','edge_bps','minimum_basis_bps','positive_months']].head(15).to_string(index=False),flush=True)

if __name__=='__main__':main()
