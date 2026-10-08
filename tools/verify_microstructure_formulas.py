"""Independent design checks, not a production feature pack or alpha backtest."""
import json
from pathlib import Path
import numpy as np


def touch(b, a, B, A):
    if min(b, a, B, A) <= 0 or a <= b:
        return np.full(4, np.nan)
    mid = (a + b) / 2
    return np.array([10000 * (a - b) / mid, (B - A) / (B + A),
                     ((a * B + b * A) / (B + A) - mid) / (a - b), B + A])


def ofi(previous, current):
    b0, a0, B0, A0 = previous
    b, a, B, A = current
    if not np.isfinite(touch(*previous)).all() or not np.isfinite(touch(*current)).all():
        return np.nan
    return (int(b >= b0) * B - int(b <= b0) * B0
            - int(a <= a0) * A + int(a >= a0) * A0)


def ratio(numerator, denominator):
    return numerator / denominator if denominator > 0 else np.nan


def robz(x, history):
    median = np.median(history)
    return ratio(x - median, 1.4826 * np.median(np.abs(history - median)))


def strict_quote(stamps, quotes, stamp, max_age=1):
    eligible = [i for i, t in enumerate(stamps) if t < stamp and stamp-t <= max_age]
    return quotes[eligible[-1]] if eligible else None


def run():
    checks = []
    def check(name, actual, expected):
        np.testing.assert_allclose(actual, expected, atol=1e-10, rtol=1e-10, equal_nan=True)
        checks.append(name)
    # Hand-computed touch quantities and algebraic identity over distinct states.
    check('balanced_touch', touch(99, 101, 10, 10), [200, 0, 0, 20])
    check('bid_pressure', touch(99, 101, 30, 10), [200, .5, .25, 40])
    check('ask_pressure', touch(99, 101, 10, 30), [200, -.5, -.25, 40])
    for b, a, B, A in [(10, 10.5, 2, 8), (90, 110, 150, 50), (30, 31, 7, 7)]:
        z = touch(b, a, B, A)
        check('microprice_identity_'+str(b), z[2], z[1]/2)
    check('locked_quote_unavailable', touch(100, 100, 10, 10), [np.nan]*4)
    check('zero_size_unavailable', touch(99, 101, 0, 10), [np.nan]*4)
    old = (99, 101, 10, 10)
    check('bid_size_addition', ofi(old, (99, 101, 15, 10)), 5)
    check('ask_size_addition', ofi(old, (99, 101, 10, 15)), -5)
    check('bid_price_improvement', ofi(old, (100, 101, 7, 10)), 7)
    check('ask_price_improvement', ofi(old, (99, 100, 10, 7)), -7)
    check('bid_price_retreat', ofi(old, (98, 101, 7, 10)), -10)
    check('ask_price_retreat', ofi(old, (99, 102, 10, 7)), 10)
    check('unknown_dollars_stay_in_denominator', ratio(300-100, 300+100+100), .4)
    check('zero_trade_ratio_unavailable', ratio(0, 0), np.nan)
    check('constant_baseline_unavailable', robz(2, [1, 1, 1]), np.nan)
    check('robust_baseline_scale', robz(4, [1, 2, 3]), 2/1.4826)
    check('duration_weighting', np.average([.5, -.5], weights=[1, 3]), -.25)
    check('shock_retention_half', ratio(np.log(102/100), abs(np.log(104.04/100))), .5)
    check('spread_recovery_half', ratio(.10-.06, .10-.02), .5)
    check('depth_recovery_half', ratio(60-20, 100-20), .5)
    check('breakout_dwell', ratio(20, 30), 2/3)
    check('long_return_direction', 10000*np.log(101/100), 99.50330853168092)
    # The tied/future quote must not influence trade classification.
    stamps = [0, .5, 1, 2]
    quotes = [old, old, (98, 100, 10, 10), (150, 152, 10, 10)]
    check('strict_prior_quote', strict_quote(stamps, quotes, 1), old)
    check('future_mutation_invariant', strict_quote(stamps, quotes[:-1]+[(1, 2, 1, 1)], 1), old)
    assert strict_quote(stamps, quotes, 4) is None
    checks.append('stale_quote_unavailable')
    # Standardization must exclude future data; changing later history has no effect.
    history = np.array([1., 2., 3., 500.])
    before = robz(4, history[:3]); history[3] = -500
    check('prior_baseline_future_invariant', robz(4, history[:3]), before)
    root = Path(__file__).resolve().parents[1]
    design = json.loads((root/'docs/research/MICROSTRUCTURE_RUN_DESIGN_20261005.json').read_text())
    ids = {f['id'] for f in design['features']}
    assert len(ids) == len(design['features']) == 50
    assert all(p['a'] in ids and p['b'] in ids for p in design['pairs'])
    assert design['targets']['horizons_seconds'] == [5, 15, 30, 60, 120, 180, 300, 600, 900]
    by = {f['id']: f for f in design['features']}
    horizons = set(design['targets']['horizons_seconds'])
    registry = design['targets']['registry']
    assert len({target['id'] for target in registry}) == len(registry) == 99
    moments = {target['id']: target['horizon_seconds'] for target in registry if target['type'] == 'moment'}
    assert len(moments) == 27
    for feature in by.values():
        assert set(feature['target_horizons_seconds']) <= horizons
        assert set(feature['target_ids']) == {key for key, h in moments.items() if h in feature['target_horizons_seconds']}
        if feature['window_seconds'] == 5:
            assert {5, 15, 30} <= set(feature['target_horizons_seconds'])
    seen = set()
    for pair in design['pairs']:
        key = tuple(sorted([pair['a'], pair['b']]))
        assert pair['a'] != pair['b'] and key not in seen
        seen.add(key)
        a, b = by[pair['a']], by[pair['b']]
        assert not (a['role'] == b['role'] == 'context')
        expected = (set(a['target_horizons_seconds']) if b['role'] == 'context'
                    else set(a['target_horizons_seconds']) | set(b['target_horizons_seconds']))
        assert set(pair['target_horizons_seconds']) == expected
        assert set(pair['target_ids']) == {key for key, h in moments.items() if h in expected}
        assert pair['mechanism_rationales']
    checks.extend(['short_features_have_short_targets', 'pair_horizon_masks_reconciled',
                   'unique_unordered_pairs', 'no_context_only_pairs'])
    # Each horizon's long/short touch P&L must reflect two touches, not midpoint gains.
    check('long_crossing_spread_cost', 10000*(100/101-1), -10000/101)
    check('short_crossing_spread_cost', 10000*(1-101/100), -100)
    # MFE/MAE include the decision midpoint: favorable >=0, adverse <=0.
    prices = np.array([100., 102., 99., 101.])
    path = 10000*np.log(prices/prices[0])
    check('long_path_excursions', [path.max(), path.min()], [10000*np.log(1.02), 10000*np.log(.99)])
    check('short_path_excursions', [(-path).max(), (-path).min()], [-10000*np.log(.99), -10000*np.log(1.02)])
    receipt = dict(status='passed', checks=checks, count=len(checks),
                   scope='independent math examples and manifest checks; not production implementation parity',
                   real_data_pack_verified=False, tradable_alpha_verified=False)
    (root/'docs/research/MICROSTRUCTURE_FORMULA_CHECKS_20261005.json').write_text(json.dumps(receipt, indent=2))
    print(f'{len(checks)} checks passed; {len(by)} features, {len(seen)} pairs; real-data parity pending')


if __name__ == '__main__':
    run()
