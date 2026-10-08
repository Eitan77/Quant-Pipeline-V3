"""Two fixed horizon checks for the raw profile disagreement finding."""
import json
import numpy as np
import pandas as pd
import ohlcv_bar_research as bar
from ohlcv_fresh_findings import BASE,OUT

def main():
    specs=[dict(name=f'F{h:02d}',surface_id='raw_profile_disagreement',feature_a='typical_volume_balance_15m',feature_b='typical_profile_node_distance_15m',resolution=5,cells=[4],side=1,horizon=h,tail_fraction=None,tail_side=None,family='profile_disagreement',exit_anchor='signal',tick_rounded=True) for h in [5,15]]
    (OUT/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2))
    (OUT/'BAR_CONTRACT.json').write_text(json.dumps(dict(rules=specs,slots=5,entry_mode='fresh',simultaneous_priority='prior-session liquidity',offsets=bar.LEVELS,internal_holdouts=False,sealed_access=False,warning='Bar touches are optimistic attainability checks; quote replay required'),indent=2))
    bar.OUT=OUT;bar.replay(entry_modes=['fresh'],rankings=['liquidity'],sleeve_counts=[5])

if __name__=='__main__':main()
