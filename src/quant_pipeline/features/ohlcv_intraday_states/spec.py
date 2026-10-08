from pathlib import Path
import json
SPEC=json.loads(Path(__file__).with_name('spec.json').read_text())
FEATURES=tuple(x['id'] for x in SPEC['features'])
TARGETS=tuple(x['id'] for x in SPEC['targets'])
DEFAULTS=dict(model_sessions=20,tod_sessions=20,tod_min_sessions=15,resolutions=[3,5,10],empirical_bins='eligible_same_clock_cross_section',episode_gap_minutes=1)
def registry(settings):
    if set(settings)-set(DEFAULTS): raise ValueError('Unknown OHLCV settings')
    cfg=DEFAULTS|settings
    if cfg!=DEFAULTS: raise ValueError('Frozen OHLCV settings changed; version the spec')
    return SPEC,cfg
