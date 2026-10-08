"""Independent minute marks for actual quote-driven finite-capital schedules."""
import json
import numpy as np
import pandas as pd
from ohlcv_discovery_research import OUT

def main():
    dest=OUT/'retest_all_signal_quotes';t=pd.read_parquet(dest/'capital_ledgers.parquet');grid=pd.read_csv(dest/'capital_grid.csv')
    axis=json.loads((OUT/'bar_arrays/axes.json').read_text());days=axis['days']
    prices={k:np.load(OUT/'bar_arrays'/f'execution_{k}.npy',mmap_mode='r') for k in ['close','low','high']}
    results=[]
    for r in grid.itertuples():
        z=t[(t.portfolio_key==r.portfolio_key)&t.filled].copy();capital=np.ones(r.slots)/r.slots;peak=1.;dd=0.;bound=0.;missing=0
        for di,day in enumerate(days):
            curve=np.repeat(capital[:,None],391,axis=1);bad=curve.copy()
            for x in z[z.session_date==day].sort_values('entry_fill_ns').itertuples():
                if not x.covered:continue
                start_ns=x.session_open.value
                eb=max(1,int(np.ceil((x.entry_fill_ns-start_ns)/60e9)));xb=min(390,int(np.ceil((x.exit_fill_ns-start_ns)/60e9)))
                assert xb>=eb
                initial=capital[x.slot]
                for minute in range(eb,xb):
                    p=prices['close'][di,minute-1,x.sid_code]
                    curve[x.slot,minute]=initial*(1+x.side*(p/x.entry_limit-1))
                    # Only fully held bars admit their full adverse range.
                    fully_held=start_ns+(minute-1)*60e9>=x.entry_fill_ns
                    adverse=prices['low' if x.side==1 else 'high'][di,minute-1,x.sid_code] if fully_held else p
                    bad[x.slot,minute]=initial*(1+x.side*(adverse/x.entry_limit-1))
                final=initial*(1+x.trade_return);curve[x.slot,xb:]=final;bad[x.slot,xb:]=final;capital[x.slot]=final
            values=curve.sum(0);worst=bad.sum(0)
            for v,a in zip(values,worst):
                if not np.isfinite(v) or not np.isfinite(a):missing+=1;continue
                peak=max(peak,v);dd=min(dd,v/peak-1);bound=min(bound,a/peak-1)
        assert abs(capital.sum()-1-r.compound_return)<1e-10 or r.incomplete_liabilities
        results.append(dict(portfolio_key=r.portfolio_key,minute_close_drawdown=dd,fully_held_bar_adverse_bound=bound,missing_marks=missing,terminal_return=float(capital.sum()-1),incomplete_liabilities=r.incomplete_liabilities))
    pd.DataFrame(results).to_csv(dest/'capital_risk.csv',index=False)
    (dest/'RISK_CONTRACT.json').write_text(json.dumps({'marks':'Raw minute closes after actual quote entry timestamp and before actual exit; realized quote proceeds thereafter','adverse_bound':'Only full bars held after entry and before exit; partial fill bars use their completed close. Cross-sleeve extrema need not be simultaneous. Partial-bar excursions and queue uncertainty are not measured.','missing_marks':'Explicitly counted; never claimed fully verified risk when missing','reconciled_compounding':True,'sealed_access':False},indent=2))
    print(pd.DataFrame(results).sort_values('terminal_return',ascending=False).head(8).to_string(index=False))

if __name__=='__main__':main()
