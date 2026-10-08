"""Complete run coverage with bounded, frozen investigations per mechanism."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import duckdb
from ohlcv_discovery_research import ROOT,OUT as BASE
OUT=BASE/'coverage_exhaustion'
H=[1,2,3,5,10,15]

def driver(feature):
    if feature.startswith('shock_age'):return 'shock_30'
    if feature.startswith(('shock_','typical_anchor_accept')):return 'shock_'+feature.rsplit('_',1)[1][:-1]
    if feature.startswith('frozen_'):return 'break_'+feature.rsplit('_',1)[1][:-1]
    return None

def raw():
    OUT.mkdir(exist_ok=True)
    x=pd.read_parquet(BASE/'global_screen.parquet')
    pairs=x[['feature_a','feature_b']].drop_duplicates().fillna('')
    pairs['mechanism']=pairs.feature_a+'|'+pairs.feature_b
    pairs.to_csv(OUT/'mechanism_inventory.csv',index=False)
    raw=x[x.basis.eq('raw')].copy();raw['horizon']=raw.target.str.extract(r'(\d+)m').astype(int)
    ex=x[x.basis.eq('benchmark_excess')][['surface_id','cell','target','mean_bps']].copy();ex['horizon']=ex.target.str.extract(r'(\d+)m').astype(int)
    raw=raw.merge(ex[['surface_id','cell','horizon','mean_bps']].rename(columns={'mean_bps':'excess_bps'}),on=['surface_id','cell','horizon'])
    raw['mechanism']=raw.feature_a+'|'+raw.feature_b.fillna('')
    # Broad census includes every recorded resolution and tail, and no parent gate.
    e=raw[(raw.observations>=1000)&(raw.unique_episodes>=500)&(raw.unique_securities>=50)&(raw.side*raw.excess_bps>0)&(raw.neighbor_mean_bps>0)&(raw.edge_bps>=.5)].copy()
    c=duckdb.connect();c.execute("SET memory_limit='6GB'");c.execute('SET threads=4')
    c.read_parquet(e.filename.unique().tolist(),union_by_name=True).create_view('d');c.register('e',e[['surface_id','target','cell','side']])
    m=c.execute("SELECT surface_id,target,cell,count(*) AS month_count,sum(CAST(d.mean_bps*e.side>0 AS INT)) positive_months,min(d.mean_bps*e.side) worst_month_bps FROM d JOIN e USING(surface_id,target,cell) WHERE grouping='month' GROUP BY 1,2,3").fetchdf().rename(columns={'month_count':'months'})
    s=c.execute("SELECT surface_id,target,cell,avg(CAST(d.mean_bps*e.side>0 AS INT)) positive_security_fraction FROM d JOIN e USING(surface_id,target,cell) WHERE grouping='security' GROUP BY 1,2,3").fetchdf()
    e=e.merge(m,on=['surface_id','target','cell']).merge(s,on=['surface_id','target','cell'])
    e.to_parquet(OUT/'raw_supported_states.parquet',index=False)
    v=e[(e.positive_months>=8)&(e.months>=10)&(e.positive_security_fraction>=.55)].copy()
    # At most two distinct states per mechanism and side: frequency and amplitude.
    chosen=[]
    for _,g in v.groupby(['mechanism','side']):
        chosen.extend([g.nlargest(1,'weighted_bps'),g.nlargest(1,'edge_bps')])
    picks=pd.concat(chosen).drop_duplicates(['surface_id','target','cell']) if chosen else v
    picks.to_parquet(OUT/'raw_frozen_nominations.parquet',index=False)
    inventory=pairs.merge(raw.groupby('mechanism').size().rename('raw_cell_horizons'),on='mechanism',how='left').merge(e.groupby('mechanism').size().rename('supported_states'),on='mechanism',how='left').merge(v.groupby('mechanism').size().rename('temporally_broad_states'),on='mechanism',how='left').merge(picks.groupby('mechanism').size().rename('frozen_states'),on='mechanism',how='left').fillna(0)
    inventory.to_csv(OUT/'raw_coverage.csv',index=False)
    meta=dict(mechanisms=len(pairs),singles=int((pairs.feature_b=='').sum()),pairs=int((pairs.feature_b!='').sum()),raw_cell_horizons=len(raw),supported_states=len(e),broad_states=len(v),frozen_states=len(picks),internal_holdouts=False,sealed_access=False)
    (OUT/'RAW_CENSUS_COMPLETE.json').write_text(json.dumps(meta,indent=2));print(json.dumps(meta),flush=True)

def oriented():
    import torch
    torch.set_num_threads(4);assert torch.cuda.is_available()
    inventory=pd.read_csv(OUT/'mechanism_inventory.csv').fillna('');defs=[]
    for z in inventory.itertuples():
        for d in sorted({driver(f) for f in [z.feature_a,z.feature_b] if driver(f)}):
            defs.append(dict(feature_a=z.feature_a,feature_b=z.feature_b or None,mechanism=z.mechanism,direction_column=d))
    (OUT/'ORIENTATION_CONTRACT.json').write_text(json.dumps(dict(definitions=defs,resolution=5,horizons=H,episode_rule='First entry to a cell, contiguous prior minute and known features, including event-direction changes',internal_holdouts=False,sealed_access=False),indent=2))
    axis=json.loads((BASE/'bar_arrays/axes.json').read_text());days=axis['days'];sidmap={s:i for i,s in enumerate(axis['security_ids'])};months=sorted({d[:7] for d in days});fields=sorted({f for d in defs for f in [d['feature_a'],d['feature_b']] if f})
    shape=(len(months),len(defs),25,len(H));count=np.zeros(shape,np.int64);freshcount=count.copy();sm=np.zeros(shape);em=sm.copy();fsm=sm.copy();fem=sm.copy()
    checkpoint=OUT/'orientation_checkpoint.npz';completed=0
    if checkpoint.exists():
        with np.load(checkpoint) as q:
            completed=int(q['completed']);count=q['count'];freshcount=q['freshcount'];sm=q['sm'];em=q['em'];fsm=q['fsm'];fem=q['fem']
    for di,day in enumerate(days):
        if di<completed:continue
        assert '2025-05-01'<=day<='2026-04-30'
        f=pd.read_parquet(ROOT/'observations'/f'{day}.parquet',columns=['security_id','minute']+['q_'+v for v in fields]+[f'fwd_raw_{h}m' for h in H]+[f'fwd_benchmark_excess_{h}m' for h in H])
        m=f.minute.to_numpy();s=f.security_id.map(sidmap).to_numpy();key=s*390+m
        lookup=np.full(len(sidmap)*390,-1,np.int64);lookup[key]=np.arange(len(f));prev=lookup[np.maximum(key-1,0)];pp=torch.tensor(np.maximum(prev,0),device='cuda');cont=torch.tensor((m>0)&(prev>=0),device='cuda')
        q=torch.tensor(f[['q_'+v for v in fields]].to_numpy().T,device='cuda',dtype=torch.float32);fi={v:i for i,v in enumerate(fields)}
        y=torch.tensor(f[[f'fwd_raw_{h}m' for h in H]].to_numpy().T,device='cuda',dtype=torch.float64)*1e4;ex=torch.tensor(f[[f'fwd_benchmark_excess_{h}m' for h in H]].to_numpy().T,device='cuda',dtype=torch.float64)*1e4
        with np.load(BASE/'event_direction/directions'/f'{day}.npz') as saved:
            directions={k:torch.tensor(saved[k][m,s],device='cuda',dtype=torch.float64) for k in saved.files}
        mi=months.index(day[:7])
        for start in range(0,len(defs),24):
            ds=defs[start:start+24];n=len(ds);aa=q[[fi[d['feature_a']] for d in ds]];bb=torch.stack([q[fi[d['feature_b']]] if d['feature_b'] else torch.zeros_like(q[0]) for d in ds]);dd=torch.stack([directions[d['direction_column']] for d in ds]);valid=torch.isfinite(aa)&torch.isfinite(bb)&(dd!=0)
            cell=torch.floor(aa*5).clamp(0,4).nan_to_num().long();bc=torch.floor(bb*5).clamp(0,4).nan_to_num().long();cell=torch.stack([cell[j]*5+bc[j] if d['feature_b'] else cell[j] for j,d in enumerate(ds)])
            first=valid&cont[None,:]&torch.isfinite(aa[:,pp])&torch.isfinite(bb[:,pp])&((cell!=cell[:,pp])|(dd!=dd[:,pp]))
            idx=(cell+torch.arange(n,device='cuda')[:,None]*25).flatten()
            for k in range(len(H)):
                good=valid&torch.isfinite(y[k])[None,:];fresh=first&good
                def reduce(val):return torch.bincount(idx,weights=val.flatten(),minlength=n*25).reshape(n,25).cpu().numpy()
                count[mi,start:start+n,:,k]+=reduce(good.to(torch.float64)).astype(np.int64);freshcount[mi,start:start+n,:,k]+=reduce(fresh.to(torch.float64)).astype(np.int64)
                yy=dd*torch.nan_to_num(y[k])[None,:];ee=dd*torch.nan_to_num(ex[k])[None,:]
                sm[mi,start:start+n,:,k]+=reduce(torch.where(good,yy,0));em[mi,start:start+n,:,k]+=reduce(torch.where(good,ee,0));fsm[mi,start:start+n,:,k]+=reduce(torch.where(fresh,yy,0));fem[mi,start:start+n,:,k]+=reduce(torch.where(fresh,ee,0))
        if (di+1)%10==0 or di+1==len(days):
            np.savez(checkpoint,completed=di+1,count=count,freshcount=freshcount,sm=sm,em=em,fsm=fsm,fem=fem);print('ORIENTED_SESSIONS',di+1,len(days),'DEFINITIONS',len(defs),flush=True)
    rows=[]
    for i,d in enumerate(defs):
        for cell in range(25 if d['feature_b'] else 5):
            for k,h in enumerate(H):
                nn=int(count[:,i,cell,k].sum());fn=int(freshcount[:,i,cell,k].sum());total=float(sm[:,i,cell,k].sum());ftotal=float(fsm[:,i,cell,k].sum());side=1 if total>=0 else -1
                rows.append(d|dict(definition=i,cell=cell,horizon=h,observations=nn,episodes=fn,side=side,mean_bps=side*total/nn if nn else np.nan,excess_bps=side*em[:,i,cell,k].sum()/nn if nn else np.nan,fresh_mean_bps=side*ftotal/fn if fn else np.nan,fresh_excess_bps=side*fem[:,i,cell,k].sum()/fn if fn else np.nan,positive_months=int((side*sm[:,i,cell,k]>0).sum()),fresh_positive_months=int((side*fsm[:,i,cell,k]>0).sum()),months=int((count[:,i,cell,k]>0).sum())))
    g=pd.DataFrame(rows);lookup=g.set_index(['definition','cell','horizon']);neighbors=[]
    for z in g.itertuples():
        if pd.notna(z.feature_b) and z.feature_b:
            a,b=divmod(z.cell,5);cs=[(a+da)*5+b+db for da,db in [(1,0),(-1,0),(0,1),(0,-1)] if 0<=a+da<5 and 0<=b+db<5]
        else:cs=[c for c in [z.cell-1,z.cell+1] if 0<=c<5]
        vals=[z.side*v.side*v.mean_bps for v in [lookup.loc[(z.definition,c,z.horizon)] for c in cs]];finite=[v for v in vals if np.isfinite(v)];neighbors.append(float(np.mean(finite)) if finite else np.nan)
    g['neighbor_bps']=neighbors;g.to_parquet(OUT/'oriented_all_states.parquet',index=False)
    e=g[(g.observations>=1000)&(g.episodes>=500)&(g.mean_bps>=.5)&(g.excess_bps>0)&(g.fresh_mean_bps>0)&(g.neighbor_bps>0)&(g.positive_months>=8)&(g.fresh_positive_months>=8)&(g.months>=10)].copy();e['opportunity']=e.episodes*e.fresh_mean_bps/e.horizon
    picks=[]
    for _,z in e.groupby(['definition','side']):picks.extend([z.nlargest(1,'opportunity'),z.nlargest(1,'fresh_mean_bps')])
    picked=pd.concat(picks).drop_duplicates(['definition','cell','horizon']) if picks else e
    picked.to_parquet(OUT/'oriented_frozen_nominations.parquet',index=False)
    (OUT/'ORIENTED_CENSUS_COMPLETE.json').write_text(json.dumps(dict(definitions=len(defs),cell_horizons=len(g),supported_states=len(e),frozen_states=len(picked),sessions=len(days),sealed_access=False),indent=2));print('ORIENTED_CENSUS_COMPLETE',len(g),len(picked),flush=True)

def freeze():
    raw=pd.read_parquet(OUT/'raw_frozen_nominations.parquet');oriented=pd.read_parquet(OUT/'oriented_frozen_nominations.parquet');specs=[]
    for z in raw.itertuples():
        specs.append(dict(name=f'C{len(specs):04d}',surface_id=z.surface_id,feature_a=z.feature_a,feature_b=z.feature_b if pd.notna(z.feature_b) else None,resolution=int(z.resolution),cells=[int(z.cell)],side=int(z.side),horizon=int(z.horizon),tail_fraction=float(z.tail_fraction) if pd.notna(z.tail_fraction) else None,tail_side=z.tail_side if pd.notna(z.tail_side) else None,family=z.mechanism,exit_anchor='signal',tick_rounded=True))
    for z in oriented.itertuples():
        specs.append(dict(name=f'C{len(specs):04d}',surface_id='oriented_'+str(z.definition),feature_a=z.feature_a,feature_b=z.feature_b if pd.notna(z.feature_b) else None,resolution=5,cells=[int(z.cell)],side=int(z.side),horizon=int(z.horizon),tail_fraction=None,tail_side=None,family=z.mechanism+'|'+z.direction_column,direction_column=z.direction_column,exit_anchor='signal',tick_rounded=True))
    # Reuse immutable, audited event directions without duplicating paths.
    if not (OUT/'directions').exists():
        import subprocess
        subprocess.run(['cmd','/c','mklink','/J',str(OUT/'directions'),str(BASE/'event_direction/directions')],check=True,capture_output=True)
    (OUT/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2))
    print('FROZEN_DEFINITIONS',len(specs),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['raw','oriented','freeze','replay']);a=p.parse_args()
    if a.stage=='replay':
        import ohlcv_bar_research as bar
        bar.OUT=OUT;bar.replay(entry_modes=['fresh'],rankings=['liquidity'],sleeve_counts=[5])
    else:globals()[a.stage]()
