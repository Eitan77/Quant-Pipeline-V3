"""Inspect security-only effects even when the pooled mean cancels them."""
import json
import duckdb
from ohlcv_discovery_research import ROOT, OUT

def main():
    files=[]
    for p in (ROOT/'evidence/distributions').glob('*.json'):
        files.extend(str(ROOT/a['path']) for a in json.loads(p.read_text()).get('artifacts',[]))
    c=duckdb.connect();c.execute("SET memory_limit='4GB'");c.execute('SET threads=4');c.execute("SET temp_directory='D:/AlgoResearch/Quant-Pipeline-V3/scratch/ohlcv_specialists'")
    c.read_parquet(sorted(set(files)),union_by_name=True,filename=True).create_view('d')
    print('SPECIALIST_CENSUS_START',flush=True)
    # Fixed breadth/episode floor limits one-off and tiny selected ticker effects.
    rows=c.execute('''SELECT * FROM (SELECT *,abs(mean_bps) signed_edge_bps,
          row_number() OVER (PARTITION BY feature_a,target,sign(mean_bps) ORDER BY abs(mean_bps)*sqrt(unique_episodes) DESC) pick
        FROM d WHERE grouping='security' AND regexp_matches(target,'^fwd_raw_[0-9]+m$')
          AND observations>=1000 AND unique_episodes>=500 AND abs(mean_bps)>=1)
        WHERE pick<=3''').fetchdf()
    rows.to_parquet(OUT/'security_specialist_census.parquet',index=False)
    rows.to_csv(OUT/'security_specialist_census.csv',index=False)
    (OUT/'SPECIALIST_CENSUS_COMPLETE.json').write_text(json.dumps({'distribution_files':len(set(files)),'nominations':len(rows),'all_security_groups_screened':True,'selection':'full-year discovery; not independent validation','floors':{'observations':1000,'episodes':500,'edge_bps':1},'sealed_access':False},indent=2))
    print('SPECIALIST_CENSUS_COMPLETE',len(rows),flush=True)
    print(rows[['feature_a','feature_b','target','group_value','cell','mean_bps','observations','unique_episodes']].sort_values('signed_edge_bps' if False else 'mean_bps',ascending=False).head(12).to_string(index=False),flush=True)

if __name__=='__main__':main()
