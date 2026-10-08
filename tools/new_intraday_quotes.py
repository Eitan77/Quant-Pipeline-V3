"""Bounded SIP attainability probe, fixed offsets, millisecond arrival and forced unwind."""
import json,time,threading
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
import numpy as np
import pandas as pd
import duckdb
from new_intraday_research import ROOT,OUT
from fresh_overnight_quote_replay import api_headers
from quant_pipeline.alpha_discovery.data.calendar import schedule

QOUT=OUT/'quote_probe';LEVELS=[-1,0,1,2,3,4,5]
CHOICES=[('vwap_cross_coarse_10m','liquidity_bottom10',5),('vwap_cross_bottom10_10m','trade_count_tod_tail_1m_bottom10',5),('factor_disagreement_short30m','liquidity_top10',1)]
_gate_lock=threading.Lock();_next_request=0.0;REQUEST_INTERVAL=.34

def paced_request(request):
    global _next_request
    with _gate_lock:
        now=time.monotonic();wait=max(0,_next_request-now);_next_request=max(now,_next_request)+REQUEST_INTERVAL
    if wait:time.sleep(wait)
    return urlopen(request,timeout=30)

def fetch(symbol,ts,close,headers):
    start=ts-pd.Timedelta(seconds=5);end=min(ts+pd.Timedelta(seconds=60.25),close-pd.Timedelta(milliseconds=1))
    dest=QOUT/'quotes'/f"{symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet"
    if dest.exists():return pd.read_parquet(dest)
    for cached in ['quote_probe','frontier/quote_probe','frontier/quote_full','frontier/quote_expanded','vwap_deep/quote_probe','vwap_deep/quote_full_timed30','vwap_deep/quote_takeprofit','vwap_deep/quote_population','structure_restart/quote_probe','structure_restart/quote_expanded','structure_restart/quote_other','broad_completion/quote_probe','broad_completion/quote_expanded','broad_completion/quote_full']:
        prior_cache=OUT/cached/'quotes'/dest.name
        if prior_cache.exists():
            q=pd.read_parquet(prior_cache);q.to_parquet(dest,index=False);return q
    records=[];token=None
    while True:
        p=dict(symbols=symbol,start=start.isoformat(),end=end.isoformat(),feed='sip',sort='asc',limit=10000,asof=ts.strftime('%Y-%m-%d'))
        if token:p['page_token']=token
        for attempt in range(4):
            try:
                with paced_request(Request('https://data.alpaca.markets/v2/stocks/quotes?'+urlencode(p),headers=headers)) as response:payload=json.load(response)
                break
            except Exception:
                if attempt==3:raise
                time.sleep(2**attempt)
        for z in payload.get('quotes',{}).get(symbol,[]):records.append([pd.Timestamp(z['t']).value,float(z['bp']),float(z['ap']),int(z['bs']),int(z['as'])])
        token=payload.get('next_page_token')
        if not token:break
    q=pd.DataFrame(records,columns=['ns','bid','ask','bs','az'])
    valid=(q.bid>0)&(q.ask>=q.bid)&(q.bs>0)&(q.az>0)
    if not (q.loc[valid,'ns']<=ts.value).any():
        p=dict(symbols=symbol,start=(ts-pd.Timedelta(minutes=5)).isoformat(),end=ts.isoformat(),feed='sip',sort='desc',limit=1,asof=ts.strftime('%Y-%m-%d'))
        with paced_request(Request('https://data.alpaca.markets/v2/stocks/quotes?'+urlencode(p),headers=headers)) as response:payload=json.load(response)
        for z in payload.get('quotes',{}).get(symbol,[]):
            q=pd.concat([q,pd.DataFrame([[pd.Timestamp(z['t']).value,z['bp'],z['ap'],z['bs'],z['as']]],columns=q.columns)],ignore_index=True)
    q=q.sort_values('ns').drop_duplicates('ns',keep='last');q.to_parquet(dest,index=False);return q

