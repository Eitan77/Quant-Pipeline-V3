"""Immediate executable NBBO baseline to isolate limit-entry adverse selection."""
import json
import pandas as pd
import numpy as np
from new_intraday_research import OUT

def main():
    import sys
    structure='--structure' in sys.argv
    broad='--broad' in sys.argv
    folders=['structure_restart/quote_probe','structure_restart/quote_expanded','structure_restart/quote_other'] if structure else ['vwap_deep/quote_probe','vwap_deep/quote_full_timed30','frontier/quote_probe','frontier/quote_full']
    destination=OUT/'structure_restart' if structure else OUT
    if broad:
        folders=['broad_completion/quote_probe','broad_completion/quote_expanded','broad_completion/quote_full'];destination=OUT/'broad_completion'
    rows=[]
    for folder in folders:
        root=OUT/folder
        if not (root/'frozen_attempts.parquet').exists():continue
        if (structure or broad) and not (root/'coverage.json').exists():continue
        frozen=pd.read_parquet(root/'frozen_attempts.parquet')
        if (structure or broad) and json.loads((root/'coverage.json').read_text())['sample_attempts']!=len(frozen):continue
        for r in frozen.itertuples():
            pair=[]
            for leg in ['entry','exit']:
                ts=getattr(r,leg+'_ts');dest=root/'quotes'/f"{r.symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet"
                pair.append(pd.read_parquet(dest) if dest.exists() else pd.DataFrame(columns=['ns','bid','ask','bs','az']))
            for ms in [25,100,250]:
                zs=[];ages=[]
                for leg,z in zip(['entry','exit'],pair):
                    arrival=getattr(r,leg+'_ts')+pd.Timedelta(milliseconds=ms)
                    v=z[(z.ns<=arrival.value)&(z.bid>0)&(z.ask>=z.bid)&(z.bs>0)&(z.az>0)].tail(1)
                    zs.append(v);ages.append((arrival.value-int(v.ns.iloc[0]))/1e6 if len(v) else np.nan)
                covered=all(len(z) for z in zs)
                for stress in [0,1,2,5]:
                    if covered:
                        e=float(zs[0].ask.iloc[0] if r.side==1 else zs[0].bid.iloc[0])*(1+r.side*stress/10000)
                        x=float(zs[1].bid.iloc[0] if r.side==1 else zs[1].ask.iloc[0])*(1-r.side*stress/10000)
                        ret=(x/e-1)*r.side
                    else:ret=np.nan
                    rows.append(dict(source=folder,trade_id=r.trade_id,candidate=r.candidate,subset=r.subset,slots=r.slots,latency_ms=ms,extra_adverse_bps_per_side=stress,session_date=r.session_date,symbol=r.symbol,covered=covered,return_value=ret,entry_quote_age_ms=ages[0],exit_quote_age_ms=ages[1]))
    d=pd.DataFrame(rows);d.to_parquet(destination/'immediate_quote_detail.parquet',index=False)
    s=d.groupby(['source','candidate','subset','slots','latency_ms','extra_adverse_bps_per_side']).agg(attempts=('trade_id','size'),covered=('covered','sum'),mean_return=('return_value','mean')).reset_index()
    s['mean_bps_per_attempt']=np.where(s.covered==s.attempts,s.mean_return*10000,np.nan)
    s['sample_additive_return']=np.where(s.covered==s.attempts,s.mean_return*s.attempts/s.slots,np.nan)
    s.to_csv(destination/'immediate_quote_summary.csv',index=False)
    (destination/'immediate_quote_contract.json').write_text(json.dumps(dict(reference='standing executable ask for BUY and bid for SELL at actual arrival; immediate crossing both legs',latencies_ms=[25,100,250],extra_adverse_bps_per_side=[0,1,2,5],note='Separate immediate-crossing baseline. Stress is adverse slippage relative to executable quotes, not the frozen-close limit grid. Small-size top-of-book assumption; no fees, queue/depth validation or borrow.'),indent=2))
    print(s[(s.latency_ms==100)&s.extra_adverse_bps_per_side.isin([0,2])].to_string(index=False))

if __name__=='__main__':main()
