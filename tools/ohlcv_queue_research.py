"""Venue-aware queue-position sensitivities, not asserted live-fill proof."""
import json,time,argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from urllib.request import Request
from urllib.parse import urlencode
import numpy as np
import pandas as pd
from ohlcv_discovery_research import OUT
from ohlcv_passive_research import book_at,arrival_gates
from ohlcv_quote_research import round_limit
from fresh_overnight_quote_replay import api_headers
import new_intraday_quotes as transport

DEST=OUT/'hf_passive_expansion'
INVERT=False
RULES=None
ACQUIRE_ONLY=False

def fetch(symbol,start,headers):
    path=DEST/'venue_quotes'/f"{symbol}_{start.strftime('%Y%m%dT%H%M%S')}.parquet"
    if path.exists():return pd.read_parquet(path)
    rows=[];token=None
    while True:
        params=dict(symbols=symbol,start=(start-pd.Timedelta(seconds=5)).isoformat(),end=(start+pd.Timedelta(seconds=60.25)).isoformat(),feed='sip',sort='asc',limit=10000,asof=start.strftime('%Y-%m-%d'))
        if token:params['page_token']=token
        for attempt in range(4):
            try:
                with transport.paced_request(Request('https://data.alpaca.markets/v2/stocks/quotes?'+urlencode(params),headers=headers)) as response:p=json.load(response)
                break
            except Exception:
                if attempt==3:raise
                time.sleep(2**attempt)
        rows.extend([dict(ns=pd.Timestamp(x['t']).value,bid=float(x['bp']),ask=float(x['ap']),bs=float(x['bs']),az=float(x['as']),bx=x['bx'],ax=x['ax']) for x in p.get('quotes',{}).get(symbol,[])])
        token=p.get('next_page_token')
        if not token:break
    q=pd.DataFrame(rows,columns=['ns','bid','ask','bs','az','bx','ax'])
    if not len(q[q.ns<=start.value]):
        params=dict(symbols=symbol,start=(start-pd.Timedelta(minutes=5)).isoformat(),end=start.isoformat(),feed='sip',sort='desc',limit=1,asof=start.strftime('%Y-%m-%d'))
        with transport.paced_request(Request('https://data.alpaca.markets/v2/stocks/quotes?'+urlencode(params),headers=headers)) as response:p=json.load(response)
        for x in p.get('quotes',{}).get(symbol,[]):q=pd.concat([q,pd.DataFrame([dict(ns=pd.Timestamp(x['t']).value,bid=float(x['bp']),ask=float(x['ap']),bs=float(x['bs']),az=float(x['as']),bx=x['bx'],ax=x['ax'])])],ignore_index=True)
    q=q.sort_values('ns').drop_duplicates('ns',keep='last');q.to_parquet(path,index=False);return q

def prepare(q,t,start,latency,buy,anchor,offset,ttl_seconds=60):
    activation=start.value+latency*1_000_000;expiry=start.value+int(ttl_seconds*1e9);arrival=book_at(q,activation)
    if arrival is None:return None
    limit=round_limit(anchor*(1+(1 if buy else -1)*offset/1e4),buy)
    unit=100 if start.strftime('%Y-%m-%d')<'2025-11-03' else 1
    own=float(arrival.bid if buy else arrival.ask);venue=str(arrival.bx if buy else arrival.ax);depth=float(arrival.bs if buy else arrival.az)*unit
    ahead=depth if abs(own-limit)<1e-8 else 0. if (limit>own if buy else limit<own) else np.inf
    tq=t[(t.ns>=activation)&(t.ns<expiry)&t.eligible].copy()
    # Resolve contra-side classification from the quote strictly before the print;
    # equal-timestamp quote/trade sequencing is unidentified and cannot add credit.
    qns=q.ns.to_numpy();idx=np.searchsorted(qns,tq.ns.to_numpy(),side='left')-1;ok=idx>=0;qq=q.iloc[np.maximum(idx,0)]
    prices=tq.price.to_numpy();valid=(qq.bid.to_numpy()>0)&(qq.ask.to_numpy()>=qq.bid.to_numpy())&(qq.bs.to_numpy()>0)&(qq.az.to_numpy()>0)&(tq.ns.to_numpy()-qq.ns.to_numpy()<=30e9)
    contra=prices<=qq.bid.to_numpy()+1e-8 if buy else prices>=qq.ask.to_numpy()-1e-8
    tq=tq[ok&valid&contra&(tq.exchange.to_numpy()==venue)&(prices<=limit+1e-8 if buy else prices>=limit-1e-8)]
    events=[(int(x.ns),1,float(x.price),float(x.size),str(x.exchange)) for x in tq.itertuples()]
    for x in q[(q.ns>activation)&(q.ns<expiry)].itertuples():
        events.append((int(x.ns),0,float(x.bid if buy else x.ask),float(x.bs if buy else x.az)*unit,str(x.bx if buy else x.ax)))
    # Trade first on equal timestamps so its quantity cannot also be credited
    # as a quote cancellation at that timestamp.
    events.sort(key=lambda x:(x[0],-x[1]))
    # Keep quote crossings separately; marketable-price evidence remains a proxy
    # for a live routed resting order, not an assertion about protected odd lots.
    cross=[]
    if arrival.ask<=limit if buy else arrival.bid>=limit:cross.append((activation,float(arrival.az if buy else arrival.bs)*unit))
    for x in q[(q.ns>activation)&(q.ns<expiry)&(q.bid>0)&(q.ask>=q.bid)&(q.bs>0)&(q.az>0)].itertuples():
        if x.ask<=limit if buy else x.bid>=limit:cross.append((x.ns,float(x.az if buy else x.bs)*unit))
    return dict(limit=limit,venue=venue,ahead=ahead,initial_depth=depth,initial_price=own,events=events,cross=cross)

