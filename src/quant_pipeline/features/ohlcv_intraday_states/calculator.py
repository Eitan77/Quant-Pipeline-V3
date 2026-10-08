"""OHLCV input calculator for the unchanged shared production scanner."""
from collections import deque
from pathlib import Path
import warnings
import numpy as np
from quant_pipeline.features.intraday_expansion.math import lag, rolling, cs_rank
from .spec import FEATURES, TARGETS


def div(a, b):
    a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
    return np.divide(a, b, out=np.full(a.shape, np.nan), where=np.isfinite(b) & (b > 0))


def roll_quantile(x, n, q, prior=False):
    if prior: x = lag(x)
    out = np.full_like(x, np.nan)
    if len(x) >= n:
        w = np.lib.stride_tricks.sliding_window_view(x, n, axis=0)
        out[n-1:] = np.quantile(w, q, axis=-1)
    return out


def weighted_slope(y, weight, n):
    out = np.full_like(y, np.nan)
    if len(y) < n: return out
    z = np.lib.stride_tricks.sliding_window_view(y, n, axis=0)
    w = np.lib.stride_tricks.sliding_window_view(weight, n, axis=0)
    x = np.arange(n, dtype=float)
    total = w.sum(-1); xm = div((w*x).sum(-1), total); ym = div((w*z).sum(-1), total)
    out[n-1:] = div((w*(x-xm[..., None])*(z-ym[..., None])).sum(-1),
                   (w*(x-xm[..., None])**2).sum(-1))
    return out


def rolling_corr(a, b, n):
    am = rolling(a, n, 'mean'); bm = rolling(b, n, 'mean')
    cov = rolling(a*b, n, 'mean')-am*bm
    va = np.maximum(rolling(a*a, n, 'mean')-am*am, 0)
    vb = np.maximum(rolling(b*b, n, 'mean')-bm*bm, 0)
    return div(cov, np.sqrt(va*vb))


