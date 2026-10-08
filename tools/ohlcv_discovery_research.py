"""Full-year OHLCV discovery campaign. Never reads sealed observations."""
import json
from pathlib import Path
import new_intraday_research as screen

ROOT = Path('D:/AlgoResearch/Quant-Pipeline-V3/runs/ohlcv_intraday_states_cached_20261006')
OUT = ROOT / 'research/full_year_20261007'

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    request = (ROOT / 'request.yaml').read_text()
    assert 'allow_replication_access: false' in request
    assert 'allow_final_holdout_access: false' in request
    scope = {
        'run': ROOT.name, 'discovery': ['2025-05-01', '2026-04-30'],
        'internal_holdouts': False, 'sealed_access': False,
        'entry_offsets_bps': [-1, 0, 1, 2, 3, 4, 5],
        'offset_convention': 'signed per-side execution concession: entry buy C*(1+bps/10000), short sell C*(1-bps/10000); exit reverse. Negative seeks improvement, positive tolerates concession. These are actual limit prices, not extra fees.',
        'fees_bps_per_side': 0,
        'goal': 'Executable finite-capital profit, frequent opportunities and controlled marked drawdown',
        'stages': ['complete surface census', 'diverse mechanism nominations', 'CUDA bar limit replay', 'causal ranking and shared capital', 'bounded quote path validation'],
        'rejection_policy': 'Weak mechanisms get bounded diagnostic checks, not iterative threshold fitting',
        'selection_warning': 'All choices and comparisons are discovery-selected, including months and symbols',
    }
    (OUT / 'RESEARCH_DIRECTIVE.json').write_text(json.dumps(scope, indent=2))
    screen.ROOT, screen.OUT = ROOT, OUT
    screen.main()

if __name__ == '__main__':
    main()
