"""Project verified preparation evidence into the shared source snapshot format."""
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

from .core.coordinates import SourceLines
from .core.graph import canonical, hash_text
from .core.relations import STATEMENTS
from .preparation.artifacts import digest as hash_text_bytes, json_bytes
from .prepared_extraction import ENTRY, extract_source

PROJECTION_VERSION = 'prepared-snapshot-v2'
PREPARED_AUTHORITY = 'prepared_entry'


def _span(path, bounds, lines):
    start, end = bounds
    return {'path': path, 'char_start': start, 'char_end': end,
            'line_start': lines.line_at(start), 'line_end': lines.line_at(max(start, end - 1))}


def _block(unit, entry, lines, order):
    kind, name = unit['kind'], unit['name']
    if kind in {'code_parameters_mention', 'environment'} or (kind == 'formula' and name in {'$', '\\('}):
        return None
    if kind == 'statement':
        name = name.removesuffix('*')
        kind = name if name in STATEMENTS | {'assumption', 'axiom', 'notation', 'remark'} else 'statement_other'
    kind = {'formula': 'equation', 'author': 'author_block', 'date': 'date_block'}.get(kind, kind)
    data = unit['data']
    source = _span(entry, unit['entry_range'], lines)
    arguments = [arg for arg in data.get('arguments', ()) if isinstance(arg, str) and arg.startswith('{')]
    title = data.get('title_tex') or (arguments[-1] if arguments and kind in {'title', 'author_block'} else '')
    return {'key': unit['id'], 'kind': kind, 'source': source, 'latex': unit['latex'],
            'title_tex': title.removeprefix('{').removesuffix('}'), 'order': order, 'environment': name,
            'labels': [], 'references': [],
            'prepared_data': {'prepared_entry_range': unit['entry_range'],
                **{k: data[k] for k in ('rows', 'level') if k in data}}}


def _parent(node, syntax, blocks):
    parent = syntax.get(node, {}).get('parent')
    while parent is not None and parent not in blocks:
        parent = syntax[parent]['parent']
    return parent


def _scope_at(position, section_starts, section_ids):
    index = bisect_right(section_starts, position) - 1
    return section_ids[index] if index >= 0 else None


def _place_blocks(extraction, syntax, entry, lines):
    units = extraction['source']['units']
    outline = {row['node']: row for row in extraction['source']['outline']}
    sections = [(u['entry_range'][0], u['id']) for u in units if u['id'] in outline]
    starts, section_ids = ([p[0] for p in sections], [p[1] for p in sections])
    blocks = {u['id']: b for i, u in enumerate(units) if (b := _block(u, entry, lines, i)) is not None}
    for unit in units:
        if (block := blocks.get(unit['id'])) is None:
            continue
        key = unit['id']
        scope = _scope_at(unit['entry_range'][0], starts, section_ids)
        block['parent_key'] = outline[key]['parent'] if key in outline else _parent(key, syntax, blocks) or scope
    return blocks, starts, section_ids


def _owner(node, syntax, blocks, starts, section_ids):
    return _parent(node, syntax, blocks) or _scope_at(syntax[node]['range'][0], starts, section_ids)


def _add_bibliography(bibliography, path, blocks):
    """Give verified bibliography records a prepared reading coordinate."""
    rows = {canonical(row): row for row in bibliography['entries']}
    text = ''.join(row['raw_tex'] + '\n' for row in rows.values())
    lines = SourceLines(text)
    offset = 0
    targets = {}
    for identity, row in rows.items():
        raw_tex = row['raw_tex']
        end = offset + len(raw_tex)
        key = 'bibliography:' + hash_text(identity)
        targets[identity] = key
        blocks[key] = {'key': key, 'kind': 'bib_entry', 'source': _span(path, (offset, end), lines),
                       'order': len(blocks), 'latex': raw_tex, 'source_role': 'bibliography',
                       'title_tex': row['key'], 'bibliography_key': row['key']}
        offset = end + 1
    bindings = {(row['section'], row['key']): (row['status'], [targets[canonical(entry)]
                 for entry in row['entries'] if canonical(entry) in targets]) for row in bibliography['bindings']}
    return text, bindings


