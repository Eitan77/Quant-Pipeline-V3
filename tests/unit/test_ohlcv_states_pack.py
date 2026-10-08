from copy import deepcopy
import numpy as np
from quant_pipeline.features.ohlcv_intraday_states.calculator import OHLCVCalculator
from quant_pipeline.features.ohlcv_intraday_states.spec import DEFAULTS


def fixture(seed=1):
    rng=np.random.default_rng(seed)
    c=100*np.exp(np.cumsum(rng.normal(0,.001,(100,4)),axis=0))
    o=np.vstack([c[0],c[:-1]])
    return dict(open=o,close=c,high=np.maximum(c,o)*1.001,low=np.minimum(c,o)*.999,
                volume=rng.uniform(1000,5000,c.shape),split_factor=np.ones(c.shape)), c[:,0],np.ones(4,bool)


def warm():
    engine=OHLCVCalculator(DEFAULTS)
    for i in range(35):engine.build(*fixture(i))
    return engine


def test_all_feature_prefixes_causal_and_targets_exact():
    engine=warm();other=deepcopy(engine);args=fixture(71);changed=deepcopy(args)
    for key in ['open','close','high','low']:changed[0][key][81:]*=1.2
    changed[0]['volume'][81:]*=2;changed[1][81:]*=1.1
    f,y,q,_=engine.build(*args);ff,yy,qq,_=other.build(*changed)
    assert len(f)==61 and len(y)==12
    for key in f:
        np.testing.assert_allclose(f[key][:81],ff[key][:81],equal_nan=True)
        np.testing.assert_allclose(q[key][:81],qq[key][:81],equal_nan=True)
    c=args[0]['close']
    for n in [1,2,3,5,10,15]:np.testing.assert_allclose(y[f'fwd_raw_{n}m'][:-n],c[n:]/c[:-n]-1)
    engine.close();other.close()


def test_missing_minute_never_compressed():
    engine=warm();bars,market,eligible=fixture(88)
    for key in ['open','high','low','close','volume']:bars[key][60,0]=np.nan
    f,y,_,_=engine.build(bars,market,eligible)
    assert np.isnan(y['fwd_raw_5m'][56:61,0]).all()
    assert np.isnan(f['range_path_efficiency_5m'][60:66,0]).all()
    engine.close()


def test_disk_history_matches_memory(tmp_path):
    a=OHLCVCalculator(DEFAULTS);b=OHLCVCalculator(DEFAULTS,history_root=tmp_path)
    for day in range(36):
        left=a.build(*fixture(day));right=b.build(*fixture(day))
        if day==35:
            for mapping,other in zip(left[:3],right[:3]):
                for key in mapping:np.testing.assert_array_equal(mapping[key],other[key])
    assert len(list(tmp_path.glob('*.npy')))==20
    a.close();b.close();assert not list(tmp_path.glob('*.npy'))


def test_reference_math_and_comparable_share_units():
    engine=warm();other=deepcopy(engine);bars,market,eligible=fixture(99)
    f,_,_,_=engine.build(bars,market,eligible)
    changed=deepcopy(bars);changed['volume']/=10;changed['split_factor']*=10
    ff,_,_,_=other.build(changed,market,eligible)
    np.testing.assert_allclose(f['relative_activity_5m'],ff['relative_activity_5m'],equal_nan=True)
    t=75;n=15;lo=t-n+1;cc=bars['close'][lo:t+1,0];prev=bars['close'][lo-1:t,0]
    oo=bars['open'][lo:t+1,0];hh=bars['high'][lo:t+1,0];ll=bars['low'][lo:t+1,0];vv=bars['volume'][lo:t+1,0]
    r=np.log(cc/prev);dv=(hh+ll+cc)/3*vv
    expected=np.log((r[r>0].sum()/dv[r>0].sum())/(-r[r<0].sum()/dv[r<0].sum()))
    np.testing.assert_allclose(f['impact_asymmetry_15m'][t,0],expected,rtol=1e-10)
    np.testing.assert_allclose(f['body_gap_disagreement_15m'][t,0],np.log(cc/oo).sum()-np.log(oo/prev).sum())
    np.testing.assert_allclose(f['volume_price_alignment_15m'][t,0],r.sum()/abs(r).sum()-(vv*np.sign(r)).sum()/vv.sum())
    np.testing.assert_allclose(f['rejection_skew_15m'][t,0],(np.minimum(oo,cc)-ll-hh+np.maximum(oo,cc)).sum()/(hh-ll).sum())
    np.testing.assert_allclose(f['bar_volume_concentration_15m'][t,0],(vv*vv).sum()/vv.sum()**2)
    engine.close();other.close()
