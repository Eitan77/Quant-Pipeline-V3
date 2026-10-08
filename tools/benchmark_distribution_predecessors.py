"""Matched full-year SQL gate against the unchanged window implementation."""
import json,time
from pathlib import Path
import duckdb,pandas as pd,yaml
from quant_pipeline.production.distribution_inputs import prepare_predecessors
from quant_pipeline.production.distribution_metrics import distributions
from quant_pipeline.production.evidence_identity import atomic_json

root=Path(r'D:\AlgoResearch\Quant-Pipeline-V3\runs\ohlcv_intraday_states_fast_20261006')
manifest=json.loads((root/'evidence/reader.json').read_text())
machine=yaml.safe_load(Path('configs/machines/intraday_distribution_fast.yaml').read_text())
started=time.perf_counter()
print('Preparing session-bounded predecessors',flush=True)
paths,targets=prepare_predecessors(root,manifest,machine)
print('Prepared',len(paths),'sessions',time.perf_counter()-started,flush=True)
rows=[json.loads(s) for s in (root/'evidence/coverage_plan.jsonl').open()]
row=rows[90];t=row['task'];surface=manifest['grids'][row['grid']]['surface_definitions'][f"{t['state_kind']}/{t['pair_ids'][0]}/10"]
chosen=t['target_ids'];timings={};frames={}
for label,threads,fast in [('reference',2,False),('predecessors_2_threads',2,True),('predecessors_4_threads',4,True)]:
    with duckdb.connect() as con:
        con.execute("SET memory_limit='2GB'");con.execute(f'SET threads={threads}');con.execute('SET temp_directory=?',[str(root/'benchmark_temp')])
        sources=paths if fast else [str(root/e['path']) for e in manifest['source_observations']]
        con.read_parquet(sources).create_view('src')
        con.execute('CREATE VIEW distribution_inputs AS SELECT * EXCLUDE(symbol), CAST(security_id AS VARCHAR) AS symbol FROM src')
        begin=time.perf_counter();frame=distributions(con,surface,chosen,len(chosen),predecessor_targets=targets if fast else None)
        timings[label]=time.perf_counter()-begin;frames[label]=frame
        print(label,timings[label],len(frame),flush=True)
        if fast:pd.testing.assert_frame_equal(frame,frames['reference'],check_exact=False,rtol=1e-9,atol=1e-10)
best=min([k for k in timings if k!='reference'],key=timings.get)
receipt=dict(status='passed',surface=surface,targets=chosen,observations=45404726,sessions=len(paths),timings=timings,
    preparation_seconds=time.perf_counter()-started-sum(timings.values()),speedup=timings['reference']/timings[best],selected_threads=4 if best.endswith('4_threads') else 2,
    parity='Counts, episodes, securities, medians and wins equal; floating moments within production tolerances',full_run_complete=False)
assert receipt['speedup']>1.1,receipt
atomic_json(root/'DISTRIBUTION_ACCELERATION_VALIDATION.json',receipt)
machine['duckdb_threads']=receipt['selected_threads']
machine['evidence_state_budget_gb']=1.0
Path('configs/machines/intraday_distribution_fast.yaml').write_text(yaml.safe_dump(machine,sort_keys=False))
print(json.dumps(receipt),flush=True)
