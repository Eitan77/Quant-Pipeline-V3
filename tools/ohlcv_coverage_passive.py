"""Fixed passive-fill checks across the surviving mechanism types."""
import json,shutil
from concurrent.futures import ThreadPoolExecutor,as_completed
import pandas as pd
import ohlcv_queue_research as queue
import ohlcv_passive_research as tape
from ohlcv_coverage_research import BASE
from fresh_overnight_quote_replay import api_headers

def main():
    import new_intraday_quotes as transport
    transport.REQUEST_INTERVAL=.6
    dest=BASE/'coverage_passive_controls';dest.mkdir(exist_ok=True)
    for sub in ['quotes','venue_quotes','trades']:(dest/sub).mkdir(exist_ok=True)
    # Fixed representatives of core context, dwell/retest, sparse retest,
    # short-horizon impact, and direction-oriented participation.
    rules=['C0061','C0110','C0225','C0288','C0709']
    f=pd.read_parquet(BASE/'coverage_quote_triage/frozen_attempts.parquet');f=f[f.rule.isin(rules)].copy();f.to_parquet(dest/'frozen_attempts.parquet',index=False)
    (dest/'CONTRACT.json').write_text(json.dumps(dict(rules=rules,reason='Distinct surviving mechanism types, frozen before passive results',sample='Same outcome-independent four-per-month hash attempts as quote triage',quantities=[1,100],models=['risk_averse','uniform','all_front'],anchors=['completed_close','arrival_own_quote'],offsets=[-1,0,1,2,3,4,5],gates='Predetermined all, positive signed OFI, positive signed imbalance; no threshold fitting',annual_profit_claim=False,sealed_access=False),indent=2))
    queue.DEST=dest;tape.DEST=dest;headers=api_headers();jobs={(z.symbol,getattr(z,leg+'_ts')) for z in f.itertuples() for leg in ['entry','exit']}
    cache={}
    for folder in BASE.iterdir():
        for sub in ['venue_quotes','trades']:
            if folder.is_dir() and (folder/sub).is_dir():
                for path in (folder/sub).glob('*.parquet'):cache.setdefault((sub,path.name),path)
    for symbol,ts in jobs:
        name=f"{symbol}_{ts.strftime('%Y%m%dT%H%M%S')}.parquet"
        for sub in ['venue_quotes','trades']:
            target=dest/sub/name
            if not target.exists() and (sub,name) in cache:shutil.copyfile(cache[sub,name],target)
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks=[pool.submit(fn,s,t,headers) for s,t in jobs for fn in [queue.fetch,tape.fetch]]
        for i,future in enumerate(as_completed(tasks)):
            future.result()
            if (i+1)%80==0:print('PASSIVE_INPUT_WINDOWS',i+1,len(tasks),flush=True)
    queue.RULES=None;queue.INVERT=False;queue.ACQUIRE_ONLY=False;queue.main()

if __name__=='__main__':main()
