"""Frozen broad conditions, causal rankings, checkpoint exits and funded-slot schedules."""
import json
import numpy as np
import pandas as pd
import torch
from new_intraday_research import ROOT,OUT
from quant_pipeline.alpha_discovery.data.calendar import schedule

D=OUT/'broad_completion';H=[1,3,5,10,15,30]
RANKS=['liquidity','residual_dislocation','peer_confirmation']
EXITS=[f'timed_{h}' for h in H]+['checkpoint_profit10_h10','checkpoint_loss20_h10','checkpoint_trail20_h10','adverse_first1_h10']

def nominate():
    n=pd.read_csv(D/'NOMINEES.csv');selected=[];seen=set()
    # Alternate strong specific payoff with opportunity-weighted signals.
    lists=[n.sort_values('minimum_basis_bps',ascending=False),n.sort_values('weighted_edge',ascending=False)]
    for ix in range(max(map(len,lists))):
        for frame in lists:
            if ix>=len(frame):continue
            r=frame.iloc[ix];family=(r.feature_a,str(r.feature_b))
            if family in seen:continue
            seen.add(family);selected.append(r)
            if len(selected)==20:break
        if len(selected)==20:break
    specs=[]
    for i,r in enumerate(selected):
        specs.append({'name':f'broad_{i:02d}_{r.surface_id}_c{r.cell}','surface_id':r.surface_id,'feature_a':r.feature_a,'feature_b':r.feature_b if pd.notna(r.feature_b) else None,'resolution':5,'cells':[int(r.cell)],'condition':r.condition,'side':int(r.side),'nomination_horizon':int(r.horizon),'nomination_mean_bps':float(r.edge_bps),'minimum_basis_bps':float(r.minimum_basis_bps),'symbol_whitelist':None})
    (D/'FROZEN_BROAD_RULES.json').write_text(json.dumps(specs,indent=2))
    (D/'RANK_EXIT_CONTRACT.json').write_text(json.dumps({'rules':len(specs),'rankings':RANKS,'slots':[1,5],'exits':EXITS,'checkpoints':H,'entry_modes':['level','fresh_cell_entry','persistent_two'],'entry_mode_scope':'fresh/persistence controls use liquidity ranking and timed 1/10/30 exits, at 1/5 slots; other ranking/exit comparisons use level entries','missing_previous_state':'unknown; never classified as a fresh entry or persistence','trailing':'20 bp entry-normalized signed-return retracement from prior completed checkpoint peak; execute completed trigger-close reference','profit':'exit after completed checkpoint return >=10bp; not an intrabar target fill','loss':'exit after completed checkpoint return <=-20bp','adverse_first1':'exit at checkpoint 1 when signed return <0; otherwise hard10','selection':'full discovery only; 20 distinct feature families, alternating payoff and opportunity-weighted nominations','entry_latency_ms':100,'sensitivity_ms':[25,250],'price_offsets_bps_per_side':[-1,0,1,2,3,4,5],'exit_ttl_seconds':60,'bar_only_until_quote_replayed':True},indent=2))
    return specs

def condition(f,name,liquidity):
    m=f.minute.to_numpy();v=f.q_volume_tod_tail_1m.to_numpy();market=f.q_market_tod_tail_1m.to_numpy()
    masks={'all':np.ones(len(f),bool),'opening30':m<30,'morning30_120':(m>=30)&(m<120),'midday120_300':(m>=120)&(m<300),'late300plus':m>=300,
      'liquidity_top30':liquidity>=.7,'liquidity_bottom30':liquidity<.3,'volume_top30':v>=.7,'volume_bottom30':v<.3,'market_middle40':(market>=.3)&(market<.7),'market_lower30':market<.3,'market_upper30':market>=.7,
      'liquid_normal_market':(liquidity>=.7)&(market>=.3)&(market<.7),'liquid_high_volume':(liquidity>=.7)&(v>=.7),'normal_market_high_volume':(market>=.3)&(market<.7)&(v>=.7)}
    return masks[name]

