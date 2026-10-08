"""Quote-triggered trailing exits on the frozen 36-attempt VWAP cohort."""
import json
import numpy as np
import pandas as pd
import new_intraday_quotes as q
from new_intraday_research import OUT

D=OUT/'vwap_deep/quote_takeprofit'

def main():
    f=pd.read_parquet(OUT/'vwap_deep/quote_full_timed30/frozen_attempts.parquet')
    ids=pd.read_parquet(D/'detail.parquet').trade_id.unique()
    f=f[f.trade_id.isin(ids)]
    bars=pd.read_parquet(OUT/'vwap_deep/paths.parquet')
    hard_prices=bars[bars.offset==10].set_index('signal_id')['close']
    rows=[]
    for r in f.itertuples():
        hard=r.entry_ts+pd.Timedelta(minutes=10)
        entry=pd.read_parquet(OUT/'vwap_deep/quote_full_timed30/quotes'/f"{r.symbol}_{r.entry_ts.strftime('%Y%m%dT%H%M%S')}.parquet")
        arrival=r.entry_ts+pd.Timedelta(milliseconds=100)
        ep,_=q.path(entry,arrival,arrival+pd.Timedelta(seconds=60))
        for bps in q.LEVELS:
            el=r.entry_price*(1+bps/10000);hit=ep[ep.ask<=el]
            filled=len(hit)>0
            for stop in [10,20,40]:
                covered=True;forced=False;triggered=False;ret=0.;limit_exit=False
                if filled:
                    active=max(arrival.value,int(hit.ns.iloc[0]))+100_000_000
                    parts=[]
                    for minute in range(11):
                        ts=r.entry_ts+pd.Timedelta(minutes=minute)
                        p=D/'quotes'/f"{r.symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet"
                        if not p.exists():covered=False;continue
                        parts.append(pd.read_parquet(p))
                    if not covered:ret=np.nan
                    else:
                        z=pd.concat(parts).sort_values('ns').drop_duplicates('ns',keep='last')
                        zp,_=q.path(z,pd.Timestamp(active,tz='UTC'),hard)
                        peak=np.maximum.accumulate(np.maximum(zp.bid.to_numpy(),el))
                        triggers=np.flatnonzero(zp.bid.to_numpy()<=peak*(1-stop/10000))
                        triggered=len(triggers)>0
                        if triggered:
                            i=int(triggers[0]);trigger=max(active,int(zp.ns.iloc[i]))
                            xa=pd.Timestamp(trigger+100_000_000,tz='UTC')
                            xl=peak[i]*(1-stop/10000)*(1-bps/10000)
                        else:
                            xa=hard+pd.Timedelta(milliseconds=100)
                            xl=float(hard_prices.loc[r.signal_id])*(1-bps/10000)
                        xp,_=q.path(z,xa,min(xa+pd.Timedelta(seconds=60),r.session_close-pd.Timedelta(milliseconds=1)))
                        limit_exit=bool(len(xp) and (xp.bid>=xl).any())
                        forced=bool(len(xp) and not limit_exit)
                        px=xl if limit_exit else (float(xp.iloc[-1].bid) if len(xp) else np.nan)
                        covered=np.isfinite(px);ret=px/el-1
                rows.append(dict(trade_id=r.trade_id,bps_per_side=bps,trailing_bps=stop,entry_attained=filled,covered=covered,triggered=triggered,limit_exit=limit_exit,forced_exit=forced,return_value=ret))
    d=pd.DataFrame(rows);d.to_parquet(D/'trailing_detail.parquet',index=False)
    s=d.groupby(['trailing_bps','bps_per_side']).agg(attempts=('trade_id','size'),covered=('covered','sum'),entries=('entry_attained','sum'),triggers=('triggered','sum'),limit_exits=('limit_exit','sum'),forced_exits=('forced_exit','sum'),mean_return=('return_value','mean')).reset_index()
    s['mean_bps_per_attempt']=s.mean_return*10000;s.to_csv(D/'trailing_summary.csv',index=False)
    (D/'trailing_contract.json').write_text(json.dumps(dict(latency_ms=100,exit_trigger_latency_ms=100,stops_bps=[10,20,40],hard_exit_minutes=10,cohort='same frozen 36 chronological attempts as takeprofit',price_rule='running executable bid high; fixed stop-based sell limit, 60s TTL then executable bid unwind',sample_only=True),indent=2))
    print(s[s.bps_per_side.isin([0,2,5])].to_string(index=False))

if __name__=='__main__':main()