def queue_hit(prepared,quantity,model):
    if prepared is None:return 0
    hits=[ns for ns,size in prepared['cross'] if size>=quantity];front=prepared['ahead'];depth=prepared['initial_depth'];last_price=prepared['initial_price'];continuous=True;traded=0.
    limit=prepared['limit'];venue=prepared['venue']
    for ns,kind,price,size,event_venue in prepared['events']:
        if kind==1:
            front-=size;traded+=size
            if front<=-quantity:hits.append(ns);break
        else:
            at_price=event_venue==venue and abs(price-limit)<1e-8
            if at_price:
                if continuous and abs(last_price-limit)<1e-8 and np.isfinite(front):
                    cancel=max(0.,depth-size-traded)
                    fraction=0. if model=='risk_averse' else min(1.,max(0.,front)/max(depth,1.)) if model=='uniform' else 1.
                    front=max(0.,front-fraction*cancel)
                    # Even tail-only cancellations cannot leave queue ahead
                    # larger than the remaining displayed level.
                    front=min(front,size)
                depth=size;last_price=price;traded=0.;continuous=True
            else:
                continuous=False;traded=0.;last_price=price
    return min(hits) if hits else 0

def main():
    (DEST/'venue_quotes').mkdir(exist_ok=True);f=pd.read_parquet(DEST/'frozen_attempts.parquet')
    if RULES:f=f[f.rule.isin(RULES)].copy()
    if INVERT:f['side']=-f.side
    headers=api_headers();jobs={(z.symbol,ts) for z in f.itertuples() for ts in [z.entry_ts,z.exit_ts]};quotes={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(fetch,s,ts,headers):(s,ts) for s,ts in jobs}
        for i,v in enumerate(as_completed(futures)):
            quotes[futures[v]]=v.result()
            if (i+1)%40==0:print('VENUE_WINDOWS',i+1,len(jobs),flush=True)
    if ACQUIRE_ONLY:
        (DEST/'quotes').mkdir(exist_ok=True)
        for (symbol,ts),q in quotes.items():q.to_parquet(DEST/'quotes'/f"{symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet",index=False)
        (DEST/'VENUE_ACQUIRED.json').write_text(json.dumps({'windows':len(jobs),'attempts':len(f),'sealed_access':False,'metadata':'Bid/ask venue preserved alongside complete quote path; same cache feeds passive and queue replay'},indent=2));print('VENUE_ACQUIRED',len(jobs),flush=True);return
    records=[]
    for z in f.itertuples():
        qe=quotes[z.symbol,z.entry_ts];qx=quotes[z.symbol,z.exit_ts]
        te=pd.read_parquet(DEST/'trades'/f"{z.symbol}_{z.entry_ts.strftime('%Y%m%dT%H%M%S')}.parquet");tx=pd.read_parquet(DEST/'trades'/f"{z.symbol}_{z.exit_ts.strftime('%Y%m%dT%H%M%S')}.parquet")
        for t in [te,tx]:t['eligible']=t.conditions.map(lambda c:set(json.loads(c)).issubset({'@',' ','F','I'}))&~t.exchange.isin(['D','E'])&(t['size']>0)&(t.price>0)
        for lat in [100,250]:
            ea=book_at(qe,z.entry_ts.value+lat*1_000_000);xa=book_at(qx,z.exit_ts.value+lat*1_000_000);forced=book_at(qx,z.exit_ts.value+60_200_000_000)
            gate_values=arrival_gates(qe,z.entry_ts,lat,z.side)
            for anchor in ['close','ownquote']:
                er=z.entry_reference if anchor=='close' or ea is None else float(ea.bid if z.side==1 else ea.ask)
                xr=z.exit_reference if anchor=='close' or xa is None else float(xa.ask if z.side==1 else xa.bid)
                for offset in [-1,0,1,2,3,4,5]:
                    ep=prepare(qe,te,z.entry_ts,lat,z.side==1,er,offset);xp=prepare(qx,tx,z.exit_ts,lat,z.side==-1,xr,offset)
                    for quantity in [1,100]:
                        for model in ['risk_averse','uniform','all_front']:
                            en=queue_hit(ep,quantity,model);xn=queue_hit(xp,quantity,model) if en else 0
                            unit=100 if z.session_date<'2025-11-03' else 1
                            force_sized=forced is not None and float(forced.bs if z.side==1 else forced.az)*unit>=quantity
                            covered=ea is not None and (not en or ((anchor!='ownquote' or xa is not None) and (bool(xn) or force_sized)))
                            price=xp['limit'] if xn else float(forced.bid if z.side==1 else forced.ask) if force_sized else np.nan
                            ret=z.side*(price/ep['limit']-1) if en else 0.
                            records.append(dict(trade_id=z.trade_id,rule=z.rule,session_date=z.session_date,symbol=z.symbol,latency_ms=lat,anchor=anchor,offset_bps=offset,quantity=quantity,queue_model=model,covered=covered,filled=bool(en),exit_limit_hit=bool(xn),trade_return=ret if covered else np.nan,entry_ns=en,entry_venue=ep['venue'] if ep else None,exit_venue=xp['venue'] if xp else None,**gate_values))
    prefix='inverted_' if INVERT else ''
    d=pd.DataFrame(records)
    d.to_parquet(DEST/(prefix+'venue_queue_detail.parquet'),index=False);rows=[]
    for gate in ['all','favorable_flow','favorable_imbalance']:
        selected=d if gate=='all' else d[d.signed_arrival_ofi_5s>0] if gate=='favorable_flow' else d[d.signed_arrival_imbalance>0]
        for key,g in selected.groupby(['rule','latency_ms','anchor','offset_bps','quantity','queue_model']):
            a=g[g.covered];fills=a[a.filled];m=a.groupby(a.session_date.str[:7]).trade_return.sum()
            rows.append(dict(zip(['rule','latency_ms','anchor','offset_bps','quantity','queue_model'],key))|dict(gate=gate,attempts=len(g),covered=len(a),fills=len(fills),mean_bps_per_attempt=a.trade_return.mean()*1e4,mean_bps_per_fill=fills.trade_return.mean()*1e4,sample_additive_return=a.trade_return.sum(),without_best3_fills=a.trade_return.sum()-fills.trade_return.nlargest(3).sum(),positive_months=int((m>0).sum()),months=len(m)))
    result=pd.DataFrame(rows);result.to_csv(DEST/(prefix+'venue_queue_grid.csv'),index=False)
    (DEST/(prefix+'VENUE_QUEUE_COMPLETE.json')).write_text(json.dumps({'attempts':len(f),'windows':len(jobs),'inverted_orientation':INVERT,'rules':RULES,'sealed_access':False,'annual_performance':False,'models':['risk_averse_tail_cancel_with_remaining_depth_cap','uniform_front_cancel_probability','all_front_cancellation_upper_bound'],'venue_matched_prints':True,'cancellation_credit':'Only continuous same selected venue/price; subtract executed volume to avoid double count; reset credit after quote venue/price changes','trade_quote_ties':'Classify using strictly prior quote','historical_quote_unit_change_handled':True,'limitations':['SIP top-of-book lacks order identities and hidden queue','Venue disappears from NBBO: no inferred cancellation credit','Small counterfactual orders and no impact','NBBO crossing is modeled routed attainability, not protected odd-lot priority','No borrow or fee deduction'],'queue_reference':'https://hftbacktest.readthedocs.io/en/latest/order_fill.html'},indent=2))
    print(result[(result.latency_ms==100)&(result.offset_bps==0)&(result.gate=='all')].to_string(index=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--probe-name',default='hf_passive_expansion');p.add_argument('--rules',nargs='*');p.add_argument('--invert-signals',action='store_true');p.add_argument('--acquire-only',action='store_true');a=p.parse_args();assert '/' not in a.probe_name and '\\' not in a.probe_name;DEST=OUT/a.probe_name;INVERT=a.invert_signals;RULES=a.rules;ACQUIRE_ONLY=a.acquire_only;main()
