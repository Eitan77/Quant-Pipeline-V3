"""Predeclared shared-slot portfolios built only from frozen quoted opportunities."""
import json
import numpy as np
import pandas as pd
from new_intraday_research import OUT,ROOT

D=OUT/'frontier';SHOCK='tail_dual_163_shock_excess_1pct_0.0025_upper_r10_c9'
PRIORITIES={'absorption_first':['dual_191_r10_c90',SHOCK,'dual_289_r5_c18','dual_243_r10_c97'],'shock_first':[SHOCK,'dual_191_r10_c90','dual_289_r5_c18','dual_243_r10_c97'],
    # Selected after complete discovery replay; do not describe as predeclared.
    'robust_survivors':['dual_191_r10_c90','dual_289_r5_c18']}

def allocate(f,slots,priority,attained=None):
    f=f[f.candidate.isin(priority)]
    f=f.assign(priority=f.candidate.map({name:i for i,name in enumerate(priority)})).sort_values(['session_date','minute','priority','liquidity_rank','security_id'],ascending=[True,True,True,False,True],kind='stable')
    keep=[];slot_ids=[];reservations=[];day=None
    for i,r in enumerate(f.itertuples()):
        if r.session_date!=day:free=np.full(slots,-1);active={};day=r.session_date
        if active.get(r.security_id,-1)>r.minute:continue
        slot=int(free.argmin())
        if free[slot]>r.minute:continue
        hold=r.horizon+1 if attained is None or attained[r.trade_id] else 1
        end=r.minute+hold;free[slot]=end;active[r.security_id]=end;keep.append(i);slot_ids.append(slot);reservations.append(hold)
    result=f.iloc[keep].copy();result['portfolio_slot']=slot_ids;result['reservation_minutes']=reservations;return result

def main():
    f=pd.read_parquet(D/'quote_full/frozen_attempts.parquet')
    q=pd.read_parquet(D/'quote_full/quote_detail.parquet');assert q.covered.all() and q['return'].notna().all()
    assert set(f.trade_id)==set(q.trade_id)
    immediate=pd.read_parquet(OUT/'immediate_quote_detail.parquet');immediate=immediate[immediate.source=='frontier/quote_full']
    assert immediate.covered.all() and set(immediate.trade_id)==set(f.trade_id)
    calendar=pd.Index(sorted(x.stem for x in (ROOT/'observations').glob('*.parquet')))
    records=[];ledgers=[]
    for name,priority in PRIORITIES.items():
        for slots in [1,2,5]:
            for method,data,col,level_col in [('close_reference_limits',q,'return','bps_per_side'),('immediate_crossing',immediate,'return_value','extra_adverse_bps_per_side')]:
                for (lat,level),g in data.groupby(['latency_ms',level_col]):
                    attained=dict(zip(g.trade_id,g.entry_attained)) if method=='close_reference_limits' else None
                    schedule=allocate(f,slots,priority,attained);schedule['portfolio']=name;schedule['portfolio_slots']=slots
                    if lat==100 and level==2:
                        schedule['execution_method']=method;ledgers.append(schedule)
                    trades=schedule.merge(g[['trade_id',col]],on='trade_id',validate='one_to_one')
                    assert len(trades)==len(schedule) and trades[col].notna().all()
                    trades=trades.rename(columns={col:'trade_return'})
                    # Each slot owns its capital and reinvests its realized gains;
                    # concurrent sleeves never borrow each other's capital.
                    capital=np.ones(slots)/slots;days={};notionals=[]
                    trades=trades.assign(reserved_exit=trades.minute+trades.reservation_minutes+1).sort_values(['session_date','reserved_exit','portfolio_slot'])
                    for r in trades.itertuples():
                        ret=r.trade_return;assert ret>-1
                        before=capital[r.portfolio_slot];capital[r.portfolio_slot]*=1+ret
                        days[r.session_date]=capital.sum();notionals.append(before)
                    equity=pd.Series(days).reindex(calendar).ffill().fillna(1.);daily=equity.pct_change().fillna(equity.iloc[0]-1)
                    month=daily.groupby(daily.index.str[:7]).apply(lambda x:(1+x).prod()-1)
                    drawdown=equity/equity.cummax().clip(lower=1)-1
                    records.append(dict(portfolio=name,slots=slots,method=method,latency_ms=lat,price_offset_or_extra_stress_bps_per_side=level,attempts=len(trades),terminal_capital=float(capital.sum()),account_return=float(capital.sum()-1),daily_close_drawdown=float(drawdown.min()),positive_months=int((month>0).sum()),worst_month=float(month.min())))
                    if lat==100 and level==2:
                        trades['funded_notional']=notionals;trades['execution_method']=method
                        trades.to_parquet(D/f'portfolio_{name}_{slots}slots_{method}.parquet',index=False)
    pd.DataFrame(records).to_csv(D/'shared_capital_results.csv',index=False)
    pd.concat(ledgers,ignore_index=True).to_parquet(D/'shared_capital_schedules.parquet',index=False)
    print(pd.DataFrame(records).query('latency_ms == 100 and price_offset_or_extra_stress_bps_per_side == 2').to_string(index=False))

if __name__=='__main__':main()
