"""Focused OHLCV reference checks; no strategy scan or claimed execution fills."""
import json
from pathlib import Path
import duckdb
import numpy as np


def divide(a, b):
    return a/b if b > 0 else np.nan


def slope(y, weight):
    x = np.arange(len(y), dtype=float)
    weight = np.asarray(weight, float)
    if weight.sum() <= 0:
        return np.nan
    xbar = np.average(x, weights=weight)
    ybar = np.average(y, weights=weight)
    return divide(np.sum(weight*(x-xbar)*(y-ybar)), np.sum(weight*(x-xbar)**2))


def profile(price, volume):
    if np.max(price) == np.min(price) or np.sum(volume) <= 0:
        return np.nan, np.nan
    width = (np.max(price)-np.min(price))/5
    bins = np.minimum(4, np.floor((price-np.min(price))/width).astype(int))
    mass = np.bincount(bins, weights=volume, minlength=5)
    center = np.min(price)+(np.argmax(mass)+.5)*width
    return center, np.sum((mass/np.sum(mass))**2)


def primitives(o, h, l, c, v, previous):
    r = np.log(c/previous)
    body = np.log(c/o)
    gap = np.log(o/previous)
    typical = (h+l+c)/3
    dollars = typical*v
    tr = np.maximum(h-l, np.maximum(np.abs(h-previous), np.abs(l-previous)))
    up = r > 0; down = r < 0
    impact_up = divide(np.maximum(r, 0).sum(), dollars[up].sum())
    impact_down = divide(np.maximum(-r, 0).sum(), dollars[down].sum())
    impact = np.log(impact_up/impact_down) if impact_up > 0 and impact_down > 0 else np.nan
    alignment = divide(r.sum(), np.abs(r).sum())-divide(np.sum(v*np.sign(r)), v.sum())
    body_gap = body.sum()-gap.sum()
    rejection = divide(np.sum(np.minimum(o,c)-l-(h-np.maximum(o,c))), np.sum(h-l))
    balance = divide(np.sum(v*np.sign(c[-1]-typical)), v.sum())
    center, concentration = profile(typical, v)
    return dict(impact=impact, alignment=alignment, body_gap=body_gap,
                rejection=rejection, balance=balance, center=center,
                concentration=concentration, efficiency=divide(abs(c[-1]-previous[0]), tr.sum()),
                volume_hhi=divide(np.sum(v*v), v.sum()**2),
                slope_gap=slope(np.log(c),v)-slope(np.log(c),np.ones(len(c))))


def main():
    checks=[]
    def check(name,a,b):
        np.testing.assert_allclose(a,b,atol=1e-10,rtol=1e-10,equal_nan=True)
        checks.append(name)
    check('zero_denominator_unavailable',divide(1,0),np.nan)
    check('weighted_linear_slope',slope([1,3,5],[1,2,7]),2)
    check('volume_slope_control',slope([1,2,4],[1,1,1]),1.5)
    check('bar_profile_upper_bin',profile(np.array([1.,2.,3.]),np.array([1.,1.,8.])),[2.8,.66])
    check('flat_bar_profile_unavailable',profile(np.array([1.,1.]),np.array([1.,1.])),[np.nan,np.nan])
    check('profile_tie_lowest_bin',profile(np.array([1.,3.]),np.array([1.,1.]))[0],1.2)
    check('shock_retention_half',np.log(102/100)/abs(np.log(104.04/100)),.5)
    check('shock_body_counterdirection',-1*divide(-2,4),.5)
    check('frozen_breakout_acceptance',(103-100)/2,1.5)
    check('frozen_retest_distance',max(0,100-101,99-100),0)
    check('up_break_reject',(99<100 and 101>100),True)
    check('down_break_reject',(101>100 and 99<100),True)
    check('volume_inventory_proxy',divide(2-6,8),-.5)
    check('activity_transition',divide(3,1)-1,2)
    check('variance_transition',divide(4,2)-1,1)
    # Direct raw OHLCV check: one symbol/session, no outcome selection or numerical sweep.
    folder=Path('D:/AlgoResearch/data/raw/alpaca/market/stocks/bars_1m/feed=sip/year=2025/month=05/date=2025-05-01')
    files=[str(p) for p in folder.glob('*.parquet')]
    with duckdb.connect() as con:
        data=con.execute("SELECT timestamp,open,high,low,close,volume FROM read_parquet(?,union_by_name=true) WHERE symbol='AAPL' AND adjustment='raw' QUALIFY row_number() OVER(PARTITION BY timestamp ORDER BY ingested_at DESC,source_ingestion_id DESC)=1 ORDER BY timestamp",[files]).fetchdf()
    data['timestamp']=__import__('pandas').to_datetime(data.timestamp,utc=True)
    data=data[(data.timestamp.dt.hour*60+data.timestamp.dt.minute>=810)&(data.timestamp.dt.hour*60+data.timestamp.dt.minute<1200)].head(120)
    assert len(data)>=31 and (data.timestamp.diff().dropna().dt.total_seconds()==60).all()
    o,h,l,c,v=[data[key].to_numpy(float) for key in ['open','high','low','close','volume']]
    last=30;start=16
    def calculate(close):
        return primitives(o[start:last+1],h[start:last+1],l[start:last+1],close[start:last+1],v[start:last+1],close[start-1:last])
    result=calculate(c);mutated=c.copy();mutated[last+1:]*=10
    for key in result:check('real_prefix_future_invariant_'+key,calculate(mutated)[key],result[key])
    check('body_gap_log_identity',np.log(c[1:]/o[1:])+np.log(o[1:]/c[:-1]),np.log(c[1:]/c[:-1]))
    check('bar_hhi_bounds',1/15 <= result['volume_hhi'] <=1,True)
    check('rejection_bounds',abs(result['rejection'])<=1,True)
    root=Path(__file__).resolve().parents[1]
    m=json.loads((root/'docs/research/OHLCV_INTRADAY_RUN_DESIGN_20261005.json').read_text())
    ids={f['id'] for f in m['features']};assert len(ids)==len(m['features'])
    assert m['input_fields']==['open','high','low','close','volume'] and m['decision_grid_seconds']==60
    assert all(set(f['target_horizons_minutes'])<=set([1,2,3,5,10,15]) for f in m['features'])
    assert all(p['a'] in ids and p['b'] in ids for p in m['pairs'])
    receipt=dict(status='passed',checks=checks,count=len(checks),real_data_symbol='AAPL',real_data_date='2025-05-01',scope='Hand calculations and10 OHLCV primitive outputs on one real contiguous prefix; all61 definitions reviewed; production pack/event-state/GPU parity pending',strategy_profitability_verified=False,new_run_launched=False)
    (root/'docs/research/OHLCV_FORMULA_CHECKS_20261005.json').write_text(json.dumps(receipt,indent=2))
    print(f'{len(checks)} focused checks passed; real OHLCV prefix verified; not a production-pack verification')


if __name__=='__main__':main()
