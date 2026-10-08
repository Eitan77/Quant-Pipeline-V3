"""Original r10 VWAP cell: causal rankings, top-N and predeclared exit families."""
import json
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
import torch
from new_intraday_research import ROOT,OUT
from quant_pipeline.alpha_discovery.data.calendar import schedule

D=OUT/'vwap_deep';D.mkdir(exist_ok=True)
HORIZONS=[1,2,3,5,10,15,30]
RANKS=['signal_depth','residual_shock','shock_rejection','peer_confirmation','liquidity','stable_identity']
POLICIES=[f'timed_{h}' for h in HORIZONS]+['tp10_hard10','tp20_hard10','tp40_hard10','trail10_hard10','trail20_hard10','trail40_hard10','positive1_trail20_hard10']

def hydrate():
    if (D/'signal_features.parquet').exists():return pd.read_parquet(D/'signal_features.parquet')
    f=pd.read_parquet(OUT/'condition_signal_pools.parquet');f=f[f.candidate=='vwap_cross_bottom10_10m'].copy().reset_index(drop=True)
    f['signal_id']=range(len(f));points=f[['signal_id','security_id','session_date','minute']]
    c=duckdb.connect();c.execute("SET memory_limit='4GB'");c.execute('SET threads=3');c.register('points',points)
    c.read_parquet([str(p) for p in (ROOT/'feature_values').glob('*.parquet')]).create_view('v')
    v=c.execute('''SELECT p.signal_id,v.dist_session_vwap,v.vwap_cross_age_signed,v.resid_prevol_norm_1m,
       v.lower_rejection_pressure_1m FROM v JOIN points p USING(security_id,session_date,minute)''').fetchdf()
    assert len(v)==len(f) and not v.signal_id.duplicated().any()
    f=f.merge(v,on='signal_id',validate='one_to_one')
    cal=schedule('2025-05-01','2026-04-30');bounds={str(x.session_date)[:10]:(x.market_open,x.market_close) for x in cal.itertuples()}
    f['decision_ts']=[bounds[d][0]+pd.Timedelta(minutes=int(m)+1) for d,m in zip(f.session_date,f.minute)]
    f['session_close']=[bounds[d][1] for d in f.session_date];f['signal_depth']=-f.dist_session_vwap
    f['residual_shock']=-f.resid_prevol_norm_1m
    # Cross-sectional rejection rank must use contemporaneous signals, not future days.
    f['shock_rejection']=-f.q_resid_cs_rank_1m+f.groupby(['session_date','minute']).lower_rejection_pressure_1m.rank(pct=True)
    f['peer_confirmation']=f.q_peer_gap_1m;f['liquidity']=f.liquidity_rank;f['stable_identity']=0
    f.to_parquet(D/'signal_features.parquet',index=False);return f

def paths(f):
    file=D/'paths.parquet'
    if not file.exists():
        c=duckdb.connect();c.execute("SET memory_limit='5GB'");c.execute('SET threads=3');c.register('signals',f[['signal_id','symbol','decision_ts','session_close']])
        dates=sorted(f.session_date.unique());raw=Path('D:/AlgoResearch/data/raw/alpaca/market/stocks/bars_1m/feed=sip')
        files=[str(p) for d in dates for p in (raw/f'year={d[:4]}'/f'month={d[5:7]}'/f'date={d}').glob('*.parquet')]
        c.read_parquet(files,union_by_name=True,hive_partitioning=True).create_view('raw')
        print('PATH_JOIN',len(f),'signals',len(files),'discovery files',flush=True)
        p=c.execute('''WITH points AS (SELECT *,k.step,decision_ts+(k.step-1)*INTERVAL 1 MINUTE stamp
          FROM signals,range(0,31) k(step) WHERE decision_ts+k.step*INTERVAL 1 MINUTE<=session_close)
          SELECT p.signal_id,p.step AS "offset",b.open,b.high,b.low,b.close FROM raw b JOIN points p
          ON b.symbol=p.symbol AND TRY_CAST(b.timestamp AS TIMESTAMPTZ)=p.stamp
          WHERE lower(b.feed)='sip' AND lower(b.adjustment)='raw' AND lower(b.timeframe) IN ('1min','1m')
          QUALIFY row_number() OVER(PARTITION BY p.signal_id,p.step ORDER BY
          COALESCE(TRY_CAST(b.ingested_at AS TIMESTAMP),TIMESTAMP '1900-01-01') DESC,COALESCE(b.source_ingestion_id,'') DESC)=1''').fetchdf()
        p.to_parquet(file,index=False);c.close()
    else:p=pd.read_parquet(file)
    cube=np.full((len(f),31,4),np.nan)
    cube[p.signal_id.to_numpy(int),p.offset.to_numpy(int)]=p[['open','high','low','close']].to_numpy()
    valid=np.isfinite(cube[:,0,3])&np.isfinite(cube[:,10,3])
    np.testing.assert_allclose(cube[valid,10,3]/cube[valid,0,3]-1,f.loc[valid,'raw_return'],atol=1e-10,rtol=1e-8)
    return cube

