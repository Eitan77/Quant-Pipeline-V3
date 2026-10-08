"""Broad r5 neighboring regions, three target bases; no selected ticker identities."""
import json
import duckdb
import numpy as np
import pandas as pd
from new_intraday_research import ROOT,OUT

D=OUT/'structure_restart'
STRUCTURE={'absorption_score_1m','avg_trade_size_tod_tail_1m','clv_signed_1m','dollar_per_trade_tod_tail_1m','effort_result_1m','impact_per_dollar_1m','impact_tod_tail_1m','lower_rejection_pressure_1m','pressure_return_divergence_1m','range_per_dollar_1m','signed_dollar_pressure_1m','signed_volume_pressure_1m','trade_intensity_mismatch_1m','upper_rejection_pressure_1m','volume_return_mismatch_1m','vwap_bar_location_1m','vwap_close_location_1m','vwap_pressure_1m','wick_skew_pressure_1m','peer_gap_1m','peer_gap_velocity_1m','peer_lead_pred_1m','peer_basket_resid_1m','lagged_market_response_gap_1m','network_follow_strength','network_lead_strength','resid_rank_accel_1m','resid_rank_velocity_1m','post_shock_recovery_1m'}

def main():
    D.mkdir(exist_ok=True)
    contract={'purpose':'higher frequency broad market-structure restart','regions':'ordinary r5 adjacent two-bin singles or 2x2 dual blocks; no rare tails or security whitelist','horizons':[1,2,3,5,10],'bases':['raw','beta_resid','factor_resid'],'selection':'both residual bases and raw agree; broad >=20000 observations; temporal evidence then mechanism diversity','warning':'residual means diagnose exposure, not hedge fills or profits','sealed_access':False}
    (D/'SEARCH_CONTRACT.json').write_text(json.dumps(contract,indent=2))
    x=pd.read_parquet(OUT/'global_screen.parquet')
    x=x[(x.resolution==5)&x.tail_fraction.isna()&x.target.str.match(r'fwd_(raw|beta_resid|factor_resid)_(1|2|3|5|10)m$')&(x.feature_a.isin(STRUCTURE)|x.feature_b.isin(STRUCTURE))]
    rows=[]
    for surface,g in x.groupby('surface_id',sort=False):
        first=g.iloc[0];dual=pd.notna(first.feature_b)
        regions=[[a*5+b,(a+1)*5+b,a*5+b+1,(a+1)*5+b+1] for a in range(4) for b in range(4)] if dual else [[a,a+1] for a in range(4)]
        for h in [1,2,3,5,10]:
            for cells in regions:
                vals={};counts={}
                for basis in ['raw','beta_resid','factor_resid']:
                    z=g[(g.target==f'fwd_{basis}_{h}m')&g.cell.isin(cells)]
                    n=z.observations.sum();counts[basis]=int(n);vals[basis]=float((z.mean_bps*z.observations).sum()/n) if n else np.nan
                if not all(np.isfinite(list(vals.values()))):continue
                side=1 if vals['raw']>=0 else -1
                rows.append({'surface_id':surface,'feature_a':first.feature_a,'feature_b':first.feature_b,'resolution':5,'cells':json.dumps(cells),'horizon':h,'side':side,'observations':counts['raw'],'raw_bps':side*vals['raw'],'beta_resid_bps':side*vals['beta_resid'],'factor_resid_bps':side*vals['factor_resid'],'minimum_basis_bps':min(side*v for v in vals.values()),'raw_filename':g[g.target==f'fwd_raw_{h}m'].filename.iloc[0]})
    s=pd.DataFrame(rows);s['observation_fraction']=s.observations/45404726
    s.to_parquet(D/'broad_region_screen.parquet',index=False)
    eligible=s[(s.observations>=20000)&(s.minimum_basis_bps>0)&(s.raw_bps>=1)]
    # Diverse horizons and weighted opportunity support, not edge alone.
    picks=[]
    for h,g in eligible.groupby('horizon'):
        picks.extend([g.nlargest(12,'minimum_basis_bps'),g.assign(opportunity_score=g.minimum_basis_bps*g.observation_fraction).nlargest(12,'opportunity_score')])
    n=pd.concat(picks).drop_duplicates(['surface_id','horizon','cells']).reset_index(drop=True)
    n['candidate_id']=np.arange(len(n));keys=[]
    for r in n.itertuples():
        for basis in ['raw','beta_resid','factor_resid']:
            for cell in json.loads(r.cells):keys.append({'candidate_id':r.candidate_id,'surface_id':r.surface_id,'target':f'fwd_{basis}_{r.horizon}m','cell':cell,'side':r.side,'basis_name':basis})
    k=pd.DataFrame(keys);c=duckdb.connect();c.execute("SET threads=3");c.execute("SET memory_limit='4GB'")
    paths=x[x.surface_id.isin(n.surface_id)].filename.unique().tolist();c.read_parquet(paths,union_by_name=True).create_view('d');c.register('k',k)
    monthly=c.execute("SELECT candidate_id,basis_name,group_value AS month_key,sum(d.observations) AS observations,sum(d.observations*d.mean_bps*k.side)/sum(d.observations) AS signed_bps FROM d JOIN k USING(surface_id,target,cell) WHERE grouping='month' GROUP BY 1,2,3").fetchdf().rename(columns={'month_key':'month'})
    monthly.to_csv(D/'broad_region_monthly.csv',index=False)
    m=monthly.groupby(['candidate_id','basis_name']).agg(months=('month','size'),positive_months=('signed_bps',lambda z:int((z>0).sum())),worst_month_bps=('signed_bps','min')).unstack('basis_name');m.columns=['_'.join(v) for v in m.columns];n=n.merge(m,on='candidate_id')
    n.to_csv(D/'broad_region_nominees.csv',index=False)
    robust=n[(n.positive_months_raw>=10)&(n.positive_months_beta_resid>=10)&(n.positive_months_factor_resid>=10)].sort_values('minimum_basis_bps',ascending=False)
    print('BROAD_REGIONS',len(s),'SUPPORTED_CROSS_BASIS',len(eligible),'TEMPORAL_NOMINEES',len(n),'CONSISTENT',len(robust),flush=True)
    cols=['surface_id','feature_a','feature_b','cells','horizon','side','observations','raw_bps','beta_resid_bps','factor_resid_bps','positive_months_raw','positive_months_beta_resid','positive_months_factor_resid']
    print(robust[cols].head(20).to_string(index=False),flush=True)
    selected=robust.drop_duplicates(['feature_a','feature_b']).head(12)
    specs=[]
    for r in selected.itertuples():specs.append({'name':f'structure_{r.candidate_id}_{r.surface_id}_h{r.horizon}','feature_a':r.feature_a,'feature_b':r.feature_b if pd.notna(r.feature_b) else None,'resolution':5,'cells':json.loads(r.cells),'side':int(r.side),'horizon':int(r.horizon),'tail_fraction':None,'tail_side':None})
    (D/'frozen_candidates.json').write_text(json.dumps(specs,indent=2))
    (D/'SCREEN_COMPLETE.json').write_text(json.dumps({'regions':len(s),'eligible':len(eligible),'temporal_nominees':len(n),'consistent':len(robust),'selected_distinct_rules':len(specs),'quote_execution_validated':False},indent=2))

if __name__=='__main__':main()
