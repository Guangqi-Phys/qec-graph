"""Archive compile-first inputs and stage their source projections for the workspace."""
from pathlib import Path
from tempfile import TemporaryDirectory

from .core.fs import SHA256_HEX, hash_regular
from .core.graph import canonical, hash_text, read_json
from .core.transactions import atomic_bytes, atomic_json
from .preparation.artifacts import digest
from .prepared_extraction import PreparedSource
from .prepared_snapshot import PROJECTION_VERSION, project_material
from .store import ingest


def _bundle(workspace, checksum):
    if not isinstance(checksum, str) or not SHA256_HEX.fullmatch(checksum):
        raise ValueError('Invalid prepared material manifest hash')
    return workspace.path('archive/prepared/' + checksum)


def _selection(workspace, archive_sha256):
    return workspace.path('archive/prepared-inputs/' + archive_sha256 + '.json')


def selected_preparation(workspace, archive_sha256, prior=None):
    path = _selection(workspace, archive_sha256)
    if not path.exists():
        preparation = (prior or {}).get('preparation')
        if preparation:
            return {'material_sha256': preparation['material_sha256'],
                    'original_name': (prior.get('original_names') or [archive_sha256])[0]}
        return None
    binding = read_json(path)
    if (not isinstance(binding, dict) or set(binding) != {'material_sha256', 'original_name'}
            or not isinstance(binding['original_name'], str) or Path(binding['original_name']).name != binding['original_name']):
        raise ValueError('Invalid prepared archive selection')
    _bundle(workspace, binding['material_sha256'])
    return binding


def _preserve_bundle(workspace, source):
    target = _bundle(workspace, source.manifest_sha256)
    if target.exists():
        PreparedSource(target, expected_manifest_sha256=source.manifest_sha256)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.prepared-', dir=target.parent) as directory:
        staging = Path(directory) / 'bundle'
        for relative, raw in source.material['files'].items():
            path = staging / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        staging.rename(target)


def archive_prepared(workspace, paths):
    """Copy checked artifacts while the workspace writer lock is held."""
    archive = workspace.path('archive/blobs/sha256')
    archive.mkdir(parents=True, exist_ok=True)
    digests = set()
    for path in paths:
        source = PreparedSource(Path(path), capture_files=True)
        files = source.material['files']
        raw = files.get('original.package', files['manifest.json'])
        checksum = digest(raw)
        if source.manifest.get('package_sha256') not in (None, checksum):
            raise ValueError('Prepared original package does not match its manifest')
        if checksum in digests:
            prior = selected_preparation(workspace, checksum)
            if prior and prior['material_sha256'] != source.manifest_sha256:
                raise ValueError('Two prepared inputs select different materials for the same package')
            continue
        _preserve_bundle(workspace, source)
        blob = archive / checksum
        if not blob.exists():
            atomic_bytes(blob, raw)
        elif hash_regular(blob, 128 << 20) != checksum:
            raise ValueError('Archived prepared input differs from its original package')
        atomic_json(_selection(workspace, checksum), {'material_sha256': source.manifest_sha256,
                    'original_name': Path(path).name.removesuffix('.attempt')})
        digests.add(checksum)
    return digests


def verified_prepared(workspace, checksum, material_sha256):
    source = PreparedSource(_bundle(workspace, material_sha256), expected_manifest_sha256=material_sha256,
                            capture_files=True)
    files = source.material['files']
    if digest(files.get('original.package', files['manifest.json'])) != checksum:
        raise ValueError('Prepared material no longer binds its archive input')
    return source


