"""Weighted original-signal microstructure diagnostics, not portfolio accounting."""
import json
import numpy as np
import pandas as pd
import torch
import new_intraday_quotes as q
from new_intraday_research import OUT

D=OUT/'vwap_deep/quote_population'

def main():
    f=pd.read_parquet(D/'frozen_attempts.parquet');rows=[];reference_rows=[]
    for r in f.itertuples():
        quotes=[]
        for leg in ['entry','exit']:
            ts=getattr(r,leg+'_ts');quotes.append(pd.read_parquet(D/'quotes'/f"{r.symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet"))
        refs=[]
        for leg,z in zip(['entry','exit'],quotes):
            ts=getattr(r,leg+'_ts');refs.append(z[(z.ns<=ts.value)&(z.bid>0)&(z.ask>=z.bid)&(z.bs>0)&(z.az>0)].tail(1))
        for ms in [25,100,250]:
            zs=[];ages=[]
            for leg,z in zip(['entry','exit'],quotes):
                arrival=getattr(r,leg+'_ts')+pd.Timedelta(milliseconds=ms)
                valid=z[(z.ns<=arrival.value)&(z.bid>0)&(z.ask>=z.bid)&(z.bs>0)&(z.az>0)].tail(1)
                zs.append(valid);ages.append((arrival.value-int(valid.ns.iloc[0]))/1e6 if len(valid) else np.nan)
            covered=all(len(z) for z in zs)
            base=dict(trade_id=r.trade_id,signal_id=r.signal_id,session_date=r.session_date,month=r.month,liq_band=str(r.liq_band),price_band=str(r.price_band),weight=r.population_weight,latency_ms=ms,covered=covered,bar_bps=r.raw_return*10000,entry_quote_age_ms=ages[0],exit_quote_age_ms=ages[1])
            if covered:
                e,x=zs;eb,ea=float(e.bid.iloc[0]),float(e.ask.iloc[0]);xb,xa=float(x.bid.iloc[0]),float(x.ask.iloc[0])
                base.update(spread_bps=(ea/eb-1)*10000,entry_ask_gap_bps=(ea/r.entry_price-1)*10000,mid_bps=((xb+xa)/(eb+ea)-1)*10000,cross_bps=(xb/ea-1)*10000)
            else:base.update(spread_bps=np.nan,entry_ask_gap_bps=np.nan,mid_bps=np.nan,cross_bps=np.nan)
            rows.append(base)
            for reference in ['quote_mid_at_decision','quote_touch_at_decision']:
                for level in q.LEVELS:
                    valid=all(len(z) for z in refs);ret=np.nan;entered=False;forced=False
                    if valid:
                        er=float((refs[0].bid.iloc[0]+refs[0].ask.iloc[0])/2) if reference=='quote_mid_at_decision' else float(refs[0].ask.iloc[0])
                        xr=float((refs[1].bid.iloc[0]+refs[1].ask.iloc[0])/2) if reference=='quote_mid_at_decision' else float(refs[1].bid.iloc[0])
                        el=er*(1+level/10000);xl=xr*(1-level/10000)
                        ep,_=q.path(quotes[0],r.entry_ts+pd.Timedelta(milliseconds=ms),r.entry_ts+pd.Timedelta(seconds=60,milliseconds=ms))
                        xp,_=q.path(quotes[1],r.exit_ts+pd.Timedelta(milliseconds=ms),min(r.exit_ts+pd.Timedelta(seconds=60,milliseconds=ms),r.session_close-pd.Timedelta(milliseconds=1)))
                        entered=bool(len(ep) and (ep.ask<=el).any());exited=bool(len(xp) and (xp.bid>=xl).any())
                        valid=bool(len(ep) and (not entered or len(xp)))
                        forced=entered and not exited and bool(len(xp))
                        px=xl if exited else (float(xp.bid.iloc[-1]) if forced else np.nan)
                        ret=(px/el-1)*10000 if entered and valid else (0. if valid else np.nan)
                    reference_rows.append(dict(trade_id=r.trade_id,session_date=r.session_date,month=r.month,liq_band=str(r.liq_band),weight=r.population_weight,latency_ms=ms,reference=reference,bps_per_side=level,covered=valid,entry_attained=entered,forced_exit=forced,return_bps=ret))
    d=pd.DataFrame(rows);d.to_parquet(D/'microstructure_detail.parquet',index=False)
    detail=pd.read_parquet(D/'quote_detail.parquet');summary=[]
    def add(g,name,col,level=None):
        good=g.covered & g[col].notna();den=g.weight.sum()
        value=(g.loc[good,col]*g.loc[good,'weight']).sum()/den if good.all() else np.nan
        months=g.loc[good].assign(contribution=g.loc[good,col]*g.loc[good,'weight']).groupby('month').contribution.sum()
        summary.append(dict(test=name,latency_ms=int(g.latency_ms.iloc[0]),bps_per_side=level,attempts=len(g),covered=int(good.sum()),weighted_mean_bps=value,positive_sample_months=int((months>0).sum()),months=len(months)))
    for ms,g in d.groupby('latency_ms'):
        for col in ['bar_bps','mid_bps','cross_bps']:add(g,'whole_population_'+col,col)
        for band,h in g.groupby('liq_band'):add(h,'liquidity_'+band,'cross_bps')
        for cap in [2,5,10,20]:
            h=g[g.spread_bps<=cap]
            if len(h):add(h,f'entry_spread_le_{cap}bp','cross_bps')
            for gap in [2,5,10]:
                h=g[(g.spread_bps<=cap)&(g.entry_ask_gap_bps<=gap)]
                if len(h)>=20:add(h,f'spread_le_{cap}_ask_gap_le_{gap}','cross_bps')
    detail['weight']=detail.population_weight;detail['return_bps']=detail['return']*10000
    for (ms,level),g in detail.groupby(['latency_ms','bps_per_side']):
        add(g,'whole_population_frozen_close_limits','return_bps',int(level))
        for band,h in g.groupby('liq_band',observed=True):add(h,'liquidity_limits_'+str(band),'return_bps',int(level))
    reference_detail=pd.DataFrame(reference_rows);reference_detail.to_parquet(D/'quote_reference_limits.parquet',index=False)
    for (reference,ms,level),g in reference_detail.groupby(['reference','latency_ms','bps_per_side']):
        add(g,reference,'return_bps',int(level))
    s=pd.DataFrame(summary);s.to_csv(D/'weighted_summary.csv',index=False)
    # Day clusters preserve overlap dependence; this is a diagnostic uncertainty
    # interval for the sampled discovery population, not independent validation.
    g=d[d.latency_ms==100];interval={}
    if g.covered.all():
        days=g.assign(numerator=g.cross_bps*g.weight).groupby('session_date').agg(numerator=('numerator','sum'),denominator=('weight','sum'))
        torch.manual_seed(20261005);a=torch.tensor(days.to_numpy(),device='cuda:0',dtype=torch.float64)
        ix=torch.randint(len(a),(2000,len(a)),device=a.device);z=a[ix].sum(dim=1);means=z[:,0]/z[:,1]
        interval=dict(day_clusters=len(a),bootstrap_replicates=2000,market_crossing_weighted_mean_bps=float((g.cross_bps*g.weight).sum()/g.weight.sum()),diagnostic_day_cluster_interval_95_bps=torch.quantile(means,torch.tensor([.025,.975],device=a.device,dtype=a.dtype)).cpu().tolist(),discovery_only=True)
    (D/'diagnostic_uncertainty.json').write_text(json.dumps(interval,indent=2))
    (D/'quote_reference_contract.json').write_text(json.dumps({'reference_policies':['standing midpoint at decision','standing executable touch at decision: entry ask, exit bid'],'reference_timestamp':'exact completed-bar decision time; no later quote sets the reference','bps_grid':q.LEVELS,'latencies_ms':[25,100,250],'ttl_seconds':60,'forced_exit':'executable bid at expiry','comparison':'separate explicitly frozen quote-reference candidates; original bar-reference grid preserved','not_a_portfolio':True},indent=2))
    print(s[(s.latency_ms==100)&((s.bps_per_side==2)|s.bps_per_side.isna())].to_string(index=False));print(json.dumps(interval))

if __name__=='__main__':main()
