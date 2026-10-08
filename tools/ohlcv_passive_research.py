"""Reopen execution-sensitive HF leads with tape-confirmed passive-fill brackets."""
import json,time,argparse
from pathlib import Path
from urllib.request import Request
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor,as_completed
import numpy as np
import pandas as pd
import new_intraday_quotes as transport
from fresh_overnight_quote_replay import api_headers
from ohlcv_discovery_research import OUT
from ohlcv_quote_research import round_limit

DEST=OUT/'passive_reopen'
ANCHOR='close'
INVERT=False

def freeze():
    DEST.mkdir(exist_ok=True);(DEST/'trades').mkdir(exist_ok=True)
    frames=[]
    for folder,rules in [('fast_specialist_quotes',['S003','S011','S030']),('broad_quote_paths',['R005'])]:
        z=pd.read_parquet(OUT/folder/'frozen_attempts.parquet');z=z[z.rule.isin(rules)].copy();z['quote_source']=str(OUT/folder/'quotes');frames.append(z)
    f=pd.concat(frames,ignore_index=True);f['trade_id']=np.arange(len(f));f.to_parquet(DEST/'frozen_attempts.parquet',index=False)
    (DEST/'CONTRACT.json').write_text(json.dumps({'discovery_only':True,'sealed_access':False,'internal_holdouts':False,'signals':'Previously frozen chronological full-year attempts including bar misses; no outcome resampling','offsets':[-1,0,1,2,3,4,5],'latency_ms':[100,250],'fill_brackets':['opposite_NBBO_cross','eligible_lit_trade_strictly_through_limit','eligible_lit_trade_at_or_through_limit_queue_optimistic','passive_entry_cross_only_exit'],'eligible_trade_conditions':'Regular sale @ or CTA blank, intermarket sweep F and odd-lot I; exclude other conditions and FINRA D or market-independent E','queue_size_guaranteed':False,'book_filter':'Last known valid book within 30 seconds; optional fixed signed top-book imbalance >0 known at activation','sources':['https://arxiv.org/abs/1512.03492','https://arxiv.org/abs/1011.6402','https://arxiv.org/abs/2409.12721','https://docs.alpaca.markets/us/reference/stocktrades-1']},indent=2))
    print('FROZEN_ATTEMPTS',len(f),flush=True)

def fetch(symbol,ts,headers):
    dest=DEST/'trades'/f"{symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet"
    if dest.exists():return pd.read_parquet(dest)
    records=[];token=None
    while True:
        params=dict(symbols=symbol,start=ts.isoformat(),end=(ts+pd.Timedelta(seconds=60.25)).isoformat(),feed='sip',sort='asc',limit=10000,asof=ts.strftime('%Y-%m-%d'))
        if token:params['page_token']=token
        for attempt in range(4):
            try:
                with transport.paced_request(Request('https://data.alpaca.markets/v2/stocks/trades?'+urlencode(params),headers=headers)) as response:p=json.load(response)
                break
            except Exception:
                if attempt==3:raise
                time.sleep(2**attempt)
        for x in p.get('trades',{}).get(symbol,[]):
            conditions=x.get('c',[]);eligible=set(conditions).issubset({'@',' ','F','I'}) and x.get('x') not in {'D','E'} and x['s']>0 and x['p']>0
            records.append(dict(ns=pd.Timestamp(x['t']).value,price=float(x['p']),size=int(x['s']),exchange=x.get('x'),conditions=json.dumps(conditions),eligible=eligible))
        token=p.get('next_page_token')
        if not token:break
    t=pd.DataFrame(records,columns=['ns','price','size','exchange','conditions','eligible']);t.to_parquet(dest,index=False);return t

def book_at(q,ns):
    i=np.searchsorted(q.ns.to_numpy(),ns,side='right')-1
    if i<0:return None
    b=q.iloc[i]
    if ns-b.ns>30e9 or b.bid<=0 or b.ask<b.bid or b.bs<=0 or b.az<=0:return None
    return b

