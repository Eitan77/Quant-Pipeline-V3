"""Fixed mechanism pairs under causal event orientation; weak parents permitted."""
import json
import numpy as np
import pandas as pd
import torch
from ohlcv_event_direction_research import DEST, H
from ohlcv_discovery_research import ROOT, OUT

PAIRS=[]
for n in [10,30]:
    PAIRS.extend([(f'shock_{n}',f'shock_retention_{n}m',f'shock_vol_contraction_{n}m'),(f'shock_{n}',f'shock_retention_{n}m',f'shock_counterbody_{n}m'),(f'shock_{n}',f'typical_anchor_accept_{n}m','relative_activity_3m')])
for n in [20,60]:
    PAIRS.extend([(f'break_{n}',f'frozen_break_accept_{n}m',f'frozen_break_dwell_{n}m'),(f'break_{n}',f'frozen_retest_distance_{n}m',f'frozen_break_reject_{n}m'),(f'break_{n}',f'frozen_retest_distance_{n}m','relative_activity_3m')])

def main():
    axis=json.loads((OUT/'bar_arrays/axes.json').read_text());days=axis['days'];sidmap={s:i for i,s in enumerate(axis['security_ids'])};features=sorted({k for d,a,b in PAIRS for k in [a,b]});records=[]
    (DEST/'PAIR_CONTRACT.json').write_text(json.dumps({'pairs':PAIRS,'resolution':5,'all_cells':True,'horizons':H,'single_parent_gate':False,'question':'Is event continuation/reversal conditional on acceptance, counterbody, contraction or participation?','internal_holdouts':False,'sealed_access':False},indent=2))
    for di,day in enumerate(days):
        f=pd.read_parquet(ROOT/'observations'/f'{day}.parquet',columns=['security_id','minute']+['q_'+v for v in features]+[f'fwd_raw_{h}m' for h in H]+[f'fwd_benchmark_excess_{h}m' for h in H]);sid=f.security_id.map(sidmap).to_numpy();minute=f.minute.to_numpy();q={k:torch.tensor(f['q_'+k].to_numpy(),device='cuda:0') for k in features}
        y=torch.tensor(f[[f'fwd_raw_{h}m' for h in H]].to_numpy(),device='cuda:0',dtype=torch.float32);ex=torch.tensor(f[[f'fwd_benchmark_excess_{h}m' for h in H]].to_numpy(),device='cuda:0',dtype=torch.float32)
        with np.load(DEST/'directions'/f'{day}.npz') as saved:d={k:torch.tensor(saved[k][minute,sid],device='cuda:0',dtype=torch.float32) for k in saved.files}
        for pi,(driver,a,b) in enumerate(PAIRS):
            valid=torch.isfinite(q[a])&torch.isfinite(q[b])&(d[driver]!=0);cell=(torch.floor(q[a]*5).clamp(max=4)*5+torch.floor(q[b]*5).clamp(max=4)).to(torch.int64)
            sums=torch.zeros((25,len(H)),device='cuda:0');xs=sums.clone();counts=sums.clone()
            ix=torch.nonzero(valid).flatten();c=cell[ix];target=y[ix]*d[driver][ix,None];extra=ex[ix]*d[driver][ix,None];finite=torch.isfinite(target)
            sums.index_add_(0,c,torch.where(finite,target,0));xs.index_add_(0,c,torch.where(torch.isfinite(extra),extra,0));counts.index_add_(0,c,finite.to(torch.float32))
            sm=sums.cpu().numpy()*1e4;xm=xs.cpu().numpy()*1e4;nn=counts.cpu().numpy()
            for cc in range(25):
                for k,h in enumerate(H):records.append({'pair':pi,'direction_column':driver,'feature_a':a,'feature_b':b,'cell':cc,'horizon':h,'month':day[:7],'observations':int(nn[cc,k]),'signed_sum_bps':float(sm[cc,k]),'excess_sum_bps':float(xm[cc,k])})
        if (di+1)%25==0:print('DIRECTIONAL_PAIR_SESSIONS',di+1,len(days),flush=True)
    raw=pd.DataFrame(records);keys=['pair','direction_column','feature_a','feature_b','cell','horizon'];monthly=raw.groupby(keys+['month'],as_index=False)[['observations','signed_sum_bps','excess_sum_bps']].sum();monthly.to_parquet(DEST/'pair_monthly.parquet',index=False);g=monthly.groupby(keys,as_index=False)[['observations','signed_sum_bps','excess_sum_bps']].sum();g['side']=np.where(g.signed_sum_bps>=0,1,-1);g['mean_bps']=g.side*g.signed_sum_bps/g.observations;g['benchmark_excess_bps']=g.side*g.excess_sum_bps/g.observations
    m=monthly.merge(g[keys+['side']],on=keys);m['positive']=m.side*m.signed_sum_bps>0;g=g.merge(m.groupby(keys,as_index=False).positive.sum().rename(columns={'positive':'positive_months'}),on=keys)
    look=g.set_index(['pair','cell','horizon']).signed_sum_bps/g.set_index(['pair','cell','horizon']).observations
    neighbors=[]
    for z in g.itertuples():
        a,b=divmod(z.cell,5);cs=[(a+da)*5+b+db for da,db in [(1,0),(-1,0),(0,1),(0,-1)] if 0<=a+da<5 and 0<=b+db<5];values=[z.side*look.get((z.pair,c,z.horizon),np.nan) for c in cs];neighbors.append(float(np.nanmean(values)))
    g['neighbor_signed_bps']=neighbors;g['opportunity_score']=g.mean_bps*g.observations/g.horizon;g.to_parquet(DEST/'pair_screen.parquet',index=False)
    eligible=g[(g.observations>=5000)&(g.positive_months>=8)&(g.benchmark_excess_bps>0)&(g.neighbor_signed_bps>0)];picks=[]
    for _,z in eligible.groupby('pair'):
        picks.extend([z.nlargest(1,'opportunity_score'),z.nlargest(1,'mean_bps')])
    chosen=pd.concat(picks).drop_duplicates(['pair','cell','horizon']) if picks else eligible
    specs=json.loads((DEST/'frozen_bar_rules.json').read_text());base=len(specs)
    for i,z in enumerate(chosen.itertuples()):specs.append(dict(name=f'D{base+i:03d}',surface_id=f'direction_pair_{z.pair}',feature_a=z.feature_a,feature_b=z.feature_b,resolution=5,cells=[int(z.cell)],side=int(z.side),horizon=int(z.horizon),tail_fraction=None,tail_side=None,family='direction_pair_'+str(z.pair),direction_column=z.direction_column,exit_anchor='signal',tick_rounded=True,nomination_mean_bps=float(z.mean_bps),positive_months=int(z.positive_months),neighbor_signed_bps=float(z.neighbor_signed_bps)))
    (DEST/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2));(DEST/'PAIR_SCREEN_COMPLETE.json').write_text(json.dumps({'pairs':len(PAIRS),'pair_cell_horizons':len(g),'added_rules':len(chosen),'total_rules':len(specs),'sealed_access':False},indent=2));print('DIRECTIONAL_PAIR_RULES',len(chosen),flush=True);print(chosen.sort_values('mean_bps',ascending=False)[['feature_a','feature_b','horizon','cell','side','mean_bps','observations','positive_months','neighbor_signed_bps']].head(12).to_string(index=False),flush=True)

if __name__=='__main__':main()