class OHLCVCalculator:
    def __init__(self, settings, device='cpu', history_root=None):
        self.cfg = settings; self.device = device
        self.history = deque(maxlen=20); self.sequence = 0
        self.history_root = Path(history_root) if history_root is not None else None
        if self.history_root: self.history_root.mkdir(parents=True, exist_ok=True)

    def close(self):
        while self.history:
            arrays, path = self.history.popleft()
            if path is not None:
                arrays._mmap.close(); path.unlink(missing_ok=True)

    def _save(self, volume, relative, absreturn):
        if len(self.history) == 20:
            arrays, path = self.history.popleft()
            if path is not None:
                arrays._mmap.close(); path.unlink(missing_ok=True)
        if self.history_root:
            path = self.history_root/f'ohlcv_{self.sequence:06d}.npy'
            arrays = np.lib.format.open_memmap(path, mode='w+', dtype=np.float64, shape=(3, *volume.shape))
            arrays[:] = np.stack([volume, relative, absreturn]); arrays.flush()
        else: arrays = np.stack([volume, relative, absreturn]); path = None
        self.history.append((arrays, path)); self.sequence += 1

    def _baseline(self, column, quantile):
        if len(self.history) < 15: return None
        values = np.stack([day[column] for day, _ in self.history])
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning)
            result = np.nanquantile(values, quantile, axis=0)
        return np.where(np.isfinite(values).sum(0) >= 15, result, np.nan)

    def build(self, bars, market_close, eligible):
        o, h, l, c, v = (np.array(bars[key], dtype=float, copy=True) for key in ['open','high','low','close','volume'])
        valid = (np.isfinite(o)&np.isfinite(h)&np.isfinite(l)&np.isfinite(c)&(o > 0)&(c > 0)&(l > 0)&(h >= np.maximum(o,c))&
                 (l <= np.minimum(o,c))&(v >= 0)&np.isfinite(v))
        for x in [o,h,l,c,v]: x[~valid] = np.nan
        previous = lag(c); r = np.log(div(c, previous)); body = np.log(div(c,o)); gap = np.log(div(o,previous))
        typical = (h+l+c)/3
        # Source session prices are split-consistent, while shares are raw; same
        # source-basis conversion as the existing pack's dollar-volume input.
        factor = np.asarray(bars.get('split_factor', np.ones(c.shape)), float)
        dollars = typical*v*factor
        comparable_volume = np.where(np.isfinite(factor)&(factor>0),v*factor,np.nan)
        tr = np.maximum(h-l, np.maximum(abs(h-previous), abs(l-previous)))
        tr[0] = h[0]-l[0]
        atr = rolling(tr,30,'mean',prior=True)
        median = roll_quantile(r,30,.5,prior=True)
        scale = np.full_like(c,np.nan)
        if len(c) >= 30:
            w = np.lib.stride_tricks.sliding_window_view(lag(r),30,axis=0)
            med = np.median(w,axis=-1)
            scale[29:] = 1.4826*np.median(abs(w-med[...,None]),axis=-1)
        volume_baseline = self._baseline(0,.5)
        relative = div(comparable_volume, volume_baseline) if volume_baseline is not None else np.full_like(v,np.nan)
        q90 = self._baseline(1,.9); q25 = self._baseline(2,.25)
        f = {}
        for n in [1,3,5,15]:
            f[f'relative_activity_{n}m'] = div(rolling(comparable_volume,n),rolling(volume_baseline,n)) if volume_baseline is not None else np.full_like(v,np.nan)
        for n in [5,15]:
            up = np.where(np.isfinite(r),np.maximum(r,0),np.nan)
            down = np.where(np.isfinite(r),np.maximum(-r,0),np.nan)
            du = np.where(np.isfinite(r),dollars*(r > 0),np.nan)
            dd = np.where(np.isfinite(r),dollars*(r < 0),np.nan)
            f[f'impact_asymmetry_{n}m'] = np.log(div(div(rolling(up,n),rolling(du,n)),div(rolling(down,n),rolling(dd,n))))
            flags = np.where(np.isfinite(relative)&np.isfinite(r)&np.isfinite(q90)&np.isfinite(q25),
                             ((relative > q90)&(abs(r) < q25)).astype(float),np.nan) if q90 is not None and q25 is not None else np.full_like(v,np.nan)
            f[f'high_activity_low_progress_{n}m'] = div(rolling(v*flags,n),rolling(v,n))
            overlap = div(np.maximum(0,np.minimum(h,lag(h))-np.maximum(l,lag(l))),np.maximum(h,lag(h))-np.minimum(l,lag(l)))
            f[f'range_overlap_{n}m'] = rolling(overlap,n,'mean')
            f[f'volume_price_alignment_{n}m'] = div(rolling(r,n),rolling(abs(r),n))-div(rolling(v*np.sign(r),n),rolling(v,n))
            f[f'bar_volume_concentration_{n}m'] = div(rolling(v*v,n),rolling(v,n)**2)
            f[f'body_gap_disagreement_{n}m'] = rolling(body,n)-rolling(gap,n)
            f[f'range_close_resilience_{n}m'] = div(rolling((h-l)*np.sign(r),n),rolling(h-l,n))-div(rolling(r,n),rolling(abs(r),n))
            f[f'range_path_efficiency_{n}m'] = div(abs(c-lag(c,n)),rolling(tr,n))
            f[f'rejection_skew_{n}m'] = div(rolling(np.minimum(o,c)-l-(h-np.maximum(o,c)),n),rolling(h-l,n))
            f[f'low_activity_share_{n}m'] = rolling(np.where(np.isfinite(relative),(relative < .5).astype(float),np.nan),n,'mean')
            f[f'stale_close_share_{n}m'] = rolling(np.where(np.isfinite(previous)&np.isfinite(c),(c==previous).astype(float),np.nan),n,'mean')
        for n in [15,30]:
            f[f'participation_leads_price_{n}m'] = rolling_corr(r,np.log(np.where(lag(relative)>0,lag(relative),np.nan)),n)
            delta = c-previous; a = delta; b = lag(delta)
            cov = (rolling(a*b,n)-rolling(a,n)*rolling(b,n)/n)/(n-1)
            f[f'roll_bounce_proxy_{n}m'] = div(2*np.sqrt(np.maximum(-cov,0)),c)
            f[f'volume_weighted_slope_gap_{n}m'] = div(weighted_slope(np.log(c),v,n)-weighted_slope(np.log(c),np.ones(c.shape),n),scale)
            balance = np.full_like(c,np.nan); node = balance.copy(); concentration = balance.copy()
            for t in range(n-1,len(c)):
                pp = typical[t-n+1:t+1]; vv = v[t-n+1:t+1]
                complete = np.isfinite(pp).all(0)&np.isfinite(vv).all(0)&(vv.sum(0)>0)
                balance[t] = np.where(complete,div((vv*np.sign(c[t]-pp)).sum(0),vv.sum(0)),np.nan)
                lo = np.min(pp,axis=0); width = (np.max(pp,axis=0)-lo)/5
                with np.errstate(invalid='ignore',divide='ignore'):
                    bins = np.minimum(4,np.floor((pp-lo)/width))
                mass = np.stack([np.sum(np.where(bins==k,vv,0),axis=0) for k in range(5)])
                good = complete&(width>0)
                center = lo+(np.argmax(mass,axis=0)+.5)*width
                node[t] = np.where(good,div(c[t]-center,atr[t]),np.nan)
                concentration[t] = np.where(good,div((mass*mass).sum(0),vv.sum(0)**2),np.nan)
            f[f'typical_volume_balance_{n}m'] = balance
            f[f'typical_profile_node_distance_{n}m'] = node
            f[f'typical_profile_concentration_{n}m'] = concentration
        f['activity_reentry_3_15m'] = div(rolling(relative,3,'mean'),lag(rolling(relative,12,'mean'),3))-1
        f['variance_transition_5_15m'] = div(rolling(r*r,5,'mean'),lag(rolling(r*r,10,'mean'),5))-1
        self._events(f,o,h,l,c,v,r,body,relative,typical,atr,scale,median,valid)
        targets = {}
        for n in [1,2,3,5,10,15]:
            complete = lag(rolling(valid.astype(float),n),-n)==n
            raw = np.where(complete,div(lag(c,-n),c)-1,np.nan)
            market = np.asarray(market_close,float)
            market_complete = lag(rolling(np.isfinite(market).astype(float),n),-n)==n
            excess = raw-np.where(market_complete,div(lag(market,-n),market)-1,np.nan)[:,None]
            targets[f'fwd_raw_{n}m'] = raw; targets[f'fwd_benchmark_excess_{n}m'] = excess
        assert set(f)==set(FEATURES), (set(FEATURES)-set(f),set(f)-set(FEATURES))
        assert set(targets)==set(TARGETS)
        mask = eligible[None,:]&valid
        f = {key:np.where(mask&np.isfinite(value),value,np.nan) for key,value in f.items()}
        ranks = {key:cs_rank(value) for key,value in f.items()}
        targets = {key:np.where(mask&np.isfinite(value),value,np.nan) for key,value in targets.items()}
        self._save(comparable_volume,relative,abs(r))
        count = len(eligible)
        models = dict(beta=np.full(count,np.nan),loadings=np.full((count,5),np.nan),peers=[None]*count,lead1=[None]*count,lead2=[None]*count)
        return f,targets,ranks,models

    @staticmethod
    def _events(f,o,h,l,c,v,r,body,relative,typical,atr,scale,median,valid):
        shape=c.shape; stocks=shape[1]; ids=np.arange(stocks)
        shock=(abs(r-median)>3*scale)&(scale>0)&(r!=0)
        for age_limit in [10,30]:
            keys=[f'{stem}_{age_limit}m' for stem in ['shock_retention','shock_counterbody','shock_vol_contraction','shock_participation','typical_anchor_accept']]
            for key in keys:f[key]=np.full(shape,np.nan)
            if age_limit==30:f['shock_age_30m']=np.full(shape,np.nan)
            anchor=np.full(stocks,-1,int)
            sums={key:np.zeros(stocks) for key in ['counter','absbody','sq','relative','volume','typical']}
            for t in range(shape[0]):
                if t:
                    new=shock[t-1]&valid[t]&valid[t-1];anchor[new]=t-1
                    for total in sums.values():total[new]=0
                    sums['volume'][new]=v[t-1,new];sums['typical'][new]=typical[t-1,new]*v[t-1,new]
                anchor[~valid[t]]=-1
                active=(anchor>=1)&(t-anchor<=age_limit);e=np.maximum(anchor,1)
                if not active.any():continue
                d=np.sign(r[e,ids]);n=t-e
                sums['counter'][active]+=v[t,active]*body[t,active]
                sums['absbody'][active]+=v[t,active]*abs(body[t,active])
                sums['sq'][active]+=r[t,active]**2
                sums['relative'][active]+=relative[t,active]
                sums['volume'][active]+=v[t,active];sums['typical'][active]+=typical[t,active]*v[t,active]
                values=[div(d*np.log(div(c[t],c[e-1,ids])),abs(r[e,ids])),
                        div(-d*sums['counter'],sums['absbody']),div(np.sqrt(div(sums['sq'],n)),scale[e,ids]),
                        div(sums['relative'],n),div(d*(c[t]-div(sums['typical'],sums['volume'])),atr[e,ids])]
                for key,value in zip(keys,values):f[key][t]=np.where(active,value,np.nan)
                if age_limit==30:f['shock_age_30m'][t]=np.where(active,n,np.nan)
        for lookback in [20,60]:
            keys=[f'{stem}_{lookback}m' for stem in ['frozen_break_accept','frozen_break_dwell','frozen_retest_distance','frozen_break_reject','frozen_break_participation']]
            for key in keys:f[key]=np.full(shape,np.nan)
            upper=rolling(h,lookback,'max',prior=True);lower=rolling(l,lookback,'min',prior=True)
            up=(c>upper)&(lag(c)<=upper);down=(c<lower)&(lag(c)>=lower)
            anchor=np.full(stocks,-1,int);direction=np.zeros(stocks);level=np.full(stocks,np.nan);scale_e=level.copy()
            dwell=np.zeros(stocks);reject=dwell.copy();participation=dwell.copy();retest=np.full(stocks,np.inf)
            for t in range(shape[0]):
                if t:
                    expired=(anchor<0)|(t-anchor>30)
                    new=expired&(up[t-1]|down[t-1])&valid[t]&np.isfinite(atr[t-1])
                    anchor[new]=t-1;direction[new]=np.where(up[t-1,new],1,-1)
                    level[new]=np.where(up[t-1,new],upper[t-1,new],lower[t-1,new]);scale_e[new]=atr[t-1,new]
                    dwell[new]=0;reject[new]=0;participation[new]=0;retest[new]=np.inf
                anchor[~valid[t]]=-1
                active=(anchor>=0)&(t-anchor<=30);n=t-anchor
                dwell[active]+=(direction[active]*(c[t,active]-level[active])>0)
                reject[active]+=((direction[active]*(c[t,active]-level[active])<0)&
                    (((direction[active]==1)&(h[t,active]>level[active]))|((direction[active]==-1)&(l[t,active]<level[active]))))
                participation[active]+=relative[t,active]
                distance=np.maximum(0,np.maximum(l[t]-level,level-h[t]));retest[active]=np.minimum(retest[active],distance[active])
                values=[div(direction*(c[t]-level),scale_e),div(dwell,n),div(retest,scale_e),div(reject,n),div(participation,n)]
                for key,value in zip(keys,values):f[key][t]=np.where(active,value,np.nan)