def arrival_gates(q,start,latency,side):
    clock=start.value+latency*1_000_000;arrival=book_at(q,clock)
    imbalance=side*(arrival.bs-arrival.az)/(arrival.bs+arrival.az) if arrival is not None else np.nan
    flow=q[(q.ns>clock-5_000_000_000)&(q.ns<=clock)].copy();ofi=np.nan
    if len(flow)>=2:
        prior=flow.shift();valid=(flow.bid>0)&(flow.ask>=flow.bid)&(flow.bs>0)&(flow.az>0)
        pairs=valid&valid.shift(fill_value=False)
        events=(flow.bid>=prior.bid)*flow.bs-(flow.bid<=prior.bid)*prior.bs-(flow.ask<=prior.ask)*flow.az+(flow.ask>=prior.ask)*prior.az
        if pairs.any():ofi=side*events[pairs].sum()/(flow.loc[valid,'bs']+flow.loc[valid,'az']).mean()
    return dict(signed_arrival_imbalance=imbalance,signed_arrival_ofi_5s=ofi)

def hit(q,t,start,latency,limit,buy,mode):
    activation=start.value+latency*1_000_000;expiry=start.value+60_000_000_000
    current=book_at(q,activation);hits=[]
    quantity=100 if mode=='queue100' else 1
    unit=100 if start.strftime('%Y-%m-%d')<'2025-11-03' else 1
    if current is not None and (current.ask<=limit if buy else current.bid>=limit) and float(current.az if buy else current.bs)*unit>=quantity:hits.append(activation)
    z=q[(q.ns>activation)&(q.ns<expiry)&(q.bid>0)&(q.ask>=q.bid)&(q.bs>0)&(q.az>0)]
    z=z[z.ask<=limit] if buy else z[z.bid>=limit]
    if mode in ['queue1','queue100']:z=z[(z.az if buy else z.bs)*unit>=quantity]
    if len(z):hits.append(int(z.ns.iloc[0]))
    if mode in ['queue1','queue100']:
        own=current.bid if current is not None and buy else current.ask if current is not None else np.nan
        # Full initial displayed queue ahead, no cancellation credit. Hidden queue,
        # venue allocation and depth behind the best price remain unidentified.
        ahead=(float(current.bs if buy else current.az)*unit if abs(limit-own)<1e-8 else 0. if (limit>own if buy else limit<own) else np.inf) if current is not None else np.inf
        volume=0
        z=t[(t.ns>=activation)&(t.ns<expiry)&t.eligible]
        z=z[z.price<=limit+1e-8] if buy else z[z.price>=limit-1e-8]
        for x in z.itertuples():
            state=book_at(q,x.ns)
            if state is None or not (x.price<=state.bid+1e-8 if buy else x.price>=state.ask-1e-8):continue
            volume+=x.size
            if volume>=ahead+quantity:hits.append(x.ns);break
        return min(hits) if hits else 0
    if mode!='cross':
        z=t[(t.ns>=activation)&(t.ns<expiry)&t.eligible]
        z=z[z.price<limit-1e-8] if buy and mode=='through' else z[z.price>limit+1e-8] if not buy and mode=='through' else z[z.price<=limit+1e-8] if buy else z[z.price>=limit-1e-8]
        # A print must be compatible with contemporaneous contra-side aggression.
        for x in z.itertuples():
            b=book_at(q,x.ns)
            if b is not None and (x.price<=b.bid+1e-8 if buy else x.price>=b.ask-1e-8):hits.append(x.ns);break
    return min(hits) if hits else 0

