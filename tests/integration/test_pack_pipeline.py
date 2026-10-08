"""Feature-pack routing through the original coverage and CUDA executors."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import pytest
import torch

from quant_pipeline.config import load_research_config
from quant_pipeline.features.packs import resolve_pack,preflight
from quant_pipeline.production.pack_inputs import publish_pack_inputs
from quant_pipeline.production.coverage import plan_coverage,execute_coverage
from quant_pipeline.production.distribution_metrics import DistributionConsumer
from quant_pipeline.production.evidence_store import EvidenceReader
from quant_pipeline.production.research_service import ResearchService
from quant_pipeline.production.resource_policy import ResourcePolicy

ROOT=Path(__file__).resolve().parents[2]


def request():
    research=load_research_config(ROOT/'configs/research/intraday_expansion.yaml')
    research.pop('build_reuse',None)
    research['feature_selection']={'ids':['ret_tod_tail_1m','body_share_1m']}
    research['target_selection']={'ids':['fwd_raw_1m','fwd_raw_2m']}
    research['pairs']=[{'id':1,'a':'ret_tod_tail_1m','b':'body_share_1m'}]
    research['tails']={'features':['ret_tod_tail_1m'],'fractions':[.01],'resolutions':[5,10]}
    return research


def fixture(root,research):
    pack=resolve_pack(research,ROOT)
    folder=root/'observations';folder.mkdir(parents=True)
    rng=np.random.default_rng(918)
    for day in ('2025-05-01','2025-06-02'):
        n=32
        frame=pd.DataFrame(dict(security_id=np.repeat(['1','2'],n//2),
            symbol=np.repeat(['A' if day=='2025-05-01' else 'RENAMED_A','B'],n//2),
            session_date=day,month=day[:7],minute=np.tile(np.r_[np.arange(8),np.arange(9,17)],2),
            q_ret_tod_tail_1m=np.tile([0,.001,.01,.25,.5,.99,1,np.nan],4),q_body_share_1m=rng.random(n),
            fwd_raw_1m=rng.normal(0,.001,n),fwd_raw_2m=rng.normal(0,.002,n)))
        frame.loc[::7,'fwd_raw_2m']=np.nan
        frame.to_parquet(folder/f'{day}.parquet',index=False)
    return pack


def test_full_contract_and_request_only_changes():
    research=load_research_config(ROOT/'configs/research/intraday_expansion.yaml')
    report=preflight(research,ROOT)
    assert (report['features'],report['targets'],report['exact_pairs'],report['surface_tasks'],report['cell_targets'])==(117,31,305,6210,2467228)
    selected=request();a=resolve_pack(selected,ROOT)
    selected['pairs']=[];b=resolve_pack(selected,ROOT)
    assert a.definition_hash!=b.definition_hash
    assert not any(s['kind']=='dual' for s in b.surfaces)
    assert len(b.features)==2 and len(b.targets)==2


@pytest.mark.parametrize('device',['cpu','cuda:0'])
@pytest.mark.parametrize('predecessors',[False,True])
def test_pack_shared_execution_resume_and_query(tmp_path,monkeypatch,device,predecessors):
    if device!='cpu' and not torch.cuda.is_available():pytest.skip('CUDA unavailable')
    research=request();root=tmp_path/'run';pack=fixture(root,research)
    machine=dict(run_root=str(tmp_path),duckdb_memory_limit_gb=1,duckdb_threads=1,
                 duckdb_temp=str(tmp_path/'temp'),gpu_device=device,distribution_predecessors=predecessors,
                 distribution_target_cache=predecessors,distribution_target_cache_gb=.1)
    monkeypatch.setattr(ResourcePolicy,'state_budget',lambda self,device='cpu':64<<20)
    manifest=publish_pack_inputs(root,research,pack,machine)
    plan=plan_coverage(root,manifest,[3,5,10],max_state_bytes=64<<20)
    calls=[]
    if device!='cpu':
        from quant_pipeline.production.segmented_cuda import FusedSegmentedBatch
        original=FusedSegmentedBatch.update
        def record(self,*args,**kwargs):calls.append(True);return original(self,*args,**kwargs)
        monkeypatch.setattr(FusedSegmentedBatch,'update',record)
    consumer=DistributionConsumer(root,manifest,machine)
    try:
        result=execute_coverage(root,manifest,plan,device=device,row_chunk=13,max_state_bytes=64<<20,
                                cache_bytes=1<<20,fused_cuda=True,resident_inputs=device!='cpu',consumer=consumer)
        assert result['mandatory_coverage_complete']
        if device!='cpu':assert calls
        # Consumer checked every global count, sum and sumsq against independent SQL.
        files=list((root/'evidence/distributions').glob('*/*.parquet'))
        frames=pd.concat([pd.read_parquet(p) for p in files],ignore_index=True)
        assert set(frames.surface_id)=={s['key'] for s in pack.surfaces}
        assert not frames.duplicated(['surface_id','target','cell','grouping','group_value']).any()
        assert frames.loc[frames.grouping=='security','group_value'].nunique()==2
        assert frames.loc[frames.grouping=='all','unique_securities'].max()==2
        expected=sum((s['resolution']**2 if s['kind']=='dual' else s['resolution'])*len(pack.targets) for s in pack.surfaces)
        assert len(frames[frames.grouping=='all'])==expected
        # A missing supplemental output must be regenerated through shared resume.
        files[0].unlink()
        resumed=execute_coverage(root,manifest,plan,device=device,row_chunk=13,max_state_bytes=64<<20,
                                  cache_bytes=1<<20,fused_cuda=True,consumer=consumer)
        assert resumed['mandatory_coverage_complete'] and files[0].exists()
        service=ResearchService(machine,'run')
        assert service.describe()['available']
        surface=next(s for s in pack.surfaces if s['tail'] is not None and s['b'] is None)
        answer=service.query(dict(grid='intraday_1m_tails',grouping='all',state_kind='single',
                            pair_id=surface['key'],target_id='fwd_raw_1m',resolution=1,group_id=0))
        assert answer['status']=='available' and len(answer['rows'])==1
        assert publish_pack_inputs(root,research,pack,machine)['evidence_id']==manifest['evidence_id']
    finally:consumer.close()


def test_packed_mask_preserves_original_tail_states(tmp_path):
    research=request();root=tmp_path/'run';pack=fixture(root,research)
    manifest=publish_pack_inputs(root,research,pack,{})
    raw=pd.concat([pd.read_parquet(p) for p in sorted((root/'observations').glob('*.parquet'))],ignore_index=True)
    from quant_pipeline.production.segmented_scan import SegmentedMoments
    for grid,record in manifest['grids'].items():
        reader=EvidenceReader(root,'evidence/reader.json',grid)
        for item in record['requests']:
            for r in item['resolutions']:
                surface=record['surface_definitions'][f"{item['state_kind']}/{item['pair_id']}/{r}"]
                a=raw['q_'+surface['a']].to_numpy();valid=np.isfinite(a)
                if surface['tail'] is not None:
                    valid&=(a<=surface['tail']) if surface['side']=='lower' else (a>=1-surface['tail'])
                    expected=np.zeros(len(raw),dtype=int)
                else:expected=np.minimum(np.nan_to_num(a*r).astype(int),r-1)
                if surface['b']:
                    b=raw['q_'+surface['b']].to_numpy();valid&=np.isfinite(b)
                    expected=expected*r+np.minimum(np.nan_to_num(b*r).astype(int),r-1)
                bins=reader.read_columns('bins',item['features'],0,reader.rows)
                m=SegmentedMoments(pairs=1,targets=1,groups=1,resolution=r,singles=item['state_kind']=='single',max_state_bytes=1<<20)
                m.update(bins,[0],None if m.singles else [1],np.ones((len(raw),1)),np.zeros(len(raw),np.int64))
                np.testing.assert_array_equal(m.n[0,0,0],np.bincount(expected[valid],minlength=m.cells))


def test_reused_distributions_merge_ticker_changes(tmp_path):
    import duckdb
    from quant_pipeline.production.distribution_metrics import distributions
    from quant_pipeline.production.evidence_identity import file_digest
    research=request();root=tmp_path/'run';pack=fixture(root,research)
    path=root/'observations/2025-05-01.parquet'
    data=pd.read_parquet(path);data.loc[(data.security_id=='1')&(data.minute>7),'symbol']='RENAMED_A'
    data.to_parquet(path,index=False)
    manifest=publish_pack_inputs(root,research,pack,{})
    machine={'duckdb_temp':str(tmp_path/'temp'),'duckdb_threads':1,'duckdb_memory_limit_gb':1}
    consumer=DistributionConsumer(root,manifest,machine)
    try:
        con=consumer._connect()
        surface=next(s for s in pack.surfaces if s['kind']=='dual' and s['resolution']==10)
        targets=[t['id'] for t in pack.targets]
        old=distributions(con,surface,targets,2,relation='distribution_source')
        path=tmp_path/'old.parquet';old.to_parquet(path,index=False)
        consumer.reuse=dict(source_root=str(tmp_path),symbol_to_security={'A':'1','RENAMED_A':'1','B':'2'},
            distributions={surface['key']:dict(path=path.name,surface=surface,size=path.stat().st_size,sha256=file_digest(path))})
        actual=consumer._reuse_frame(surface,targets)
        expected=distributions(con,surface,targets,2)
        keys=['target','grouping','group_value','cell']
        pd.testing.assert_frame_equal(actual.sort_values(keys).reset_index(drop=True)[expected.columns],
            expected.sort_values(keys).reset_index(drop=True),check_dtype=False,atol=1e-10,rtol=1e-9)
    finally:consumer.close()


def test_session_build_with_pack_selection_and_reuse(tmp_path,monkeypatch):
    from dataclasses import replace
    from quant_pipeline.production import session_build as builder
    research=request();research['run_name']='run'
    research['periods']['discovery']={'start':'2025-05-01','end':'2025-05-02'}
    root=tmp_path/'run';panel=root/'cache/calculation_panels/intraday_1m.parquet';panel.parent.mkdir(parents=True)
    pack=resolve_pack(research,ROOT)
    records=[]
    for date in ('2025-04-30','2025-05-01','2025-05-02'):
        for sid,symbol in [('0','SPY'),('1','A'),('2','B')]:
            for minute in range(4):
                records.append(dict(security_id=sid,symbol=symbol,session_date=date,
                    bar_start_ts_utc=pd.Timestamp(date+' 13:30Z')+pd.Timedelta(minutes=minute),
                    open=100.,high=101.,low=99.,close=100.+minute,volume=1000.,vwap=100.,trade_count=50.,split_factor=1.))
    pd.DataFrame(records).to_parquet(panel,index=False)
    class Calculator:
        calls=0
        def __init__(self,*args,**kwargs):pass
        def close(self):pass
        def build(self,bars,market,eligible):
            Calculator.calls+=1;shape=bars['close'].shape
            values={f['id']:bars['close']*.001 for f in pack.features}
            ranks={f['id']:np.full(shape,.5) for f in pack.features}
            targets={t['id']:bars['close']*.00001 for t in pack.targets}
            models=dict(beta=np.ones(shape[1]),loadings=np.ones((shape[1],5)),peers=[None]*shape[1],lead1=[None]*shape[1])
            return values,targets,ranks,models
    class Core:
        def initialize(self):pass
        def execute(self,stage):return {}
    class Adapter:
        def __init__(self,research,*args):assert 'feature_selection' not in research and 'target_selection' not in research
        def build_run(self):return Core()
    class Telemetry:
        def event(self,*args,**kwargs):pass
        def progress(self,*args,**kwargs):pass
    names=pd.DataFrame(dict(security_id=['1','2'],symbol=['A','B']))
    eligibility=pd.DataFrame([dict(security_id=sid,session_date=date,eligible=True) for sid in ('1','2')
                              for date in ('2025-04-30','2025-05-01','2025-05-02')])
    monkeypatch.setattr(builder,'LegacyCoreAdapter',Adapter)
    monkeypatch.setattr(builder,'load_daily_eligibility',lambda *args:(names,eligibility))
    machine=dict(duckdb_temp=str(tmp_path/'temp'),duckdb_memory_limit_gb=1,duckdb_threads=1,gpu_device='cpu')
    pack=replace(pack,calculator=Calculator)
    first=builder.build_pack(root,research,machine,ROOT,Telemetry(),pack,{'source_manifest_hash':'fixture'})
    assert first['sessions']==2 and first['observations']==16 and Calculator.calls==3
    again=builder.build_pack(root,research,machine,ROOT,Telemetry(),pack,{'source_manifest_hash':'fixture'})
    assert again['observations']==16 and Calculator.calls==3


def test_standard_runner_owns_pack_execution(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from quant_pipeline.production import coverage
    from quant_pipeline.production import runner,session_build
    research=request();research['run_name']='run'
    root=tmp_path/'run';fixture(root,research)
    machine=dict(run_root=str(tmp_path),data_root=str(tmp_path/'source'),duckdb_temp=str(tmp_path/'temp'),
                 duckdb_memory_limit_gb=1,duckdb_threads=1,gpu_device='cpu',evidence_disk_budget_gb=.01)
    monkeypatch.setattr(runner,'build_production_source_manifest',lambda **kwargs:{'source_manifest_hash':'fixture'})
    monkeypatch.setattr(session_build,'build_pack',lambda *args,**kwargs:{'observations':64})
    monkeypatch.setattr(ResourcePolicy,'state_budget',lambda *args:64<<20)
    monkeypatch.setattr(coverage.shutil,'disk_usage',lambda path:SimpleNamespace(free=200<<30))
    calls=[];original=runner.execute_coverage
    def shared(*args,**kwargs):calls.append(True);return original(*args,**kwargs)
    monkeypatch.setattr(runner,'execute_coverage',shared)
    result=runner.V3ProductionRunner(research=research,machine=machine,repo_root=ROOT,telemetry=None).run()
    assert result['mandatory_coverage_complete'] and calls==[True]
    marker=json.loads((root/'EVIDENCE_COMPLETE.json').read_text())
    assert marker['execution_backend']=='production_coverage'
    assert marker['surface_tasks']==len(resolve_pack(research,ROOT).surfaces)
