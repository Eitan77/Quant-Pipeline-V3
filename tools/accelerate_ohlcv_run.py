"""Preserve the stopped run and verify its inputs in a successor identity."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,sqlite3
import yaml
from quant_pipeline.config import load_research_config
from quant_pipeline.features.packs import resolve_pack
from quant_pipeline.production.evidence_identity import digest,atomic_json,file_digest
from quant_pipeline.production.session_build import build_artifacts

repo=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--parent',default='ohlcv_intraday_states_20261005');parser.add_argument('--successor',default='ohlcv_intraday_states_fast_20261006');args=parser.parse_args()
parent=Path(r'D:\AlgoResearch\Quant-Pipeline-V3\runs')/args.parent
root=parent.with_name(args.successor)
if root.exists():raise RuntimeError('Successor already exists')
root.mkdir()
for source in parent.rglob('*'):
    relative=source.relative_to(parent);destination=root/relative
    if source.is_dir():destination.mkdir(exist_ok=True);continue
    if source.name in ['production_identity.json','MONITOR_STATE.json','RESUME_RECEIPT.json','STATUS.json'] or source.name.endswith(('-wal','-shm')):continue
    if '.partial' in source.name:continue
    if source.suffix=='.sqlite':
        with sqlite3.connect(source) as src,sqlite3.connect(destination) as dst:src.backup(dst)
    elif source.suffix in ['.parquet','.npy','.npz']:
        os.link(source,destination)
    else:shutil.copy2(source,destination)
research=load_research_config(parent/'request.yaml');research['run_name']=root.name
text=yaml.safe_dump(research,sort_keys=False)
(root/'request.yaml').write_text(text)
(repo/'configs/research'/f'{root.name}.yaml').write_text(text)
pack=resolve_pack(research,repo)
fingerprint=digest(dict(request=research,pack=pack.definition_hash,builder=file_digest(repo/'src/quant_pipeline/production/session_build.py')))
completed=json.loads((root/'build_complete.json').read_text())
actual=build_artifacts(root,research,completed['build_fingerprints'],[f['id'] for f in pack.features],[t['id'] for t in pack.targets])
assert all(actual[k]==completed[k] for k in actual)
completed['fingerprint']=fingerprint
atomic_json(root/'build_complete.json',completed)
atomic_json(root/'pack_build_identity.json',dict(fingerprint=fingerprint))
reader=json.loads((root/'evidence/reader.json').read_text())
pack_inputs=json.loads((root/'evidence/pack_inputs.json').read_text())
for entry in pack_inputs['artifacts']:
    assert file_digest(root/entry['path'])==entry['sha256'],entry['path']
coverage=json.loads((root/'evidence/coverage_status.json').read_text())
atomic_json(root/'SUCCESSOR_REUSE.json',dict(parent=str(parent),successor=str(root),sessions=actual['sessions'],observations=actual['observations'],
    evidence_id=reader['evidence_id'],committed_tasks=coverage['completed_tasks'],packed_input_hashes_verified=True,
    preserved_build_fingerprints=completed['build_fingerprints'],reason='Validated exact distribution acceleration; parent run remains immutable'))
machine=yaml.safe_load((repo/'configs/machines/intraday_distribution_fast.yaml').read_text())
machine['distribution_predecessors']=True
machine['duckdb_threads']=8
machine['evidence_state_budget_gb']=1.0
machine['distribution_target_cache']=True
machine['distribution_target_cache_gb']=4
machine['distribution_query_target_cap']=12
(repo/'configs/machines/intraday_distribution_cached.yaml').write_text(yaml.safe_dump(machine,sort_keys=False))
print(json.dumps(dict(root=str(root),completed_tasks=coverage['completed_tasks'],sessions=actual['sessions'])),flush=True)