def replay():
    f=pd.read_parquet(DEST/'frozen_attempts.parquet');headers=api_headers();jobs=set()
    if INVERT:f['side']=-f.side
    if 'quote_source' not in f:f['quote_source']=str(DEST/'quotes')
    for z in f.itertuples():jobs.update([(z.symbol,z.entry_ts),(z.symbol,z.exit_ts)])
    tape={};errors=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(fetch,s,ts,headers):(s,ts) for s,ts in jobs}
        for i,v in enumerate(as_completed(futures)):
            try:tape[futures[v]]=v.result()
            except Exception as e:errors.append({'window':str(futures[v]),'error':type(e).__name__})
            if (i+1)%40==0:print('TAPE_WINDOWS',i+1,len(jobs),'ERRORS',len(errors),flush=True)
    assert not errors,errors
    for t in tape.values():
        t['eligible']=t.conditions.map(lambda c:set(json.loads(c)).issubset({'@',' ','F','I'}))&~t.exchange.isin(['D','E'])&(t['size']>0)&(t.price>0)
    records=[]
    for z in f.itertuples():
        qe=pd.read_parquet(Path(z.quote_source)/f"{z.symbol}_{z.entry_ts.strftime('%Y%m%dT%H%M%S')}.parquet").sort_values('ns')
        qx=pd.read_parquet(Path(z.quote_source)/f"{z.symbol}_{z.exit_ts.strftime('%Y%m%dT%H%M%S')}.parquet").sort_values('ns')
        te=tape[z.symbol,z.entry_ts];tx=tape[z.symbol,z.exit_ts]
        for lat in [100,250]:
            arrival=book_at(qe,z.entry_ts.value+lat*1_000_000);imb=z.side*(arrival.bs-arrival.az)/(arrival.bs+arrival.az) if arrival is not None else np.nan
            clock=z.entry_ts.value+lat*1_000_000
            flow=qe[(qe.ns>clock-5_000_000_000)&(qe.ns<=clock)&(qe.bid>0)&(qe.ask>=qe.bid)&(qe.bs>0)&(qe.az>0)]
            if len(flow)>=2:
                prior=flow.shift();events=(flow.bid>=prior.bid)*flow.bs-(flow.bid<=prior.bid)*prior.bs-(flow.ask<=prior.ask)*flow.az+(flow.ask>=prior.ask)*prior.az
                ofi=z.side*events.iloc[1:].sum()/(flow.bs+flow.az).mean()
            else:ofi=np.nan
            for b in [-1,0,1,2,3,4,5]:
                exit_book=book_at(qx,z.exit_ts.value+lat*1_000_000)
                er=(arrival.bid if z.side==1 else arrival.ask) if ANCHOR=='ownquote' and arrival is not None else z.entry_reference
                xr=(exit_book.ask if z.side==1 else exit_book.bid) if ANCHOR=='ownquote' and exit_book is not None else z.exit_reference
                el=round_limit(er*(1+z.side*b/1e4),z.side==1);xl=round_limit(xr*(1-z.side*b/1e4),z.side==-1)
                for mode in ['cross','through','touch','through_exit_cross','touch_exit_cross','queue1','queue100']:
                    en=hit(qe,te,z.entry_ts,lat,el,z.side==1,mode.split('_')[0]) if arrival is not None else 0
                    xn=hit(qx,tx,z.exit_ts,lat,xl,z.side==-1,'cross' if '_exit_cross' in mode else mode) if en else 0
                    forced=book_at(qx,z.exit_ts.value+60_200_000_000)
                    covered=arrival is not None and (not en or ((ANCHOR!='ownquote' or exit_book is not None) and (bool(xn) or forced is not None)))
                    price=xl if xn else float(forced.bid if z.side==1 else forced.ask) if forced is not None else np.nan
                    ret=z.side*(price/el-1) if en else 0.
                    marks={}
                    for seconds in [5,30]:
                        mark=book_at(qe,en+seconds*1_000_000_000) if en and en+seconds*1_000_000_000<=z.entry_ts.value+60_250_000_000 else None
                        marks[f'mid_markout_{seconds}s_bps']=z.side*((mark.bid+mark.ask)/2/el-1)*1e4 if mark is not None else np.nan
                    exit_ns=xn if xn else z.exit_ts.value+60_200_000_000
                    eb=book_at(qe,en) if en else None;xb=book_at(qx,exit_ns) if en else None
                    mid_move=z.side*np.log(((xb.bid+xb.ask)/2)/((eb.bid+eb.ask)/2))*1e4 if eb is not None and xb is not None else np.nan
                    capture=z.side*np.log(((eb.bid+eb.ask)/2)/el)*1e4+z.side*np.log(price/((xb.bid+xb.ask)/2))*1e4 if eb is not None and xb is not None else np.nan
                    records.append(dict(trade_id=z.trade_id,rule=z.rule,symbol=z.symbol,session_date=z.session_date,side=z.side,offset_bps=b,latency_ms=lat,fill_model=mode,covered=covered,filled=bool(en),exit_limit_hit=bool(xn),trade_return=ret if covered else np.nan,signed_arrival_imbalance=imb,signed_arrival_ofi_5s=ofi,entry_ns=en,mid_move_log_bps=mid_move,execution_capture_log_bps=capture,**marks))
    prefix=('inverted_' if INVERT else '')+('' if ANCHOR=='close' else 'ownquote_')
    d=pd.DataFrame(records);d['anchor']=ANCHOR;d.to_parquet(DEST/(prefix+'passive_detail.parquet'),index=False);rows=[]
    for gate in ['all','favorable_imbalance','favorable_flow','favorable_both']:
        selected=d if gate=='all' else d[d.signed_arrival_imbalance>0] if gate=='favorable_imbalance' else d[d.signed_arrival_ofi_5s>0] if gate=='favorable_flow' else d[(d.signed_arrival_imbalance>0)&(d.signed_arrival_ofi_5s>0)]
        for key,g in selected.groupby(['rule','latency_ms','offset_bps','fill_model']):
            a=g[g.covered];fills=a[a.filled];m=a.groupby(a.session_date.str[:7]).trade_return.sum()
            rows.append(dict(zip(['rule','latency_ms','offset_bps','fill_model'],key))|dict(gate=gate,attempts=len(g),covered=len(a),fills=len(fills),mean_bps_per_attempt=a.trade_return.mean()*1e4,mean_bps_per_fill=fills.trade_return.mean()*1e4,sum_return=a.trade_return.sum(),without_best3_fill_return=a.trade_return.sum()-fills.trade_return.nlargest(3).sum(),positive_months=int((m>0).sum()),months=len(m),mid_markout_5s_bps=fills.mid_markout_5s_bps.mean(),mid_markout_30s_bps=fills.mid_markout_30s_bps.mean(),mid_move_log_bps=fills.mid_move_log_bps.mean(),execution_capture_log_bps=fills.execution_capture_log_bps.mean()))
    result=pd.DataFrame(rows);result.to_csv(DEST/(prefix+'passive_grid.csv'),index=False)
    (DEST/(prefix+'COMPLETE.json')).write_text(json.dumps({'attempts':len(f),'tape_windows':len(jobs),'errors':errors,'models':7,'anchor':ANCHOR,'inverted_orientation':INVERT,'anchor_contract':'close = original completed last trade close; ownquote = known activation bid for buys / ask for sells, including exits','trade_condition_audit':'Both CTA blank and UTP @ regular sale supported; nonstandard/late/derivative prints excluded','queue_proxy':'1/100 shares behind full initial best-price displayed queue; no cancellation credit; all eligible lit prints pooled across venues, so not venue-exact queue proof; worse-than-best depth unknown','quote_size_units':'Round lots x100 before 2025-11-03, shares thereafter; AMCR below $250 remains 100-share round lot','quote_size_source':'https://docs.alpaca.markets/us/v1.1/changelog/marketdata-bid-and-ask-size-display-change','quote_queue_capacity_proven':False,'annual_performance':False,'sealed_access':False},indent=2))
    print(result[(result.latency_ms==100)&(result.gate=='all')&(result.offset_bps.isin([-1,0,1]))].to_string(index=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['freeze','replay']);p.add_argument('--probe-name',default='passive_reopen');p.add_argument('--anchor',choices=['close','ownquote'],default='close');p.add_argument('--invert-signals',action='store_true');a=p.parse_args();assert '/' not in a.probe_name and '\\' not in a.probe_name;DEST=OUT/a.probe_name;ANCHOR=a.anchor;INVERT=a.invert_signals;globals()[a.stage]()