def hydrate(specs,minutes):
    if all((D/(s['name']+'_pool.parquet')).exists() for s in specs):return
    fields=sorted({s[k] for s in specs for k in ['feature_a','feature_b'] if s.get(k)}|{'volume_tod_tail_1m','market_tod_tail_1m','resid_cs_rank_1m','peer_gap_1m'})
    pools={s['name']:[] for s in specs}
    for j,path in enumerate(sorted((ROOT/'observations').glob('*.parquet'))):
        f=pd.read_parquet(path,columns=['symbol','security_id','session_date','month','minute']+['q_'+v for v in fields]+[f'fwd_raw_{h}m' for h in H])
        prior=pd.read_parquet(ROOT/'feature_values'/path.name,columns=['security_id','minute','liquidity_rank_20d']);assert np.array_equal(f.security_id,prior.security_id) and np.array_equal(f.minute,prior.minute)
        liq=prior.liquidity_rank_20d.to_numpy()
        security_codes=pd.factorize(f.security_id,sort=True)[0];point_keys=security_codes*400+f.minute.to_numpy()
        assert len(np.unique(point_keys))==len(f)
        point_index=np.full((security_codes.max()+1)*400,-1);point_index[point_keys]=np.arange(len(f));previous=point_index[np.maximum(point_keys-1,0)];previous[f.minute.to_numpy()==0]=-1
        for s in specs:
            a=f['q_'+s['feature_a']].to_numpy();cell=np.floor(a*5).clip(0,4);valid=np.isfinite(a)
            if s['feature_b']:
                b=f['q_'+s['feature_b']].to_numpy();cell=cell*5+np.floor(b*5).clip(0,4);valid&=np.isfinite(b)
            matched=valid&np.isin(cell,s['cells']);known_previous=(previous>=0)&valid[previous.clip(min=0)]
            previous_matched=matched[previous.clip(min=0)]
            mask=matched&condition(f,s['condition'],liq)
            ix=np.flatnonzero(mask)
            if len(ix):
                z=f.iloc[ix][['symbol','security_id','session_date','month','minute','q_resid_cs_rank_1m','q_peer_gap_1m']+[f'fwd_raw_{h}m' for h in H]].copy();z['liquidity']=liq[ix];z['session_minutes']=minutes[path.stem];z['fresh_cell_entry']=(known_previous&~previous_matched)[ix];z['persistent_two']=(known_previous&previous_matched)[ix];pools[s['name']].append(z)
        if (j+1)%25==0:print('POOL_SESSIONS',j+1,251,flush=True)
    for s in specs:
        pd.concat(pools[s['name']],ignore_index=True).to_parquet(D/(s['name']+'_pool.parquet'),index=False)

def plans(f,side):
    y=torch.tensor(f[[f'fwd_raw_{h}m' for h in H]].to_numpy(),device='cuda:0',dtype=torch.float64);signed=y*side
    result={}
    for j,h in enumerate(H):result[f'timed_{h}']=(np.full(len(f),h),y[:,j].cpu().numpy(),torch.isfinite(y[:,j]).cpu().numpy())
    checkpoints=torch.tensor(H[:4],device='cuda:0');contiguous=torch.isfinite(y[:,:4]).to(torch.int32).cumprod(1).bool()
    peak=torch.cat([torch.zeros((len(f),1),device='cuda:0',dtype=y.dtype),signed[:,:3].cummax(1).values.clamp(min=0)],1)
    for name,hit in [('checkpoint_profit10_h10',signed[:,:4]>=.001),('checkpoint_loss20_h10',signed[:,:4]<=-.002),('checkpoint_trail20_h10',signed[:,:4]<=peak-.002)]:
        at=torch.where(hit&contiguous,torch.arange(4,device='cuda:0')[None,:],4).min(1).values.clamp(max=3)
        ret=y.gather(1,at[:,None]).squeeze(1);good=contiguous.gather(1,at[:,None]).squeeze(1)
        result[name]=(checkpoints[at].cpu().numpy(),ret.cpu().numpy(),good.cpu().numpy())
    at=torch.where(signed[:,0]<0,0,3);ret=y.gather(1,at[:,None]).squeeze(1);good=contiguous.gather(1,at[:,None]).squeeze(1)
    result['adverse_first1_h10']=(checkpoints[at].cpu().numpy(),ret.cpu().numpy(),good.cpu().numpy())
    return result

