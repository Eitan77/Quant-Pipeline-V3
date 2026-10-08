"""Batched CUDA price checks; fixed finite-capital accounts without large pools."""
import json
import numpy as np
import pandas as pd
import torch
from ohlcv_coverage_research import OUT,BASE,ROOT
from ohlcv_bar_research import allocate,LEVELS
from quant_pipeline.alpha_discovery.data.calendar import schedule
from ohlcv_coverage_price_batch import checks

def main():
    torch.set_num_threads(4);assert torch.cuda.is_available()
    specs=json.loads((OUT/'frozen_bar_rules.json').read_text());axis=json.loads((BASE/'bar_arrays/axes.json').read_text());days=axis['days'];sids=axis['security_ids'];sidmap={s:i for i,s in enumerate(sids)};nr=len(specs);nl=len(LEVELS);slots=5
    fields=sorted({s[k] for s in specs for k in ['feature_a','feature_b'] if s.get(k)})
    price={k:np.load(BASE/'bar_arrays'/f'execution_{k}.npy',mmap_mode='r') for k in ['open','high','low','close']}
    cal=schedule(days[0],days[-1]);minutes={str(r.session_date)[:10]:int((r.market_close-r.market_open).total_seconds()/60) for r in cal.itertuples()}
    liq=pd.read_parquet(BASE/'prior_liquidity_raw_corrected.parquet');liq['score']=liq.groupby('session_date').prior_dv.rank(pct=True);liq=liq.set_index(['session_date','security_id']).score
    logs=np.zeros((nr,nl,len(days),slots));security_sums=np.zeros((nr,nl,len(sids)));counters=np.zeros((nr,nl,4),np.int64);returns=np.zeros((nr,nl));completed=0
    checkpoint=OUT/'execution_checkpoint.npz'
    if checkpoint.exists():
        with np.load(checkpoint) as z:logs=z['logs'];security_sums=z['security_sums'];counters=z['counters'];returns=z['returns'];completed=int(z['completed'])
    levels=torch.tensor(LEVELS,device='cuda',dtype=torch.float64)[None,:]/1e4
    for di,day in enumerate(days):
        if di<completed:continue
        assert '2025-05-01'<=day<='2026-04-30'
        f=pd.read_parquet(ROOT/'observations'/f'{day}.parquet',columns=['security_id','minute']+['q_'+v for v in fields]);m=torch.tensor(f.minute.to_numpy(),device='cuda');s=torch.tensor(f.security_id.map(sidmap).to_numpy(),device='cuda');key=s*390+m;index=torch.full((len(sids)*390,),-1,device='cuda',dtype=torch.long);index[key]=torch.arange(len(f),device='cuda');prev=index[(key-1).clamp(min=0)];pp=prev.clamp(min=0)
        p={k:torch.tensor(np.array(v[di]),device='cuda',dtype=torch.float64) for k,v in price.items()};q={k:torch.tensor(f['q_'+k].to_numpy(),device='cuda') for k in fields};score=liq.reindex(pd.MultiIndex.from_arrays([[day]*len(f),f.security_id])).fillna(-np.inf).to_numpy()
        with np.load(BASE/'event_direction/directions'/f'{day}.npz') as z:directions={k:torch.tensor(z[k][f.minute.to_numpy(),f.security_id.map(sidmap).to_numpy()],device='cuda') for k in z.files}
        for ri,ix,mm,ss,fills,rets,goods in checks(specs,q,m,s,prev,pp,directions,p,levels,minutes[day]):
            spec=specs[ri];h=spec['horizon'];order=np.lexsort((ss,-score[ix],mm))
            for bi in range(nl):
                keep,sl=allocate(order,mm,ss,fills[:,bi]|~goods[:,bi],slots,h-1);ok=goods[keep,bi];actual=fills[keep,bi]&ok;rr=np.where(ok,rets[keep,bi],0.)
                logs[ri,bi,di]=np.bincount(sl,weights=np.log1p(rr),minlength=slots);security_sums[ri,bi]+=np.bincount(ss[keep],weights=rr,minlength=len(sids));counters[ri,bi]+=np.array([len(keep),actual.sum(),(~ok).sum(),len(ix)]);returns[ri,bi]+=rr.sum()
        if (di+1)%10==0 or di+1==len(days):
            np.savez(checkpoint,completed=di+1,logs=logs,security_sums=security_sums,counters=counters,returns=returns);print('EXECUTION_SESSIONS',di+1,len(days),'RULES',nr,flush=True)
    rows=[];months=np.array([d[:7] for d in days]);monthly_records=[]
    for ri,spec in enumerate(specs):
        for bi,b in enumerate(LEVELS):
            equity=np.exp(logs[ri,bi].cumsum(0)).mean(1);daily=equity/np.r_[1.,equity[:-1]]-1;mon=np.array([np.prod(1+daily[months==mo])-1 for mo in sorted(set(months))]);attempts,fills,missing,signals=counters[ri,bi];positive=np.maximum(security_sums[ri,bi],0)
            rows.append(dict(key=f"{spec['name']}__fresh__liquidity__n5__b{b}",rule=spec['name'],family=spec['family'],side=spec['side'],horizon=spec['horizon'],mode='fresh',ranking='liquidity',slots=slots,offset_bps=b,signals=int(signals),attempts=int(attempts),trades=int(fills),missing_liabilities=int(missing),replay_complete=missing==0,compound_return=equity[-1]-1,daily_close_drawdown=(equity/np.maximum.accumulate(np.r_[1.,equity])[1:]-1).min(),positive_months=int((mon>0).sum()),worst_month=mon.min(),mean_trade_bps=returns[ri,bi]*1e4/fills if fills else np.nan,trades_per_session=fills/len(days),fill_rate=fills/attempts if attempts else np.nan,return_without_best5_days=np.prod(1+np.delete(daily,np.argsort(daily)[-5:]))-1,top5_symbol_positive_share=np.sort(positive)[-5:].sum()/positive.sum() if positive.sum() else np.nan,active_sessions=int((logs[ri,bi]!=0).any(1).sum()),symbols=int((security_sums[ri,bi]!=0).sum()),exit_anchor='signal',tick_rounded=True,unknown_return_placeholder='Zero only for screening; incomplete accounts cannot be promoted'))
            monthly_records.extend(dict(rule=spec['name'],offset_bps=b,month=mo,return_=v) for mo,v in zip(sorted(set(months)),mon))
    grid=pd.DataFrame(rows);grid.to_parquet(OUT/'bar_account_grid.parquet',index=False);grid.to_csv(OUT/'bar_account_grid.csv',index=False);pd.DataFrame(monthly_records).to_csv(OUT/'bar_monthly.csv',index=False)
    (OUT/'BAR_REPLAY_COMPLETE.json').write_text(json.dumps(dict(rules=nr,schedules=len(rows),discovery_sessions=len(days),offsets=LEVELS,sealed_access=False,quote_validated=False,allocation='Five equal sleeves, fresh signals, prior-session liquidity, actual miss reservation and no security overlap',unknown_liabilities_explicit=True),indent=2))
    print(grid[(grid.compound_return>0)&(grid.offset_bps<=1)].sort_values('compound_return',ascending=False).head(15).to_string(index=False),flush=True)

if __name__=='__main__':main()
