"""CUDA signal/limit replay and finite-capital discovery; separate from pipeline."""
from __future__ import annotations
import argparse, json, hashlib, time
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import torch
from numba import njit
from quant_pipeline.alpha_discovery.data.calendar import schedule
from ohlcv_discovery_research import ROOT, OUT
BASE_OUT = OUT

LEVELS = [-1, 0, 1, 2, 3, 4, 5]
PRICE_FIELDS = ['execution_open','execution_high','execution_low','execution_close']

def family(feature):
    for prefix in ['shock','frozen','impact','high_activity','range','volume_price','participation','bar_volume','body','rejection','typical_anchor','typical_volume','typical_profile','volume_weighted','low_activity','stale','roll','relative','activity','variance']:
        if feature.startswith(prefix): return prefix
    return feature

def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    x = pd.read_parquet(OUT/'global_screen.parquet')
    x = x[x.target.str.match(r'fwd_raw_\d+m$')].copy()
    x['family'] = x.feature_a.map(family)
    # Diverse screen: do not exclude a mechanism merely for sub-bp gross means.
    eligible = x[(x.observations>=1000)&(x.unique_episodes>=500)&(x.unique_securities>=30)]
    parts=[]
    for _,g in eligible.groupby(['family','side']):
        parts.extend([g.nlargest(3,'weighted_bps'),g.nlargest(3,'edge_bps'),g.nlargest(2,'interaction_lift_bps')])
    # Each single family gets its strongest frequent short-hold control.
    singles=eligible[eligible.feature_b.isna()&(eligible.target!='fwd_raw_15m')]
    for _,g in singles.groupby(['feature_a','side']): parts.append(g.nlargest(1,'weighted_bps'))
    n=pd.concat(parts).drop_duplicates(['surface_id','target','cell']).copy()
    keys=['surface_id','target','cell']
    paths=n.filename.unique().tolist()
    c=duckdb.connect();c.execute("SET memory_limit='4GB'");c.execute('SET threads=4')
    c.read_parquet(paths,union_by_name=True).create_view('d');c.register('n',n[keys+['side']])
    sub=c.execute("SELECT d.*,n.side FROM d JOIN n USING(surface_id,target,cell) WHERE grouping IN ('month','security')").fetchdf()
    sub.to_parquet(OUT/'diverse_subgroups.parquet',index=False)
    m=sub[sub.grouping=='month'].copy();m['signed']=m.side*m.mean_bps
    temporal=m.groupby(keys).agg(months=('signed','size'),positive_months=('signed',lambda z:int((z>0).sum())),worst_month_bps=('signed','min')).reset_index()
    n=n.merge(temporal,on=keys,how='left')
    b=sub[sub.grouping=='security'].copy();b['signed']=b.side*b.mean_bps
    breadth=b.groupby(keys).agg(positive_security_fraction=('signed',lambda z:float((z>0).mean()))).reset_index()
    n=n.merge(breadth,on=keys,how='left');n.to_parquet(OUT/'diverse_nominees.parquet',index=False)
    # Broad screen retained; replay enough distinct mechanisms, not correlated grids.
    viable=n[(n.positive_months>=8)&(n.positive_security_fraction>=.5)].copy()
    selected=[]
    for _,g in viable.groupby(['family','side']):
        for metric in ['weighted_bps','edge_bps']:
            selected.extend(g.nlargest(1,metric).to_dict('records'))
    selected=pd.DataFrame(selected).drop_duplicates(keys)
    specs=[]
    for i,r in enumerate(selected.itertuples()):
        specs.append(dict(name=f'R{i:03d}',surface_id=r.surface_id,feature_a=r.feature_a,feature_b=r.feature_b if pd.notna(r.feature_b) else None,resolution=int(r.resolution),cells=[int(r.cell)],side=int(r.side),horizon=int(r.target.split('_')[-1][:-1]),tail_fraction=float(r.tail_fraction) if pd.notna(r.tail_fraction) else None,tail_side=r.tail_side if pd.notna(r.tail_side) else None,family=r.family,nomination_mean_bps=float(r.edge_bps),nomination_observations=int(r.observations),positive_months=int(r.positive_months)))
    (OUT/'frozen_bar_rules.json').write_text(json.dumps(specs,indent=2))
    directive=json.loads((OUT/'RESEARCH_DIRECTIVE.json').read_text());directive['offset_convention']='Positive execution concession: entry buy C*(1+b/10000), sell C*(1-b/10000); exit opposite. No extra fees/rebates.'
    (OUT/'RESEARCH_DIRECTIVE.json').write_text(json.dumps(directive,indent=2))
    contract={'rules':len(specs),'diverse_screen':len(n),'viable_screen':len(viable),'slots':[1,5],'rankings':['prior_liquidity','signal_extremity'],'entry_modes':['level','fresh'],'entry_ttl_bars':1,'entry_reference':'completed signal close; limit active next full bar; fill at limit without favorable-open improvement','holding':'Assume entry at end of next bar, then hold h full bars; exit reference completed close t+1+h','exit':'One bar limit order after exit reference; if untouched forced at that bar close. All trades and missed orders reserve capital until resolution. No same-bar entry/exit ordering assumptions.','close_cutoff':'All exits at least 5 minutes before actual exchange close','offsets_bps':LEVELS,'fees_bps_per_side':0,'bar_touch_is_actual_fill_proof':False,'internal_holdouts':False,'sealed_access':False,'numerical_device':'cuda:0','price_basis':'raw execution prices, split-safe within session','code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (OUT/'BAR_REPLAY_CONTRACT.json').write_text(json.dumps(contract,indent=2))
    print('DIVERSE_NOMINATION',len(n),'VIABLE',len(viable),'FROZEN_RULES',len(specs),flush=True)

def bars():
    dest=OUT/'bar_arrays';dest.mkdir(exist_ok=True)
    if (dest/'COMPLETE.json').exists():return
    days=sorted(p.stem for p in (ROOT/'observations').glob('*.parquet'))
    assert len(days)==251 and days[0]=='2025-05-01' and days[-1]=='2026-04-30'
    security=pq.read_table(ROOT/'evidence/inputs/security.parquet').to_pandas().sort_values('group_id').security.tolist()
    shape=(len(days),390,len(security));day_map={d:i for i,d in enumerate(days)};sid_map={s:i for i,s in enumerate(security)}
    arrays={k:np.lib.format.open_memmap(dest/(k+'.npy'),mode='w+',dtype='float64',shape=shape) for k in PRICE_FIELDS}
    for a in arrays.values():a[:]=np.nan
    seen=np.zeros(shape,dtype=bool)
    pf=pq.ParquetFile(ROOT/'cache/calculation_panels/intraday_1m.parquet')
    fields=['security_id','session_date','bar_start_ts_utc']+PRICE_FIELDS
    for j,batch in enumerate(pf.iter_batches(batch_size=250000,columns=fields)):
        f=batch.to_pandas();dates=f.session_date.astype(str);d=dates.map(day_map);s=f.security_id.map(sid_map)
        valid=d.notna()&s.notna();f=f.loc[valid];d=d[valid].to_numpy(dtype=int);s=s[valid].to_numpy(dtype=int)
        local=pd.to_datetime(f.bar_start_ts_utc,utc=True).dt.tz_convert('America/New_York');m=(local.dt.hour*60+local.dt.minute-570).to_numpy(dtype=int)
        good=(m>=0)&(m<390);d,s,m=d[good],s[good],m[good];f=f.iloc[np.flatnonzero(good)]
        if len(f):
            flat=np.ravel_multi_index((d,m,s),shape);assert len(np.unique(flat))==len(flat) and not seen[d,m,s].any(), 'Duplicate bar keys'
            seen[d,m,s]=True
            for k,a in arrays.items():a[d,m,s]=f[k].to_numpy()
        if (j+1)%75==0:print('BAR_ARRAY_BATCH',j+1,flush=True)
    for a in arrays.values():a.flush()
    (dest/'axes.json').write_text(json.dumps({'days':days,'security_ids':security,'shape':shape}))
    (dest/'COMPLETE.json').write_text(json.dumps({'populated_bars':int(seen.sum()),'sealed_access':False,'source':str(ROOT/'cache/calculation_panels/intraday_1m.parquet')}))
    print('BAR_ARRAYS_COMPLETE',int(seen.sum()),flush=True)

@njit
def allocate(order,mins,sids,filled,slots,hold):
    free=np.full(slots,-1);active=np.full(524,-1);keep=np.empty(len(order),np.int64);sleeves=np.empty(len(order),np.int64);n=0
    for i in order:
        minute=mins[i];sid=sids[i];slot=np.argmin(free)
        if free[slot]>minute or active[sid]>minute:continue
        # Ordering is causal. Fill status is used only after committing this order.
        stop=minute+hold+3 if filled[i] else minute+2
        free[slot]=stop;active[sid]=stop
        keep[n]=i;sleeves[n]=slot;n+=1
    return keep[:n],sleeves[:n]

def metrics(trades,slots,days):
    if not len(trades):return {}
    daily=pd.Series(0.,index=days);equity=np.ones(slots)/slots;curve=[]
    for day,g in trades.groupby('session_date',sort=True):
        before=equity.sum()
        for z in g.sort_values(['exit_minute','slot']).itertuples():equity[z.slot]*=1+z.trade_return
        after=equity.sum();daily.loc[day]=(after/before)-1;curve.append((day,after))
    eq=(1+daily).cumprod();dd=eq/np.maximum.accumulate(np.r_[1.,eq.to_numpy()])[1:]-1
    monthly=(1+daily).groupby(daily.index.str[:7]).prod()-1
    filled=trades[trades.filled];sums=filled.groupby('security_id').trade_return.sum();pos=sums.clip(lower=0)
    return dict(compound_return=float(eq.iloc[-1]-1),daily_close_drawdown=float(dd.min()),positive_months=int((monthly>0).sum()),worst_month=float(monthly.min()),trades=len(filled),attempts=len(trades),fill_rate=float(trades.filled.mean()),trades_per_session=len(filled)/len(days),active_sessions=filled.session_date.nunique(),symbols=filled.security_id.nunique(),mean_trade_bps=float(filled.trade_return.mean()*1e4) if len(filled) else 0.,daily_sharpe=float(daily.mean()/daily.std()*np.sqrt(251)) if daily.std() else 0.,top5_symbol_positive_share=float(pos.nlargest(5).sum()/pos.sum()) if pos.sum() else 0.,return_without_best5_days=float((1+daily.drop(daily.nlargest(5).index)).prod()-1))

def fast_metrics(ret,filled,day,sid,slot,slots,days):
    logs=np.bincount(day*slots+slot,weights=np.log1p(ret),minlength=len(days)*slots).reshape(len(days),slots)
    eq=np.exp(logs.cumsum(0)).mean(1);daily=eq/np.r_[1.,eq[:-1]]-1
    dd=eq/np.maximum.accumulate(np.r_[1.,eq])[1:]-1
    months=np.array([d[:7] for d in days]);monthly=np.array([np.prod(1+daily[months==m])-1 for m in sorted(set(months))])
    actual=ret[filled];sums=np.bincount(sid[filled],weights=actual,minlength=524);positive=np.maximum(sums,0)
    return dict(compound_return=float(eq[-1]-1),daily_close_drawdown=float(dd.min()),positive_months=int((monthly>0).sum()),worst_month=float(monthly.min()),trades=int(filled.sum()),attempts=len(ret),fill_rate=float(filled.mean()),trades_per_session=float(filled.sum()/len(days)),active_sessions=len(np.unique(day[filled])),symbols=len(np.unique(sid[filled])),mean_trade_bps=float(actual.mean()*1e4) if len(actual) else 0.,daily_sharpe=float(daily.mean()/daily.std(ddof=1)*np.sqrt(251)) if daily.std() else 0.,top5_symbol_positive_share=float(np.sort(positive)[-5:].sum()/positive.sum()) if positive.sum() else 0.,return_without_best5_days=float(np.prod(1+np.delete(daily,np.argsort(daily)[-5:]))-1))

def replay(entry_modes=None, rankings=None, sleeve_counts=None):
    torch.set_num_threads(4);assert torch.cuda.is_available()
    specs=json.loads((OUT/'frozen_bar_rules.json').read_text());axis=json.loads((BASE_OUT/'bar_arrays/axes.json').read_text());days=axis['days'];sids=axis['security_ids'];sidmap={s:i for i,s in enumerate(sids)}
    prices={k:np.load(BASE_OUT/'bar_arrays'/f'{k}.npy',mmap_mode='r') for k in PRICE_FIELDS}
    cal=schedule(days[0],days[-1]);minutes={str(r.session_date)[:10]:int((r.market_close-r.market_open).total_seconds()/60) for r in cal.itertuples()}
    fields=sorted({s[k] for s in specs for k in ['feature_a','feature_b'] if s.get(k)})
    pooldir=OUT/'bar_pools';pooldir.mkdir(exist_ok=True)
    for s in specs:(pooldir/s['name']).mkdir(exist_ok=True)
    liquidity=None
    # Known before open, simple prior-day dollar-volume rank control. Never uses today's future volume.
    cache=BASE_OUT/'prior_liquidity_raw_corrected.parquet'
    if not cache.exists():
        c=duckdb.connect();c.execute("SET memory_limit='4GB'");c.execute('SET threads=4')
        q=c.execute('''WITH daily AS (SELECT security_id,session_date,sum(volume*coalesce(vwap,close)*split_factor) dv FROM read_parquet(?) GROUP BY 1,2), prior AS (SELECT *,median(dv) OVER (PARTITION BY security_id ORDER BY session_date ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING) prior_dv FROM daily) SELECT security_id,CAST(session_date AS VARCHAR) session_date,prior_dv FROM prior WHERE session_date BETWEEN DATE '2025-05-01' AND DATE '2026-04-30' ''',[str(ROOT/'cache/calculation_panels/intraday_1m.parquet')]).fetchdf();q.to_parquet(cache,index=False)
    liq=pd.read_parquet(cache);liq['liquidity']=liq.groupby('session_date').prior_dv.rank(pct=True);liq=liq.set_index(['session_date','security_id']).liquidity
    dev='cuda:0';levels=torch.tensor(LEVELS,device=dev,dtype=torch.float64)/1e4
    for di,day in enumerate(days):
        if (pooldir/f'{day}.complete').exists():continue
        f=pd.read_parquet(ROOT/'observations'/f'{day}.parquet',columns=['symbol','security_id','minute']+['q_'+v for v in fields])
        m=torch.tensor(f.minute.to_numpy(),device=dev);si=torch.tensor(f.security_id.map(sidmap).to_numpy(),device=dev)
        p={k:torch.tensor(np.array(v[di]),device=dev) for k,v in prices.items()}
        q={k:torch.tensor(f['q_'+k].to_numpy(),device=dev) for k in fields}
        liquidity=liq.reindex(pd.MultiIndex.from_arrays([[day]*len(f),f.security_id])).to_numpy()
        key=si*390+m;index=torch.full((len(sids)*390,),-1,device=dev,dtype=torch.long);index[key]=torch.arange(len(f),device=dev)
        prev=index[(key-1).clamp(min=0)]
        direction_data={}
        if any(s.get('direction_column') for s in specs):
            with np.load(OUT/'directions'/f'{day}.npz') as saved:
                direction_data={k:torch.tensor(saved[k],device=dev) for k in saved.files}
        for spec in specs:
            h=spec['horizon'];shift=0 if spec.get('exit_anchor')=='signal' else 1;r=spec['resolution'];a=q[spec['feature_a']];valid=torch.isfinite(a);known_state=torch.isfinite(a)
            if spec['tail_fraction'] is not None:
                valid &= (a<=spec['tail_fraction']) if spec['tail_side']=='lower' else (a>=1-spec['tail_fraction']);cell=torch.zeros_like(a)
            else:cell=torch.floor(a*r).clamp(max=r-1)
            if spec['feature_b']:
                b=q[spec['feature_b']];valid &= torch.isfinite(b);known_state &= torch.isfinite(b);cell=cell*r+torch.floor(b*r).clamp(max=r-1)
            match=valid&torch.isin(cell,torch.tensor(spec['cells'],device=dev))
            if spec.get('security_ids'):
                match &= torch.isin(si,torch.tensor([sidmap[s] for s in spec['security_ids']],device=dev))
            driver=direction_data[spec['direction_column']][m,si] if spec.get('direction_column') else torch.ones_like(m)
            match &= driver!=0
            # Previous-state transitions require a truly contiguous observed minute.
            known=(m>0)&(prev>=0)&known_state[prev.clamp(min=0)];fresh=known&(~match[prev.clamp(min=0)]|(driver!=driver[prev.clamp(min=0)]))
            ix=torch.nonzero(match&(m+h+shift+2<=minutes[day]-5)).flatten()
            if not len(ix):continue
            mm=m[ix];ss=si[ix];side=(spec['side']*driver[ix]).to(torch.float64);ref=p['execution_close'][mm,ss]
            entry_limit=ref[:,None]*(1+side[:,None]*levels)
            if spec.get('tick_rounded'):
                tick=torch.where(entry_limit>=1,.01,.0001);entry_limit=torch.where(side[:,None]==1,torch.floor(entry_limit/tick+1e-8),torch.ceil(entry_limit/tick-1e-8))*tick
            elo=p['execution_low'][mm+1,ss,None];ehi=p['execution_high'][mm+1,ss,None]
            filled=torch.where(side[:,None]==1,elo<=entry_limit,ehi>=entry_limit)
            entry_known=torch.isfinite(elo)&torch.isfinite(ehi)&torch.isfinite(ref[:,None])
            filled &= entry_known
            exit_ref=p['execution_close'][mm+shift+h,ss];exit_limit=exit_ref[:,None]*(1-side[:,None]*levels)
            if spec.get('tick_rounded'):
                tick=torch.where(exit_limit>=1,.01,.0001);exit_limit=torch.where(side[:,None]==-1,torch.floor(exit_limit/tick+1e-8),torch.ceil(exit_limit/tick-1e-8))*tick
            xlo=p['execution_low'][mm+shift+1+h,ss,None];xhi=p['execution_high'][mm+shift+1+h,ss,None]
            exit_hit=torch.where(side[:,None]==1,xhi>=exit_limit,xlo<=exit_limit)
            force=p['execution_close'][mm+shift+1+h,ss,None];xp=torch.where(exit_hit,exit_limit,force)
            ret=side[:,None]*(xp/entry_limit-1);ret=torch.where(filled,ret,0.)
            # Missing exit liability never disappears from a profitable table.
            good=entry_known.expand_as(filled)&(~filled|(torch.isfinite(exit_ref[:,None])&torch.isfinite(xlo)&torch.isfinite(xhi)&torch.isfinite(force)))
            z=f.iloc[ix.cpu().numpy()].drop(columns=['q_'+v for v in fields]).copy();z['session_date']=day;z['sid_code']=ss.cpu().numpy();z['side']=side.cpu().numpy().astype(np.int8);z['liquidity']=liquidity[ix.cpu().numpy()];z['fresh']=fresh[ix].cpu().numpy()
            z['extremity']=(abs(a[ix]-.5) if not spec['feature_b'] else abs(a[ix]-.5)+abs(q[spec['feature_b']][ix]-.5)).cpu().numpy();z['entry_reference']=ref.cpu().numpy();z['exit_reference']=exit_ref.cpu().numpy()
            for k,level in enumerate(LEVELS):
                z[f'filled_{level}']=filled[:,k].cpu().numpy();z[f'return_{level}']=ret[:,k].cpu().numpy();z[f'good_{level}']=good[:,k].cpu().numpy();z[f'exit_hit_{level}']=exit_hit[:,k].cpu().numpy()
            z.to_parquet(pooldir/spec['name']/f'{day}.parquet',index=False)
        (pooldir/f'{day}.complete').write_text('complete')
        if (di+1)%25==0:print('GPU_SESSIONS',di+1,len(days),flush=True)
    print('GPU_HYDRATION_COMPLETE',flush=True)
    results=[]
    for spec in specs:
        name=spec['name'];paths=sorted((pooldir/name).glob('*.parquet'));pool=pd.concat([pd.read_parquet(p) for p in paths],ignore_index=True) if paths else pd.DataFrame()
        if pool.empty:continue
        if spec.get('minute_range'):
            lower,upper=spec['minute_range'];pool=pool[pool.minute.between(lower,upper-1)].copy()
            if pool.empty:continue
        if 'side' not in pool:pool['side']=spec['side']
        pool['liquidity']=liq.reindex(pd.MultiIndex.from_arrays([pool.session_date,pool.security_id])).to_numpy()
        gridpath=OUT/f'{name}_account_grid.parquet'
        if gridpath.exists() and 'compound_return' in pd.read_parquet(gridpath).columns:
            results.extend(pd.read_parquet(gridpath).to_dict('records'));continue
        local_results=[];schedules={}
        for mode in (entry_modes if entry_modes is not None else ['level','fresh']):
            g=pool if mode=='level' else pool[pool.fresh]
            for rank in (rankings if rankings is not None else ['liquidity','extremity']):
                for slots in (sleeve_counts if sleeve_counts is not None else [1,5]):
                    if g.empty:continue
                    gi=g.index.to_numpy();mm=g.minute.to_numpy();ss=g.sid_code.to_numpy();daycode=pd.Categorical(g.session_date,categories=days).codes.astype(np.int64);score=g[rank].fillna(-np.inf).to_numpy()
                    order=np.lexsort((ss,-score,mm,daycode));starts=np.r_[0,np.flatnonzero(daycode[order][1:]!=daycode[order][:-1])+1];ends=np.r_[starts[1:],len(order)]
                    for level in LEVELS:
                        fill=g[f'filled_{level}'].to_numpy();rets=g[f'return_{level}'].to_numpy();good=g[f'good_{level}'].to_numpy();ixs=[];slotids=[]
                        for start,end in zip(starts,ends):
                            # Unknown paths reserve a full holding block; do not recycle that capital as a known miss.
                            hold=spec['horizon']-(1 if spec.get('exit_anchor')=='signal' else 0)
                            ix,slot=allocate(order[start:end],mm,ss,fill|~good,slots,hold);ixs.append(ix);slotids.append(slot)
                        ix=np.concatenate(ixs);slot=np.concatenate(slotids);key=f'{name}__{mode}__{rank}__n{slots}__b{level}'
                        missing=int((~good[ix]).sum());known_returns=np.where(good[ix],rets[ix],0.);info=fast_metrics(known_returns,fill[ix]&good[ix],daycode[ix],ss[ix],slot,slots,days)
                        local_results.append(dict(key=key,rule=name,family=spec['family'],side=spec['side'],horizon=spec['horizon'],exit_anchor=spec.get('exit_anchor','fill'),tick_rounded=spec.get('tick_rounded',False),mode=mode,ranking=rank,slots=slots,offset_bps=level,signals=len(g),missing_liabilities=missing,replay_complete=missing==0,unknown_return_placeholder='zero only for screening; incomplete schedules cannot be promoted',**info))
                        schedules[key]=(gi[ix],slot,level)
        print('ACCOUNT_RULE_COMPLETE',name,'signals',len(pool),flush=True)
        # Durable per-rule artifacts allow interruption/reuse without losing results.
        grid=pd.DataFrame(local_results);grid.to_parquet(gridpath,index=False);results.extend(local_results)
        valid=grid[(grid.missing_liabilities<=np.maximum(3,grid.attempts*.005))&(grid.trades>=200)&(grid.positive_months>=8)]
        picks=pd.concat([valid[valid.offset_bps>=0].nlargest(2,'compound_return'),valid[valid.offset_bps==-1].nlargest(1,'compound_return')]).drop_duplicates('key')
        ledgers=[]
        for key in picks.key:
            ix,slot,level=schedules[key];t=pool.loc[ix].copy();t['key']=key;t['slot']=slot;t['filled']=t[f'filled_{level}'];t['trade_return']=t[f'return_{level}'];t['good']=t[f'good_{level}'];t['exit_minute']=t.minute+spec['horizon']+(2 if spec.get('exit_anchor')=='signal' else 3);t.loc[~t.filled,'exit_minute']=t.minute+2
            ledgers.append(t[['key','symbol','security_id','sid_code','session_date','minute','exit_minute','slot','side','filled','trade_return','good','entry_reference','exit_reference','liquidity','extremity']])
        if ledgers:pd.concat(ledgers,ignore_index=True).to_parquet(OUT/f'{name}_account_ledgers.parquet',index=False)
    result=pd.DataFrame(results);result.to_parquet(OUT/'bar_account_grid.parquet',index=False);result.to_csv(OUT/'bar_account_grid.csv',index=False)
    (OUT/'BAR_REPLAY_COMPLETE.json').write_text(json.dumps({'rules':len(specs),'schedules':len(result),'discovery_sessions':len(days),'offsets':LEVELS,'sealed_access':False,'quote_validated':False},indent=2))
    print(result[(result.offset_bps>=0)&(result.missing_liabilities==0)].sort_values('compound_return',ascending=False).head(18).to_string(index=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','bars','replay']);p.add_argument('--output-suffix');args=p.parse_args()
    if args.output_suffix:
        assert '/' not in args.output_suffix and '\\' not in args.output_suffix
        OUT=BASE_OUT/args.output_suffix;OUT.mkdir(exist_ok=True)
    globals()[args.stage]()
