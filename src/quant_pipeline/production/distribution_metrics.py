"""Optional exact distribution statistics consumed by the shared coverage executor.

This module owns no scan scheduling, GPU kernels, or run-specific pair planning.
"""
from pathlib import Path
import json, os, shutil
import duckdb, numpy as np, pandas as pd
from .evidence_identity import atomic_json, file_digest, digest
from .resource_policy import ResourcePolicy


def sql_state(task, prefix='q_'):
    def quote(key): return '"'+key.replace('"','""')+'"'
    a=quote(prefix+task['a']);r=task['resolution'];good=f'isfinite({a})'
    first=f'least({r}-1,floor({a}*{r}))::INTEGER'
    if task['tail'] is not None:
        sign='<=' if task['side']=='lower' else '>='
        cut=task['tail'] if task['side']=='lower' else 1-task['tail']
        good+=f' AND {a}{sign}{cut}';first='0'
    if task['b']:
        b=quote(prefix+task['b']);good+=f' AND isfinite({b})'
        first=f'({first})*{r}+least({r}-1,floor({b}*{r}))::INTEGER'
    return f'CASE WHEN {good} THEN {first} ELSE -1 END'


def distributions(con,task,targets,batch_size,relation='distribution_inputs',predecessor_targets=None,group_labels=None,grouping_passes=False):
    frames=[]
    for start in range(0,len(targets),batch_size):
        chosen=targets[start:start+batch_size]
        fields=','.join(f'"{key}"*10000 AS y{j}' for j,key in enumerate(chosen))
        mask='+'.join(f'(CASE WHEN isfinite(y{j}) THEN {1<<j}::BIGINT ELSE 0 END)' for j in range(len(chosen)))
        aggregates=[]
        metrics=['observations','unique_episodes','unique_symbols','mean_bps','median_bps','win_rate','dispersion_bps','standard_error_bps']
        for j in range(len(chosen)):
            valid=f'isfinite(y{j})'; filt=f' FILTER(WHERE {valid})'
            aggregates.extend([f'count(*){filt} AS m{j}_0',
                f'count(*) FILTER(WHERE {valid} AND (starts & {1<<j})<>0) AS m{j}_1',
                f'count(DISTINCT symbol){filt} AS m{j}_2',f'avg(y{j}){filt} AS m{j}_3',
                f'median(y{j}){filt} AS m{j}_4',f'avg((y{j}>0)::INTEGER){filt} AS m{j}_5',
                f'stddev_samp(y{j}){filt} AS m{j}_6',
                f'(stddev_samp(y{j}){filt})/sqrt(count(*){filt}) AS m{j}_7'])
        finite_any=' OR '.join(f'isfinite(y{j})' for j in range(len(chosen)))
        if predecessor_targets is None:
            assigned_extra=''
            episodes=f'''SELECT *,valid_mask & CASE WHEN minute-lag(minute) OVER w=1
                THEN ~lag(valid_mask) OVER w ELSE -1::BIGINT END AS starts FROM active
                WINDOW w AS (PARTITION BY symbol,session_date,cell ORDER BY minute)'''
        else:
            previous_mask='+'.join(f'CASE WHEN (previous_valid_mask & {1<<predecessor_targets.index(key)}::BIGINT)<>0 THEN {1<<j}::BIGINT ELSE 0 END' for j,key in enumerate(chosen))
            assigned_extra=f',previous_contiguous,({previous_mask}) AS previous_mask,{sql_state(task,"previous_q_")} AS previous_cell'
            episodes='SELECT *,valid_mask & CASE WHEN previous_contiguous AND cell=previous_cell THEN ~previous_mask ELSE -1::BIGINT END AS starts FROM active'
        source=f'''WITH assigned AS (SELECT symbol,session_date,minute,month,{fields},{sql_state(task)} AS cell{assigned_extra}
                FROM {relation}), active AS (SELECT *,{mask} AS valid_mask FROM assigned WHERE cell>=0 AND ({finite_any})),
            episodes AS ({episodes})'''
        query=f'''{source}
            SELECT cell,CASE WHEN grouping(symbol)=0 THEN 'symbol' WHEN grouping(month)=0 THEN 'month' ELSE 'all' END AS grouping,
                coalesce(CAST(symbol AS VARCHAR),CAST(month AS VARCHAR),'all') AS group_value,{','.join(aggregates)}
            FROM episodes GROUP BY GROUPING SETS ((cell),(cell,symbol),(cell,month)) ORDER BY 1,2,3'''
        if grouping_passes:
            # Build cell/episode membership only once for all target slabs.
            # Aggregate bounded target slabs from that shared table rather than
            # re-reading/joining source Parquet and recomputing membership.
            table='distribution_episode_inputs'
            con.execute(f'DROP TABLE IF EXISTS {table}')
            columns=','.join(f'y{j}' for j in range(len(chosen)))
            try:
                con.execute(f'CREATE TEMP TABLE {table} AS {source} SELECT symbol,month,cell,starts,{columns} FROM episodes')
                pieces=[]
                for offset in range(0,len(chosen),4):
                    bounded=','.join(aggregates[offset*8:(offset+4)*8])
                    piece=con.execute(f'''SELECT cell,
                        CASE WHEN grouping(symbol)=0 THEN 'symbol' WHEN grouping(month)=0 THEN 'month' ELSE 'all' END AS grouping,
                        coalesce(CAST(symbol AS VARCHAR),CAST(month AS VARCHAR),'all') AS group_value,{bounded}
                        FROM {table} GROUP BY GROUPING SETS ((cell),(cell,symbol),(cell,month)) ORDER BY 1,2,3''').fetchdf()
                    if pieces:
                        if not piece.iloc[:,:3].equals(pieces[0].iloc[:,:3]):
                            raise ValueError('Distribution target grouping keys changed')
                        piece=piece.iloc[:,3:]
                    pieces.append(piece)
                wide=pd.concat(pieces,axis=1)
            finally:
                con.execute(f'DROP TABLE IF EXISTS {table}')
        else:
            wide=con.execute(query).fetchdf()
        if group_labels is not None:
            for grouping,labels in group_labels.items():
                selected=wide.grouping==grouping
                mapped=wide.loc[selected,'group_value'].map(labels)
                if mapped.isna().any():raise ValueError('Unmapped distribution group')
                wide.loc[selected,'group_value']=mapped
            wide=wide.sort_values(['cell','grouping','group_value']).reset_index(drop=True)
        for j,key in enumerate(chosen):
            columns=['cell','grouping','group_value']+[f'm{j}_{m}' for m in range(8)]
            frame=wide[columns].rename(columns={f'm{j}_{m}':metric for m,metric in enumerate(metrics)})
            frame=frame.loc[frame.observations>0].copy(); frame['target']=key; frames.append(frame)
    return pd.concat(frames,ignore_index=True) if frames else pd.DataFrame()


