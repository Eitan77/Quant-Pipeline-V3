"""Independent reference replay and outcome-independent quote triage."""
import argparse,json,shutil
from pathlib import Path
import pandas as pd
import numpy as np
import ohlcv_bar_research as bar
import ohlcv_quote_research as quote
from ohlcv_coverage_research import BASE,OUT,ROOT

def reference():
    dest=BASE/'coverage_finalists'
    if not (dest/'directions').exists():
        import subprocess
        subprocess.run(['cmd','/c','mklink','/J',str(dest/'directions'),str(BASE/'event_direction/directions')],check=True,capture_output=True)
    bar.OUT=dest;bar.replay(entry_modes=['fresh'],rankings=['liquidity'],sleeve_counts=[5])
    fast=pd.read_parquet(OUT/'bar_account_grid.parquet').set_index('key');slow=pd.read_parquet(dest/'bar_account_grid.parquet').set_index('key');cols=['compound_return','daily_close_drawdown','mean_trade_bps','attempts','trades','missing_liabilities','signals','positive_months','return_without_best5_days']
    err=(fast.loc[slow.index,cols]-slow[cols]).abs().max();assert err.max()<1e-8,err.to_dict()
    (OUT/'REFERENCE_PARITY.json').write_text(json.dumps(dict(reference='Original per-rule CUDA pool and account harness, newly generated with same cutoff',rules=slow.rule.nunique(),schedules=len(slow),errors=err.to_dict(),prior_cache_difference='Earlier campaigns used a one-minute-earlier signal cutoff; stale pool totals are not exact references for this pass'),indent=2))
    print('REFERENCE_PARITY_CONFIRMED',len(slow),flush=True)

def quotes():
    source=BASE/'coverage_finalists';grid=pd.read_parquet(source/'bar_account_grid.parquet');names=pd.read_csv(source/'BAR_SUPPORTED_CHOICES.csv').rule.unique();grid=grid[grid.rule.isin(names)]
    selected=grid.sort_values('compound_return',ascending=False).drop_duplicates('rule')
    quote.PROBE_DIR=BASE/'coverage_quote_triage';quote.SOURCE_CAMPAIGN='coverage_finalists';quote.MAX_BOOK_AGE_SECONDS=30;quote.BOUNDED_PROBE=True;quote.SAMPLING_METHOD='hash';quote.freeze(selected.key.tolist(),4)
    # Reuse exact-window files from previous standard SIP endpoint probes.
    cache={}
    for folder in BASE.iterdir():
        if folder.is_dir() and (folder/'frozen_attempts.parquet').exists() and (folder/'quotes').is_dir():
            for f in (folder/'quotes').glob('*.parquet'):cache.setdefault(f.name,f)
    attempts=pd.read_parquet(quote.PROBE_DIR/'frozen_attempts.parquet');reuse=0
    for z in attempts.itertuples():
        for leg in ['entry','exit']:
            name=f"{z.symbol}_{getattr(z,leg+'_ts').strftime('%Y%m%dT%H%M%S')}.parquet";target=quote.PROBE_DIR/'quotes'/name
            if not target.exists() and name in cache:shutil.copyfile(cache[name],target);reuse+=1
    print('EXACT_QUOTE_WINDOWS_REUSED',reuse,flush=True);quote.replay(batch_windows=True)

def attribution():
    dest=BASE/'coverage_quote_triage';f=pd.read_parquet(dest/'frozen_attempts.parquet');q=pd.read_parquet(dest/'quote_detail.parquet');parts=[]
    for day,g in f.groupby('session_date'):
        hs=sorted(set(g.horizon));d=pd.read_parquet(ROOT/'observations'/f'{day}.parquet',columns=['security_id','minute']+[v for h in hs for v in [f'fwd_raw_{h}m',f'fwd_benchmark_excess_{h}m']]).set_index(['security_id','minute'])
        for z in g.itertuples():
            row=d.loc[(z.security_id,z.minute)];market=row[f'fwd_raw_{z.horizon}m']-row[f'fwd_benchmark_excess_{z.horizon}m'];parts.append(dict(trade_id=z.trade_id,benchmark_label_return=market))
    detail=q.merge(pd.DataFrame(parts),on='trade_id');detail['benchmark_attribution_return']=detail.trade_return-detail.side*detail.benchmark_label_return*detail.filled
    records=[]
    for (rule,lat,b),g in detail.groupby(['rule','latency_ms','offset_bps']):
        z=g[g.covered&np.isfinite(g.benchmark_label_return)];fill=z[z.filled]
        records.append(dict(rule=rule,latency_ms=lat,offset_bps=b,covered_attempts=len(z),fills=len(fill),raw_quote_bps_per_fill=fill.trade_return.mean()*1e4,benchmark_attribution_bps_per_fill=fill.benchmark_attribution_return.mean()*1e4,benchmark_attribution_bps_per_attempt=z.benchmark_attribution_return.mean()*1e4,positive_attribution_months=int((z.groupby(z.session_date.str[:7]).benchmark_attribution_return.sum()>0).sum())))
    pd.DataFrame(records).to_csv(dest/'benchmark_attribution.csv',index=False)
    (dest/'BENCHMARK_ATTRIBUTION_SCOPE.json').write_text(json.dumps(dict(purpose='Diagnostic: can broad-market movement explain quote losses?',not_a_hedged_execution_backtest=True,warning='Uses original signal-close benchmark label, not matched hedge entry and exit times; excludes hedge spread, fees and sizing. Positive values require actual SPY-leg replay.'),indent=2))

def full():
    import new_intraday_quotes as transport
    transport.REQUEST_INTERVAL=.6
    quote.PROBE_DIR=BASE/'coverage_breakout_full';quote.SOURCE_CAMPAIGN='coverage_finalists';quote.MAX_BOOK_AGE_SECONDS=30;quote.BOUNDED_PROBE=False;quote.ALL_SIGNALS=True;quote.SAMPLING_METHOD='hash'
    quote.freeze(['C0045__fresh__liquidity__n5__b-1'],100000)
    cache={}
    for folder in BASE.iterdir():
        if folder.is_dir() and (folder/'frozen_attempts.parquet').exists() and (folder/'quotes').is_dir():
            for f in (folder/'quotes').glob('*.parquet'):cache.setdefault(f.name,f)
    f=pd.read_parquet(quote.PROBE_DIR/'frozen_attempts.parquet');reused=0
    for z in f.itertuples():
        for leg in ['entry','exit']:
            name=f"{z.symbol}_{getattr(z,leg+'_ts').strftime('%Y%m%dT%H%M%S')}.parquet";dest=quote.PROBE_DIR/'quotes'/name
            if not dest.exists() and name in cache:shutil.copyfile(cache[name],dest);reused+=1
    print('FULL_YEAR_ATTEMPTS',len(f),'EXACT_WINDOWS_REUSED',reused,flush=True);quote.replay(batch_windows=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['reference','quotes','attribution','full']);a=p.parse_args();globals()[a.stage]()