def path(q,arrival,end):
    q=q[(q.bid>0)&(q.ask>=q.bid)&(q.bs>0)&(q.az>0)].sort_values('ns')
    prior=q[q.ns<=arrival.value].tail(1);later=q[(q.ns>arrival.value)&(q.ns<=end.value)]
    return pd.concat([prior,later]),(arrival.value-int(prior.ns.iloc[0]))/1e6 if len(prior) else np.nan

def fetch_group(symbols,ts,close,headers):
    """Exact same endpoint windows, batched only when their timestamps coincide."""
    result={};missing=[]
    for symbol in symbols:
        dest=QOUT/'quotes'/f"{symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet"
        caches=[dest]+[OUT/folder/'quotes'/dest.name for folder in ['quote_probe','frontier/quote_probe','frontier/quote_full','frontier/quote_expanded','vwap_deep/quote_population','structure_restart/quote_probe','structure_restart/quote_expanded','structure_restart/quote_other','broad_completion/quote_probe','broad_completion/quote_expanded','broad_completion/quote_full']]
        hit=next((p for p in caches if p.exists()),None)
        if hit is not None:
            result[symbol]=pd.read_parquet(hit)
            if hit!=dest:result[symbol].to_parquet(dest,index=False)
        else:missing.append(symbol)
    if not missing:return result
    records={s:[] for s in missing};token=None
    while True:
        params=dict(symbols=','.join(missing),start=(ts-pd.Timedelta(seconds=5)).isoformat(),end=min(ts+pd.Timedelta(seconds=60.25),close-pd.Timedelta(milliseconds=1)).isoformat(),feed='sip',sort='asc',limit=10000,asof=ts.strftime('%Y-%m-%d'))
        if token:params['page_token']=token
        for attempt in range(4):
            try:
                with paced_request(Request('https://data.alpaca.markets/v2/stocks/quotes?'+urlencode(params),headers=headers)) as response:payload=json.load(response)
                break
            except Exception:
                if attempt==3:raise
                time.sleep(2**attempt)
        for symbol,zs in payload.get('quotes',{}).items():
            for z in zs:records[symbol].append([pd.Timestamp(z['t']).value,float(z['bp']),float(z['ap']),int(z['bs']),int(z['as'])])
        token=payload.get('next_page_token')
        if not token:break
    for symbol in missing:
        frame=pd.DataFrame(records[symbol],columns=['ns','bid','ask','bs','az'])
        valid=(frame.bid>0)&(frame.ask>=frame.bid)&(frame.bs>0)&(frame.az>0)
        if not (frame.loc[valid,'ns']<=ts.value).any():
            params=dict(symbols=symbol,start=(ts-pd.Timedelta(minutes=5)).isoformat(),end=ts.isoformat(),feed='sip',sort='desc',limit=1,asof=ts.strftime('%Y-%m-%d'))
            with paced_request(Request('https://data.alpaca.markets/v2/stocks/quotes?'+urlencode(params),headers=headers)) as response:payload=json.load(response)
            for z in payload.get('quotes',{}).get(symbol,[]):
                frame=pd.concat([frame,pd.DataFrame([[pd.Timestamp(z['t']).value,z['bp'],z['ap'],z['bs'],z['as']]],columns=frame.columns)],ignore_index=True)
        frame=frame.sort_values('ns').drop_duplicates('ns',keep='last')
        frame.to_parquet(QOUT/'quotes'/f"{symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet",index=False);result[symbol]=frame
    return result

