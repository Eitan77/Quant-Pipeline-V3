"""Coverage gap: frequent supported candidates omitted by per-family compression."""
import json
import pandas as pd
from ohlcv_discovery_research import OUT

def main():
    dest=OUT/'hf_reopen';dest.mkdir(exist_ok=True)
    x=pd.read_parquet(OUT/'diverse_nominees.parquet');old=json.loads((OUT/'causal_account/frozen_bar_rules.json').read_text())
    used={(s['surface_id'],s['horizon'],c) for s in old for c in s['cells']}
    x['horizon']=x.target.str.extract(r'(\d+)m').astype(int)
    x=x[[(z.surface_id,z.horizon,z.cell) not in used for z in x.itertuples()]]
    eligible=x[(x.unique_episodes>=5000)&(x.horizon<=5)&(x.positive_months>=8)&(x.positive_security_fraction>=.5)].copy()
    # One strongest frequency-weighted candidate per exact feature/pair and sign,
    # rather than compressing unrelated horizon/profile variants into one family.
    chosen=eligible.sort_values('weighted_bps',ascending=False).drop_duplicates(['feature_a','feature_b','side']).head(20)
    specs=[]
    for i,z in enumerate(chosen.itertuples()):
        specs.append(dict(name=f'H{i:03d}',surface_id=z.surface_id,feature_a=z.feature_a,feature_b=z.feature_b if pd.notna(z.feature_b) else None,resolution=int(z.resolution),cells=[int(z.cell)],side=int(z.side),horizon=int(z.horizon),tail_fraction=float(z.tail_fraction) if pd.notna(z.tail_fraction) else None,tail_side=z.tail_side if pd.notna(z.tail_side) else None,family=z.family,nomination_mean_bps=float(z.edge_bps),positive_months=int(z.positive_months),exit_anchor='signal',tick_rounded=True))
    chosen.to_parquet(dest/'omitted_supported_nominations.parquet',index=False)
    (dest/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2))
    (dest/'CONTRACT.json').write_text(json.dumps({'reason':'Earlier broad census compressed each family to one headline weighted/edge nominee; frequent exact-feature variants remained untested','eligible_omitted':len(eligible),'definitions':len(specs),'thresholds':'No new fitted thresholds: original recorded cells/tails','discovery_only':True,'internal_holdouts':False,'sealed_access':False,'execution':'Signal-anchored, raw prices, penny rounding, all -1 through +5bp, capital reservation'},indent=2))
    print('HF_REOPEN_RULES',len(specs),'OMITTED_SUPPORTED',len(eligible),flush=True)

if __name__=='__main__':main()
