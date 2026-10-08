"""Session-bounded predecessor preparation for exact distribution episodes.

Unique security/session/minute keys let an episode start depend only on the
immediately preceding clock minute. No per-surface window sort is necessary.
"""
from pathlib import Path
import os
import shutil
import numpy as np
import pandas as pd
from .evidence_identity import atomic_json, digest, file_digest


def add_predecessors(frame, targets, features):
    if len(targets)>62:
        raise ValueError('Predecessor validity mask supports at most 62 targets')
    order=np.lexsort((frame.minute.to_numpy(),frame.session_date.astype(str).to_numpy(),frame.security_id.astype(str).to_numpy()))
    security=frame.security_id.astype(str).to_numpy()[order]
    session=frame.session_date.astype(str).to_numpy()[order]
    minute=frame.minute.to_numpy()[order]
    same=np.zeros(len(frame),dtype=bool)
    same[1:]=(security[1:]==security[:-1])&(session[1:]==session[:-1])
    if np.any(same[1:]&(minute[1:]==minute[:-1])):
        raise ValueError('Duplicate security/session/minute: predecessor optimization requires unique keys')
    contiguous=same.copy()
    contiguous[1:]&=minute[1:]-minute[:-1]==1
    inverse=np.empty(len(order),dtype=np.int64);inverse[order]=np.arange(len(order))
    frame=frame.copy()
    frame['previous_contiguous']=contiguous[inverse]
    valid=np.zeros(len(frame),dtype=np.int64)
    for i,key in enumerate(targets):
        valid |= np.isfinite(frame[key].to_numpy()).astype(np.int64)<<i
    prior_mask=np.zeros(len(frame),dtype=np.int64)
    prior_mask[1:]=valid[order[:-1]]
    frame['previous_valid_mask']=prior_mask[inverse]
    # Assign together to avoid pandas fragmentation and keep session memory bounded.
    previous={}
    for key in features:
        values=frame['q_'+key].to_numpy()[order]
        prior=np.full(len(frame),np.nan,dtype=np.float64)
        prior[1:]=values[:-1]
        previous['previous_q_'+key]=prior[inverse]
    return pd.concat([frame,pd.DataFrame(previous,index=frame.index)],axis=1)


def prepare_predecessors(root, manifest, machine):
    root=Path(root)
    targets=sorted({key for grid in manifest['grids'].values() for key in grid['targets']})
    features=sorted({key for grid in manifest['grids'].values() for surface in grid['surface_definitions'].values()
                     for key in (surface['a'],surface['b']) if key is not None})
    identity=digest(dict(evidence_id=manifest['evidence_id'],targets=targets,features=features,
                         implementation=file_digest(Path(__file__)),schema=1))
    folder=root/'evidence'/'distribution_inputs'/identity
    folder.mkdir(parents=True,exist_ok=True)
    paths=[]
    for entry in manifest['source_observations']:
        source=root/entry['path'];path=folder/source.name;marker=path.with_suffix('.json')
        signature=dict(source=entry,identity=identity)
        if marker.exists() and path.exists():
            import json
            saved=json.loads(marker.read_text())
            if saved.get('signature')==signature and saved['size']==path.stat().st_size and saved['sha256']==file_digest(path):
                paths.append(str(path));continue
        if shutil.disk_usage(folder).free<int(machine.get('disk_reserve_gb',8)*(1<<30)):
            raise OSError('Predecessor inputs reached disk reserve')
        if source.stat().st_size!=entry['size'] or source.stat().st_mtime_ns!=entry['mtime']:
            raise ValueError('Predecessor source identity changed')
        frame=pd.read_parquet(source,columns=['symbol','security_id','session_date','month','minute']+targets+['q_'+key for key in features])
        # A source file is a session; refusing overlaps preserves predecessor semantics.
        if frame.session_date.nunique()!=1:
            raise ValueError('Predecessor preparation requires one session per source file')
        result=add_predecessors(frame,targets,features)
        temporary=path.with_suffix('.partial.parquet')
        result.to_parquet(temporary,index=False,compression='zstd');os.replace(temporary,path)
        atomic_json(marker,dict(signature=signature,size=path.stat().st_size,sha256=file_digest(path)))
        paths.append(str(path))
    atomic_json(folder/'COMPLETE.json',dict(identity=identity,sessions=len(paths),targets=targets))
    return paths,targets
