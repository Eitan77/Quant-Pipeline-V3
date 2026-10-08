"""Bounded raw-findings investigation, full discovery year, no strategy search."""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path('D:/AlgoResearch/Quant-Pipeline-V3/runs/ohlcv_intraday_states_cached_20261006')
BASE=ROOT/'research/full_year_20261007'
OUT=BASE/'fresh_findings'
FEATURES=['typical_volume_balance_15m','high_activity_low_progress_15m','frozen_retest_distance_60m']

def main():
    OUT.mkdir(exist_ok=True)
    marker=json.loads((ROOT/'EVIDENCE_COMPLETE.json').read_text())
    assert marker['status']=='complete' and not marker['replication_accessed'] and not marker['final_holdout_accessed']
    x=pd.read_parquet(BASE/'all_cells.parquet')
    ordinary=x[(x.resolution==5)&x.tail_fraction.isna()]
    singles=ordinary[ordinary.feature_b.isna()]
    singles.to_parquet(OUT/'single_feature_shapes.parquet',index=False)
    # Inspect whole surfaces and fixed coarse bins, not isolated maximum cells.
    chosen=ordinary[ordinary.feature_a.isin(FEATURES)&ordinary.feature_b.isna()]
    balance=ordinary[(ordinary.feature_a=='typical_volume_balance_15m')&ordinary.feature_b.isin(['relative_activity_5m','roll_bounce_proxy_15m','typical_profile_node_distance_15m'])]
    pd.concat([chosen,balance]).to_parquet(OUT/'investigated_shapes.parquet',index=False)
    subgroup=[]
    for path in chosen.filename.unique():
        d=pd.read_parquet(path)
        subgroup.append(d[d.grouping.isin(['month','security'])])
    sub=pd.concat(subgroup,ignore_index=True)
    sub.to_parquet(OUT/'original_subgroups.parquet',index=False)
    summaries=[]
    for (feature,target,cell),g in sub.groupby(['feature_a','target','cell']):
        if cell not in [0,3,4]:continue
        side=-1 if feature=='high_activity_low_progress_15m' or (feature=='typical_volume_balance_15m' and cell==4) else 1
        sec=g[g.grouping=='security']; month=g[g.grouping=='month']
        contribution=sec.mean_bps*sec.observations*side
        order=np.argsort(-contribution.to_numpy()); keep=np.ones(len(sec),bool);keep[order[:5]]=False
        summaries.append(dict(feature=feature,target=target,cell=int(cell),side=side,
            positive_months=int((month.mean_bps*side>0).sum()),months=len(month),
            positive_security_fraction=float((sec.mean_bps*side>0).mean()),
            signed_bps_without_best5_securities=float((contribution.to_numpy()[keep]).sum()/sec.observations.to_numpy()[keep].sum())))
    pd.DataFrame(summaries).to_csv(OUT/'breadth.csv',index=False)
    axes=json.loads((BASE/'bar_arrays/axes.json').read_text()); days=axes['days']; sidmap={s:i for i,s in enumerate(axes['security_ids'])}
    assert days[0]=='2025-05-01' and days[-1]=='2026-04-30'
    op=np.load(BASE/'bar_arrays/execution_open.npy',mmap_mode='r')
    cl=np.load(BASE/'bar_arrays/execution_close.npy',mmap_mode='r')
    records=[]
    for di,day in enumerate(days):
        f=pd.read_parquet(ROOT/'observations'/f'{day}.parquet',columns=['security_id','minute']+['q_'+v for v in FEATURES])
        m=f.minute.to_numpy(); s=f.security_id.map(sidmap).to_numpy(); key=s*390+m
        lookup=np.full(len(sidmap)*390,-1,dtype=np.int64);lookup[key]=np.arange(len(f))
        prev=lookup[np.maximum(key-1,0)]
        for name,feature,lo,hi,side in [('balance_low',FEATURES[0],0,.2,1),('balance_high',FEATURES[0],.8,1,-1),('absorption_rare_low',FEATURES[1],0,.2,-1),('retest_broad_middle_high',FEATURES[2],.6,.8,1)]:
            q=f['q_'+feature].to_numpy(); match=np.isfinite(q)&(q>=lo)&(q<hi)
            known=(m>0)&(prev>=0)&np.isfinite(q[np.maximum(prev,0)])
            fresh=known&~match[np.maximum(prev,0)]
            # Same rows for all horizons and both anchors. No future-return filtering.
            ix=np.flatnonzero(match&fresh&(m+15<390))
            mm=m[ix];ss=s[ix];c=cl[di,mm,ss];o=op[di,mm+1,ss]
            for h in [1,5,15]:
                end=cl[di,mm+h,ss]
                r=side*(end/c-1)*1e4; delayed=side*(end/o-1)*1e4
                records.append(pd.DataFrame(dict(day=day,name=name,security_id=f.security_id.iloc[ix].to_numpy(),minute=mm,horizon=h,signal_close_bps=r,next_open_bps=delayed,close_to_next_open_bps=side*(o/c-1)*1e4)))
        if (di+1)%50==0:print('SESSIONS',di+1,flush=True)
    events=pd.concat(records,ignore_index=True)
    events.to_parquet(OUT/'episode_response.parquet',index=False)
    out=[]
    for (name,h),g in events.groupby(['name','horizon']):
        complete=np.isfinite(g[['signal_close_bps','next_open_bps','close_to_next_open_bps']]).all(axis=1)
        z=g[complete];monthly=z.groupby(z.day.str[:7]).next_open_bps.mean();securities=z.groupby('security_id').next_open_bps.agg(['sum','count'])
        remain=securities.drop(securities['sum'].nlargest(5).index)
        out.append(dict(name=name,horizon=h,episodes=len(g),covered=len(z),sessions=z.day.nunique(),securities=z.security_id.nunique(),
            signal_close_bps=z.signal_close_bps.mean(),next_open_bps=z.next_open_bps.mean(),close_to_next_open_bps=z.close_to_next_open_bps.mean(),
            next_open_positive_months=int((monthly>0).sum()),next_open_without_best5_securities_bps=remain['sum'].sum()/remain['count'].sum()))
    summary=pd.DataFrame(out);summary.to_csv(OUT/'episode_response_summary.csv',index=False)
    events.groupby(['name','horizon',events.day.str[:7]]).agg(episodes=('minute','size'),signal_close_bps=('signal_close_bps','mean'),next_open_bps=('next_open_bps','mean')).to_csv(OUT/'monthly_episode_response.csv')
    print(summary.round(4).to_string(index=False),flush=True)
    for feature in ['relative_activity_5m','roll_bounce_proxy_15m','typical_profile_node_distance_15m']:
        z=balance[(balance.feature_b==feature)&(balance.target=='fwd_benchmark_excess_1m')]
        print('\nBALANCE x',feature,'1m excess bps\n',z.pivot(index='state_a',columns='state_b',values='mean_bps').round(3).to_string(),flush=True)
    (OUT/'SCOPE.json').write_text(json.dumps(dict(run=ROOT.name,discovery=[days[0],days[-1]],internal_holdouts=False,sealed_access=False,
        purpose='Raw surface shape, breadth, and same-cohort first episode response; no parameter optimization',
        caveat='Next bar open is a price diagnostic, not a guaranteed executable fill. No PnL claim.'),indent=2))

