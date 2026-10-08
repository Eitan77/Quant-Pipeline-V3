import duckdb
import numpy as np
import pandas as pd
import pytest
from quant_pipeline.production.distribution_inputs import add_predecessors
from quant_pipeline.production.distribution_metrics import distributions


def test_predecessor_parity_with_gaps_missing_targets_tails_and_cells():
    rng=np.random.default_rng(124)
    frame=pd.DataFrame([dict(symbol=s,security_id=s,session_date=day,month=day[:7],minute=m)
        for s in ['A','B','C'] for day in ['2025-05-01','2025-06-02'] for m in range(40) if m not in [4,5,19]])
    for key in ['a','b']:frame['q_'+key]=rng.random(len(frame))
    frame.loc[::13,'q_a']=np.nan
    targets=['y1','y2','y3','y4','y5']
    for key in targets:
        frame[key]=rng.normal(0,.001,len(frame));frame.loc[rng.random(len(frame))<.12,key]=np.nan
    frame=frame.sample(frac=1,random_state=71).reset_index(drop=True)
    fast=add_predecessors(frame,targets,['a','b'])
    with duckdb.connect() as con:
        con.register('original',frame);con.register('fast',fast)
        for b in [None,'b']:
            for r in [3,5,10]:
                for tail,side in [(None,None),(.1,'lower'),(.1,'upper')]:
                    task=dict(a='a',b=b,resolution=r,tail=tail,side=side)
                    expected=distributions(con,task,targets,4,relation='original')
                    actual=distributions(con,task,targets,4,relation='fast',predecessor_targets=targets)
                    pd.testing.assert_frame_equal(actual,expected,check_exact=False,rtol=1e-12,atol=1e-12)
    duplicate=pd.concat([frame,frame.iloc[:1]],ignore_index=True)
    with pytest.raises(ValueError,match='Duplicate'):add_predecessors(duplicate,targets,['a','b'])


def test_all_target_cache_survives_restart_and_avoids_slab_queries(tmp_path,monkeypatch):
    import quant_pipeline.production.distribution_metrics as module
    rng=np.random.default_rng(87)
    frame=pd.DataFrame(dict(symbol=['A']*80,session_date=['2025-05-01']*80,month=['2025-05']*80,
        minute=np.arange(80),q_a=rng.random(80),q_b=rng.random(80)))
    targets=[f'y{i}' for i in range(6)]
    for i,key in enumerate(targets):
        frame[key]=rng.normal(0,.001,len(frame));frame.loc[i::9,key]=np.nan
    task=dict(a='a',b='b',resolution=5,tail=None,side=None)
    manifest=dict(evidence_id='test',grids={'grid':{'targets':{key:{} for key in targets}}})
    machine=dict(distribution_target_cache=True,distribution_target_cache_gb=.01,disk_reserve_gb=0)
    with duckdb.connect() as con:
        con.register('distribution_inputs',frame)
        expected=[distributions(con,task,chosen,len(chosen)) for chosen in [targets[:4],targets[4:]]]
        calls=[];original=module.distributions
        def count(*args,**kwargs):calls.append(list(args[2]));return original(*args,**kwargs)
        monkeypatch.setattr(module,'distributions',count)
        consumer=module.DistributionConsumer(tmp_path,manifest,machine)
        monkeypatch.setattr(consumer,'_connect',lambda:con)
        actual=consumer._computed_frame('grid',task,targets[:4])
        pd.testing.assert_frame_equal(actual.reset_index(drop=True),expected[0],check_exact=False,rtol=1e-12,atol=1e-12)
        restarted=module.DistributionConsumer(tmp_path,manifest,machine)
        def forbidden():raise AssertionError('Cache hit must not connect or query')
        monkeypatch.setattr(restarted,'_connect',forbidden)
        actual=restarted._computed_frame('grid',task,targets[4:])
        pd.testing.assert_frame_equal(actual.reset_index(drop=True),expected[1],check_exact=False,rtol=1e-12,atol=1e-12)
        assert calls==[targets] and restarted.cache_hits==1
        cache=next(restarted.target_cache.glob('*.parquet'))
        with cache.open('ab') as stream:stream.write(b'changed')
        with pytest.raises(ValueError,match='integrity'):restarted._computed_frame('grid',task,targets[:4])
