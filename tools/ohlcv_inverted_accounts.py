"""Actual opposite-direction fills, never a linear sign flip of old PnL."""
import json
import numpy as np
import pandas as pd
import torch
from ohlcv_discovery_research import OUT
import ohlcv_bar_research as engine

def main():
    source=OUT/'hf_reopen';dest=OUT/'execution_inverted';dest.mkdir(exist_ok=True);pools=dest/'bar_pools';pools.mkdir(exist_ok=True)
    old={z['name']:z for z in json.loads((source/'frozen_bar_rules.json').read_text())};specs=[]
    for i,name in enumerate(['H000','H012']):
        spec=old[name].copy();spec['name']=f'I{i:03d}';spec['side']=-spec['side'];spec['parent_rule']=name;spec['family']='execution_inverted_'+spec['family'];specs.append(spec);(pools/spec['name']).mkdir(exist_ok=True)
    (dest/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2))
    axis=json.loads((OUT/'bar_arrays/axes.json').read_text());days=axis['days'];prices={k:np.load(OUT/'bar_arrays'/f'execution_{k}.npy',mmap_mode='r') for k in ['close','low','high']}
    levels=torch.tensor(engine.LEVELS,device='cuda:0',dtype=torch.float64)[None,:]/1e4
    for di,day in enumerate(days):
        marker=pools/f'{day}.complete'
        if marker.exists():continue
        p={k:torch.tensor(np.array(v[di]),device='cuda:0') for k,v in prices.items()}
        for s in specs:
            path=source/'bar_pools'/s['parent_rule']/f'{day}.parquet'
            if not path.exists():continue
            z=pd.read_parquet(path);m=torch.tensor(z.minute.to_numpy(),device='cuda:0');sid=torch.tensor(z.sid_code.to_numpy(),device='cuda:0');side=s['side'];h=s['horizon']
            ref=p['close'][m,sid];el=ref[:,None]*(1+side*levels);tick=torch.where(el>=1,.01,.0001)
            el=(torch.floor(el/tick+1e-8) if side==1 else torch.ceil(el/tick-1e-8))*tick
            lo=p['low'][m+1,sid,None];hi=p['high'][m+1,sid,None];known=torch.isfinite(lo)&torch.isfinite(hi)&torch.isfinite(ref[:,None])
            filled=(lo<=el if side==1 else hi>=el)&known
            xr=p['close'][m+h,sid];xl=xr[:,None]*(1-side*levels);tick=torch.where(xl>=1,.01,.0001)
            xl=(torch.ceil(xl/tick-1e-8) if side==1 else torch.floor(xl/tick+1e-8))*tick
            xlo=p['low'][m+h+1,sid,None];xhi=p['high'][m+h+1,sid,None];force=p['close'][m+h+1,sid,None]
            exit_hit=xhi>=xl if side==1 else xlo<=xl;xp=torch.where(exit_hit,xl,force)
            returns=torch.where(filled,side*(xp/el-1),0.)
            good=known.expand_as(filled)&(~filled|(torch.isfinite(xr[:,None])&torch.isfinite(xlo)&torch.isfinite(xhi)&torch.isfinite(force)))
            z['side']=side;z['entry_reference']=ref.cpu().numpy();z['exit_reference']=xr.cpu().numpy()
            for j,b in enumerate(engine.LEVELS):
                z[f'filled_{b}']=filled[:,j].cpu().numpy();z[f'return_{b}']=returns[:,j].cpu().numpy();z[f'good_{b}']=good[:,j].cpu().numpy();z[f'exit_hit_{b}']=exit_hit[:,j].cpu().numpy()
            z.to_parquet(pools/s['name']/f'{day}.parquet',index=False)
        marker.write_text('complete')
        if (di+1)%50==0:print('INVERTED_GPU_DAYS',di+1,len(days),flush=True)
    (dest/'CONTRACT.json').write_text(json.dumps({'reason':'Fill-conditioned direction can differ from unconditional forward-return sign','parents':['H000','H012'],'opposite_direction_fills_recomputed':True,'price_paths':'Original raw discovery bars, same signals and horizons, penny rounding, signal-clock exit','no_new_thresholds':True,'discovery_only':True,'internal_holdouts':False,'sealed_access':False},indent=2))
    engine.OUT=dest;engine.replay()

if __name__=='__main__':main()
