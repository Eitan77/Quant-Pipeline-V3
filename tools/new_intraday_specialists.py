"""Full raw-universe specialist search, including states with weak pooled edge."""
import json
import duckdb
import pandas as pd
from new_intraday_research import OUT

def main():
    global_cells=pd.read_parquet(OUT/'global_screen.parquet')
    raw=global_cells[global_cells.target.str.match(r'fwd_raw_\d+m$')].copy()
    c=duckdb.connect();c.execute("SET memory_limit='5GB'");c.execute('SET threads=3')
    c.execute("SET temp_directory='D:/AlgoResearch/Quant-Pipeline-V3/scratch/duckdb'")
    print('SPECIALIST_SCAN',raw.filename.nunique(),'files',flush=True)
    c.read_parquet(raw.filename.unique().tolist(),union_by_name=True).create_view('d')
    c.register('global_cells',raw[['surface_id','target','cell','mean_bps']].rename(columns={'mean_bps':'pooled_bps'}))
    # These are exploratory discovery-selected security subsets, never validation.
    query='''SELECT d.surface_id,d.target,d.cell,CASE WHEN d.mean_bps>0 THEN 1 ELSE -1 END side,
        count(*) securities,sum(d.observations) observations,sum(d.unique_episodes) episodes,
        sum(d.mean_bps*d.observations)/sum(d.observations) subset_bps,
        max(abs(d.mean_bps)) best_security_abs_bps,first(g.pooled_bps) pooled_bps
        FROM d JOIN global_cells g USING(surface_id,target,cell)
        WHERE d.grouping='security' AND d.observations>=200 AND d.unique_episodes>=100
        AND abs(d.mean_bps)>=4 AND d.target SIMILAR TO 'fwd_raw_[0-9]+m'
        GROUP BY 1,2,3,4 HAVING sum(d.observations)>=1000'''
    f=c.execute(query).fetchdf()
    f=f.merge(raw[['surface_id','target','cell','feature_a','feature_b','resolution','tail_fraction','tail_side']].drop_duplicates(),on=['surface_id','target','cell'])
    f['edge_bps']=abs(f.subset_bps);f['hidden']=abs(f.pooled_bps)<2
    f.to_parquet(OUT/'specialist_universe.parquet',index=False)
    picks=pd.concat([g.nlargest(20,'edge_bps') for _,g in f[f.hidden].groupby('target')]).drop_duplicates(['surface_id','target','cell','side'])
    c.register('picks',picks[['surface_id','target','cell','side']])
    detail=c.execute('''SELECT d.*,p.side FROM d JOIN picks p USING(surface_id,target,cell)
      WHERE grouping='security' AND observations>=200 AND unique_episodes>=100 AND mean_bps*p.side>=4''').fetchdf()
    detail.to_parquet(OUT/'hidden_specialist_members.parquet',index=False)
    picks.to_csv(OUT/'hidden_specialists.csv',index=False)
    print('SPECIALISTS_COMPLETE',len(f),'supported subsets;',len(picks),'hidden nominations',flush=True)
    print(picks.sort_values('edge_bps',ascending=False)[['surface_id','target','cell','side','securities','observations','subset_bps','pooled_bps']].head(15).to_string(index=False),flush=True)

if __name__=='__main__':main()
