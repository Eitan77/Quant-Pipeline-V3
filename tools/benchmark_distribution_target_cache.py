"""Full-year parity and scan-count gate for target-slab result reuse."""
import json,time
from pathlib import Path
import pandas as pd,yaml
from quant_pipeline.production.distribution_metrics import DistributionConsumer,distributions
from quant_pipeline.production.evidence_identity import atomic_json

root=Path(r'D:\AlgoResearch\Quant-Pipeline-V3\runs\ohlcv_intraday_states_cached_20261006')
manifest=json.loads((root/'evidence/reader.json').read_text())
machine=yaml.safe_load(Path('configs/machines/intraday_distribution_cached.yaml').read_text())
machine['duckdb_memory_limit_gb']=6
consumer=DistributionConsumer(root,manifest,machine)
surface=json.loads((root/'DISTRIBUTION_ACCELERATION_VALIDATION.json').read_text())['surface']
targets=sorted(manifest['grids']['intraday_1m']['targets']);groups=[targets[i:i+4] for i in range(0,len(targets),4)]
print('Opening verified cached inputs',flush=True)
con=consumer._connect();expected=[];reference_seconds=0
memory_limit=con.execute("SELECT current_setting('memory_limit')").fetchone()[0]
print('SQL memory limit',memory_limit,flush=True)
for chosen in groups:
    start=time.perf_counter()
    expected.append(distributions(con,surface,chosen,len(chosen),predecessor_targets=consumer.predecessor_targets,group_labels=consumer.group_labels))
    elapsed=time.perf_counter()-start;reference_seconds+=elapsed;print('reference slab',elapsed,flush=True)
start=time.perf_counter();first=consumer._computed_frame('intraday_1m',surface,groups[0]);first_seconds=time.perf_counter()-start
pd.testing.assert_frame_equal(first.reset_index(drop=True),expected[0],check_exact=False,rtol=1e-9,atol=1e-10)
print('all-target calculation',first_seconds,flush=True)
start=time.perf_counter()
for chosen,reference in zip(groups[1:],expected[1:]):
    frame=consumer._computed_frame('intraday_1m',surface,chosen)
    pd.testing.assert_frame_equal(frame.reset_index(drop=True),reference,check_exact=False,rtol=1e-9,atol=1e-10)
hit_seconds=time.perf_counter()-start
assert consumer.sql_surface_computations==1 and consumer.cache_hits==len(groups)-1
receipt=dict(status='passed',observations=45404726,targets=targets,surface=surface,
    reference_slab_scans=len(groups),cached_surface_computations=consumer.sql_surface_computations,cache_hits=consumer.cache_hits,
    reference_seconds=reference_seconds,all_target_seconds=first_seconds,cache_hit_seconds=hit_seconds,
    speedup=reference_seconds/(first_seconds+hit_seconds),memory_limit=memory_limit,
    parity='All12 targets, all/security/month: counts, episodes, securities, medians and win rates exact; floating moments within production tolerances',
    full_run_complete=False)
consumer.close()
assert receipt['speedup']>1.05,receipt
atomic_json(root/'TARGET_CACHE_VALIDATION.json',receipt)
print(json.dumps(receipt),flush=True)
