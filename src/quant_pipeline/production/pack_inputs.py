"""Publish session-pack outputs into the original verified evidence contract.

Tail masks are lazy column definitions, not another scanner or duplicated arrays.
"""
from pathlib import Path
import json
import os
import shutil
import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .evidence_identity import atomic_json, digest, file_digest


def publish_pack_inputs(root, research, pack, machine,telemetry=None):
    root=Path(root)
    paths=sorted((root/'observations').glob('*.parquet'))
    if not paths: raise ValueError('No session observations')
    signature=[dict(path=p.relative_to(root).as_posix(),size=p.stat().st_size,mtime=p.stat().st_mtime_ns) for p in paths]
    identity=digest(dict(pack=pack.definition_hash,sessions=signature,
                         publisher=file_digest(Path(__file__)),discovery=research['periods']['discovery']))
    marker=root/'evidence'/'pack_inputs.json'
    if marker.exists():
        previous=json.loads(marker.read_text())
        if previous['identity']!=identity: raise ValueError('Published pack inputs changed; use a new run name')
        for entry in previous['artifacts']:
            path=root/entry['path']
            if not path.exists() or path.stat().st_size!=entry['size'] or file_digest(path)!=entry['sha256']:
                raise ValueError(f'Pack input integrity failure: {path}')
        return json.loads((root/'evidence'/'reader.json').read_text())
    folder=root/'evidence'/'inputs';folder.mkdir(parents=True,exist_ok=True)
    features=[f['id'] for f in pack.features];targets=[t['id'] for t in pack.targets]
    mask_features=sorted({s['a'] for s in pack.surfaces if s['tail'] is not None})
    rows=sum(pq.read_metadata(path).num_rows for path in paths)
    required=rows*(len(features)+8*(len(targets)+len(mask_features)+3))+rows*24
    reserve=int(machine.get('disk_reserve_gb',8)*(1<<30))
    if shutil.disk_usage(folder).free<required+reserve:
        raise OSError('Insufficient disk space for packed inputs plus reserve')
    with duckdb.connect() as con:
        con.execute('SET threads=?',[2])
        symbols=[str(row[0]) for row in con.execute('SELECT DISTINCT security_id FROM read_parquet(?) ORDER BY 1',[[str(p) for p in paths]]).fetchall()]
        months=[row[0] for row in con.execute('SELECT DISTINCT month FROM read_parquet(?) ORDER BY 1',[[str(p) for p in paths]]).fetchall()]
    labels={'all':['all'],'security':symbols,'month':months}
    maps={key:{value:i for i,value in enumerate(values)} for key,values in labels.items()}
    shapes={'bins':(rows,len(features)),'targets':(rows,len(targets))}
    if mask_features: shapes['ranks']=(rows,len(mask_features))
    shapes.update({key:(rows,) for key in labels})
    arrays={key:np.lib.format.open_memmap(folder/(key+'.partial.npy'),mode='w+',
                 dtype=np.uint8 if key=='bins' else np.int64 if key in labels else np.float64,shape=shape)
            for key,shape in shapes.items()}
    finite_features=np.zeros(len(features),np.int64);finite_targets=np.zeros(len(targets),np.int64)
    obs_temp=folder/'observations.partial.parquet';writer=None;offset=0
    try:
        columns=['security_id','symbol','session_date','month','minute']+[f'q_{key}' for key in features]+targets
        for path in paths:
            for batch in pq.ParquetFile(path).iter_batches(batch_size=50000,columns=columns):
                frame=batch.to_pandas();stop=offset+len(frame)
                if not frame.session_date.astype(str).between(research['periods']['discovery']['start'],research['periods']['discovery']['end']).all():
                    raise ValueError('Pack observations outside discovery')
                q=frame[[f'q_{key}' for key in features]].to_numpy(dtype=np.float64)
                valid=np.isfinite(q)
                if np.any(valid&((q<0)|(q>1))): raise ValueError('Ranks outside [0,1]')
                clean=np.where(valid,q,0)
                bins=(np.minimum((clean*3).astype(np.uint8),2)+3*np.minimum((clean*5).astype(np.uint8),4)+15*np.minimum((clean*10).astype(np.uint8),9))
                arrays['bins'][offset:stop]=np.where(valid,bins,255)
                values=frame[targets].to_numpy(dtype=np.float64)
                arrays['targets'][offset:stop]=values
                finite_features+=valid.sum(axis=0);finite_targets+=np.isfinite(values).sum(axis=0)
                if mask_features: arrays['ranks'][offset:stop]=q[:,[features.index(key) for key in mask_features]]
                arrays['all'][offset:stop]=0
                arrays['security'][offset:stop]=frame.security_id.astype(str).map(maps['security']).to_numpy()
                arrays['month'][offset:stop]=frame.month.map(maps['month']).to_numpy()
                times=pd.to_datetime(frame.session_date).dt.tz_localize('America/New_York')+pd.to_timedelta(frame.minute+571,unit='m')
                obs=pd.DataFrame(dict(observation_id=np.arange(offset,stop,dtype=np.int64),security_id=frame.security_id,
                                     symbol=frame.symbol,session_date=frame.session_date,decision_ts=times.dt.tz_convert('UTC')))
                table=pa.Table.from_pandas(obs,preserve_index=False)
                if writer is None: writer=pq.ParquetWriter(obs_temp,table.schema,compression='zstd')
                writer.write_table(table);offset=stop
            if telemetry:telemetry.progress('publish-inputs',offset,rows,session=path.stem)
        if offset!=rows: raise ValueError('Observation count changed during publication')
        missing=[key for key,n in zip(features+targets,np.r_[finite_features,finite_targets]) if not n]
        if missing: raise ValueError(f'Zero finite coverage: {missing}')
    finally:
        if writer is not None:writer.close()
        for array in arrays.values():array.flush();array._mmap.close()
    for key in arrays: os.replace(folder/(key+'.partial.npy'),folder/(key+'.npy'))
    os.replace(obs_temp,folder/'observations.parquet')
    observation_id=file_digest(folder/'observations.parquet')
    def ref(key,column=None):
        value=dict(path=(folder/(key+'.npy')).relative_to(root).as_posix(),shape=list(shapes[key]),
                   dtype=str(np.dtype(np.uint8 if key=='bins' else np.int64 if key in labels else np.float64)),observation_id=observation_id)
        if column is not None:value['column']=column
        return value
    groups={}
    for key,values in labels.items():
        label_path=folder/(key+'.parquet')
        pd.DataFrame({'group_id':np.arange(len(values)),key:values}).to_parquet(label_path,index=False)
        groups[key]=ref(key)|dict(labels=label_path.relative_to(root).as_posix(),groups=len(values),
                                 definition_id=digest(dict(observation=observation_id,group=key,labels=values)),availability='available')
    bins={key:ref('bins',i)|dict(definition_hash=digest(pack.features[i])) for i,key in enumerate(features)}
    target_refs={key:ref('targets',i)|dict(definition_hash=digest(pack.targets[i])) for i,key in enumerate(targets)}
    common=dict(rows=rows,observation_id=observation_id,observations=(folder/'observations.parquet').relative_to(root).as_posix(),
                targets=target_refs,groups=groups,source_stage_ids={'build-inputs':identity})
    normal=common|dict(bins=bins,requests=[],surface_definitions={})
    tails=common|dict(bins={},requests=[],surface_definitions={},logical_grid='intraday_1m')
    requests={}
    for surface in pack.surfaces:
        tail=surface['tail'] is not None;r=surface['resolution']
        if tail:
            record=tails
            pair=surface['key'].removesuffix(f'_r{r}') if surface['b'] else surface['key']
            base=surface['b'] or surface['a']
            mask=ref('ranks',mask_features.index(surface['a']))|dict(op='le' if surface['side']=='lower' else 'ge',
                    threshold=surface['tail'] if surface['side']=='lower' else 1-surface['tail'])
            record['bins'][pair]=bins[base]|dict(mask=mask,constant_zero=surface['b'] is None,
                                                definition_hash=digest(surface|{'resolution':None,'key':pair}))
            kind='single';endpoints=[pair];grid='intraday_1m_tails'
        else:
            record=normal;kind=surface['kind'];grid='intraday_1m'
            pair=surface['a'] if kind=='single' else surface['key'].removesuffix(f'_r{r}')
            endpoints=[surface['a']]+([surface['b']] if surface['b'] else [])
        record['surface_definitions'][f'{kind}/{pair}/{r}']=surface
        key=(grid,kind,pair)
        request=requests.setdefault(key,dict(state_kind=kind,pair_id=pair,features=endpoints,resolutions=[]))
        request['resolutions'].append(r)
    grids={'intraday_1m':normal}
    if tails['bins']:grids['intraday_1m_tails']=tails
    for (grid,_,_),request in requests.items():grids[grid]['requests'].append(request)
    scope=dict(grids=list(grids),discovery=research['periods']['discovery'],resolutions=research['resolutions'],
               features=[dict(id=f['id'],definition_hash=digest(f),grid='intraday_1m') for f in pack.features],
               targets=[dict(t,definition_hash=digest(t),grid='intraday_1m') for t in pack.targets])
    manifest=dict(schema_version=1,grids=grids,scope=scope,committed_inputs={'build-inputs':identity},
                  pack_id=pack.pack_id,surfaces=list(pack.surfaces),source_observations=signature)
    manifest['evidence_id']=digest(manifest)
    atomic_json(root/'evidence'/'reader.json',manifest)
    atomic_json(root/'resolved_research_scope.json',scope)
    artifacts=[dict(path=p.relative_to(root).as_posix(),size=p.stat().st_size,sha256=file_digest(p)) for p in sorted(folder.iterdir()) if '.partial' not in p.name]
    artifacts.append(dict(path='evidence/reader.json',size=(root/'evidence'/'reader.json').stat().st_size,sha256=file_digest(root/'evidence'/'reader.json')))
    atomic_json(marker,dict(identity=identity,artifacts=artifacts))
    return manifest