def main():
    import sys
    global QOUT
    full_factor='--full-factor' in sys.argv
    hidden_probe='--hidden-probe' in sys.argv
    deep_full='--deep-full' in sys.argv
    population='--population' in sys.argv
    deep='--deep' in sys.argv or deep_full or population
    frontier_full='--frontier-full' in sys.argv
    frontier_expanded='--frontier-expanded' in sys.argv
    frontier='--frontier' in sys.argv or frontier_full or frontier_expanded
    structure_expanded='--structure-expanded' in sys.argv
    structure_extra='--structure-extra' in sys.argv
    structure='--structure' in sys.argv or structure_expanded or structure_extra
    broad_full='--broad-full' in sys.argv
    broad_expanded='--broad-expanded' in sys.argv
    broad='--broad' in sys.argv or broad_full or broad_expanded
    if full_factor:QOUT=OUT/'quote_full_factor_top10'
    if hidden_probe:QOUT=OUT/'quote_hidden_probe'
    if deep:QOUT=OUT/'vwap_deep/quote_probe'
    if deep_full:QOUT=OUT/'vwap_deep/quote_full_timed30'
    if frontier:QOUT=OUT/'frontier/quote_probe'
    if frontier_full:QOUT=OUT/'frontier/quote_full'
    if frontier_expanded:QOUT=OUT/'frontier/quote_expanded'
    if population:QOUT=OUT/'vwap_deep/quote_population'
    if structure:QOUT=OUT/'structure_restart/quote_probe'
    if structure_expanded:QOUT=OUT/'structure_restart/quote_expanded'
    if structure_extra:QOUT=OUT/'structure_restart/quote_other'
    if broad:QOUT=OUT/'broad_completion/quote_probe'
    if broad_expanded:QOUT=OUT/'broad_completion/quote_expanded'
    if broad_full:QOUT=OUT/'broad_completion/quote_full'
    QOUT.mkdir(exist_ok=True);(QOUT/'quotes').mkdir(exist_ok=True)
    full=pd.read_parquet(OUT/'condition_trade_ledgers.parquet');parts=[]
    choices=[('factor_disagreement_short30m','liquidity_top10',1)] if full_factor else CHOICES
    if deep:
        full=pd.read_parquet(OUT/'vwap_deep/nominated_ledgers.parquet').copy()
        full['candidate']=full['key'];full['raw_return']=full.exit_reference_return
        choices=[tuple(x) for x in json.loads((OUT/'vwap_deep/QUOTE_CHOICES.json').read_text())]
        if deep_full:choices=[('timed_30__opening30__signal_depth__n1','opening30',1)]
    if frontier:
        full=pd.read_parquet(OUT/'frontier/condition_trade_ledgers.parquet')
        choices=[tuple(x) for x in json.loads((OUT/'frontier/QUOTE_CHOICES.json').read_text())]
        if frontier_full:choices=[tuple(x) for x in json.loads((OUT/'frontier/FULL_QUOTE_CHOICES.json').read_text())]
        if frontier_expanded:choices=[tuple(x) for x in json.loads((OUT/'frontier/EXPANDED_QUOTE_CHOICES.json').read_text())]
    if structure:
        full=pd.read_parquet(OUT/'structure_restart/bar_trade_ledgers.parquet');full['subset']='all'
        choices=[tuple(x) for x in json.loads((OUT/'structure_restart/QUOTE_CHOICES.json').read_text())]
        if structure_expanded:choices=[tuple(x) for x in json.loads((OUT/'structure_restart/EXPANDED_QUOTE_CHOICES.json').read_text())]
        if structure_extra:choices=[tuple(x) for x in json.loads((OUT/'structure_restart/OTHER_QUOTE_CHOICES.json').read_text())]
    if broad:
        full=pd.read_parquet(OUT/'broad_completion/NOMINATED_LEDGERS.parquet')
        choice_file='FULL_QUOTE_CHOICES.json' if broad_full else ('EXPANDED_QUOTE_CHOICES.json' if broad_expanded else 'QUOTE_CHOICES.json')
        choices=[tuple(x) for x in json.loads((OUT/'broad_completion'/choice_file).read_text())]
    if population:
        full=pd.read_parquet(OUT/'vwap_deep/population_features.parquet').drop(columns='entry_price')
        full['candidate']='original_vwap_pool';full['subset']=full.liq_band.astype(str);full['slots']=1;full['horizon']=10
        rng=np.random.default_rng(20261005);choices=[]
        for _,g in full.groupby(['month','liq_band'],observed=True,sort=True):
            selected=g.iloc[rng.choice(len(g),min(5,len(g)),replace=False)].copy()
            selected['population_weight']=len(g)/len(selected);parts.append(selected)
        (QOUT/'sampling_contract.json').write_text(json.dumps({'population_signals':len(full),'signal':'unchanged dual_253 r10 cell5 long10m','sampling':'uniform random without replacement, up to five per month and causal liquidity quintile','seed':20261005,'selection_uses_returns':False,'population_weights':'stratum N/sample N','not_a_portfolio':'signals may overlap; never treat weighted population anomaly estimates as finite-capital returns'},indent=2))
    if hidden_probe:
        full=pd.read_parquet(OUT/'hidden_replay/bar_trade_ledgers.parquet');full['subset']='discovery_security_specialists'
        choices=[('single_dist_session_low_r5_0_specialists','discovery_security_specialists',5),('dual_250_r10_49_specialists','discovery_security_specialists',5)]
    for name,subset,slots in choices:
        g=full[(full.candidate==name)&(full.subset==subset)&(full.slots==slots)].copy()
        if full_factor or deep_full or frontier_full or broad_full:
            parts.append(g);continue
        for month,f in g.groupby('month'):
            f=f.sort_values(['session_date','minute','security_id'])
            # Equally spaced chronological attempts; never selected by their returns.
            if broad_expanded:
                import hashlib
                seed=int.from_bytes(hashlib.sha256((name+str(month)+'20261005').encode()).digest()[:8],'little')
                picks=np.sort(np.random.default_rng(seed).choice(len(f),min(12,len(f)),replace=False))
            else:picks=np.unique(np.linspace(0,len(f)-1,min(12 if frontier_expanded or structure_expanded else 3,len(f)),dtype=int))
            parts.append(f.iloc[picks])
    f=pd.concat(parts,ignore_index=True);f['trade_id']=range(len(f))
    if broad_expanded:
        (QOUT/'sampling_contract.json').write_text(json.dumps({'sampling':'uniform random without replacement within frozen candidate/month, up to12 per month','seed':'first8 bytes SHA256(candidate + month + 20261005), little-endian','uses_returns':False,'reason':'avoid overrepresenting first/last monthly trade boundaries; strategies unchanged','discovery_selection':True},indent=2))
    cal=schedule('2025-05-01','2026-04-30');bounds={str(x.session_date)[:10]:(x.market_open,x.market_close) for x in cal.itertuples()}
    f['entry_ts']=[bounds[d][0]+pd.Timedelta(minutes=int(m)+1) for d,m in zip(f.session_date,f.minute)]
    f['exit_ts']=f.entry_ts+pd.to_timedelta(f.horizon,unit='m');f['session_close']=[bounds[d][1] for d in f.session_date]
    points=pd.concat([f[['security_id','symbol','entry_ts']].rename(columns={'entry_ts':'stamp'}),f[['security_id','symbol','exit_ts']].rename(columns={'exit_ts':'stamp'})]).drop_duplicates()
    points['bar_start']=points.stamp-pd.Timedelta(minutes=1)
    print('ENDPOINT_PRICES',len(points),'points',flush=True)
    c=duckdb.connect()
    c.execute("SET memory_limit='4GB'");c.execute('SET threads=3');c.register('points',points)
    # Preserve the bridge's exact version precedence, but restrict to requested
    # discovery dates and endpoint keys before the deduplication window.
    raw_root=Path('D:/AlgoResearch/data/raw/alpaca/market/stocks/bars_1m/feed=sip')
    files=[]
    for date in sorted(f.session_date.unique()):
        files.extend(str(p) for p in (raw_root/f'year={date[:4]}'/f'month={date[5:7]}'/f'date={date}').glob('*.parquet'))
    c.read_parquet(files,union_by_name=True,hive_partitioning=True).create_view('endpoint_source')
    b=c.execute('''SELECT p.security_id,p.stamp,b.symbol,b.close,
        TRY_CAST(b.timestamp AS TIMESTAMPTZ)+INTERVAL 1 MINUTE availability_ts_utc
        FROM endpoint_source b JOIN points p ON b.symbol=p.symbol AND TRY_CAST(b.timestamp AS TIMESTAMPTZ)=p.bar_start
        WHERE lower(b.feed)='sip' AND lower(b.adjustment)='raw' AND lower(b.timeframe) IN ('1min','1m')
        QUALIFY row_number() OVER(PARTITION BY p.security_id,p.stamp ORDER BY
        COALESCE(TRY_CAST(b.ingested_at AS TIMESTAMP),TIMESTAMP '1900-01-01') DESC,
        COALESCE(b.source_ingestion_id,'') DESC)=1''').fetchdf();c.close()
    assert not b.duplicated(['security_id','stamp']).any()
    f=f.drop(columns='symbol').merge(b.rename(columns={'stamp':'entry_ts','close':'entry_price','availability_ts_utc':'entry_available'}),on=['security_id','entry_ts'],how='left',validate='many_to_one')
    f=f.merge(b.drop(columns='symbol').rename(columns={'stamp':'exit_ts','close':'exit_price','availability_ts_utc':'exit_available'}),on=['security_id','exit_ts'],how='left',validate='many_to_one')
    f.to_parquet(QOUT/'frozen_attempts.parquet',index=False)
    assert f.entry_price.notna().all() and f.exit_price.notna().all()
    assert (f.entry_available<=f.entry_ts).all() and (f.exit_available<=f.exit_ts).all()
    np.testing.assert_allclose(f.exit_price/f.entry_price-1,f.raw_return,atol=1e-10,rtol=1e-8)
    headers=api_headers();jobs={}
    for row in f.itertuples():
        for leg in ['entry','exit']:
            ts=getattr(row,leg+'_ts')
            if ts<row.session_close:jobs[(row.symbol,ts)]=row.session_close
    errors=[];quotes={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        batched='--batch' in sys.argv
        if batched:
            groups={}
            for (s,t),close in jobs.items():groups.setdefault((t,close),[]).append(s)
            print('BATCHED_ENDPOINTS',len(jobs),'windows',len(groups),'timestamp groups',flush=True)
            futures={pool.submit(fetch_group,symbols,t,close,headers):[(s,t) for s in symbols] for (t,close),symbols in groups.items()}
        else:futures={pool.submit(fetch,s,t,close,headers):[(s,t)] for (s,t),close in jobs.items()}
        for i,future in enumerate(as_completed(futures)):
            keys=futures[future]
            try:
                result=future.result()
                if batched:
                    for s,t in keys:quotes[(s,t)]=result[s]
                else:quotes[keys[0]]=result
            except Exception as exc:
                for s,t in keys:errors.append({'symbol':s,'ts':t.isoformat(),'error':type(exc).__name__,'http_code':getattr(exc,'code',None)})
            if (i+1)%25==0:print('QUOTES',i+1,len(futures),'groups' if batched else 'windows','errors',len(errors),flush=True)
    if errors:
        remaining=[]
        for err in errors:
            key=(err['symbol'],pd.Timestamp(err['ts']))
            try:quotes[key]=fetch(key[0],key[1],jobs[key],headers)
            except Exception as exc:remaining.append(err|{'error':type(exc).__name__,'http_code':getattr(exc,'code',None)})
        errors=remaining
    rows=[]
    for row in f.itertuples():
        for latency in ([25,100,250] if deep or frontier or structure or broad else [0,100,250]):
            ea=row.entry_ts+pd.Timedelta(milliseconds=latency);xa=row.exit_ts+pd.Timedelta(milliseconds=latency)
            ee=min(ea+pd.Timedelta(seconds=60),row.session_close-pd.Timedelta(milliseconds=1));xe=min(xa+pd.Timedelta(seconds=60),row.session_close-pd.Timedelta(milliseconds=1))
            entry,entry_age=path(quotes.get((row.symbol,row.entry_ts),pd.DataFrame(columns=['ns','bid','ask','bs','az'])),ea,ee)
            exitq,exit_age=path(quotes.get((row.symbol,row.exit_ts),pd.DataFrame(columns=['ns','bid','ask','bs','az'])),xa,xe)
            for bps in LEVELS:
                el=row.entry_price*(1+row.side*bps/10000);xl=row.exit_price*(1-row.side*bps/10000)
                hit=entry[entry.ask<=el] if row.side==1 else entry[entry.bid>=el]
                exit_hit=exitq[exitq.bid>=xl] if row.side==1 else exitq[exitq.ask<=xl]
                entry_ok=len(hit)>0 and ea<row.session_close;limit_exit=entry_ok and len(exit_hit)>0 and xa<row.session_close
                forced=entry_ok and not limit_exit and len(exitq)>0 and xa<row.session_close
                covered=len(entry)>0 and (not entry_ok or (len(exitq)>0 and xa<row.session_close))
                px=xl if limit_exit else (float(exitq.iloc[-1].bid if row.side==1 else exitq.iloc[-1].ask) if forced else np.nan)
                ret=(px/el-1 if row.side==1 else 1-px/el) if entry_ok and np.isfinite(px) else (0.0 if not entry_ok and len(entry)>0 else np.nan)
                rows.append({'trade_id':row.trade_id,'candidate':row.candidate,'subset':row.subset,'slots':row.slots,'session_date':row.session_date,'symbol':row.symbol,'latency_ms':latency,'bps_per_side':bps,'entry_reference':row.entry_price,'exit_reference':row.exit_price,'entry_limit':el,'exit_limit':xl,'entry_attained':entry_ok,'exit_attained':limit_exit,'forced_exit':forced,'covered':covered,'return':ret,'entry_quote_age_ms':entry_age,'exit_quote_age_ms':exit_age,'entry_attainment_wait_ms':max(0,(int(hit.ns.iloc[0])-ea.value)/1e6) if entry_ok else np.nan,'entry_spread_bps':(float(entry.ask.iloc[0])/float(entry.bid.iloc[0])-1)*10000 if len(entry) else np.nan})
    detail=pd.DataFrame(rows)
    if population:
        detail=detail.merge(f[['trade_id','signal_id','month','liq_band','price_band','population_weight','liquidity_rank']],on='trade_id',validate='many_to_one')
    detail.to_parquet(QOUT/'quote_detail.parquet',index=False);summary=[]
    for key,g in detail.groupby(['candidate','subset','slots','latency_ms','bps_per_side']):
        summary.append(dict(zip(['candidate','subset','slots','latency_ms','bps_per_side'],key))|{'attempts':len(g),'covered_attempts':int(g.covered.sum()),'entries':int(g.entry_attained.sum()),'limit_exits':int(g.exit_attained.sum()),'forced_exits':int(g.forced_exit.sum()),'mean_bps_per_attempt':g['return'].mean()*10000,'mean_bps_per_fill':g.loc[g.entry_attained,'return'].mean()*10000,'sample_additive_account_return':g['return'].sum()/key[2],'median_arrival_spread_bps':g.entry_spread_bps.median()})
    s=pd.DataFrame(summary);s.to_csv(QOUT/'quote_grid.csv',index=False);s.to_parquet(QOUT/'quote_grid.parquet',index=False)
    if population:
        s['sample_additive_account_return']=np.nan
        s.to_csv(QOUT/'quote_grid.csv',index=False);s.to_parquet(QOUT/'quote_grid.parquet',index=False)
    (QOUT/'coverage.json').write_text(json.dumps({'windows':len(jobs),'errors':errors,'sample_attempts':len(f),'full_frozen_schedule':full_factor or deep_full or frontier_full or broad_full,'latencies_ms':[25,100,250] if deep or frontier or structure or broad else [0,100,250],'selected_within_discovery':True,'depth_capacity_validated':False},indent=2))
    print(s[s.latency_ms==100].to_string(index=False),flush=True)

if __name__=='__main__':main()