def stage_prepared(workspace, cfg, state, checksum, selection, prior, *, captured, manifest_hashes, tool_identity):
    from .core.progress import outcome

    binding = {'material_sha256': selection['material_sha256'], 'status': 'invalid'}
    result = {'archive_sha256': checksum, 'status': 'parse_failed', 'processing_completed': False,
              'semantic_status': 'not_extracted', 'processor': PROJECTION_VERSION,
              'format': 'prepared_material', 'preparation': binding,
              'original_names': [selection['original_name']]}
    try:
        source = verified_prepared(workspace, checksum, binding['material_sha256'])
        binding['status'] = source.manifest['status']
        result.update(source_tree_hash=source.manifest['source_tree_sha256'],
                      entrypoint=source.manifest['entry'] or 'entry.tex')
        body = source.document.get('body_range')
        if not body or body[0] == body[1]:
            return workspace._keep_prior({**result, 'status': 'prepared_partial',
                'reason': 'Prepared material has no usable body; inspect its diagnostics'}, prior)
        if binding['status'] == 'partial' and _keeps_published_projection(prior):
            return workspace._keep_prior({**result, 'status': 'prepared_partial',
                'reason': 'Retained the published source after partial preparation'}, prior)
        version = _stage_projection(workspace, cfg, state, source, captured, manifest_hashes, tool_identity)
        result.update(work_id=version['work_id'], upstream_version=version['upstream_version'],
                      source_version_id=version['id'], source_snapshot_id=version['snapshot_id'],
                      entrypoint=version['entrypoint'], semantic_status='semantic_pending')
        if binding['status'] == 'ready':
            return {**result, 'status': 'processing_completed', 'processing_completed': True}
        return {**result, 'status': 'prepared_partial', 'reason': 'Published available evidence from partial preparation'}
    except (OSError, ValueError, RuntimeError) as exc:
        outcome('partial', detail=str(exc))
        return workspace._keep_prior({**result, 'reason': str(exc).replace(str(workspace.root), '<workspace>')}, prior)


def _keeps_published_projection(prior):
    return prior.get('processing_completed') or prior.get('retained_prior_extraction')


def _stage_projection(workspace, cfg, state, source, captured, manifest_hashes, tool_identity):
    tree_hash = source.manifest['source_tree_sha256']
    metadata = cfg.get('sources', {}).get(tree_hash, {})
    work_id = metadata.get('work_id', 'work:local:' + tree_hash)
    upstream = metadata.get('upstream_version')
    suffix = hash_text(canonical([tree_hash, work_id, upstream]))
    with TemporaryDirectory(prefix='prepared-projection-', dir=workspace.path('.qecgraph')) as directory:
        project = Path(directory) / 'project'
        parsed, binding = project_material(source, project)
        entry, store = parsed['entry'], Path(directory) / 'store'
        ingest(project / entry, 'source-' + suffix, store, project_root=project,
               _tool_identity=tool_identity, _prepared=(parsed, binding))
        version = workspace.registry.stage_source(
            state, work_id, 'source:local:' + suffix, store, title=metadata.get('title'),
            upstream_version=upstream, canonical_url=metadata.get('canonical_url'), replace_projection=True,
            captured=captured, manifest_hashes=manifest_hashes)
    return {**version, 'entrypoint': entry}


def prepared_issues(workspace, state):
    for checksum, material in state.get('materials', {}).items():
        if not (binding := material.get('preparation')):
            continue
        try:
            source = verified_prepared(workspace, checksum, binding['material_sha256'])
            if source.manifest['status'] != binding['status']:
                raise ValueError('Prepared archive status differs from the published binding')
            _check_prepared_version(state, material, binding)
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            yield {'code': 'prepared_material_invalid', 'archive_sha256': checksum, 'severity': 'error',
                   'message': str(exc).replace(str(workspace.root), '<workspace>')}


def _check_prepared_version(state, material, binding):
    if material.get('retained_prior_extraction') or not material.get('source_version_id'):
        return
    version = state['versions'][material['source_version_id']]
    if (version['snapshot_id'] == material['source_snapshot_id']
            and version.get('prepared_material_sha256') != binding['material_sha256']):
        raise ValueError('Published source version differs from its prepared archive binding')


def prepared_ai_source(workspace, graph, snapshot, material):
    from .llm.normalize import NormalizedSource

    entry = material['entrypoint']
    relative = (snapshot / 'sources' / entry).relative_to(workspace.registry.root)
    raw = workspace.path('machine/' + relative.as_posix()).read_bytes()
    bounds = {'byte_start': 0, 'byte_end': len(raw)}
    segment = {'normalized': bounds, 'origin': {'path': entry, **bounds}, 'kind': 'prepared'}
    source = NormalizedSource(material['source_tree_hash'], raw, {}, (segment,))
    sections = sorted(node['data']['prepared_entry_range'][0] for node in graph['nodes'] if node['kind'] == 'section')
    bounds = sorted({0, len(source.text), *sections})
    return source, [{entry: (low, high)} for low, high in zip(bounds, bounds[1:])]
