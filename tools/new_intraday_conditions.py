"""Discovery subset experiments: tails, time, confirmations and security specialists."""
import json
import duckdb
import numpy as np
import pandas as pd
import torch
from new_intraday_research import ROOT, OUT
from new_intraday_replay import allocate

CONDITIONS=['volume_tod_tail_1m','dollar_volume_tod_tail_1m','trade_count_tod_tail_1m','path_eff_3m','factor_common_share_1m','resid_cs_rank_1m','peer_gap_1m','prevol_tod_tail_30m']

def main():
    specs=json.loads((OUT/'frozen_candidates.json').read_text())
    pools=pd.concat([pd.read_parquet(OUT/(x['name']+'_signal_pool.parquet')) for x in specs],ignore_index=True)
    points=pools[['security_id','session_date','minute']].drop_duplicates()
    c=duckdb.connect();c.execute("SET memory_limit='4GB'");c.execute('SET threads=3');c.register('points',points)
    files=[str(p) for p in sorted((ROOT/'observations').glob('*.parquet'))]
    c.read_parquet(files).create_view('obs')
    fields=','.join('o.q_'+x for x in CONDITIONS)
    print('CONDITION_JOIN',len(points),'selected signal points',flush=True)
    extra=c.execute(f'SELECT p.*,{fields} FROM obs o JOIN points p USING(security_id,session_date,minute)').fetchdf()
    assert not extra.duplicated(['security_id','session_date','minute']).any()
    pools=pools.merge(extra,on=['security_id','session_date','minute'],validate='many_to_one')
    pools.to_parquet(OUT/'condition_signal_pools.parquet',index=False)
    device='cuda:0';levels=torch.tensor([-1,0,1,2,3,4,5],device=device,dtype=torch.float64)/10000
    records=[];freeze=[];ledgers=[]
    for name,g in pools.groupby('candidate',sort=False):
        signed=g.raw_return*g.side
        subsets={'all':np.ones(len(g),bool),'opening30':g.minute.to_numpy()<30,'morning30_120':g.minute.between(30,119).to_numpy(),'midday120_300':g.minute.between(120,299).to_numpy(),'late300plus':g.minute.to_numpy()>=300}
        for field in CONDITIONS:
            z=torch.tensor(g['q_'+field].to_numpy(),device=device)
            subsets[field+'_bottom10']=(z<=.1).cpu().numpy();subsets[field+'_top10']=(z>=.9).cpu().numpy()
        # Actual cross-sectional liquidity rank, known before today's open.
        subsets['liquidity_bottom10']=(g.liquidity_rank<=.1).to_numpy();subsets['liquidity_top10']=(g.liquidity_rank>=.9).to_numpy()
        stats=g.assign(signed_bps=signed*10000).groupby('security_id').agg(n=('signed_bps','size'),edge=('signed_bps','mean'))
        specialists=stats[(stats.n>=30)&(stats.edge>=6)].index.tolist()
        if specialists:
            subsets['discovery_security_specialists']=g.security_id.isin(specialists).to_numpy()
            freeze.append({'candidate':name,'subset':'discovery_security_specialists','security_ids':specialists,'selection':'full discovery pooled signed mean >=6bp, N>=30; exploratory selected subset'})
        for subset,mask in subsets.items():
            q=g.loc[mask]
            if len(q)<100:continue
            for slots in [1,5,10]:
                t=allocate(q,slots)
                if len(t)<50:continue
                ratios=1+torch.tensor(t.raw_return.to_numpy(),device=device,dtype=torch.float64)[:,None]
                ret=ratios*(1-levels)/(1+levels)-1 if t.side.iloc[0]==1 else 1-ratios*(1+levels)/(1-levels)
                grid=ret.cpu().numpy()
                for k,bps in enumerate([-1,0,1,2,3,4,5]):
                    daily=pd.Series(grid[:,k]/slots,index=t.session_date).groupby(level=0).sum()
                    months=daily.groupby(daily.index.str[:7]).sum()
                    total=daily.sum();cum=daily.cumsum().to_numpy();dd=cum-np.maximum.accumulate(np.r_[0,cum])[1:]
                    records.append({'candidate':name,'subset':subset,'slots':slots,'bps_per_side':bps,'signals':len(q),'trades':len(t),'active_sessions':len(daily),'trades_per_session':len(t)/251,'securities':t.security_id.nunique(),'mean_trade_bps':grid[:,k].mean()*10000,'additive_account_return':total,'positive_months':int((months>0).sum()),'worst_month_return':months.min(),'max_additive_drawdown':dd.min()})
                # Save every tested accepted schedule; reuse for quote selection, no silent refit.
                t=t.copy();t['subset']=subset;t['slots']=slots;ledgers.append(t)
        print('CONDITIONS_COMPLETE',name,flush=True)
    s=pd.DataFrame(records);s.to_parquet(OUT/'condition_grid.parquet',index=False);s.to_csv(OUT/'condition_grid.csv',index=False)
    pd.concat(ledgers,ignore_index=True).to_parquet(OUT/'condition_trade_ledgers.parquet',index=False)
    (OUT/'specialist_subset_definitions.json').write_text(json.dumps(freeze,indent=2))
    q=s[(s.bps_per_side==2)&(s.positive_months>=9)&(s.trades>=300)].sort_values('additive_account_return',ascending=False)
    print(q.head(20).to_string(index=False),flush=True)

if __name__=='__main__':
    import sys
    if '--frontier' in sys.argv:OUT=OUT/'frontier'
    main()
