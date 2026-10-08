"""Exhaustive raw-target temporal and cross-sectional census, no finalist-only gate."""
import json
import duckdb
import pandas as pd
from new_intraday_research import ROOT,OUT

def main():
    raw=pd.read_parquet(OUT/'global_screen.parquet');raw=raw[raw.target.str.match(r'fwd_raw_\d+m$')]
    c=duckdb.connect();c.execute("SET memory_limit='5GB'");c.execute('SET threads=3');c.execute("SET temp_directory='D:/AlgoResearch/Quant-Pipeline-V3/scratch/duckdb'")
    print('CENSUS_BIND',raw.filename.nunique(),'files',flush=True)
    c.read_parquet(raw.filename.unique().tolist(),union_by_name=True).create_view('d')
    c.register('keys',raw[['surface_id','target','cell','side']])
    result=c.execute('''SELECT d.surface_id,d.target,d.cell,
      count(*) FILTER(WHERE grouping='month') month_count,
      count(*) FILTER(WHERE grouping='month' AND mean_bps*k.side>0) positive_months,
      min(mean_bps*k.side) FILTER(WHERE grouping='month') worst_month_bps,
      max(mean_bps*k.side) FILTER(WHERE grouping='month') best_month_bps,
      max(abs(mean_bps*observations)) FILTER(WHERE grouping='month')/
        nullif(sum(abs(mean_bps*observations)) FILTER(WHERE grouping='month'),0) top_month_abs_contribution,
      count(*) FILTER(WHERE grouping='security' AND observations>=100) supported_securities,
      avg((mean_bps*k.side>0)::INTEGER) FILTER(WHERE grouping='security' AND observations>=100) positive_security_fraction,
      max(abs(mean_bps)) FILTER(WHERE grouping='security' AND observations>=200) best_security_abs_bps,
      count(*) FILTER(WHERE grouping='security' AND observations>=200 AND mean_bps>=4) long_specialist_count,
      count(*) FILTER(WHERE grouping='security' AND observations>=200 AND mean_bps<=-4) short_specialist_count
      FROM d JOIN keys k USING(surface_id,target,cell) WHERE grouping IN ('month','security')
      GROUP BY 1,2,3''').fetchdf()
    result=raw.merge(result,on=['surface_id','target','cell'],how='left',validate='one_to_one')
    result['discovery_observation_fraction']=result.observations/45404726
    result['discovery_weighted_bps']=result.edge_bps*result.discovery_observation_fraction
    result.to_parquet(OUT/'all_raw_coverage_census.parquet',index=False)
    # Explicit family ledger: every declared feature and numbered pair has a disposition.
    manifest=json.loads((ROOT/'evidence/reader.json').read_text());surfaces=pd.DataFrame(manifest['surfaces'])
    counted=result.groupby('surface_id').agg(raw_cells=('cell','size'),best_abs_edge=('edge_bps','max'),largest_supported_specialist=('best_security_abs_bps','max'),best_month_count=('positive_months','max')).reset_index()
    ledger=surfaces.merge(counted,left_on='key',right_on='surface_id',how='left')
    ledger['review_stage']='all_cells_horizons_basis_resolution + raw_temporal_security_census'
    ledger.to_csv(OUT/'SURFACE_COVERAGE_LEDGER.csv',index=False)
    (OUT/'COVERAGE_CENSUS_COMPLETE.json').write_text(json.dumps({'declared_surfaces':len(surfaces),'reviewed_populated_raw_cells':len(result),'surfaces_with_raw_evidence':int(ledger.raw_cells.notna().sum()),'discovery_only':True,'execution_replay_exhaustive':False,'note':'Every result is screened. This is not a claim that every conceivable strategy/filter/exit is tested.'},indent=2))
    print('CENSUS_COMPLETE',len(result),'raw cells',len(ledger),'surface dispositions',flush=True)

if __name__=='__main__':main()