def profile_disagreement():
    axes=json.loads((BASE/'bar_arrays/axes.json').read_text()); sidmap={s:i for i,s in enumerate(axes['security_ids'])}
    op=np.load(BASE/'bar_arrays/execution_open.npy',mmap_mode='r');cl=np.load(BASE/'bar_arrays/execution_close.npy',mmap_mode='r')
    rows=[]
    for di,day in enumerate(axes['days']):
        assert '2025-05-01'<=day<='2026-04-30'
        f=pd.read_parquet(ROOT/'observations'/f'{day}.parquet',columns=['security_id','minute','q_typical_volume_balance_15m','q_typical_profile_node_distance_15m'])
        m=f.minute.to_numpy();s=f.security_id.map(sidmap).to_numpy();a=f.q_typical_volume_balance_15m.to_numpy();b=f.q_typical_profile_node_distance_15m.to_numpy()
        lookup=np.full(len(sidmap)*390,-1,dtype=np.int64);key=s*390+m;lookup[key]=np.arange(len(f));prev=lookup[np.maximum(key-1,0)]
        for name,side,match in [('profile_disagreement_long',1,(a<.2)&(b>=.8)),('profile_disagreement_short',-1,(a>=.8)&(b<.2))]:
            known=(m>0)&(prev>=0)&np.isfinite(a[np.maximum(prev,0)])&np.isfinite(b[np.maximum(prev,0)])
            ix=np.flatnonzero(match&known&~match[np.maximum(prev,0)]&(m+15<390));mm=m[ix];ss=s[ix]
            for h in [1,5,15]:
                rows.append(pd.DataFrame(dict(name=name,side=side,day=day,security_id=f.security_id.iloc[ix].to_numpy(),minute=mm,horizon=h,
                    signal_close_bps=side*(cl[di,mm+h,ss]/cl[di,mm,ss]-1)*1e4,
                    next_open_bps=side*(cl[di,mm+h,ss]/op[di,mm+1,ss]-1)*1e4)))
    events=pd.concat(rows,ignore_index=True);events.to_parquet(OUT/'profile_disagreement_episodes.parquet',index=False)
    result=[]
    for (name,h),g in events.groupby(['name','horizon']):
        z=g[np.isfinite(g.signal_close_bps)&np.isfinite(g.next_open_bps)]
        sec=z.groupby('security_id').next_open_bps.agg(['sum','count']);remain=sec.drop(sec['sum'].nlargest(5).index)
        result.append(dict(name=name,horizon=h,episodes=len(g),covered=len(z),sessions=z.day.nunique(),securities=z.security_id.nunique(),signal_close_bps=z.signal_close_bps.mean(),next_open_bps=z.next_open_bps.mean(),positive_months=int((z.groupby(z.day.str[:7]).next_open_bps.mean()>0).sum()),without_best5_securities_bps=remain['sum'].sum()/remain['count'].sum()))
    summary=pd.DataFrame(result);summary.to_csv(OUT/'profile_disagreement_summary.csv',index=False);print(summary.round(4).to_string(index=False))
    events.groupby(['name','horizon',events.day.str[:7]]).agg(episodes=('minute','size'),next_open_bps=('next_open_bps','mean')).to_csv(OUT/'profile_disagreement_monthly.csv')

if __name__=='__main__':
    profile_disagreement() if '--profile-disagreement' in sys.argv else main()
