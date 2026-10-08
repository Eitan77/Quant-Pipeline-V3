"""Causal capital recycling across every frozen quote-path signal."""
import json
import numpy as np
import pandas as pd
from ohlcv_discovery_research import OUT

def main():
    dest=OUT/'retest_all_signal_quotes'
    f=pd.read_parquet(dest/'frozen_attempts.parquet')
    q=pd.read_parquet(dest/'quote_detail.parquet')
    assert len(f)==472 and f.trade_id.is_unique
    rows=[];ledgers=[];monthly=[]
    for latency in [100,250]:
        arrival=[]
        for z in f.itertuples():
            book=pd.read_parquet(dest/'quotes'/f"{z.symbol}_{z.entry_ts.strftime('%Y%m%dT%H%M%S')}.parquet")
            clock=z.entry_ts.value+latency*1_000_000
            b=book[book.ns<=clock].tail(1)
            known=bool(len(b) and clock-int(b.ns.iloc[0])<=30e9 and b.bid.iloc[0]>0 and b.ask.iloc[0]>=b.bid.iloc[0] and b.bs.iloc[0]>0 and b.az.iloc[0]>0)
            arrival.append((known,float((b.ask.iloc[0]/b.bid.iloc[0]-1)*1e4) if known else np.nan))
        work=f.copy();work['arrival_known']=[a[0] for a in arrival];work['causal_spread']=[a[1] for a in arrival]
        work['activation_ns']=work.entry_ts.astype('int64')+latency*1_000_000
        for offset in [-1,0,1,2,3,4,5]:
            detail=q[(q.latency_ms==latency)&(q.offset_bps==offset)].drop(columns=['key','rule','session_date','symbol','side','trade_return','filled'])
            detail=detail.rename(columns={'covered':'quote_covered'})
            outcomes=q[(q.latency_ms==latency)&(q.offset_bps==offset)].set_index('trade_id')
            for rank in ['liquidity','extremity','spread']:
                order=work.sort_values(['activation_ns','causal_spread' if rank=='spread' else rank,'security_id'],ascending=[True,rank=='spread',True])
                for slots in [1,5]:
                    busy=np.zeros(slots,dtype=np.int64);held=[None]*slots;accepted=[];skipped_entry=0;blocked=0
                    for z in order.itertuples():
                        if not z.arrival_known:skipped_entry+=1;continue
                        available=np.flatnonzero(busy<=z.activation_ns)
                        if not len(available) or any(held[k]==z.security_id and busy[k]>z.activation_ns for k in range(slots)):
                            blocked+=1;continue
                        slot=int(available[0]);o=outcomes.loc[z.trade_id]
                        # A miss reserves pending capital through cancellation acknowledgement.
                        release=int(o.exit_fill_ns) if o.filled else z.entry_ts.value+60_100_000_000
                        assert release>z.activation_ns
                        busy[slot]=release;held[slot]=z.security_id
                        accepted.append(dict(trade_id=z.trade_id,slot=slot,release_ns=release,activation_ns=z.activation_ns,entry_ts=z.entry_ts,session_open=z.session_open,sid_code=z.sid_code,security_id=z.security_id,causal_spread=z.causal_spread,**o.to_dict()))
                    t=pd.DataFrame(accepted);key=f'{rank}__n{slots}__b{offset}__lat{latency}'
                    t['portfolio_key']=key;ledgers.append(t)
                    incomplete=int((~t.covered).sum());fills=t[t.filled].sort_values('exit_fill_ns')
                    capital=np.ones(slots)/slots;day_equity={};profit_by_day={};profit_by_symbol={};cost_returns={}
                    for fee in [0,.5,1]:
                        cap=np.ones(slots)/slots
                        for z in fills.itertuples():
                            if z.covered:cap[z.slot]*=1+z.trade_return-2*fee/1e4
                        cost_returns[str(fee)]=float(cap.sum()-1) if not incomplete else None
                    for day in json.loads((OUT/'bar_arrays/axes.json').read_text())['days']:
                        before=capital.sum()
                        for z in fills[fills.session_date==day].itertuples():
                            if not z.covered:continue
                            pnl=capital[z.slot]*z.trade_return;capital[z.slot]+=pnl
                            profit_by_symbol[z.symbol]=profit_by_symbol.get(z.symbol,0)+pnl
                        day_equity[day]=float(capital.sum());profit_by_day[day]=float(capital.sum()-before)
                    eq=np.array(list(day_equity.values()));dd=float(np.min(eq/np.maximum.accumulate(np.r_[1.,eq])[1:]-1))
                    months=pd.Series(day_equity).groupby(lambda d:d[:7]).last();mr=months/months.shift(fill_value=1)-1
                    monthly.extend([dict(portfolio_key=key,month=m,return_value=r) for m,r in mr.items()])
                    # Re-run accounting after dropping best five trading days, no rescheduling.
                    best=set(sorted(profit_by_day,key=profit_by_day.get,reverse=True)[:5]);cap=np.ones(slots)/slots
                    for z in fills.itertuples():
                        if z.covered and z.session_date not in best:cap[z.slot]*=1+z.trade_return
                    total=float(eq[-1]-1)
                    rows.append(dict(portfolio_key=key,ranking=rank,slots=slots,offset_bps=offset,latency_ms=latency,signals=len(f),attempts=len(t),fills=len(fills),entry_quality_skips=skipped_entry,capital_or_symbol_blocks=blocked,incomplete_liabilities=incomplete,compound_return=total if not incomplete else None,daily_close_drawdown=dd if not incomplete else None,positive_months=int((mr>0).sum()),fills_per_session=len(fills)/251,symbols=fills.symbol.nunique(),return_without_best5_days=float(cap.sum()-1) if not incomplete else None,largest_symbol_profit_share=max(profit_by_symbol.values(),default=0)/total if total>0 else None,cost_sensitivity_returns=json.dumps(cost_returns),median_spread_bps=float(t.causal_spread.median())))
    result=pd.DataFrame(rows);result.to_csv(dest/'capital_grid.csv',index=False)
    pd.concat(ledgers,ignore_index=True).to_parquet(dest/'capital_ledgers.parquet',index=False)
    pd.DataFrame(monthly).to_csv(dest/'capital_monthly.csv',index=False)
    (dest/'CAPITAL_CONTRACT.json').write_text(json.dumps({'all_472_signals':True,'rankings':['prior20session_raw_dollar_liquidity','frozen_cell_extremity','known_activation_NBBO_spread'],'no_future_fill_selection':True,'unknown_arrival_book':'skip before submitting; never rank future first quote','miss_reservation':'expiry plus 100ms cancel acknowledgement','filled_reservation':'actual simulated exit fill timestamp','capital':'independent equal sleeves with realized proceeds reinvested; no same security overlap','fees':'zero base, fixed 0.5 and 1 bp per side sensitivities; borrow unmodeled','quote_attainability_only':True,'sealed_access':False},indent=2))
    print(result[result.latency_ms==100].sort_values('compound_return',ascending=False).head(12).to_string(index=False))

if __name__=='__main__':main()
