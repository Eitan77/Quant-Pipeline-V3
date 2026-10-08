"""Calendar, concentration and drawdown statistics for complete frozen quote ledgers."""
import pandas as pd
import numpy as np
from new_intraday_research import ROOT,OUT

def main():
    calendar=pd.Index(sorted(x.stem for x in (ROOT/'observations').glob('*.parquet')))
    rows=[];monthly=[]
    for source in ['vwap_deep/quote_full_timed30','frontier/quote_full']:
        dest=OUT/source
        if not (dest/'quote_detail.parquet').exists():continue
        d=pd.read_parquet(dest/'quote_detail.parquet')
        for key,g in d.groupby(['candidate','subset','slots','latency_ms','bps_per_side']):
            assert g.covered.all() and g['return'].notna().all(), 'Incomplete ledger cannot produce complete account statistics'
            daily=g.groupby('session_date')['return'].sum().reindex(calendar,fill_value=0)/key[2]
            months=daily.groupby(daily.index.str[:7]).sum();cum=daily.cumsum();dd=cum-np.maximum.accumulate(np.r_[0,cum.to_numpy()])[1:]
            contribution=g.groupby('symbol')['return'].sum();positive=contribution.clip(lower=0)
            fields=dict(zip(['candidate','subset','slots','latency_ms','bps_per_side'],key))
            rows.append(fields|dict(source=source,attempts=len(g),entries=int(g.entry_attained.sum()),additive_return=daily.sum(),compound_daily_return=(1+daily).prod()-1,max_additive_drawdown=dd.min(),positive_months=int((months>0).sum()),worst_month_return=months.min(),top5_positive_symbol_share=positive.nlargest(5).sum()/positive.sum() if positive.sum() else np.nan))
            monthly.extend(fields|dict(source=source,month=m,return_value=v) for m,v in months.items())
    pd.DataFrame(rows).to_csv(OUT/'full_quote_account_stats.csv',index=False)
    pd.DataFrame(monthly).to_csv(OUT/'full_quote_monthly.csv',index=False)
    print(pd.DataFrame(rows).query('latency_ms == 100 and bps_per_side == 2').to_string(index=False))

if __name__=='__main__':main()
