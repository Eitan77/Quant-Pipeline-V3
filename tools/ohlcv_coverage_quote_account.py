"""Chronological five-sleeve account for the full-year fixed breakout rule."""
import json
import numpy as np
import pandas as pd
from ohlcv_coverage_research import BASE
from ohlcv_quote_research import round_limit

def main():
    dest=BASE/'coverage_breakout_full';f=pd.read_parquet(dest/'frozen_attempts.parquet');q=pd.read_parquet(dest/'quote_detail.parquet');axis=json.loads((BASE/'bar_arrays/axes.json').read_text());days=axis['days'];daymap={d:i for i,d in enumerate(days)}
    close=np.load(BASE/'bar_arrays/execution_close.npy',mmap_mode='r');low=np.load(BASE/'bar_arrays/execution_low.npy',mmap_mode='r');high=np.load(BASE/'bar_arrays/execution_high.npy',mmap_mode='r');rows=[];ledgers=[];monthly=[];diagnostics=[]
    for lat in [100,250]:
        work=f.copy();work['activation_ns']=work.entry_ts.astype('int64')+lat*1000000;known=[]
        for z in work.itertuples():
            book=pd.read_parquet(dest/'quotes'/f"{z.symbol}_{z.entry_ts.strftime('%Y%m%dT%H%M%S')}.parquet");b=book[book.ns<=z.activation_ns].tail(1)
            known.append(bool(len(b) and z.activation_ns-int(b.ns.iloc[0])<=30e9 and b.bid.iloc[0]>0 and b.ask.iloc[0]>=b.bid.iloc[0] and b.bs.iloc[0]>0 and b.az.iloc[0]>0))
        work['arrival_known']=known;work=work.sort_values(['activation_ns','liquidity','security_id'],ascending=[True,False,True])
        for offset in [-1,0,1,2,3,4,5]:
            outcomes=q[(q.latency_ms==lat)&(q.offset_bps==offset)].set_index('trade_id');busy=np.zeros(5,np.int64);held=[None]*5;accepted=[];rejected_book=0
            for z in work.itertuples():
                if not z.arrival_known:rejected_book+=1;continue
                free=np.flatnonzero(busy<=z.activation_ns)
                if not len(free) or any(held[k]==z.security_id and busy[k]>z.activation_ns for k in range(5)):continue
                slot=int(free[0]);o=outcomes.loc[z.trade_id];unknown=not bool(o.covered)
                release=int(o.exit_fill_ns) if o.filled and not unknown else z.exit_ts.value+60_200_000_000 if unknown else z.entry_ts.value+60_100_000_000
                assert release>z.activation_ns
                busy[slot]=release;held[slot]=z.security_id
                accepted.append(z._asdict()|dict(slot=slot,covered=not unknown,quote_filled=bool(o.filled),trade_return=float(o.trade_return) if not unknown else 0.,entry_fill_ns=int(o.entry_fill_ns),exit_fill_ns=int(o.exit_fill_ns),entry_limit=float(o.entry_limit),release_ns=release))
            t=pd.DataFrame(accepted);t['latency_ms']=lat;t['offset_bps']=offset;ledgers.append(t);capital=np.ones(5)/5;daily=[];curve=[];adverse=[]
            for di,day in enumerate(days):
                before=capital.sum();marks=np.repeat(capital[:,None],391,axis=1);worst=marks.copy();z=t[t.session_date==day].sort_values(['activation_ns','slot'])
                for tr in z.itertuples():
                    if not tr.covered or not tr.quote_filled:continue
                    slot=tr.slot;start=capital[slot];origin=tr.session_open.value;first=int(np.ceil((tr.entry_fill_ns-origin)/60e9));end=int(np.ceil((tr.exit_fill_ns-origin)/60e9));first=max(1,min(first,390));end=max(first,min(end,390));idx=np.arange(first,end)
                    if len(idx):
                        vals=start*(1+tr.side*(close[di,idx-1,tr.sid_code]/tr.entry_limit-1));bound=start*(1+tr.side*((low if tr.side==1 else high)[di,idx-1,tr.sid_code]/tr.entry_limit-1));bound[0]=vals[0];marks[slot,idx]=vals;worst[slot,idx]=bound
                    capital[slot]*=1+tr.trade_return;marks[slot,end:]=capital[slot];worst[slot,end:]=capital[slot]
                curve.extend(marks.sum(0));adverse.extend(worst.sum(0));daily.append(capital.sum()/before-1)
            daily=np.array(daily);eq=np.cumprod(1+daily);month_ids=np.array([d[:7] for d in days]);mon=np.array([np.prod(1+daily[month_ids==mo])-1 for mo in sorted(set(month_ids))]);filled=t[t.covered&t.quote_filled];secs=filled.groupby('security_id').trade_return.sum().clip(lower=0)
            cv=np.array(curve);av=np.array(adverse);running=np.fmax.accumulate(np.r_[1.,cv])[1:];finite=np.isfinite(cv)&np.isfinite(av)&np.isfinite(running)
            rows.append(dict(latency_ms=lat,offset_bps=offset,attempts=len(t),fills=len(filled),trades_per_session=len(filled)/251,missing_liabilities=int((~t.covered).sum()),unknown_arrival_rejections=rejected_book,compound_return=eq[-1]-1,daily_close_drawdown=(eq/np.maximum.accumulate(np.r_[1.,eq])[1:]-1).min(),minute_marked_drawdown=float(np.min(cv[finite]/running[finite]-1)),adverse_bar_drawdown_bound=float(np.min(av[finite]/running[finite]-1)),missing_marks=int((~finite).sum()),positive_months=int((mon>0).sum()),worst_month=mon.min(),mean_fill_bps=filled.trade_return.mean()*1e4,return_without_best5_days=np.prod(1+np.delete(daily,np.argsort(daily)[-5:]))-1,top5_symbol_positive_share=secs.nlargest(5).sum()/secs.sum() if secs.sum() else np.nan,active_sessions=filled.session_date.nunique(),symbols=filled.security_id.nunique()))
            monthly.extend(dict(latency_ms=lat,offset_bps=offset,month=mo,return_=v) for mo,v in zip(sorted(set(month_ids)),mon))
            # Execution attribution using the causally known break direction, no filter fitted.
            for day,g in filled.groupby('session_date'):
                with np.load(BASE/'event_direction/directions'/f'{day}.npz') as z:dr=z['break_20'][g.minute.to_numpy(),g.sid_code.to_numpy()]
                diagnostics.extend(dict(latency_ms=lat,offset_bps=offset,session_date=day,event_direction=int(d),trade_return=float(r)) for d,r in zip(dr,g.trade_return))
    result=pd.DataFrame(rows);result.to_csv(dest/'funded_quote_accounts.csv',index=False);pd.concat(ledgers,ignore_index=True).to_parquet(dest/'funded_quote_ledgers.parquet',index=False);pd.DataFrame(monthly).to_csv(dest/'funded_quote_monthly.csv',index=False);pd.DataFrame(diagnostics).to_csv(dest/'break_direction_attribution.csv',index=False)
    (dest/'QUOTE_ACCOUNT_COMPLETE.json').write_text(json.dumps(dict(all_signal_attempts=len(f),accounts=len(rows),slots=5,capital_recycling='Actual quote fill/exit times; misses reserve until cancel acknowledgement; unknowns reserve through planned force exit',arrival_gate='Valid known noncrossed standing book within 30 seconds, applied before order placement',costs='Gross, fees and borrow not deducted',sizes='Displayed crossing diagnostic, no size or routing guarantee',internal_holdouts=False,sealed_access=False),indent=2));print(result[result.latency_ms==100].round(5).to_string(index=False))

if __name__=='__main__':main()
