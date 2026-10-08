"""Month-weighted quote cohort estimates, keeping every attempted entry in accounting."""
import json
import numpy as np
import pandas as pd
from intraday_broad_rank_exit import D

def main():
    import sys
    folder='quote_expanded' if '--expanded' in sys.argv else 'quote_probe';p=D/folder
    proof=json.loads((p/'coverage.json').read_text());assert not proof['errors']
    f=pd.read_parquet(p/'frozen_attempts.parquet');q=pd.read_parquet(p/'quote_detail.parquet');assert q.covered.all() and q['return'].notna().all()
    assert len(f)==proof['sample_attempts']
    library=pd.read_parquet(D/'NOMINATED_LEDGERS.parquet',columns=['candidate','month'])
    counts=library.groupby(['candidate','month']).size().rename('population_n').reset_index();sample=f.groupby(['candidate','month']).size().rename('sample_n').reset_index()
    f=f.merge(counts,on=['candidate','month'],validate='many_to_one').merge(sample,on=['candidate','month'],validate='many_to_one');f['weight']=f.population_n/f.sample_n
    q=q.merge(f[['trade_id','month','weight','rule','ranking','exit_policy','entry_mode']],on='trade_id',validate='many_to_one')
    rows=[]
    for key,g in q.groupby(['candidate','subset','slots','latency_ms','bps_per_side']):
        month=g.groupby('month')['return'].sum();w=g.weight.to_numpy();ret=g['return'].to_numpy()
        rows.append(dict(zip(['candidate','subset','slots','latency_ms','bps_per_side'],key))|{'rule':g.rule.iloc[0],'ranking':g.ranking.iloc[0],'exit_policy':g.exit_policy.iloc[0],'entry_mode':g.entry_mode.iloc[0],'attempts':len(g),'symbols':g.symbol.nunique(),'sample_months':len(month),'positive_sample_months':int((month>0).sum()),'weighted_mean_bps':float(np.sum(w*ret)/np.sum(w)*10000),'unweighted_mean_bps':float(ret.mean()*10000),'entry_quote_age_p95_ms':g.entry_quote_age_ms.quantile(.95),'median_spread_bps':g.entry_spread_bps.median()})
    stats=pd.DataFrame(rows);stats.to_csv(p/'cohort_stats.csv',index=False)
    (p/'COHORT_STATS_CONTRACT.json').write_text(json.dumps({'weight':'frozen accepted attempts per month / sampled attempts per month','missed_entries':'retained at zero, included in denominators','samples_overlap_across_variants':True,'weighted_mean_is_not_account_profit':True,'no_annual_extrapolation':True},indent=2))
    if folder=='quote_probe':
        # Test feasible low-cost price settings too; no +2-only gate.
        positive=stats[(stats.latency_ms==100)&stats.bps_per_side.isin([-1,0,1,2])&(stats.weighted_mean_bps>0)]
        best=positive.sort_values(['weighted_mean_bps','positive_sample_months'],ascending=False).drop_duplicates('rule')
        best.to_csv(D/'POSITIVE_FAMILY_COHORTS.csv',index=False)
        (D/'EXPANDED_QUOTE_CHOICES.json').write_text(json.dumps([[r.candidate,r.subset,int(r.slots)] for r in best.itertuples()],indent=2))
        print('POSITIVE_FAMILIES',len(best));print(best[['rule','candidate','bps_per_side','weighted_mean_bps','positive_sample_months']].to_string(index=False))
    else:print(stats[(stats.latency_ms==100)&stats.bps_per_side.isin([-1,0,2])][['candidate','bps_per_side','weighted_mean_bps','positive_sample_months']].to_string(index=False))

if __name__=='__main__':main()
