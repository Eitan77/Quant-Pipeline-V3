"""Discovery-only exploration of committed intraday expansion distributions."""
import json
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

ROOT = Path('D:/AlgoResearch/Quant-Pipeline-V3/runs/intraday_expansion_shared_20261002')
OUT = ROOT / 'research/intraday_20261005'

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    marker=json.loads((ROOT/'EVIDENCE_COMPLETE.json').read_text())
    assert marker['coverage']['mandatory_coverage_complete'] and marker['status']=='complete'
    assert not marker['replication_accessed'] and not marker['final_holdout_accessed']
    files=[]
    for p in (ROOT/'evidence/distributions').glob('*.json'):
        receipt=json.loads(p.read_text())
        files.extend(str(ROOT/a['path']) for a in receipt.get('artifacts',[]))
    files=sorted(set(files))
    c=duckdb.connect();c.execute("SET memory_limit='6GB'");c.execute('SET threads=4')
    c.execute("SET temp_directory='D:/AlgoResearch/Quant-Pipeline-V3/scratch/duckdb'")
    c.read_parquet(files,union_by_name=True,filename=True).create_view('d')
    print('GLOBAL_SCAN',len(files),'committed distribution files',flush=True)
    glob=c.execute("SELECT * FROM d WHERE grouping='all' AND observations>0").fetchdf()
    glob.to_parquet(OUT/'all_cells.parquet',index=False)
    keys=['surface_id','target']
    glob['frequency']=glob.observations/glob.groupby(keys).observations.transform('sum')
    glob['side']=np.where(glob.mean_bps>=0,1,-1)
    glob['edge_bps']=abs(glob.mean_bps)
    glob['weighted_bps']=glob.frequency*glob.edge_bps
    glob['episodes_per_session']=glob.unique_episodes/251
    # Parent-conditional lift uses the same jointly valid universe.
    for axis in ['state_a','state_b']:
        by=keys+[axis]
        glob[axis+'_parent_bps']=(glob.mean_bps*glob.observations).groupby([glob[k] for k in by]).transform('sum')/glob.groupby(by).observations.transform('sum')
    baseline=(glob.mean_bps*glob.observations).groupby([glob[k] for k in keys]).transform('sum')/glob.groupby(keys).observations.transform('sum')
    glob['interaction_lift_bps']=glob.side*(glob.mean_bps-glob.state_a_parent_bps-glob.state_b_parent_bps+baseline)
    # Neighbor support is evidence, not a selection score.
    lookup=glob.set_index(keys+['cell']).mean_bps.to_dict()
    neighbors=[]
    for x in glob.itertuples():
        r=x.resolution; cells=[]
        if pd.notna(x.feature_b):
            a,b=divmod(x.cell,r)
            for da,db in [(1,0),(-1,0),(0,1),(0,-1)]:
                if 0<=a+da<r and 0<=b+db<r: cells.append((a+da)*r+b+db)
        else: cells=[z for z in [x.cell-1,x.cell+1] if 0<=z<r]
        vals=[lookup.get((x.surface_id,x.target,z),np.nan)*x.side for z in cells]
        vals=[v for v in vals if np.isfinite(v)]
        neighbors.append((np.mean(vals) if vals else np.nan,sum(v>0 for v in vals),len(vals)))
    glob[['neighbor_mean_bps','positive_neighbors','neighbor_count']]=neighbors
    glob.to_parquet(OUT/'global_screen.parquet',index=False)
    raw=glob[glob.target.str.match(r'fwd_raw_\d+m$')].copy()
    supported=raw[(raw.observations>=1000)&(raw.unique_securities>=50)&(raw.unique_episodes>=500)]
    # Diverse nominations: include frequency, edge, interactions, and short horizons.
    pools=[]
    for target,g in supported.groupby('target'):
        for metric in ['edge_bps','weighted_bps','interaction_lift_bps']:
            pools.append(g.nlargest(20,metric))
    nominees=pd.concat(pools).drop_duplicates(['surface_id','target','cell'])
    c.register('nominees',nominees[['surface_id','target','cell','side','filename']])
    paths=nominees.filename.unique().tolist()
    c.read_parquet(paths,union_by_name=True).create_view('selected')
    sub=c.execute('''SELECT d.*,n.side FROM selected d JOIN nominees n USING(surface_id,target,cell)
       WHERE d.grouping IN ('month','security')''').fetchdf()
    sub.to_parquet(OUT/'nominee_subgroups.parquet',index=False)
    monthly=sub[sub.grouping=='month'].copy();monthly['signed_bps']=monthly.side*monthly.mean_bps
    mk=['surface_id','target','cell']
    temporal=monthly.groupby(mk).agg(months=('mean_bps','size'),positive_months=('signed_bps',lambda x:int((x>0).sum())),worst_month_bps=('signed_bps','min'),best_month_bps=('signed_bps','max')).reset_index()
    security=sub[sub.grouping=='security'].copy();security['signed_sum']=security.side*security.mean_bps*security.observations
    breadth=[]
    for key,g in security.groupby(mk):
        positive=g.signed_sum.clip(lower=0); denom=positive.sum()
        breadth.append(dict(zip(mk,key))|{'securities':len(g),'positive_security_fraction':float((g.side*g.mean_bps>0).mean()),'top5_positive_contribution_share':float(positive.nlargest(5).sum()/denom) if denom else np.nan})
    nominees=nominees.merge(temporal,on=mk,how='left').merge(pd.DataFrame(breadth),on=mk,how='left')
    nominees.to_parquet(OUT/'nominees.parquet',index=False)
    nominees.sort_values('edge_bps',ascending=False).to_csv(OUT/'nominees.csv',index=False)
    info={'run':ROOT.name,'evidence_id':marker['evidence_id'],'files':len(files),'cells':len(glob),'raw_cells':len(raw),'nominees':len(nominees),'discovery':['2025-05-01','2026-04-30'],'sealed_access':False,'execution_validated':False,'bps_per_side':[-1,0,1,2,3,4,5]}
    (OUT/'screen_summary.json').write_text(json.dumps(info,indent=2))
    columns=['surface_id','feature_a','feature_b','target','cell','side','edge_bps','observations','episodes_per_session','positive_months','positive_security_fraction','top5_positive_contribution_share','neighbor_mean_bps']
    robust=nominees[(nominees.positive_months>=9)&(nominees.positive_security_fraction>=.55)]
    print(json.dumps(info),flush=True)
    print('BROAD_SUPPORTED',robust.sort_values('edge_bps',ascending=False)[columns].head(18).to_string(index=False),flush=True)

if __name__=='__main__': main()