def _attach_references(extraction, syntax, blocks, starts, section_ids, citations, entry, lines):
    data = extraction['source']
    for label in data['labels']:
        owner = _owner(label['node'], syntax, blocks, starts, section_ids)
        if owner in blocks:
            blocks[owner]['labels'].extend(label['keys'])
    events = defaultdict(list)
    for ref in data['cross_references']:
        for binding in ref['targets']:
            events[ref['node']].append(('ref', binding['key'], binding['status'], binding['nodes']))
    for row in data['citations']:
        keys = [row['key']] if 'key' in row else row.get('keys', [])
        for key in keys:
            status, targets = citations.get((row['section'], key), ('missing', []))
            events[row['node']].append(('cite', key, status, targets))
    for node, refs in events.items():
        if node not in syntax:
            continue
        owner = _owner(node, syntax, blocks, starts, section_ids)
        if owner in blocks:
            blocks[owner]['references'].extend({'kind': kind, 'targets': [label],
                'prepared': {'status': status, 'keys': [key for key in keys if key in blocks]},
                'source': _span(entry, syntax[node]['range'], lines)}
                for kind, label, status, keys in refs)


def _prepared_assets(source, extraction, project, syntax, blocks, starts, section_ids, entry, lines):
    files = source.material['files']
    resources = []
    for asset in extraction['source']['assets']:
        path = asset['path']
        area = 'build/files/' if asset['source'] == 'compiled' else 'sources/'
        raw = files.get(area + path)
        if raw is None:
            continue
        if hash_text_bytes(raw) != asset['sha256']:
            raise ValueError('Prepared asset differs from its recorded hash')
        target = '_qecgraph_prepared/assets/' + path
        project[target] = raw
        for node in asset['call_nodes']:
            if node in syntax:
                resources.append({'path': target, 'kind': 'prepared_asset', 'literal': path,
                                  'block_key': _owner(node, syntax, blocks, starts, section_ids),
                                  'source': _span(entry, syntax[node]['range'], lines)})
    return resources


def _audit_artifacts(source, extraction, project, resources, entry):
    paths = {'extraction': '_qecgraph_prepared/extraction.json'}
    artifacts = {paths['extraction']: json_bytes(extraction, indent=None)}
    for name in ('source-map.json', 'source-projection.json'):
        if raw := source.material['files'].get(name):
            path = '_qecgraph_prepared/' + name
            artifacts[path] = raw
    project.update(artifacts)
    for path in artifacts:
        resources.append({'path': path, 'kind': 'prepared_audit', 'literal': path,
                          'source': _span(entry, (0, 0), SourceLines(''))})
    return {'extraction_path': paths['extraction'],
            'audit_artifacts': {path: hash_text_bytes(raw) for path, raw in artifacts.items()}}


def project_material(source, root):
    """Build downstream documents and coordinates from verified prepared content."""
    extraction = extract_source(source)
    entry, bibliography_path = ENTRY, 'bibliography.tex'
    syntax = {row['id']: row for row in source.document['nodes']}
    lines = SourceLines(source.text)
    blocks, starts, section_ids = _place_blocks(extraction, syntax, entry, lines)
    bibliography, citations = _add_bibliography(extraction['source']['bibliography'], bibliography_path, blocks)
    _attach_references(extraction, syntax, blocks, starts, section_ids, citations, entry, lines)
    texts = {entry: source.text}
    if bibliography:
        texts[bibliography_path] = bibliography
    project = {path: text.encode('utf-8') for path, text in texts.items()}
    hashes = {path: hash_text_bytes(raw) for path, raw in project.items()}
    files = [{'path': path, 'text': text, 'encoding': 'utf-8', 'sha256': hashes[path]} for path, text in texts.items()]
    resources = _prepared_assets(source, extraction, project, syntax, blocks, starts, section_ids, entry, lines)
    audit = _audit_artifacts(source, extraction, project, resources, entry)
    for path, raw in project.items():
        target = Path(root) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    binding = {**extraction['input'], **audit, 'projection_version': PROJECTION_VERSION,
               'authority': PREPARED_AUTHORITY, 'published_sources': hashes}
    diagnostics = [{'severity': 'warning', 'source': None, **row} for row in extraction['source']['diagnostics']]
    return {'entry': entry, 'files': files, 'blocks': list(blocks.values()), 'resources': resources,
            'diagnostics': diagnostics, 'prepared': binding}, binding
