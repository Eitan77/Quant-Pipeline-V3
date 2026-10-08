"""One fixed inventory cycle matched to short-lived microstructure alpha."""
import json,argparse
import numpy as np
import pandas as pd
from ohlcv_queue_research import DEST,prepare,queue_hit
from ohlcv_passive_research import book_at,arrival_gates
from ohlcv_discovery_research import OUT

def main():
    f=pd.read_parquet(DEST/'frozen_attempts.parquet');records=[]
    for z in f.itertuples():
        path=f"{z.symbol}_{z.entry_ts.strftime('%Y%m%dT%H%M%S')}.parquet"
        q=pd.read_parquet(DEST/'venue_quotes'/path);t=pd.read_parquet(DEST/'trades'/path)
        t['eligible']=t.conditions.map(lambda c:set(json.loads(c)).issubset({'@',' ','F','I'}))&~t.exchange.isin(['D','E'])&(t['size']>0)&(t.price>0)
        for latency in [100,250]:
            arrival=book_at(q,z.entry_ts.value+latency*1_000_000)
            if arrival is None:continue
            gate_values=arrival_gates(q,z.entry_ts,latency,z.side)
            entry_anchor=float(arrival.bid if z.side==1 else arrival.ask)
            for offset in [-1,0,1,2,3,4,5]:
                ep=prepare(q,t,z.entry_ts,latency,z.side==1,entry_anchor,offset,ttl_seconds=15)
                for quantity in [1,100]:
                    for model in ['risk_averse','uniform','all_front']:
                        en=queue_hit(ep,quantity,model);xn=0;covered=True;ret=0.;forced_exit=False
                        if en:
                            exit_start=pd.Timestamp(en+5_000_000_000,tz='UTC')
                            exit_book=book_at(q,exit_start.value+latency*1_000_000)
                            force_clock=exit_start.value+15_200_000_000;force=book_at(q,force_clock)
                            if exit_book is None:covered=False
                            else:
                                anchor=float(exit_book.ask if z.side==1 else exit_book.bid)
                                xp=prepare(q,t,exit_start,latency,z.side==-1,anchor,offset,ttl_seconds=15)
                                xn=queue_hit(xp,quantity,model)
                                unit=100 if z.session_date<'2025-11-03' else 1
                                force_sized=force is not None and float(force.bs if z.side==1 else force.az)*unit>=quantity
                                price=xp['limit'] if xn else float(force.bid if z.side==1 else force.ask) if force_sized else np.nan
                                covered=np.isfinite(price);ret=z.side*(price/ep['limit']-1);forced_exit=not bool(xn)
                        records.append(dict(trade_id=z.trade_id,rule=z.rule,session_date=z.session_date,latency_ms=latency,offset_bps=offset,quantity=quantity,queue_model=model,covered=covered,filled=bool(en),exit_limit_hit=bool(xn),forced_exit=forced_exit,trade_return=ret if covered else np.nan,entry_ns=en,exit_ns=xn,**gate_values))
    d=pd.DataFrame(records)
    d.to_parquet(DEST/'fast_cycle_detail.parquet',index=False);rows=[]
    for gate in ['all','favorable_flow','favorable_imbalance']:
        selected=d if gate=='all' else d[d.signed_arrival_ofi_5s>0] if gate=='favorable_flow' else d[d.signed_arrival_imbalance>0]
        for key,g in selected.groupby(['rule','latency_ms','offset_bps','quantity','queue_model']):
            a=g[g.covered];fills=a[a.filled];months=a.groupby(a.session_date.str[:7]).trade_return.sum()
            rows.append(dict(zip(['rule','latency_ms','offset_bps','quantity','queue_model'],key))|dict(gate=gate,attempts=len(g),covered=len(a),fills=len(fills),mean_bps_per_attempt=a.trade_return.mean()*1e4,mean_bps_per_fill=fills.trade_return.mean()*1e4,sample_additive_return=a.trade_return.sum(),without_best3_fills=a.trade_return.sum()-fills.trade_return.nlargest(3).sum(),positive_months=int((months>0).sum()),sample_months=len(months),forced_exits=int(fills.forced_exit.sum())))
    grid=pd.DataFrame(rows);grid.to_csv(DEST/'fast_cycle_grid.csv',index=False)
    (DEST/'FAST_CYCLE_COMPLETE.json').write_text(json.dumps({'hypothesis':'Post-fill 5-second inventory horizon follows short-lived markout instead of forcing 1-minute label plus 1-minute exit TTL','policy':'15-second entry TTL at known own-side quote; actual fill then 5 seconds holding; 15-second exit TTL; force opposite book after expiry+200ms','parameter_tuning':False,'sealed_access':False,'sample_attempts':len(f),'annual_performance':False,'queue_models':'Same venue-aware no-cancellation/uniform/all-front bounds; hidden queue and routing unproven'},indent=2))
    print(grid[grid.latency_ms==100].sort_values('mean_bps_per_attempt',ascending=False).head(12).to_string(index=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--probe-name',default='hf_passive_expansion');a=p.parse_args();assert '/' not in a.probe_name and '\\' not in a.probe_name;DEST=OUT/a.probe_name;main()
