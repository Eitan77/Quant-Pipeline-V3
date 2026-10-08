"""Minute equity marks and bounded time-window controls for bar finalists."""
import json
import numpy as np
import pandas as pd
from ohlcv_bar_research import ROOT, OUT, LEVELS, allocate, fast_metrics

def marked(t,spec,slots,offset,axes,prices):
    capital=np.ones(slots)/slots;path=[];adverse=[];days=axes['days'];h=spec['horizon'];side=spec['side']
    for di,day in enumerate(days):
        curve=np.repeat(capital[:,None],391,axis=1);worst=curve.copy()
        z=t[t.session_date==day].sort_values(['minute','slot'])
        for r in z.itertuples():
            if not r.filled:continue
            entry=r.minute+2;end=r.minute+h+3;sid=r.sid_code;slot=r.slot
            start=curve[slot,entry-1];el=r.entry_reference*(1+side*offset/1e4)
            marks=prices['execution_close'][di,entry-1:end,sid]
            lows=prices['execution_low' if side==1 else 'execution_high'][di,entry-1:end,sid]
            vals=start*(1+side*(marks/el-1));bad=start*(1+side*(lows/el-1))
            # Entry bar's range can precede entry: use only its completed close.
            bad[0]=vals[0]
            curve[slot,entry:end+1]=vals;worst[slot,entry:end+1]=bad
            finish=start*(1+r.trade_return);curve[slot,end:]=finish;worst[slot,end:]=finish
        capital=curve[:,-1];path.extend(curve.sum(0));adverse.extend(worst.sum(0))
    v=np.array(path);a=np.array(adverse);running=np.fmax.accumulate(np.r_[1.,v])[1:]
    finite=np.isfinite(v)&np.isfinite(a)
    return {'minute_close_marked_drawdown':float(np.min(v[finite]/running[finite]-1)), 'bar_adverse_drawdown_bound':float(np.min(a[finite]/running[finite]-1)), 'terminal_marked_return':float(v[-1]-1), 'missing_marks':int((~finite).sum()), 'adverse_bound_note':'Bar lows/highs may not occur simultaneously across slots; conservative bound, not a realized path'}

def main():
    axis=json.loads((OUT/'bar_arrays/axes.json').read_text());days=axis['days'];prices={k:np.load(OUT/'bar_arrays'/f'{k}.npy',mmap_mode='r') for k in ['execution_close','execution_low','execution_high']}
    records=[];controls=[]
    for folder in [OUT,OUT/'specialists']:
        if not (folder/'bar_account_grid.parquet').exists():continue
        g=pd.read_parquet(folder/'bar_account_grid.parquet');specs={s['name']:s for s in json.loads((folder/'frozen_bar_rules.json').read_text())}
        supported=g[(g.missing_liabilities==0)&(g.trades>=251)&(g.positive_months>=8)&(g.return_without_best5_days>0)]
        picks=pd.concat([supported[supported.offset_bps>=0].sort_values('compound_return',ascending=False).drop_duplicates('family').head(12),supported[supported.offset_bps==-1].sort_values('compound_return',ascending=False).drop_duplicates('family').head(4)]).drop_duplicates('rule')
        for r in picks.itertuples():
            source=folder/f'{r.rule}_account_ledgers.parquet'
            if not source.exists():continue
            t=pd.read_parquet(source);t=t[t.key==r.key].copy()
            if t.empty:continue
            diag=marked(t,specs[r.rule],r.slots,r.offset_bps,axis,prices);records.append({'key':r.key,'source':str(folder),'rule':r.rule,'family':r.family,**diag})
            # Fixed broad time buckets, bounded one-pass test; no minute-by-minute fitting.
            pool=pd.concat([pd.read_parquet(p) for p in sorted((folder/'bar_pools'/r.rule).glob('*.parquet'))],ignore_index=True)
            for bucket,lower,upper in [('opening',0,30),('morning',30,120),('midday',120,300),('late',300,390)]:
                z=pool[pool.minute.between(lower,upper-1)];z=z if r.mode=='level' else z[z.fresh]
                if z.empty:continue
                mm=z.minute.to_numpy();ss=z.sid_code.to_numpy();dc=pd.Categorical(z.session_date,categories=days).codes.astype(np.int64);score=z[r.ranking].fillna(-np.inf).to_numpy();order=np.lexsort((ss,-score,mm,dc));starts=np.r_[0,np.flatnonzero(dc[order][1:]!=dc[order][:-1])+1];ends=np.r_[starts[1:],len(order)]
                for b in LEVELS:
                    fill=z[f'filled_{b}'].to_numpy();rets=z[f'return_{b}'].to_numpy();good=z[f'good_{b}'].to_numpy();ix=[];sl=[]
                    for start,end in zip(starts,ends):
                        a,s=allocate(order[start:end],mm,ss,fill,r.slots,r.horizon);ix.append(a);sl.append(s)
                    ix=np.concatenate(ix);sl=np.concatenate(sl);missing=int((~good[ix]).sum());stats=fast_metrics(rets[ix],fill[ix],dc[ix],ss[ix],sl,r.slots,days) if not missing else {}
                    controls.append({'parent_key':r.key,'source':str(folder),'rule':r.rule,'bucket':bucket,'offset_bps':b,'slots':r.slots,'ranking':r.ranking,'mode':r.mode,'missing_liabilities':missing,**stats})
            print('MARKED_DIAGNOSTICS',r.key,flush=True)
    pd.DataFrame(records).to_csv(OUT/'marked_diagnostics.csv',index=False);pd.DataFrame(controls).to_parquet(OUT/'time_bucket_controls.parquet',index=False)
    (OUT/'DIAGNOSTICS_COMPLETE.json').write_text(json.dumps({'marked_finalists':len(records),'time_controls':len(controls),'fixed_time_buckets':True,'iterative_threshold_fitting':False,'sealed_access':False},indent=2))
    print(pd.DataFrame(records).to_string(index=False),flush=True)

if __name__=='__main__':main()
