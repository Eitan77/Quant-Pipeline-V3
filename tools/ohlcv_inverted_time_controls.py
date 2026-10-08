"""Fixed preexisting broad clock buckets, no minute-by-minute threshold search."""
import json
from pathlib import Path
from ohlcv_discovery_research import OUT
import ohlcv_bar_research as engine

def main():
    dest=OUT/'inverted_time_controls';dest.mkdir(exist_ok=True);pool=dest/'bar_pools';pool.mkdir(exist_ok=True)
    parents=json.loads((OUT/'execution_inverted/frozen_bar_rules.json').read_text());specs=[]
    for parent in parents:
        for label,lower,upper in [('opening',0,30),('morning',30,120),('midday',120,300),('late',300,390)]:
            spec=parent.copy();spec['name']=parent['name']+'_'+label;spec['minute_range']=[lower,upper];spec['family']=parent['family']+'_'+label;specs.append(spec)
            link=pool/spec['name']
            if not link.exists():
                # Caller creates Windows junctions before replay; never copy/delete
                # full paths or modify the shared immutable signal pools.
                print('JUNCTION_NEEDED',str(link),str(OUT/'execution_inverted/bar_pools'/parent['name']),flush=True)
    (dest/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2))
    (dest/'CONTRACT.json').write_text(json.dumps({'reason':'Small equally spaced monthly probes include first/last opportunities and overrepresent the open/close; test full discovery-year clock structure instead of extrapolating samples','buckets':[[0,30],[30,120],[120,300],[300,390]],'clock_thresholds':'Same four coarse buckets used before reopening; no fitted minute boundaries','signals':'Unchanged two inverted parents; finite-capital allocation separately inside each fixed bucket','sealed_access':False,'internal_holdouts':False},indent=2))

if __name__=='__main__':main()
