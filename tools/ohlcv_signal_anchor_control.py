"""Fixed signal-clock execution control; reuses frozen signals, no new thresholds."""
import json
import numpy as np
import pandas as pd
import torch
from ohlcv_bar_research import OUT, LEVELS

def rounded(x,buy):
    tick=torch.where(x>=1,.01,.0001)
    return (torch.floor(x/tick+1e-8) if buy else torch.ceil(x/tick-1e-8))*tick

def main():
    dest=OUT/'signal_anchor';dest.mkdir(exist_ok=True);pooldir=dest/'bar_pools';pooldir.mkdir(exist_ok=True)
    axis=json.loads((OUT/'bar_arrays/axes.json').read_text());days=axis['days'];prices={k:np.load(OUT/'bar_arrays'/f'{k}.npy',mmap_mode='r') for k in ['execution_close','execution_low','execution_high']}
    definitions=[];sources={}
    for source in [OUT,OUT/'specialists']:
        for s in json.loads((source/'frozen_bar_rules.json').read_text()):
            z=dict(s);z['exit_anchor']='signal';z['tick_rounded']=True;definitions.append(z);sources[s['name']]=source
    (dest/'frozen_bar_rules.json').write_text(json.dumps(definitions,indent=2))
    contract={'comparison':'Same frozen signals and rankings; scheduled exit reference C_(t+h), active only after it completes, versus conservative entry-bar-close plus h full bars. At h=1 entry order expires before exit order activates.','limit_prices':'Buy down / sell up to allowed penny precision; no favorable-open price improvement','horizons':'Unchanged original signal horizons, not fitted alternatives','fees_bps_per_side':0,'offsets':LEVELS,'internal_holdouts':False,'sealed_access':False,'execution_proven':False}
    (dest/'EXECUTION_CONTROL.json').write_text(json.dumps(contract,indent=2))
    levels=torch.tensor(LEVELS,device='cuda:0',dtype=torch.float64)/1e4
    for di,day in enumerate(days):
        if (pooldir/f'{day}.complete').exists():continue
        p={k:torch.tensor(np.array(v[di]),device='cuda:0') for k,v in prices.items()}
        for s in definitions:
            folder=pooldir/s['name'];folder.mkdir(exist_ok=True);path=sources[s['name']]/'bar_pools'/s['name']/f'{day}.parquet'
            if not path.exists():continue
            z=pd.read_parquet(path);m=torch.tensor(z.minute.to_numpy(),device='cuda:0');sid=torch.tensor(z.sid_code.to_numpy(),device='cuda:0');side=s['side'];h=s['horizon']
            ref=p['execution_close'][m,sid];el=rounded(ref[:,None]*(1+side*levels),side==1);xr=p['execution_close'][m+h,sid];xl=rounded(xr[:,None]*(1-side*levels),side==-1)
            lo=p['execution_low'][m+1,sid,None];hi=p['execution_high'][m+1,sid,None];filled=(lo<=el) if side==1 else (hi>=el)
            xlo=p['execution_low'][m+h+1,sid,None];xhi=p['execution_high'][m+h+1,sid,None];hit=(xhi>=xl) if side==1 else (xlo<=xl);force=p['execution_close'][m+h+1,sid,None]
            known=torch.isfinite(lo)&torch.isfinite(hi)&torch.isfinite(ref[:,None]);filled &= known;good=known.expand_as(filled)&(~filled|(torch.isfinite(xr[:,None])&torch.isfinite(xlo)&torch.isfinite(xhi)&torch.isfinite(force)))
            xp=torch.where(hit,xl,force);ret=torch.where(filled,side*(xp/el-1),0.)
            z['exit_reference']=xr.cpu().numpy()
            for k,b in enumerate(LEVELS):z[f'filled_{b}']=filled[:,k].cpu().numpy();z[f'return_{b}']=ret[:,k].cpu().numpy();z[f'good_{b}']=good[:,k].cpu().numpy();z[f'exit_hit_{b}']=hit[:,k].cpu().numpy()
            z.to_parquet(folder/f'{day}.parquet',index=False)
        (pooldir/f'{day}.complete').write_text('complete')
        if (di+1)%25==0:print('SIGNAL_ANCHOR_REPRICE',di+1,len(days),flush=True)
    (dest/'REPRICE_COMPLETE.json').write_text(json.dumps({'rules':len(definitions),'sessions':len(days),'sealed_access':False}))

if __name__=='__main__':main()
