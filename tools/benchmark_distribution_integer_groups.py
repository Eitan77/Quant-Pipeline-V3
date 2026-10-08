import json,time
from pathlib import Path
import duckdb,pandas as pd,yaml
from quant_pipeline.production.distribution_metrics import distributions,connect_integer_groups
from quant_pipeline.production.evidence_identity import atomic_json

root=Path(r'D:\AlgoResearch\Quant-Pipeline-V3\runs\ohlcv_intraday_states_fast_20261006')
manifest=json.loads((root/'evidence/reader.json').read_text())
prior=json.loads((root/'DISTRIBUTION_ACCELERATION_VALIDATION.json').read_text())
folder=next((root/'evidence/distribution_inputs').iterdir())
assert (folder/'COMPLETE.json').exists()
paths=[str(folder/Path(e['path']).name) for e in manifest['source_observations']]
targets=json.loads((folder/'COMPLETE.json').read_text())['targets']
frames={};timings={}
for label,threads,fast in [('reference',2,False),('integer_groups_4',4,True),('integer_groups_8',8,True)]:
    with duckdb.connect() as con:
        con.execute("SET memory_limit='2GB'");con.execute(f'SET threads={threads}')
        con.execute('SET temp_directory=?',[str(root/'benchmark_temp')])
        sources=paths if fast else [str(root/e['path']) for e in manifest['source_observations']]
        con.read_parquet(sources).create_view('distribution_source')
        labels=connect_integer_groups(con,root,manifest) if fast else None
        if not fast:con.execute('CREATE VIEW distribution_inputs AS SELECT * EXCLUDE(symbol), CAST(security_id AS VARCHAR) AS symbol FROM distribution_source')
        start=time.perf_counter()
        frame=distributions(con,prior['surface'],prior['targets'],4,predecessor_targets=targets if fast else None,group_labels=labels)
        timings[label]=time.perf_counter()-start;frames[label]=frame
        print(label,timings[label],flush=True)
        if fast:pd.testing.assert_frame_equal(frame,frames['reference'],check_exact=False,rtol=1e-9,atol=1e-10)
best=min((k for k in timings if k!='reference'),key=timings.get)
receipt=prior|dict(timings=timings,memory_limit_gb=2,speedup=timings['reference']/timings[best],selected_threads=int(best[-1]),method='cached predecessors and integer group keys')
assert receipt['speedup']>1.5,receipt
atomic_json(root/'DISTRIBUTION_ACCELERATION_VALIDATION.json',receipt)
p=Path('configs/machines/intraday_distribution_fast.yaml');m=yaml.safe_load(p.read_text());m['duckdb_threads']=receipt['selected_threads'];m['evidence_state_budget_gb']=1.0;p.write_text(yaml.safe_dump(m,sort_keys=False))
print(json.dumps(receipt),flush=True)
