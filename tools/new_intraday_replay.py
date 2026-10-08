"""Frozen discovery nominations, GPU price sensitivity, conflict-aware bar references."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from new_intraday_research import ROOT, OUT

def allocate(f,slots):
    f=f.sort_values(['session_date','minute','liquidity_rank','security_id'],ascending=[True,True,False,True],kind='stable')
    keep=[];last_day=None
    for i,row in enumerate(f.itertuples()):
        if row.session_date!=last_day:
            free=np.full(slots,-1);active={};last_day=row.session_date
        m=row.minute; end=m+row.horizon+1
        if active.get(row.security_id,-1)>m:continue
        slot=int(free.argmin())
        if free[slot]>m:continue
        keep.append(i);free[slot]=end;active[row.security_id]=end
    return f.iloc[keep].copy()

def main():
    import sys
    from quant_pipeline.alpha_discovery.data.calendar import schedule
    specs=json.loads((OUT/'frozen_candidates.json').read_text())
    no_delay='--no-delay' in sys.argv
    cal=schedule('2025-05-01','2026-04-30')
    session_minutes={str(x.session_date)[:10]:int((x.market_close-x.market_open).total_seconds()/60) for x in cal.itertuples()}
    device='cuda:0' if torch.cuda.is_available() else 'cpu'
    print('REPLAY_DEVICE',device,flush=True)
    features=sorted({x[k] for x in specs for k in ['feature_a','feature_b'] if x.get(k)})
    targets=sorted({f"fwd_raw_{x['horizon']}m" for x in specs}|{'fwd_raw_1m'})
    columns=['symbol','security_id','session_date','month','minute']+['q_'+f for f in features]+targets
    pools={x['name']:[] for x in specs}
    days=sorted((ROOT/'observations').glob('*.parquet'))
    cached='--cached' in sys.argv
    if cached:
        for rule in specs:
            z=pd.read_parquet(OUT/(rule['name']+'_signal_pool.parquet'))
            z=z[z.minute+z.horizon+1 < z.session_date.map(session_minutes)]
            pools[rule['name']]=[z]
    for j,path in enumerate([] if cached else days):
        f=pd.read_parquet(path,columns=columns)
        values={col:torch.as_tensor(f[col].to_numpy(),device=device) for col in columns[5:]}
        # Ranking is fixed, causal prior-20-session liquidity, independent of outcome.
        liquidity=pd.read_parquet(ROOT/'feature_values'/path.name,columns=['liquidity_rank_20d']).liquidity_rank_20d.to_numpy()
        for rule in specs:
            a=values['q_'+rule['feature_a']];r=rule['resolution']
            if rule.get('tail_fraction') is not None:
                tail=rule['tail_fraction'];valid=torch.isfinite(a)&((a<=tail) if rule['tail_side']=='lower' else (a>=1-tail));cell=torch.zeros_like(a)
            else:valid=torch.isfinite(a);cell=torch.floor(a*r).clamp(max=r-1)
            if rule.get('feature_b'):
                b=values['q_'+rule['feature_b']];valid &= torch.isfinite(b);cell=cell*r+torch.floor(b*r).clamp(max=r-1)
            mask=valid&torch.isin(cell,torch.tensor(rule['cells'],device=device))
            y=values[f"fwd_raw_{rule['horizon']}m"];first=values['fwd_raw_1m']
            mask &= torch.isfinite(y)
            mask &= torch.tensor(f.minute.to_numpy()+rule['horizon']+1 < session_minutes[path.stem],device=device)
            if rule.get('security_ids'):
                mask &= torch.tensor(f.security_id.isin(rule['security_ids']).to_numpy(),device=device)
            ix=torch.nonzero(mask).flatten();ind=ix.cpu().numpy()
            if len(ind):
                z=f.iloc[ind][columns[:5]].copy();z['candidate']=rule['name'];z['side']=rule['side'];z['horizon']=rule['horizon'];z['liquidity_rank']=liquidity[ind]
                z['raw_return']=y[ix].cpu().numpy()
                if not no_delay:
                    delayed=torch.where(torch.isfinite(first[ix])&(1+first[ix]>0),(1+y[ix])/(1+first[ix])-1,torch.nan)
                    z['delay1_return']=delayed.cpu().numpy()
                pools[rule['name']].append(z)
        if (j+1)%25==0:print('SESSION',j+1,len(days),flush=True)
    summaries=[];ledgers=[];monthly=[]
    calendar=pd.Index([p.stem for p in days])
    levels=torch.tensor([-1,0,1,2,3,4,5],device=device,dtype=torch.float64)/10000
    for rule in specs:
        parts=pools[rule['name']]
        if not parts:continue
        pool=pd.concat(parts,ignore_index=True)
        pool.to_parquet(OUT/(rule['name']+'_signal_pool.parquet'),index=False)
        for slots in [1,5,10]:
            trades=allocate(pool,slots);trades['slots']=slots;ledgers.append(trades)
            for reference in (['raw_return'] if no_delay else ['raw_return','delay1_return']):
                reference_trades=trades[np.isfinite(trades[reference])]
                ratios=1+torch.tensor(reference_trades[reference].to_numpy(),device=device,dtype=torch.float64)[:,None]
                returns=ratios*(1-levels)/(1+levels)-1 if rule['side']==1 else 1-ratios*(1+levels)/(1-levels)
                grid=returns.cpu().numpy()
                for k,bps in enumerate([-1,0,1,2,3,4,5]):
                    ret=grid[:,k];daily=pd.Series(ret/slots,index=reference_trades.session_date).groupby(level=0).sum().reindex(calendar,fill_value=0)
                    months=daily.groupby(daily.index.str[:7]).sum();cum=daily.cumsum();dd=cum-np.maximum.accumulate(np.r_[0,cum.to_numpy()])[1:]
                    summaries.append({'candidate':rule['name'],'slots':slots,'reference':reference,'bps_per_side':bps,'signals':len(pool),'trades':len(reference_trades),'missing_reference_trades':len(trades)-len(reference_trades),'active_sessions':reference_trades.session_date.nunique(),'trades_per_session':len(reference_trades)/len(days),'mean_trade_bps':ret.mean()*10000,'additive_account_return':daily.sum(),'compound_daily_return':(1+daily).prod()-1,'max_additive_drawdown':dd.min(),'positive_months':int((months>0).sum()),'positive_active_days':float((daily[daily!=0]>0).mean()),'daily_account_bps':daily.mean()*10000})
                    monthly.extend({'candidate':rule['name'],'slots':slots,'reference':reference,'bps_per_side':bps,'month':m,'account_return':v} for m,v in months.items())
    pd.concat(ledgers,ignore_index=True).to_parquet(OUT/'bar_trade_ledgers.parquet',index=False)
    s=pd.DataFrame(summaries);s.to_csv(OUT/'bar_bps_grid.csv',index=False);s.to_parquet(OUT/'bar_bps_grid.parquet',index=False)
    pd.DataFrame(monthly).to_csv(OUT/'bar_monthly.csv',index=False)
    print(s[(s.slots==10)&(s.bps_per_side.isin([0,2,5]))].to_string(index=False),flush=True)

if __name__=='__main__':
    import sys
    if '--hidden' in sys.argv:
        OUT=OUT/'hidden_replay';OUT.mkdir(exist_ok=True)
    if '--frontier' in sys.argv:
        OUT=OUT/'frontier';OUT.mkdir(exist_ok=True)
    if '--structure' in sys.argv:
        OUT=OUT/'structure_restart';OUT.mkdir(exist_ok=True)
    main()