def allocate_indices(f,score,mask,hold,slots):
    ix=np.flatnonzero(mask);w=f.iloc[ix][['session_date','minute','security_id']].copy();w['score']=score[ix];w['ix']=ix
    w=w.sort_values(['session_date','minute','score','security_id'],ascending=[True,True,False,True],kind='stable')
    keep=[];day=None
    for row in w.itertuples():
        if row.session_date!=day:free=np.full(slots,-1);active={};day=row.session_date
        m=row.minute
        if active.get(row.security_id,-1)>m:continue
        slot=int(free.argmin())
        if free[slot]>m:continue
        end=m+int(hold[row.ix])+1;free[slot]=end;active[row.security_id]=end;keep.append(row.ix)
    return np.array(keep,int)

def main():
    f=hydrate();cube=paths(f);device='cuda:0';t=torch.tensor(cube,device=device,dtype=torch.float64)
    entry=t[:,0,3];close=t[:,:,3]/entry[:,None]-1;high=t[:,:,1]/entry[:,None]-1;low=t[:,:,2]/entry[:,None]-1
    plans={};n=len(f);offset=torch.arange(1,11,device=device)[None,:]
    contiguous=torch.isfinite(t[:,1:,3]).to(torch.int32).cumprod(dim=1).bool()
    for h in HORIZONS:plans[f'timed_{h}']=(np.full(n,h),close[:,h].cpu().numpy(),np.isfinite(cube[:,h,3])&np.isfinite(cube[:,0,3]))
    for bps in [10,20,40]:
        for kind in ['tp','trail']:
            if kind=='tp':touch=high[:,1:11]>=bps/10000
            else:
                peak=torch.maximum(torch.ones_like(entry[:,None]),(1+high[:,1:11]).cummax(dim=1).values)
                # Stop based only on earlier completed highs; no high-before-low assumption.
                prior=torch.cat([torch.ones_like(entry[:,None]),peak[:,:-1]],dim=1)
                touch=(1+low[:,1:11])<=prior*(1-bps/10000)
            hit=torch.where(touch&contiguous[:,:10],offset,11).min(dim=1).values
            hold=hit.clamp(max=10)
            # TP is hypothetical limit; trailing exit is completed trigger-minute close.
            r=torch.where(hit<=10,torch.full_like(entry,bps/10000),close[:,10]) if kind=='tp' else close.gather(1,hold[:,None]).squeeze(1)
            good=torch.isfinite(entry)&contiguous.gather(1,(hold-1)[:,None]).squeeze(1)
            plans[f'{kind}{bps}_hard10']=(hold.cpu().numpy(),r.cpu().numpy(),good.cpu().numpy())
    # The first-minute gate is known only after that minute closes. Trailing
    # monitoring starts in minute two, using only already completed highs.
    prior_peak=(1+high[:,1:10]).cummax(dim=1).values.clamp(min=1)
    gate_touch=(1+low[:,2:11])<=prior_peak*(1-.002)
    gated_hit=torch.where(gate_touch&contiguous[:,1:10],torch.arange(2,11,device=device)[None,:],11).min(dim=1).values
    gated_hold=gated_hit.clamp(max=10);positive=close[:,1]>0
    hold=torch.where(positive,gated_hold,1)
    r=close.gather(1,hold[:,None]).squeeze(1)
    good=torch.isfinite(entry)&contiguous.gather(1,(hold-1)[:,None]).squeeze(1)
    plans['positive1_trail20_hard10']=(hold.cpu().numpy(),r.cpu().numpy(),good.cpu().numpy())
    subsets={'all':np.ones(n,bool),'opening30':f.minute.to_numpy()<30,'morning':f.minute.between(30,119).to_numpy(),'midday':f.minute.between(120,299).to_numpy(),'late':f.minute.to_numpy()>=300}
    for name,col in [('liquidity',f.liquidity_rank),('volume',f.q_volume_tod_tail_1m),('trade_count',f.q_trade_count_tod_tail_1m),('peer_gap',f.q_peer_gap_1m),('path_eff',f.q_path_eff_3m)]:
        subsets[name+'_top10']=(col>=.9).to_numpy();subsets[name+'_bottom10']=(col<=.1).to_numpy()
    subsets['liquidity_top50']=(f.liquidity_rank>=.5).to_numpy();subsets['liquidity_top25']=(f.liquidity_rank>=.75).to_numpy()
    specialists=f.groupby('security_id').raw_return.agg(['count','mean']);ids=specialists[(specialists['count']>=30)&(specialists['mean']>=.0006)].index.tolist()
    subsets['discovery_specialists']=f.security_id.isin(ids).to_numpy()
    (D/'PREDECLARED_SEARCH.json').write_text(json.dumps({'signal':'dual_253_r10 cell5, original VWAP low-decile x cross-age rank50-60','rankings':RANKS,'slots':[1,3,5,10],'exit_policies':POLICIES,'subsets':list(subsets),'specialist_ids':ids,'selection_period':'full discovery; all selections in-sample','delays_ms':[25,100,250],'bps_per_side':[-1,0,1,2,3,4,5],'bar_path_fills':'hypothetical; require subsequent quote validation','trailing_policy':'prior completed highs only; execute trigger minute close reference'},indent=2))
    rows=[];schedule={};levels=torch.tensor([-1,0,1,2,3,4,5],device=device,dtype=torch.float64)/10000
    for policy,(hold,r,good) in plans.items():
        end=f.decision_ts+pd.to_timedelta(hold,unit='m');valid=good&(end<f.session_close).to_numpy()
        grid=((1+torch.tensor(r,device=device)[:,None])*(1-levels)/(1+levels)-1).cpu().numpy()
        for subset,mask in subsets.items():
            for rank in RANKS:
                score=f[rank].to_numpy()
                for slots in [1,3,5,10]:
                    ix=allocate_indices(f,score,mask&valid,hold,slots)
                    if len(ix)<100:continue
                    key=f'{policy}__{subset}__{rank}__n{slots}';schedule[key]=(ix,hold[ix],r[ix])
                    for k,bps in enumerate([-1,0,1,2,3,4,5]):
                        ret=grid[ix,k];daily=pd.Series(ret/slots,index=f.session_date.iloc[ix]).groupby(level=0).sum();months=daily.groupby(daily.index.str[:7]).sum();cum=daily.cumsum().to_numpy();dd=cum-np.maximum.accumulate(np.r_[0,cum])[1:]
                        rows.append({'key':key,'exit_policy':policy,'subset':subset,'ranking':rank,'slots':slots,'bps_per_side':bps,'trades':len(ix),'securities':f.security_id.iloc[ix].nunique(),'active_sessions':len(daily),'mean_bps':ret.mean()*10000,'account_additive':ret.sum()/slots,'positive_months':int((months>0).sum()),'worst_month':months.min(),'drawdown':dd.min(),'trades_per_session':len(ix)/251})
        print('EXIT_COMPLETE',policy,flush=True)
    result=pd.DataFrame(rows);result.to_parquet(D/'search_grid.parquet',index=False);result.to_csv(D/'search_grid.csv',index=False)
    # Diverse survivors; retain the unchanged original at top-1/top-3 as controls.
    qualified=result[(result.bps_per_side==2)&(result.positive_months>=9)&(result.trades>=250)]
    nominations=qualified.sort_values('account_additive',ascending=False).drop_duplicates(['exit_policy','ranking']).head(12)
    controls=result[(result.exit_policy=='timed_10')&(result.subset=='all')&(result.ranking.isin(['signal_depth','shock_rejection','liquidity']))&(result.slots.isin([1,3]))&(result.bps_per_side==2)]
    nominations=pd.concat([nominations,controls]).drop_duplicates('key');nominations.to_csv(D/'nominations.csv',index=False)
    ledger=[]
    for row in nominations.itertuples():
        ix,hold,r=schedule[row.key];z=f.iloc[ix].copy();z['key']=row.key;z['exit_policy']=row.exit_policy;z['subset']=row.subset;z['ranking']=row.ranking;z['slots']=row.slots;z['horizon']=hold;z['exit_reference_return']=r;ledger.append(z)
    pd.concat(ledger,ignore_index=True).to_parquet(D/'nominated_ledgers.parquet',index=False)
    print(nominations.to_string(index=False),flush=True)

if __name__=='__main__':main()
