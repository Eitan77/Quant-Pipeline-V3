"""Production feature parity and prefix causality for event orientation."""
import json
import numpy as np
import pandas as pd
import torch
from ohlcv_discovery_research import ROOT, OUT
from ohlcv_event_direction_research import orientations, prior_window

def main():
    axis=json.loads((OUT/'bar_arrays/axes.json').read_text());sids={s:i for i,s in enumerate(axis['security_ids'])};arrays={k:np.load(OUT/'bar_arrays'/f'{k}.npy',mmap_mode='r') for k in ['execution_open','execution_high','execution_low','execution_close']};report=[]
    for day in ['2025-05-01','2025-11-03','2026-04-30']:
        di=axis['days'].index(day);p={k:torch.tensor(np.array(v[di]),device='cuda:0') for k,v in arrays.items()};dirs,anchors=orientations(p);cut={k:v.clone() for k,v in p.items()}
        for v in cut.values():v[158:]=float('nan')
        early,_=orientations(cut)
        for k in dirs:assert np.array_equal(dirs[k][:158],early[k][:158]),(day,k)
        f=pd.read_parquet(ROOT/'feature_values'/f'{day}.parquet',columns=['security_id','minute','frozen_break_accept_20m','frozen_break_accept_60m']);sid=f.security_id.map(sids).to_numpy();m=f.minute.to_numpy();c=p['execution_close'];hi=p['execution_high'];lo=p['execution_low'];prev=torch.cat([torch.full_like(c[:1],float('nan')),c[:-1]]);tr=torch.maximum(hi-lo,torch.maximum(abs(hi-prev),abs(lo-prev)));tr[0]=hi[0]-lo[0];atr=prior_window(tr,30,'mean').cpu().numpy();close=c.cpu().numpy()
        for n in [20,60]:
            e=anchors[f'break_{n}'][m,sid];d=dirs[f'break_{n}'][m,sid];boundary=anchors[f'level_{n}'][m,sid];ix=np.flatnonzero((e>=0)&np.isfinite(f[f'frozen_break_accept_{n}m']))[::30];calc=d[ix]*(close[m[ix],sid[ix]]-boundary[ix])/atr[e[ix],sid[ix]];stored=f[f'frozen_break_accept_{n}m'].to_numpy()[ix];err=float(np.nanmax(abs(calc-stored))) if len(ix) else 0.;assert err<1e-6,(day,n,err);report.append({'date':day,'window':n,'checks':len(ix),'max_error':err})
    (OUT/'event_direction/BREAK_AND_PREFIX_AUDIT.json').write_text(json.dumps({'status':'passed','prefixes':3,'break_checks':report,'future_invariance':True,'sealed_access':False},indent=2));print('BREAK_ANCHORS_AND_CAUSAL_PREFIXES_PASSED',sum(z['checks'] for z in report),flush=True)

if __name__=='__main__':main()