def order_and_groups(f,score):
    sid=torch.tensor(pd.factorize(f.security_id,sort=True)[0],device='cuda:0');key=torch.tensor(pd.factorize(f.session_date,sort=True)[0]*400+f.minute.to_numpy(),device='cuda:0')
    score=torch.tensor(np.nan_to_num(score,nan=-np.inf),device='cuda:0',dtype=torch.float64)
    order=torch.argsort(sid,stable=True);order=order[torch.argsort(score[order],descending=True,stable=True)];order=order[torch.argsort(key[order],stable=True)]
    kk=key[order].cpu().numpy();order=order.cpu().numpy();starts=np.r_[0,np.flatnonzero(kk[1:]!=kk[:-1])+1];ends=np.r_[starts[1:],len(order)]
    return order,starts,ends,kk[starts]

def allocate(f,ordering,hold,good,slots):
    order,starts,ends,keys=ordering;mins=f.minute.to_numpy();sid=f.security_id.to_numpy();keep=[];slot_ids=[];day=-1
    valid=good&(mins+hold+1<f.session_minutes.to_numpy())
    for start,end,key in zip(starts,ends,keys):
        today=int(key//400);minute=int(key%400)
        if today!=day:free=np.full(slots,-1);active={};day=today
        if free.min()>minute:continue
        for ix in order[start:end]:
            if not valid[ix] or active.get(sid[ix],-1)>minute:continue
            slot=int(free.argmin())
            if free[slot]>minute:break
            stop=minute+int(hold[ix])+1;free[slot]=stop;active[sid[ix]]=stop;keep.append(ix);slot_ids.append(slot)
    return np.array(keep,int),np.array(slot_ids,int)

def main():
    specs=json.loads((D/'FROZEN_BROAD_RULES.json').read_text()) if (D/'FROZEN_BROAD_RULES.json').exists() else nominate()
    cal=schedule('2025-05-01','2026-04-30');minutes={str(r.session_date)[:10]:int((r.market_close-r.market_open).total_seconds()/60) for r in cal.itertuples()};calendar=pd.Index(sorted(minutes))
    hydrate(specs,minutes);rows=[];nominated=[]
    levels=torch.tensor([-1,0,1,2,3,4,5],device='cuda:0',dtype=torch.float64)/10000
    for s in specs:
        part=D/(s['name']+'_grid.parquet');ledger=D/(s['name']+'_nominated.parquet')
        if part.exists() and ledger.exists():rows.append(pd.read_parquet(part));nominated.append(pd.read_parquet(ledger));continue
        f=pd.read_parquet(D/(s['name']+'_pool.parquet'));p=plans(f,s['side']);scores={'liquidity':f.liquidity.to_numpy(),'residual_dislocation':-s['side']*(f.q_resid_cs_rank_1m.to_numpy()-.5),'peer_confirmation':s['side']*(f.q_peer_gap_1m.to_numpy()-.5)}
        records=[];best=[]
        for rank,score in scores.items():
            ordering=order_and_groups(f,score)
            for policy,(hold,ret,good) in p.items():
                modes=['level','fresh_cell_entry','persistent_two'] if rank=='liquidity' and policy in ['timed_1','timed_10','timed_30'] else ['level']
                for mode in modes:
                    mode_good=good if mode=='level' else good&f[mode].to_numpy()
                    for slots in [1,5]:
                        ix,slot_ids=allocate(f,ordering,hold,mode_good,slots)
                        if len(ix)<50:continue
                        ratio=1+torch.tensor(ret[ix],device='cuda:0',dtype=torch.float64)[:,None]
                        grid=(ratio*(1-levels)/(1+levels)-1 if s['side']==1 else 1-ratio*(1+levels)/(1-levels)).cpu().numpy()
                        key=f"{s['name']}__{rank}__{policy}__n{slots}"+(f'__{mode}' if mode!='level' else '')
                        for k,bps in enumerate([-1,0,1,2,3,4,5]):
                            daily=pd.Series(grid[:,k]/slots,index=f.session_date.iloc[ix]).groupby(level=0).sum().reindex(calendar,fill_value=0);month=daily.groupby(daily.index.str[:7]).sum();cum=daily.cumsum();dd=cum-np.maximum.accumulate(np.r_[0,cum])[1:]
                            records.append({'key':key,'rule':s['name'],'condition':s['condition'],'ranking':rank,'entry_mode':mode,'exit_policy':policy,'slots':slots,'bps_per_side':bps,'trades':len(ix),'trades_per_session':len(ix)/251,'active_sessions':f.session_date.iloc[ix].nunique(),'symbols':f.symbol.iloc[ix].nunique(),'mean_trade_bps':grid[:,k].mean()*10000,'additive_account_return':daily.sum(),'positive_months':int((month>0).sum()),'worst_month':month.min(),'drawdown':dd.min()})
                        best.append((key,ix,slot_ids,hold[ix],ret[ix]))
        g=pd.DataFrame(records);g.to_parquet(part,index=False);rows.append(g)
        supported=g[(g.bps_per_side==2)&(g.trades>=150)&(g.symbols>=30)&(g.positive_months>=8)]
        # Predeclared diverse nominations, not hundreds of correlated winners.
        picks=supported.sort_values('additive_account_return',ascending=False).drop_duplicates('exit_policy').head(3)
        control=g[(g.bps_per_side==2)&(g.ranking=='liquidity')&(g.exit_policy==f"timed_{s['nomination_horizon']}")&(g.slots==1)&(g.entry_mode=='level')]
        picks=pd.concat([picks,control]).drop_duplicates('key');pieces=[]
        for key,ix,slot_ids,hold,ret in best:
            if key not in set(picks.key):continue
            r=picks[picks.key==key].iloc[0];z=f.iloc[ix].copy();z['candidate']=key;z['rule']=s['name'];z['subset']=s['condition'];z['slots']=int(r.slots);z['side']=s['side'];z['horizon']=hold;z['raw_return']=ret;z['portfolio_slot']=slot_ids;z['exit_policy']=r.exit_policy;z['ranking']=r.ranking;z['entry_mode']=r.entry_mode;pieces.append(z)
        z=pd.concat(pieces,ignore_index=True);z.to_parquet(ledger,index=False);nominated.append(z)
        print('RULE_COMPLETE',s['name'],'signals',len(f),'schedules',len(g)//7,'quote_nominations',len(picks),flush=True)
    g=pd.concat(rows,ignore_index=True);g.to_parquet(D/'RANK_EXIT_GRID.parquet',index=False);g.to_csv(D/'RANK_EXIT_GRID.csv',index=False)
    pd.concat(nominated,ignore_index=True).to_parquet(D/'NOMINATED_LEDGERS.parquet',index=False)
    (D/'RANK_EXIT_COMPLETE.json').write_text(json.dumps({'rules':len(specs),'rankings':RANKS,'exits':EXITS,'slots':[1,5],'supported_schedules':len(g)//7,'price_grid_rows':len(g),'quote_execution_validated':False,'sealed_access':False},indent=2))
    print(g[(g.bps_per_side==2)&(g.positive_months>=9)].sort_values('additive_account_return',ascending=False).head(15).to_string(index=False),flush=True)

if __name__=='__main__':main()
