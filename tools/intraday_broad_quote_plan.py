"""Diverse quote cohorts; reconstruct only frozen accepted schedules from the GPU grid."""
import json
import numpy as np
import pandas as pd
from intraday_broad_rank_exit import D,plans,order_and_groups,allocate

def main():
    specs=json.loads((D/'FROZEN_BROAD_RULES.json').read_text());g=pd.read_parquet(D/'RANK_EXIT_GRID.parquet');g=g[g.bps_per_side==2]
    chosen=[]
    for s in specs:
        x=g[g.rule==s['name']]
        chosen.append(x[(x.ranking=='liquidity')&(x.exit_policy==f"timed_{s['nomination_horizon']}")&(x.entry_mode=='level')&(x.slots==1)])
        eligible=x[(x.trades>=150)&(x.symbols>=30)&(x.positive_months>=8)&(x.additive_account_return>0)]
        chosen.append(eligible.sort_values('additive_account_return',ascending=False).head(1))
    # Keep fixed policy families represented even if their bar net estimate is weak.
    eligible=g[(g.trades>=150)&(g.symbols>=30)]
    for policy in ['checkpoint_profit10_h10','checkpoint_loss20_h10','checkpoint_trail20_h10','adverse_first1_h10']:
        chosen.append(eligible[eligible.exit_policy==policy].sort_values('additive_account_return',ascending=False).drop_duplicates('rule').head(3))
    for mode in ['fresh_cell_entry','persistent_two']:
        chosen.append(eligible[eligible.entry_mode==mode].sort_values('additive_account_return',ascending=False).drop_duplicates('rule').head(2))
    for rank in ['residual_dislocation','peer_confirmation']:
        chosen.append(eligible[eligible.ranking==rank].sort_values('additive_account_return',ascending=False).drop_duplicates('rule').head(2))
    picked=pd.concat(chosen).drop_duplicates('key');picked.to_csv(D/'FROZEN_QUOTE_NOMINATIONS.csv',index=False)
    (D/'QUOTE_NOMINATION_CONTRACT.json').write_text(json.dumps({'selection':'one unchanged control per family; one positive supported alternative; three distinct families per checkpoint exit; two per fresh/persistent entry; two per alternative ranking','quote_sampling':'three chronological attempts per discovery month, without outcome selection','schedules':len(picked),'samples_are_not_portfolios':True,'expansion':'positive primary cohorts get larger fixed chronological samples before any annual/full-book claim','not_exhaustive_execution':'all family conditions screened and ranking/exit classes compared; quote validation selective'},indent=2))
    pieces=[]
    for s in specs:
        selected=picked[picked.rule==s['name']]
        f=pd.read_parquet(D/(s['name']+'_pool.parquet'));p=plans(f,s['side']);order={}
        scores={'liquidity':f.liquidity.to_numpy(),'residual_dislocation':-s['side']*(f.q_resid_cs_rank_1m.to_numpy()-.5),'peer_confirmation':s['side']*(f.q_peer_gap_1m.to_numpy()-.5)}
        for r in selected.itertuples():
            if r.ranking not in order:order[r.ranking]=order_and_groups(f,scores[r.ranking])
            hold,ret,good=p[r.exit_policy];valid=good if r.entry_mode=='level' else good&f[r.entry_mode].to_numpy()
            ix,si=allocate(f,order[r.ranking],hold,valid,r.slots)
            assert len(ix)==r.trades
            z=f.iloc[ix].copy();z['candidate']=r.key;z['rule']=s['name'];z['subset']=r.condition;z['slots']=r.slots;z['side']=s['side'];z['horizon']=hold[ix];z['raw_return']=ret[ix];z['portfolio_slot']=si;z['ranking']=r.ranking;z['entry_mode']=r.entry_mode;z['exit_policy']=r.exit_policy;pieces.append(z)
    f=pd.concat(pieces,ignore_index=True);f.to_parquet(D/'NOMINATED_LEDGERS.parquet',index=False)
    (D/'QUOTE_CHOICES.json').write_text(json.dumps([[r.key,r.condition,int(r.slots)] for r in picked.itertuples()],indent=2))
    print('FROZEN_QUOTE_SCHEDULES',len(picked),'covered_classes',sorted(picked.exit_policy.unique()),flush=True)

if __name__=='__main__':main()
