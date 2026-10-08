"""Bounded full NBBO paths for resting take-profit after confirmed VWAP entries."""
import json
from concurrent.futures import ThreadPoolExecutor,as_completed
import pandas as pd
import numpy as np
import new_intraday_quotes as q
from fresh_overnight_quote_replay import api_headers
from new_intraday_research import OUT

D=OUT/'vwap_deep/quote_takeprofit'

def main():
    D.mkdir(exist_ok=True);(D/'quotes').mkdir(exist_ok=True);q.QOUT=D
    original=pd.read_parquet(OUT/'vwap_deep/quote_full_timed30/frozen_attempts.parquet')
    pieces=[]
    for _,g in original.groupby('month'):
        g=g.sort_values(['session_date','minute']);pieces.append(g.iloc[np.unique(np.linspace(0,len(g)-1,min(3,len(g)),dtype=int))])
    f=pd.concat(pieces).reset_index(drop=True)
    bars=pd.read_parquet(OUT/'vwap_deep/paths.parquet');paths={k:g.set_index('offset') for k,g in bars.groupby('signal_id')}
    jobs={};plans=[]
    for row in f.itertuples():
        b=paths[row.signal_id];hard=row.entry_ts+pd.Timedelta(minutes=10);hard_price=float(b.loc[10,'close'])
        for bps in q.LEVELS:
            el=row.entry_price*(1+bps/10000)
            entry_path=pd.read_parquet(OUT/'vwap_deep/quote_full_timed30/quotes'/f"{row.symbol}_{row.entry_ts.strftime('%Y%m%dT%H%M%S')}.parquet")
            arrival=row.entry_ts+pd.Timedelta(milliseconds=100);ep,_=q.path(entry_path,arrival,arrival+pd.Timedelta(seconds=60));hit=ep[ep.ask<=el]
            filled=len(hit)>0;active=max(arrival.value,int(hit.ns.iloc[0]))+100_000_000 if filled else None
            for tp in [10,20,40]:
                limit=row.entry_price*(1+tp/10000)*(1-bps/10000)
                # Inspect every minute of these 36 sampled attempts: an executable
                # bid can touch a target without a matching trade high.
                mins=list(range(1,11)) if filled else []
                windows=[]
                for m in mins:
                    stamp=row.entry_ts+pd.Timedelta(minutes=int(m)-1);windows.append(stamp);jobs[(row.symbol,stamp)]=row.session_close
                if filled:jobs[(row.symbol,hard)]=row.session_close
                plans.append({'trade_id':row.trade_id,'symbol':row.symbol,'session_date':row.session_date,'bps':bps,'tp':tp,'el':el,'limit':limit,'filled':filled,'active':active,'windows':windows,'hard':hard,'hard_price':hard_price,'close':row.session_close})
    quotes={};errors=[];headers=api_headers()
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(q.fetch,s,t,close,headers):(s,t) for (s,t),close in jobs.items()}
        for i,future in enumerate(as_completed(futures)):
            key=futures[future]
            try:quotes[key]=future.result()
            except Exception as exc:errors.append({'symbol':key[0],'ts':key[1].isoformat(),'type':type(exc).__name__})
            if (i+1)%25==0:print('TP_WINDOWS',i+1,len(jobs),flush=True)
    unresolved=[]
    for e in errors:
        key=e['symbol'],pd.Timestamp(e['ts'])
        try:quotes[key]=q.fetch(*key,jobs[key],headers)
        except Exception:unresolved.append(e)
    rows=[]
    for p in plans:
        covered=True;tp_hit=False;forced=False;hard_limit=False;ret=0.
        if p['filled']:
            candidates=[]
            for stamp in p['windows']:
                z=quotes.get((p['symbol'],stamp))
                if z is None:covered=False;continue
                z,_=q.path(z,pd.Timestamp(p['active'],tz='UTC'),p['hard']+pd.Timedelta(milliseconds=100))
                # Include the standing quote at activation, then updates. Later
                # windows' prior quotes belong to the already observed history.
                z=z[(z.ns< p['hard'].value+100_000_000)]
                if len(z):candidates.append(z)
            merged=pd.concat(candidates).sort_values('ns') if candidates else pd.DataFrame(columns=['bid'])
            tp_hit=bool(len(merged) and (merged.bid>=p['limit']).any())
            if tp_hit:px=p['limit']
            else:
                z=quotes.get((p['symbol'],p['hard']))
                if z is None:covered=False;px=np.nan
                else:
                    arrival=p['hard']+pd.Timedelta(milliseconds=100);hp,_=q.path(z,arrival,min(arrival+pd.Timedelta(seconds=60),p['close']-pd.Timedelta(milliseconds=1)))
                    hlimit=p['hard_price']*(1-p['bps']/10000);hard_limit=bool(len(hp) and (hp.bid>=hlimit).any())
                    forced=bool(len(hp) and not hard_limit);px=hlimit if hard_limit else (float(hp.iloc[-1].bid) if len(hp) else np.nan)
                    if not np.isfinite(px):covered=False
            ret=px/p['el']-1
        rows.append({'trade_id':p['trade_id'],'symbol':p['symbol'],'session_date':p['session_date'],'bps_per_side':p['bps'],'takeprofit_bps':p['tp'],'entry_attained':p['filled'],'tp_attained':tp_hit,'hard_limit_exit':hard_limit,'forced_exit':forced,'covered':covered,'return':ret})
    detail=pd.DataFrame(rows);detail.to_parquet(D/'detail.parquet',index=False)
    summary=detail.groupby(['takeprofit_bps','bps_per_side']).agg(attempts=('trade_id','size'),covered=('covered','sum'),entries=('entry_attained','sum'),tp_exits=('tp_attained','sum'),hard_limit_exits=('hard_limit_exit','sum'),forced_exits=('forced_exit','sum'),mean_return=('return','mean')).reset_index();summary['mean_bps_per_attempt']=summary.mean_return*10000
    summary.to_csv(D/'summary.csv',index=False);(D/'coverage.json').write_text(json.dumps({'windows':len(jobs),'attempts':len(f),'errors':unresolved,'latency_ms':100,'exit_latency_ms_after_fill':100,'takeprofit_bps':[10,20,40],'hard_exit_minutes':10,'sample_only':True,'reference_entry_schedule':'frozen opening30 depth top1; earlier full timed30 schedule'},indent=2))
    print(summary[summary.bps_per_side.isin([0,2,5])].to_string(index=False),flush=True)

if __name__=='__main__':main()
