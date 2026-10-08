"""Small real-bar input/production-CUDA gate before the full discovery launch."""
from pathlib import Path
import json,time,hashlib
import duckdb,numpy as np,pandas as pd,torch
from quant_pipeline.config import load_research_config,load_machine_config
from quant_pipeline.features.packs import resolve_pack
from quant_pipeline.features.ohlcv_intraday_states.calculator import OHLCVCalculator
from quant_pipeline.features.ohlcv_intraday_states.spec import DEFAULTS,FEATURES
from quant_pipeline.production.pack_inputs import publish_pack_inputs
from quant_pipeline.production.coverage import plan_coverage,execute_coverage
from quant_pipeline.production.distribution_metrics import DistributionConsumer
from quant_pipeline.production.segmented_cuda import FusedSegmentedBatch


def main():
    repo=Path(__file__).resolve().parents[1]
    calculator_path=repo/'src/quant_pipeline/features/ohlcv_intraday_states/calculator.py'
    calculator_hash=hashlib.sha256(calculator_path.read_bytes()).hexdigest()
    destination=Path('D:/AlgoResearch/Quant-Pipeline-V3/validation')/('ohlcv_states_20261005_'+calculator_hash[:12])
    destination.mkdir(parents=True,exist_ok=True)
    raw=Path('D:/AlgoResearch/data/raw/alpaca/market/stocks/bars_1m/feed=sip/year=2025')
    files=[]
    for month in ['03','04','05']:
        for day in sorted((raw/f'month={month}').glob('date=*')):
            date=day.name.removeprefix('date=')
            if '2025-03-03'<=date<='2025-05-02':files.extend(str(p) for p in day.glob('*.parquet'))
    symbols=['AAPL','MSFT','AMZN','META','NVDA','TSLA','JPM','XOM']
    with duckdb.connect() as con:
        con.execute("SET threads=3");con.execute("SET memory_limit='2GB'")
        data=con.execute('''SELECT symbol,TRY_CAST(timestamp AS TIMESTAMPTZ) stamp,open,high,low,close,volume
          FROM read_parquet(?,union_by_name=true,hive_partitioning=true)
          WHERE symbol IN (SELECT unnest(?)) AND lower(adjustment)='raw'
          QUALIFY row_number() OVER(PARTITION BY symbol,timestamp ORDER BY ingested_at DESC,source_ingestion_id DESC)=1
          ORDER BY stamp,symbol''',[files,symbols+['SPY']]).fetchdf()
    local=pd.to_datetime(data.stamp,utc=True).dt.tz_convert('America/New_York')
    data['day']=local.dt.strftime('%Y-%m-%d');data['minute']=local.dt.hour*60+local.dt.minute-570
    data=data[data.minute.between(0,389)]
    engine=OHLCVCalculator(DEFAULTS);parts=[];counts=dict.fromkeys(FEATURES,0);started=time.monotonic()
    for day,g in data.groupby('day',sort=True):
        arrays={key:np.full((390,len(symbols)),np.nan) for key in ['open','high','low','close','volume']}
        for i,symbol in enumerate(symbols):
            z=g[g.symbol==symbol]
            assert not z.minute.duplicated().any()
            for key in arrays:arrays[key][z.minute.to_numpy(),i]=z[key].to_numpy()
        arrays['split_factor']=np.ones(arrays['close'].shape)
        market=np.full(390,np.nan);z=g[g.symbol=='SPY'];market[z.minute.to_numpy()]=z.close.to_numpy()
        f,y,q,_=engine.build(arrays,market,np.ones(len(symbols),bool))
        if day>='2025-05-01':
            for key in f:counts[key]+=int(np.isfinite(f[key]).sum())
            t,i=np.where(np.isfinite(arrays['close']))
            frame=dict(symbol=np.array(symbols)[i],security_id=np.array(symbols)[i],session_date=day,month=day[:7],minute=t)
            frame.update({key:value[t,i] for key,value in y.items()})
            frame.update({f'q_{key}':value[t,i] for key,value in q.items()})
            parts.append(pd.DataFrame(frame))
        print('REAL_INPUT',day,flush=True)
    engine.close()
    assert all(counts.values()),[key for key,value in counts.items() if not value]
    frame=pd.concat(parts,ignore_index=True)
    folder=destination/'observations';folder.mkdir(exist_ok=True)
    for day,g in frame.groupby('session_date'):g.to_parquet(folder/f'{day}.parquet',index=False)
    research=load_research_config(repo/'configs/research/ohlcv_intraday_states.yaml')
    research['feature_selection']={'ids':['shock_retention_10m','impact_asymmetry_5m']}
    research['target_selection']={'ids':['fwd_raw_1m','fwd_raw_15m']}
    research['pairs']=[dict(id=1,a='shock_retention_10m',b='impact_asymmetry_5m')]
    research['tails']=dict(features=['shock_retention_10m'],fractions=[.1],resolutions=[5])
    pack=resolve_pack(research,repo)
    machine=dict(duckdb_threads=2,duckdb_memory_limit_gb=1,duckdb_temp=str(destination/'temp'),gpu_device='cuda:0')
    assert torch.cuda.is_available()
    manifest=publish_pack_inputs(destination,research,pack,machine)
    plan=plan_coverage(destination,manifest,[3,5,10],max_state_bytes=64<<20)
    original=FusedSegmentedBatch.update;calls=[]
    def record(self,*args,**kwargs):calls.append(True);return original(self,*args,**kwargs)
    FusedSegmentedBatch.update=record
    consumer=DistributionConsumer(destination,manifest,machine)
    try:
        result=execute_coverage(destination,manifest,plan,device='cuda:0',row_chunk=1000,max_state_bytes=64<<20,cache_bytes=1<<20,fused_cuda=True,resident_inputs=True,consumer=consumer)
    finally:consumer.close();FusedSegmentedBatch.update=original
    assert calls and result['mandatory_coverage_complete']
    receipt=dict(status='passed',calculator_sha256=calculator_hash,finite_real_counts=counts,real_sessions=len(parts),real_symbols=symbols,production_cuda_update_calls=len(calls),mandatory_coverage_complete=True,elapsed_seconds=time.monotonic()-started,
                 verification_scope='All61 input families populated on two real discovery sessions; representative1m/15m/single/dual/tails use standard publisher/coverage/fused CUDA; consumer reconciles global moments against independent SQL',full_run_complete=False)
    (destination/'VALIDATION_COMPLETE.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt))


if __name__=='__main__':main()
