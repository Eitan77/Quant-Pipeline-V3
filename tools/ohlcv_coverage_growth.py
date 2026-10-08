"""One bounded slower-repricing hypothesis, not a hold-time optimization."""
import json
import pandas as pd
from ohlcv_coverage_research import BASE,OUT
import ohlcv_coverage_execution as execution

def main():
    dest=BASE/'coverage_growth_control';dest.mkdir(exist_ok=True)
    x=pd.read_parquet(OUT/'oriented_all_states.parquet')
    # Canonical shock-retention mechanism; take the broadest supported state.
    e=x[(x.horizon==15)&x.feature_a.eq('shock_retention_10m')&x.feature_b.eq('stale_close_share_5m')&(x.episodes>=10000)&(x.fresh_mean_bps>=1)&(x.fresh_excess_bps>0)&(x.fresh_positive_months>=8)&(x.neighbor_bps>0)]
    chosen=e.nlargest(1,'episodes');assert len(chosen)==1
    z=chosen.iloc[0];profile=x[(x.definition==z.definition)&(x.cell==z.cell)].copy();profile.to_csv(dest/'observed_response_shape.csv',index=False)
    assert z.side*profile.loc[profile.horizon==5,'side'].iloc[0]*profile.loc[profile.horizon==5,'fresh_mean_bps'].iloc[0]<z.fresh_mean_bps
    specs=[dict(name=f'L{h:02d}',surface_id='growth_control',feature_a=z.feature_a,feature_b=z.feature_b,resolution=5,cells=[int(z.cell)],side=int(z.side),horizon=h,tail_fraction=None,tail_side=None,family='shock_retention_slower_repricing',direction_column=z.direction_column,exit_anchor='signal',tick_rounded=True) for h in [30,60]]
    (dest/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2));(dest/'CONTRACT.json').write_text(json.dumps(dict(question='Does continued post-shock mean reversion beyond the saved 15-minute targets pay for execution?',selection='One broad canonical shock-retention state selected by episode count, then fixed 30 and 60 minute controls; no intermediate times or further tuning',internal_holdouts=False,sealed_access=False),indent=2))
    execution.OUT=dest;execution.main()

if __name__=='__main__':main()
