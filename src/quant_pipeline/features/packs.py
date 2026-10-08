"""Declarative feature-pack inputs to the standard production pipeline."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from .pack_loader import load_pack
from quant_pipeline.production.evidence_identity import digest


@dataclass(frozen=True)
class Pack:
    pack_id: str
    features: tuple
    targets: tuple
    surfaces: tuple
    settings: dict
    calculator: object
    definition_hash: str


def resolve_pack(research, repo_root):
    request = research['feature_pack']
    if not isinstance(request,dict) or set(request)-{'id','settings'}:
        raise ValueError('Feature-pack request accepts id and settings')
    name = request['id']
    if not isinstance(name, str) or not name or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789_' for c in name):
        raise ValueError('Invalid feature-pack ID')
    path = Path(repo_root)/'feature_packs'/'builtin'/name/'pack.yaml'
    metadata, registry, calculator = load_pack(path)
    spec, settings = registry(request.get('settings', {}))
    def select(family, selection):
        declared = {item['id']: item for item in spec[family]}
        if set(research.get(selection,{}))-{'ids'}:
            raise ValueError('Pack selections require explicit ids')
        chosen = research.get(selection, {}).get('ids', list(declared))
        if not chosen or len(set(chosen)) != len(chosen) or set(chosen)-declared.keys():
            raise ValueError(f'Invalid {family} selection')
        return tuple(declared[key] for key in chosen)
    features = select('features', 'feature_selection')
    targets = select('targets', 'target_selection')
    available = {item['id'] for item in features}
    singles = research.get('singles', [item['id'] for item in features])
    pairs = research.get('pairs', [p for p in spec['pairs'] if p['a'] in available and p['b'] in available])
    if not isinstance(singles, list) or len(set(singles)) != len(singles) or set(singles)-available:
        raise ValueError('Singles must be distinct selected feature IDs')
    ids = set()
    if not isinstance(pairs,list):raise ValueError('Pairs must be a list')
    for pair in pairs:
        if set(pair) != {'id','a','b'} or pair['a'] not in available or pair['b'] not in available or str(pair['id']) in ids:
            raise ValueError('Pairs require unique IDs and selected feature endpoints')
        ids.add(str(pair['id']))
    surfaces = []
    for r in research['resolutions']:
        for key in singles:
            surfaces.append(dict(key=f'single_{key}_r{r}', kind='single', a=key, b=None, resolution=r, tail=None, side=None))
        for pair in pairs:
            label = str(pair['id']).zfill(3)
            surfaces.append(dict(key=f'dual_{label}_r{r}', kind='dual', a=pair['a'], b=pair['b'], resolution=r, tail=None, side=None))
    tails = research.get('tails', dict(features=spec['tail_features'], fractions=spec['tail_fractions'], resolutions=spec['tail_bins']))
    if set(tails)-{'features','fractions','resolutions'}:
        raise ValueError('Unknown tail request fields')
    for key in tails.get('features', []):
        if key not in available:
            # Defaults naturally narrow with an explicit feature selection.
            if 'tails' in research: raise ValueError('Tail feature is outside selected features')
            continue
        for fraction in tails['fractions']:
            if not 0 < fraction < .5: raise ValueError('Tail fractions must be between 0 and 0.5')
            for side in ('lower','upper'):
                stem=f'{key}_{fraction}_{side}'
                surfaces.append(dict(key=f'tail_single_{stem}',kind='tail',a=key,b=None,resolution=1,tail=fraction,side=side))
                for pair in pairs:
                    if pair['a'] != key: continue
                    for r in tails['resolutions']:
                        if r not in (3,5,10): raise ValueError('Invalid tail resolution')
                        label=str(pair['id']).zfill(3)
                        surfaces.append(dict(key=f'tail_dual_{label}_{stem}_r{r}',kind='tail',a=key,b=pair['b'],resolution=r,tail=fraction,side=side))
    if not surfaces or len({s['key'] for s in surfaces}) != len(surfaces):
        raise ValueError('Empty or duplicate surface requests')
    module=Path(__import__(calculator.__module__,fromlist=['__file__']).__file__).parent
    implementation={p.name:sha256(p.read_bytes()).hexdigest() for p in module.iterdir() if p.suffix in {'.py','.json'}}
    identity=digest(dict(metadata=metadata,features=features,targets=targets,surfaces=surfaces,settings=settings,implementation=implementation))
    return Pack(name,features,targets,tuple(surfaces),settings,calculator,identity)


def preflight(research, repo_root=None):
    pack=resolve_pack(research,repo_root or Path(__file__).resolve().parents[3])
    return dict(features=len(pack.features),targets=len(pack.targets),
                exact_pairs=sum(s['kind']=='dual' for s in pack.surfaces)//len(research['resolutions']),
                surface_tasks=len(pack.surfaces),
                cell_targets=sum((s['resolution']**2 if s['kind']=='dual' else s['resolution'])*len(pack.targets) for s in pack.surfaces),
                fingerprint=pack.definition_hash,settings=pack.settings,production_launched=False)
