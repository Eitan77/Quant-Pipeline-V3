"""Bounded complete-window SIP quote path probes for frozen bar finalists."""
import argparse, json, hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import numpy as np
import pandas as pd
from quant_pipeline.alpha_discovery.data.calendar import schedule
import new_intraday_quotes as transport
from fresh_overnight_quote_replay import api_headers
from ohlcv_discovery_research import ROOT, OUT
from ohlcv_bar_research import allocate

LEVELS=[-1,0,1,2,3,4,5]
PROBE_DIR=OUT/'quote_paths'
MAX_BOOK_AGE_SECONDS=2
SOURCE_CAMPAIGN=None
ALL_SIGNALS=False
BOUNDED_PROBE=False
SAMPLING_METHOD='even'

def round_limit(price,buy):
    tick=.01 if price>=1 else .0001
    units=price/tick
    return (np.floor(units+1e-8) if buy else np.ceil(units-1e-8))*tick

def freeze(choices,samples):
    dest=PROBE_DIR;dest.mkdir(exist_ok=True);(dest/'quotes').mkdir(exist_ok=True)
    grids=[]
    folders=[OUT,OUT/'specialists',OUT/'signal_anchor',OUT/'event_direction'] if SOURCE_CAMPAIGN is None else [OUT/SOURCE_CAMPAIGN]
    for folder in folders:
        if (folder/'bar_account_grid.parquet').exists():
            g=pd.read_parquet(folder/'bar_account_grid.parquet');g['source']=str(folder);grids.append(g)
    grid=pd.concat(grids,ignore_index=True)
    if choices:
        chosen=grid[grid.key.isin(choices)].copy()
        assert not chosen.key.duplicated().any(), 'Ambiguous schedule key; specify --source-campaign'
        assert len(chosen)==len(choices)
    else:
        valid=grid[(grid.missing_liabilities<=np.maximum(3,grid.attempts*.005))&(grid.trades>=251)&(grid.positive_months>=9)&(grid.return_without_best5_days>0)&(grid.daily_close_drawdown>=-.2)]
        chosen=pd.concat([valid[valid.offset_bps>=0].sort_values('compound_return',ascending=False).drop_duplicates('family').head(4),valid[valid.offset_bps==-1].sort_values('compound_return',ascending=False).drop_duplicates('family').head(2)]).drop_duplicates('rule')
    chosen.to_csv(dest/'FROZEN_CHOICES.csv',index=False);parts=[]
    for row in chosen.itertuples():
        source=Path(row.source);rules={s['name']:s for s in json.loads((source/'frozen_bar_rules.json').read_text())};spec=rules[row.rule]
        # Fixed first attempts, equally spaced in chronological order within each month.
        # Includes missed bar orders; outcome never decides quote sampling.
        ledgerpath=source/f'{row.rule}_account_ledgers.parquet'
        ledger=pd.read_parquet(ledgerpath) if ledgerpath.exists() else pd.DataFrame()
        ledger=ledger[ledger.key==row.key].copy() if len(ledger) else ledger
        if ledger.empty or ALL_SIGNALS:
            pools=pd.concat([pd.read_parquet(p) for p in sorted((source/'bar_pools'/row.rule).glob('*.parquet'))],ignore_index=True)
            if row.ranking=='liquidity':
                prior=pd.read_parquet(OUT/'prior_liquidity_raw_corrected.parquet');prior['liquidity']=prior.groupby('session_date').prior_dv.rank(pct=True);lookup=prior.set_index(['session_date','security_id']).liquidity
                pools['liquidity']=lookup.reindex(pd.MultiIndex.from_arrays([pools.session_date,pools.security_id])).to_numpy()
            if row.mode=='fresh':pools=pools[pools.fresh]
            pieces=[]
            for day,z in pools.groupby('session_date',sort=True):
                mm=z.minute.to_numpy();ss=z.sid_code.to_numpy();score=z[row.ranking].fillna(-np.inf).to_numpy();order=np.lexsort((ss,-score,mm));fill=z[f'filled_{row.offset_bps}'].to_numpy()
                good=z[f'good_{row.offset_bps}'].to_numpy();hold=row.horizon-(1 if spec.get('exit_anchor')=='signal' else 0)
                if ALL_SIGNALS:ix=order;slot=np.zeros(len(ix),dtype=int)
                else:ix,slot=allocate(order,mm,ss,fill|~good,row.slots,hold)
                t=z.iloc[ix].copy();t['slot']=slot;t['key']=row.key;t['filled']=t[f'filled_{row.offset_bps}'];t['trade_return']=t[f'return_{row.offset_bps}'];t['good']=t[f'good_{row.offset_bps}'];pieces.append(t)
            ledger=pd.concat(pieces,ignore_index=True)
        ledger['month']=ledger.session_date.str[:7];ledger=ledger.sort_values(['session_date','minute','security_id'])
        sample_pieces=[]
        for _,g in ledger.groupby('month'):
            if SAMPLING_METHOD=='hash':
                hashes=[hashlib.sha256(f'{row.key}|{t.session_date}|{t.security_id}|{t.minute}|fixed_discovery_probe_v1'.encode()).digest() for t in g.itertuples()]
                ix=np.argsort(np.array(hashes,dtype='S32'))[:min(samples,len(g))]
            else:ix=np.linspace(0,len(g)-1,min(samples,len(g)),dtype=int)
            z=g.iloc[ix].copy();z['rule']=row.rule;z['source']=str(source)
            if not spec.get('direction_column'):z['side']=spec['side']
            z['horizon']=spec['horizon'];z['exit_anchor']=spec.get('exit_anchor','fill');z['slots']=row.slots;parts.append(z)
        # Every unresolved bar-path liability gets a quote check, irrespective of its sampled outcome.
        unknown=ledger[~ledger.good].copy()
        if len(unknown) and not BOUNDED_PROBE:
            unknown['rule']=row.rule;unknown['source']=str(source)
            if not spec.get('direction_column'):unknown['side']=spec['side']
            unknown['horizon']=spec['horizon'];unknown['exit_anchor']=spec.get('exit_anchor','fill');unknown['slots']=row.slots;parts.append(unknown)
    assert parts,'No bar finalists qualify; inspect weaker candidates explicitly before claiming exhaustion'
    f=pd.concat(parts,ignore_index=True).drop_duplicates(['key','session_date','minute','security_id']);cal=schedule('2025-05-01','2026-04-30');bounds={str(z.session_date)[:10]:(z.market_open,z.market_close) for z in cal.itertuples()}
    f['session_open']=pd.to_datetime([bounds[d][0] for d in f.session_date],utc=True);f['session_close']=pd.to_datetime([bounds[d][1] for d in f.session_date],utc=True)
    f['entry_ts']=f.session_open+pd.to_timedelta(f.minute+1,unit='m');shift=np.where(f.exit_anchor=='signal',1,2);f['exit_ts']=f.session_open+pd.to_timedelta(f.minute+f.horizon+shift,unit='m')
    f=f[f.exit_ts+pd.Timedelta(seconds=60.2)<=f.session_close-pd.Timedelta(minutes=5)].copy().reset_index(drop=True);f['trade_id']=np.arange(len(f))
    f['exit_reference_fallback']=False
    if f.exit_reference.isna().any():
        axis=json.loads((OUT/'bar_arrays/axes.json').read_text());prices=np.load(OUT/'bar_arrays/execution_close.npy',mmap_mode='r');daymap={d:i for i,d in enumerate(axis['days'])}
        for i,z in f[f.exit_reference.isna()].iterrows():
            previous=prices[daymap[z.session_date],z.minute+z.horizon+(0 if z.exit_anchor=='fill' else -1),z.sid_code]
            f.loc[i,'exit_reference']=previous;f.loc[i,'exit_reference_fallback']=True
    f['exit_market_only']=f.exit_reference.isna()
    assert f.entry_reference.notna().all(), 'Missing causal entry reference'
    f.to_parquet(dest/'frozen_attempts.parquet',index=False)
    contract={'choices':chosen.key.tolist(),'attempts':len(f),'all_unfunded_signals':ALL_SIGNALS,'sample_attempts_per_month':samples,'sample_method':'Chronologically evenly spaced attempts inside each discovery month, including missed bar orders; frozen before quotes','discovery_only':True,'internal_holdouts':False,'sealed_access':False,'entry_activation_ms':[100,250],'reference':'Raw completed signal/exit close; prices copied from scalar-audited bar pools; if scheduled exit close missing, use one-bar-old completed close, recorded explicitly','entry_expiry':'At next minute boundary; unfilled orders cancel','holding':'Fixed same conservative bar schedule; no outcome-dependent exit selection','exit_expiry':'At next minute boundary; cancel acknowledged +100ms, force opposite book at +200ms','max_book_age_seconds':MAX_BOOK_AGE_SECONDS,'offsets':LEVELS,'limit_rounding':'Buy down / sell up to $0.01 above $1, $0.0001 below $1; never exceed offset price concession','precision_source':'https://docs.alpaca.markets/us/docs/orders-at-alpaca','fees_bps_per_side':0,'passive_queue_capacity_proven':False,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (dest/'FROZEN_PROBE.json').write_text(json.dumps(contract,indent=2))
    contract['sample_method']='Smallest SHA256 hashes of schedule key, date, security, minute and fixed salt, independently per discovery month; outcomes not used' if SAMPLING_METHOD=='hash' else contract['sample_method']
    contract['sampling_method']=SAMPLING_METHOD
    (dest/'FROZEN_PROBE.json').write_text(json.dumps(contract,indent=2))
    if BOUNDED_PROBE:
        contract['unknown_bar_liabilities']='Not exhaustively appended in this bounded exploratory sample; all unknowns must be resolved before annual account promotion'
        contract['bounded_exploratory_probe']=True
        (dest/'FROZEN_PROBE.json').write_text(json.dumps(contract,indent=2))
    print('FROZEN_QUOTE_ATTEMPTS',len(f),'RULES',len(chosen),flush=True)

def window(q,start,latency):
    q=q.sort_values('ns')
    activation=start+pd.Timedelta(milliseconds=latency);expiry=start+pd.Timedelta(seconds=60)
    prior=q[q.ns<=activation.value].tail(1);arrival_known=bool(len(prior) and activation.value-int(prior.ns.iloc[0])<=MAX_BOOK_AGE_SECONDS*1e9 and prior.bid.iloc[0]>0 and prior.ask.iloc[0]>=prior.bid.iloc[0] and prior.bs.iloc[0]>0 and prior.az.iloc[0]>0)
    if not arrival_known:prior=prior.iloc[:0]
    later=q[(q.ns>activation.value)&(q.ns<expiry.value)&(q.bid>0)&(q.ask>=q.bid)&(q.bs>0)&(q.az>0)]
    return pd.concat([prior,later]),arrival_known

def replay(batch_windows=False):
    dest=PROBE_DIR;f=pd.read_parquet(dest/'frozen_attempts.parquet');transport.ROOT=ROOT;transport.OUT=OUT;transport.QOUT=dest
    headers=api_headers();jobs={}
    for z in f.itertuples():
        for leg in ['entry','exit']:
            jobs[(z.symbol,getattr(z,leg+'_ts'))]=z.session_close
    quotes={};errors=[]
    grouped={}
    if batch_windows:
        for (s,t),close in jobs.items():grouped.setdefault((t,close),[]).append(s)
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks={pool.submit(transport.fetch_group,ss,t,close,headers):(ss,t) for (t,close),ss in grouped.items()} if batch_windows else {pool.submit(transport.fetch,s,t,close,headers):(s,t) for (s,t),close in jobs.items()}
        for i,future in enumerate(as_completed(tasks)):
            key=tasks[future]
            try:
                result=future.result()
                if batch_windows:quotes.update({(s,key[1]):q for s,q in result.items()})
                else:quotes[key]=result
            except Exception as e:errors.append({'symbol':key[0],'ts':str(key[1]),'error':type(e).__name__,'http_code':getattr(e,'code',None)})
            if (i+1)%40==0:print('QUOTE_WINDOWS',len(quotes),len(jobs),'ERRORS',len(errors),flush=True)
    records=[];empty=pd.DataFrame(columns=['ns','bid','ask','bs','az'])
    for z in f.itertuples():
        e=quotes.get((z.symbol,z.entry_ts),empty);x=quotes.get((z.symbol,z.exit_ts),empty)
        for lat in [100,250]:
            ep,eknown=window(e,z.entry_ts,lat);xp,xknown=window(x,z.exit_ts,lat)
            force_clock=z.exit_ts+pd.Timedelta(seconds=60.2)
            book=x[x.ns<=force_clock.value].tail(1)
            force_known=bool(len(book) and force_clock.value-int(book.ns.iloc[0])<=MAX_BOOK_AGE_SECONDS*1e9 and book.bid.iloc[0]>0 and book.ask.iloc[0]>=book.bid.iloc[0] and book.bs.iloc[0]>0 and book.az.iloc[0]>0)
            for b in LEVELS:
                el=round_limit(z.entry_reference*(1+z.side*b/1e4),z.side==1);xl=round_limit(z.exit_reference*(1-z.side*b/1e4),z.side==-1) if not z.exit_market_only else np.nan
                eh=ep[ep.ask<=el] if z.side==1 else ep[ep.bid>=el]
                xh=xp[xp.bid>=xl] if z.side==1 else xp[xp.ask<=xl]
                filled=bool(len(eh));exit_hit=filled and bool(len(xh));resolved_force=xknown if z.exit_market_only else force_known
                covered=eknown and (not filled or (xknown and (exit_hit or resolved_force)))
                force_book=xp.head(1) if z.exit_market_only else book
                price=xl if exit_hit else (float(force_book.bid.iloc[0] if z.side==1 else force_book.ask.iloc[0]) if resolved_force else np.nan)
                ret=z.side*(price/el-1) if filled and np.isfinite(price) else (0. if not filled and eknown else np.nan)
                entry_ns=max(z.entry_ts.value+lat*1_000_000,int(eh.ns.iloc[0])) if filled else 0
                exit_ns=(max(z.exit_ts.value+lat*1_000_000,int(xh.ns.iloc[0])) if exit_hit else (z.exit_ts.value+lat*1_000_000 if z.exit_market_only else force_clock.value)) if filled else 0
                records.append(dict(trade_id=z.trade_id,key=z.key,rule=z.rule,session_date=z.session_date,symbol=z.symbol,side=z.side,latency_ms=lat,offset_bps=b,max_book_age_seconds=MAX_BOOK_AGE_SECONDS,filled=filled,exit_limit_hit=exit_hit,forced_exit=filled and not exit_hit,covered=covered,trade_return=ret,bar_filled=getattr(z,'filled'),bar_return=z.trade_return,entry_limit=el,exit_limit=xl,entry_fill_ns=entry_ns,exit_fill_ns=exit_ns,entry_wait_ms=max(0,(int(eh.ns.iloc[0])-z.entry_ts.value)/1e6) if filled else np.nan,entry_opposite_size_raw=float(eh.az.iloc[0] if z.side==1 else eh.bs.iloc[0]) if filled else np.nan,arrival_spread_bps=float((ep.ask.iloc[0]/ep.bid.iloc[0]-1)*1e4) if len(ep) else np.nan))
    detail=pd.DataFrame(records);detail.to_parquet(dest/'quote_detail.parquet',index=False);rows=[]
    for key,g in detail.groupby(['key','rule','latency_ms','offset_bps']):
        good=g[g.covered];filled=good[good.filled]
        monthly=good.groupby(good.session_date.str[:7]).trade_return.sum()
        rows.append(dict(zip(['key','rule','latency_ms','offset_bps'],key))|dict(attempts=len(g),covered_attempts=len(good),fills=len(filled),fill_rate=float(filled.shape[0]/len(good)) if len(good) else 0.,mean_bps_per_attempt=float(good.trade_return.mean()*1e4),mean_bps_per_fill=float(filled.trade_return.mean()*1e4),positive_sample_months=int((monthly>0).sum()),sample_months=len(monthly),sample_additive_return=float(good.trade_return.sum()),median_arrival_spread_bps=float(good.arrival_spread_bps.median()),missing_attempts=int((~g.covered).sum())))
    result=pd.DataFrame(rows);result.to_csv(dest/'quote_grid.csv',index=False);result.to_parquet(dest/'quote_grid.parquet',index=False)
    (dest/'QUOTE_PROBE_COMPLETE.json').write_text(json.dumps({'windows':len(jobs),'attempts':len(f),'errors':errors,'coverage_complete':bool(detail.covered.all()),'max_book_age_seconds':MAX_BOOK_AGE_SECONDS,'not_annual_performance':True,'sealed_access':False},indent=2))
    (dest/'REPLAY_PARAMETERS.json').write_text(json.dumps({'max_book_age_seconds':MAX_BOOK_AGE_SECONDS,'book_state':'Last observed valid noncrossed state carried until update, subject to explicit age bound; quote age is reported quality sensitivity, not an assumed execution fee','precision':'Buy down, sell up to penny above $1','exit_reference_missing':'One-bar-old completed close if available; otherwise market exit on first fresh known book at scheduled arrival','script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},indent=2))
    print(result[result.latency_ms==100].to_string(index=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['freeze','replay']);p.add_argument('--choices',nargs='*');p.add_argument('--samples-per-month',type=int,default=4);p.add_argument('--probe-name',default='quote_paths');p.add_argument('--max-book-age-seconds',type=float,default=2);p.add_argument('--source-campaign');p.add_argument('--all-signals',action='store_true');p.add_argument('--bounded-probe',action='store_true');p.add_argument('--sampling-method',choices=['even','hash'],default='even');a=p.parse_args()
    assert '/' not in a.probe_name and '\\' not in a.probe_name;PROBE_DIR=OUT/a.probe_name
    MAX_BOOK_AGE_SECONDS=a.max_book_age_seconds
    SOURCE_CAMPAIGN=a.source_campaign
    ALL_SIGNALS=a.all_signals
    BOUNDED_PROBE=a.bounded_probe
    SAMPLING_METHOD=a.sampling_method
    if a.stage=='freeze':freeze(a.choices,a.samples_per_month)
    else:replay()
