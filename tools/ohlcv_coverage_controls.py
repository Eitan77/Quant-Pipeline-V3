"""One fixed frequent control per mechanism, with no minimum edge gate."""
import json
import pandas as pd
from ohlcv_coverage_research import BASE,OUT
import ohlcv_coverage_execution as execution

def main():
    dest=BASE/'coverage_frequency_controls';dest.mkdir(exist_ok=True)
    x=pd.read_parquet(BASE/'global_screen.parquet')
    x=x[x.basis.eq('raw')&x.target.eq('fwd_raw_5m')&x.tail_fraction.isna()&(x.resolution==3)].copy()
    x['mechanism']=x.feature_a+'|'+x.feature_b.fillna('')
    # Largest populated coarse state, not the best outcome or an optimized tail.
    chosen=x.sort_values('observations',ascending=False).drop_duplicates('mechanism')
    specs=[]
    for z in chosen.itertuples():
        specs.append(dict(name=f'W{len(specs):04d}',surface_id=z.surface_id,feature_a=z.feature_a,feature_b=z.feature_b if pd.notna(z.feature_b) else None,resolution=3,cells=[int(z.cell)],side=int(z.side),horizon=5,tail_fraction=None,tail_side=None,family=z.mechanism,exit_anchor='signal',tick_rounded=True))
    chosen.to_parquet(dest/'fixed_control_states.parquet',index=False);(dest/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2))
    (dest/'CONTRACT.json').write_text(json.dumps(dict(purpose='Prevent rejection of frequent weak-return contexts before execution: one highest-population r3 state per each of the 635 mechanisms, fixed five-minute horizon, sign from descriptive raw mean',minimum_edge_gate=False,minimum_month_gate=False,internal_holdouts=False,sealed_access=False,slots=5,offsets=[-1,0,1,2,3,4,5]),indent=2))
    assert len(specs)==635
    execution.OUT=dest;execution.main()

if __name__=='__main__':main()