def connect_integer_groups(con,root,manifest):
    """Keep UUID strings out of the repeated exact aggregate group keys."""
    groups=manifest['grids']['intraday_1m']['groups']
    labels={}
    for family,grouping in [('security','symbol'),('month','month')]:
        frame=pd.read_parquet(Path(root)/groups[family]['labels'])
        con.register('distribution_'+family+'_labels',frame)
        labels[grouping]={str(i):str(value) for i,value in zip(frame.group_id,frame[family])}
    con.execute('''CREATE VIEW distribution_inputs AS
        SELECT src.* EXCLUDE(symbol,month),s.group_id AS symbol,m.group_id AS month
        FROM distribution_source src
        JOIN distribution_security_labels s ON CAST(src.security_id AS VARCHAR)=s.security
        JOIN distribution_month_labels m ON src.month=m.month''')
    expected=manifest['grids']['intraday_1m']['rows']
    if con.execute('SELECT count(*) FROM distribution_inputs').fetchone()[0]!=expected:
        raise ValueError('Distribution group dictionary does not cover the source rows')
    return labels


class DistributionConsumer:
    """Bounded exact median/episode output, committed before the coverage task."""
    def __init__(self,root,manifest,machine):
        self.root=Path(root);self.manifest=manifest;self.machine=machine;self.con=None
        self.folder=self.root/'evidence'/'distributions';self.folder.mkdir(parents=True,exist_ok=True)
        receipt=self.root/'build_reuse.json'
        self.reuse=json.loads(receipt.read_text()) if receipt.exists() else {}
        self.reused_surfaces=0;self.computed_surfaces=0
        self.predecessor_targets=None
        self.group_labels=None
        self.target_cache=self.root/'evidence'/'distribution_target_cache'
        self.cache_hits=0
        self.sql_surface_computations=0
        self.cache_implementation=file_digest(Path(__file__))

    def complete(self,grid,task):
        if task['grouping_id']!='all':return True
        marker=self.folder/(task['task_id']+'.json')
        if not marker.exists():return False
        saved=json.loads(marker.read_text())
        if saved['task']!=task or saved['evidence_id']!=self.manifest['evidence_id']:raise ValueError('Distribution identity mismatch')
        for entry in saved['artifacts']:
            path=self.root/entry['path']
            if not path.exists():return False
            if path.stat().st_size!=entry['size'] or file_digest(path)!=entry['sha256']:
                raise ValueError('Distribution artifact integrity failure')
        return True

    def _connect(self):
        if self.con is None:
            self.con=duckdb.connect()
            self.con.execute('SET memory_limit=?',[f'{ResourcePolicy(self.machine).duckdb_gib()}GB'])
            self.con.execute('SET threads=?',[2 if self.machine.get('duckdb_threads','auto')=='auto' else int(self.machine['duckdb_threads'])])
            self.con.execute('SET temp_directory=?',[str(self.machine['duckdb_temp'])])
            paths=[str(self.root/entry['path']) for entry in self.manifest['source_observations']]
            # Security identity survives ticker changes; symbol remains a display label upstream.
            if self.machine.get('distribution_predecessors',False):
                from .distribution_inputs import prepare_predecessors
                paths,self.predecessor_targets=prepare_predecessors(self.root,self.manifest,self.machine)
            relation=self.con.read_parquet(paths)
            relation.create_view('distribution_source')
            if self.predecessor_targets is not None:
                self.group_labels=connect_integer_groups(self.con,self.root,self.manifest)
            else:
                self.con.execute('CREATE VIEW distribution_inputs AS SELECT * EXCLUDE(symbol), CAST(security_id AS VARCHAR) AS symbol FROM distribution_source')
        return self.con

    def _reuse_frame(self,surface,targets):
        entry=self.reuse.get('distributions',{}).get(surface['key'])
        if entry is None:return None
        if entry['surface']!=surface:raise ValueError('Reusable distribution definition changed')
        path=Path(self.reuse['source_root'])/entry['path']
        if path.stat().st_size!=entry['size'] or file_digest(path)!=entry['sha256']:
            raise ValueError('Reusable distribution artifact changed')
        frame=pd.read_parquet(path)
        frame=frame.loc[frame.target.isin(targets)&(frame.observations>0)].copy()
        mapping=self.reuse['symbol_to_security']
        if not hasattr(self,'alias_ids'):
            counts=pd.Series(mapping).value_counts()
            self.alias_ids=counts[counts>1].index.tolist()
            con=self._connect()
            # Only ticker-changing securities require new distribution calculations.
            con.execute('CREATE TEMP TABLE alias_source AS SELECT * FROM distribution_source WHERE security_id IN (SELECT unnest(?))',[self.alias_ids])
            con.execute('CREATE VIEW alias_inputs AS SELECT * EXCLUDE(symbol),CAST(security_id AS VARCHAR) AS symbol FROM alias_source')
        symbol_rows=frame.grouping=='symbol'
        mapped=frame.loc[symbol_rows,'group_value'].map(mapping)
        if mapped.isna().any():raise ValueError('Unmapped reusable symbol')
        frame.loc[symbol_rows,'group_value']=mapped
        if self.alias_ids:
            frame=frame.loc[~((frame.grouping=='symbol')&frame.group_value.isin(self.alias_ids))].copy()
            repaired=distributions(self._connect(),surface,targets,len(targets),relation='alias_inputs')
            frame=pd.concat([frame,repaired.loc[repaired.grouping=='symbol']],ignore_index=True)
            # All/month means, medians, moments and episodes are unchanged. Only
            # the count of distinct identities changes when ticker names merge.
            fields=','.join(f'count(DISTINCT symbol) FILTER(WHERE isfinite("{t}"))-count(DISTINCT security_id) FILTER(WHERE isfinite("{t}")) AS c{i}' for i,t in enumerate(targets))
            correction=self._connect().execute(f'''WITH assigned AS (SELECT *,{sql_state(surface)} AS cell FROM alias_source)
                SELECT cell,CASE WHEN grouping(month)=0 THEN 'month' ELSE 'all' END AS grouping,
                       coalesce(month,'all') AS group_value,{fields}
                FROM assigned WHERE cell>=0 GROUP BY GROUPING SETS ((cell),(cell,month))''').fetchdf()
            for i,target in enumerate(targets):
                counts=correction.set_index(['cell','grouping','group_value'])[f'c{i}']
                selected=(frame.target==target)&frame.grouping.isin(['all','month'])
                keys=pd.MultiIndex.from_frame(frame.loc[selected,['cell','grouping','group_value']])
                frame.loc[selected,'unique_symbols']-=counts.reindex(keys).fillna(0).to_numpy()
        self.reused_surfaces+=1
        return frame

    def _computed_frame(self,grid,surface,targets):
        """Compute the surface once for all targets, not once per task slab."""
        enabled=bool(self.machine.get('distribution_target_cache',False))
        chosen=sorted(self.manifest['grids'][grid]['targets']) if enabled else list(targets)
        signature=dict(evidence_id=self.manifest['evidence_id'],surface=surface,targets=chosen,
                       implementation=self.cache_implementation,schema=1)
        key=digest(signature);path=self.target_cache/(key+'.parquet');marker=path.with_suffix('.json')
        if enabled and marker.exists() and path.exists():
            saved=json.loads(marker.read_text())
            if (saved['signature']!=signature or saved['size']!=path.stat().st_size
                    or saved['sha256']!=file_digest(path)):
                raise ValueError('Distribution target cache integrity failure')
            frame=pd.read_parquet(path)
            os.utime(marker,None)
            self.cache_hits+=1
        else:
            con=self._connect()
            cap=int(self.machine.get('distribution_query_target_cap',12))
            if not 1<=cap<=62:raise ValueError('Invalid distribution query target cap')
            frame=distributions(con,surface,chosen,min(cap,len(chosen)),
                predecessor_targets=self.predecessor_targets,group_labels=self.group_labels,grouping_passes=enabled)
            self.sql_surface_computations+=1
            if enabled:
                self.target_cache.mkdir(parents=True,exist_ok=True)
                budget=int(self.machine.get('distribution_target_cache_gb',4)*(1<<30))
                if budget<=0:raise ValueError('Distribution target cache budget must be positive')
                reserve=int(self.machine.get('disk_reserve_gb',8)*(1<<30))
                if shutil.disk_usage(self.target_cache).free<reserve:
                    raise OSError('Distribution target cache reached disk reserve')
                temporary=path.with_suffix('.partial.parquet')
                frame.to_parquet(temporary,index=False,compression='zstd');os.replace(temporary,path)
                atomic_json(marker,dict(signature=signature,size=path.stat().st_size,sha256=file_digest(path)))
                self._trim_target_cache(budget,key)
        return frame.loc[frame.target.isin(targets)].copy()

    def _trim_target_cache(self,budget,current):
        # Only disposable derived cache entries are evicted; final outputs stay.
        entries=[]
        for marker in self.target_cache.glob('*.json'):
            path=marker.with_suffix('.parquet')
            if path.exists():entries.append((marker.stat().st_mtime_ns,marker,path,path.stat().st_size))
        size=sum(item[3] for item in entries)
        for _,marker,path,n in sorted(entries):
            if size<=budget:break
            if marker.stem==current:continue
            marker.unlink();path.unlink();size-=n
        if size>budget:
            # Oversized single entries are served but not retained.
            marker=self.target_cache/(current+'.json');path=marker.with_suffix('.parquet')
            marker.unlink(missing_ok=True);path.unlink(missing_ok=True)

    def consume(self,grid,task,moments):
        if task['grouping_id']!='all' or self.complete(grid,task):return
        if shutil.disk_usage(self.folder).free<int(self.machine.get('disk_reserve_gb',2)*(1<<30)):
            raise OSError('Distribution output reached the disk reserve; resume after freeing space')
        n,s,q=moments.numpy();artifacts=[]
        definitions=self.manifest['grids'][grid]['surface_definitions']
        for pi,pair in enumerate(task['pair_ids']):
            surface=definitions[f"{task['state_kind']}/{pair}/{task['resolution']}"]
            frame=self._reuse_frame(surface,task['target_ids'])
            if frame is None:
                frame=self._computed_frame(grid,surface,task['target_ids'])
                self.computed_surfaces+=1
            cells=task['resolution'] if task['state_kind']=='single' else task['resolution']**2
            empty=[]
            for ti,target in enumerate(task['target_ids']):
                selected=frame[(frame.target==target)&(frame.grouping=='all')].set_index('cell') if not frame.empty else pd.DataFrame()
                actual=np.zeros(cells,np.int64);sums=np.zeros(cells);squares=np.zeros(cells)
                if not selected.empty:
                    ids=selected.index.to_numpy(dtype=int);actual[ids]=selected.observations
                    sums[ids]=selected.mean_bps.to_numpy()*actual[ids]/10000
                    squares[ids]=np.where(actual[ids]>1,(selected.dispersion_bps.to_numpy()/10000)**2*(actual[ids]-1),0)+sums[ids]**2/actual[ids]
                np.testing.assert_array_equal(actual,n[ti,pi,0])
                np.testing.assert_allclose(sums,s[ti,pi,0],atol=1e-10,rtol=1e-9)
                np.testing.assert_allclose(squares,q[ti,pi,0],atol=1e-10,rtol=1e-8)
                for cell in np.flatnonzero(actual==0):
                    empty.append(dict(target=target,cell=int(cell),grouping='all',group_value='all',observations=0,
                                      unique_episodes=0,unique_symbols=0,mean_bps=np.nan,median_bps=np.nan,
                                      win_rate=np.nan,dispersion_bps=np.nan,standard_error_bps=np.nan))
            if empty:frame=pd.concat([frame,pd.DataFrame(empty)],ignore_index=True)
            frame['grouping']=frame.grouping.replace({'symbol':'security'})
            frame=frame.rename(columns={'unique_symbols':'unique_securities'})
            frame['surface_id']=surface['key'];frame['feature_a']=surface['a'];frame['feature_b']=surface['b']
            frame['resolution']=surface['resolution'];frame['tail_fraction']=surface['tail'];frame['tail_side']=surface['side']
            frame['state_a']=0 if surface['tail'] is not None else frame.cell//surface['resolution'] if surface['b'] else frame.cell
            frame['state_b']=frame.cell%surface['resolution'] if surface['b'] else -1
            frame['basis']=frame.target.map({t['id']:t.get('basis','raw') for t in self.manifest['scope']['targets']})
            frame['bin_definition']='same_clock_prior60_empirical_midrank'
            frame['direction']=np.sign(frame.mean_bps.fillna(0)).astype(int)
            frame['t_stat']=frame.mean_bps/frame.standard_error_bps.replace(0,np.nan)
            frame['inference']='descriptive_observation_SE; overlapping observations; episodes reported separately'
            directory=self.folder/task['task_id'][:24];directory.mkdir(parents=True,exist_ok=True)
            path=directory/f'{pi}.parquet';temporary=path.with_suffix('.partial.parquet')
            frame.to_parquet(temporary,index=False,compression='zstd');os.replace(temporary,path)
            artifacts.append(dict(path=path.relative_to(self.root).as_posix(),size=path.stat().st_size,sha256=file_digest(path)))
        atomic_json(self.folder/(task['task_id']+'.json'),dict(task=task,evidence_id=self.manifest['evidence_id'],artifacts=artifacts))
        atomic_json(self.folder/'reuse_status.json',dict(reused_surface_batches=self.reused_surfaces,computed_surface_batches=self.computed_surfaces,
            target_cache_hits=self.cache_hits,sql_surface_computations=self.sql_surface_computations))

    def close(self):
        if self.con is not None:self.con.close();self.con=None

