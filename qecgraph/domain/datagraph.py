"""Immutable, source-version scoped QEC candidates. No automatic research-record promotion."""
from __future__ import annotations

from collections import defaultdict

from ..core.coordinates import SourceLines
from ..core.fs import SHA256_HEX, managed_path, regular_managed_path
from ..core.graph import canonical, hash_text, read_json
from ..core.transactions import immutable_json
from .method_sources import METHODS, bibliography_links, implementation_sources

RULE_VERSION = 'datagraph-v5'


def _path(digest):
    if not SHA256_HEX.fullmatch(digest):
        raise ValueError('Invalid DataGraph digest')
    return f'datagraph/{digest}.json'


def _span(lines, start, end):
    if not 0 <= start < end <= len(lines.text):
        raise ValueError('Invalid DataGraph source range')
    return {'char_start': start, 'char_end': end, 'line_start': lines.line_at(start),
            'line_end': lines.line_at(end - 1)}


def _citation(file, lines, start, end):
    return {**file, **_span(lines, start, end)}


def _mention(row, file, lines):
    start, end = row.pop('start'), row.pop('end')
    a, b = row.pop('evidence_start'), row.pop('evidence_end')
    if not a <= start < end <= b:
        raise ValueError('DataGraph evidence does not contain the mention')
    source = _citation(file, lines, start, end)
    identity = [file['source_version_id'], file['path'], row['kind'], start, end]
    return {**row, 'id': 'candidate:' + hash_text(canonical(identity)), 'status': 'proposed',
            'origin': 'source_rules', 'source': source, 'literal': lines.text[start:end],
            'evidence': _citation(file, lines, a, b), 'quote': lines.text[a:b]}


def _link_codes(rows, lines):
    # Identical parameters in distinct places must never merge two code instances.
    targets = {(r['source']['char_start'], r['source']['char_end']): r
               for r in rows if r['kind'] == 'code'}
    for row in list(rows):
        spans = row.pop('code_spans', [])
        row['edges'] = []
        if not spans:
            continue
        for i, (name, span) in enumerate(zip(row['codes'], spans, strict=True)):
            source = {**row['source'], **_span(lines, *span)}
            target = targets.get(tuple(span))
            if target is None:
                code = {'kind': 'code', 'name': name, 'start': span[0], 'end': span[1], 'codes': [],
                        'evidence_start': span[0], 'evidence_end': span[1], 'code_kind': 'method_subject',
                        'n': None, 'k': None, 'd': None, 'edges': []}
                target = targets[tuple(span)] = _mention(code, source, lines)
                rows.append(target)
            row['codes'][i] = target['name']
            row['edges'].append({'relation': row.get('relation') or 'reported_for',
                                 'status': 'candidate', 'target': target['id'], 'label': target['name'], 'source': source})


def _link_experiments(rows):
    """Only a parsed experiment qualifier can create a decoder-to-performance edge."""
    from .algorithm_extract import normalize_algorithm_name
    by_name = defaultdict(list)
    for row in rows:
        if row['kind'] == 'decoder':
            by_name[row['name']].append(row)
    for point in rows:
        decoder = point.get('conditions', {}).get('decoder')
        if not decoder:
            continue
        span = point['evidence']
        matches = [r for r in by_name[normalize_algorithm_name(decoder, 'decoder')]
                   if span['char_start'] <= r['source']['char_start'] < span['char_end']]
        if len(matches) != 1:
            continue
        method, = matches
        point['edges'].append({'relation': 'uses_decoder', 'target': method['id'],
                               'status': 'candidate', 'source': method['source']})
        method.setdefault('observations', []).append({k: point[k] for k in
            ('id', 'metric', 'value', 'value_unit', 'value_relation', 'conditions', 'codes', 'source')})
        if not method['codes'] and point['codes']:
            method.update(codes=point['codes'], relation='used_with', applicability='stated')
            method['edges'].extend({**e, 'relation': 'used_with'} for e in point['edges']
                                   if e['relation'] == 'reported_for')


def _file_rows(snapshot, version, meta, bibliography):
    from .algorithm_extract import extract_algorithms
    from .auto_data import extract_data

    path = meta['path']
    text = regular_managed_path(snapshot, 'sources/' + path).read_bytes().decode('utf-8')
    if hash_text(text) != meta['sha256']:
        raise ValueError('DataGraph source hash mismatch')
    file = {'path': path, 'file_sha256': meta['sha256'], 'source_version_id': version['id'],
            'snapshot_id': version['snapshot_id']}
    methods = extract_algorithms(text)
    bound, unresolved = implementation_sources(text, methods, bibliography)
    lines = SourceLines(text)
    for item in [*unresolved, *(item for group in bound.values() for item in group)]:
        item['source'] = _citation(file, lines, item.pop('char_start'), item.pop('char_end'))
    rows = [_mention(m, file, lines) for m in methods + extract_data(text, include_entities=True)]
    _link_codes(rows, lines)
    _link_experiments(rows)
    return rows, bound, unresolved


def method_id(row):
    source = row['source']
    return 'method:' + hash_text(canonical([RULE_VERSION, source['source_version_id'], source['snapshot_id'],
                                            row['kind'], row['name']]))


def _reproductions(version, rows, methods, snapshot):
    """Bind the local demonstrations to their exact source versions, never to a parameter tuple."""
    from importlib.resources import files
    from ..core.graph import strict_json_loads
    resources = files('qecgraph.reproductions')
    for name in ('repetition3', 'steane_distance', 'steane_lookup', 'tailored_surface_single_z'):
        spec = strict_json_loads(resources.joinpath(name + '.binding.json').read_text(encoding='utf-8'))
        if (spec['source_version_id'], spec['snapshot_id']) != (version['id'], version['snapshot_id']):
            continue
        evidence = spec['evidence'][1]
        text = regular_managed_path(snapshot, 'sources/' + evidence['path']).read_bytes().decode('utf-8')
        if hash_text(text) != evidence['file_sha256']:
            raise ValueError('Reproduction source differs from registered file')
        source = {**evidence, 'source_version_id': version['id'], 'snapshot_id': version['snapshot_id']}
        row = {'kind': spec['kind'], 'name': spec['name'], 'origin': 'independent_reproduction',
               'status': 'proposed', 'source': source, 'evidence': source,
               'quote': text[source['char_start']:source['char_end']], 'codes': [spec['scope']['code']],
               'relation': 'used_with', 'edges': [], 'scope': spec['scope']}
        key = method_id(row)
        if key in methods and methods[key]['status'].startswith('author_'):
            continue
        rows.append({**row, 'method_id': key, 'id': 'reproduction:' + key.split(':')[1]})
        methods[key] = {'status': 'independent_reproduction', **spec['implementation'],
                        'scope': spec['scope'], 'limitations': spec['limitations'], 'sources': spec['evidence']}


def _build(graph, snapshot, version):
    rows, unresolved = [], []
    bound = defaultdict(list)
    bibliography = bibliography_links(graph, version)
    for node in graph['nodes']:
        if node['kind'] != 'source_file' or node['origin'] != 'parser':
            continue
        path = node['data']['path']
        if path.lower().endswith(('.bib', '.bbl')) or (graph.get('prepared') and path != graph['entry']):
            continue
        found, sources, unbound = _file_rows(snapshot, version, node['data'], bibliography)
        rows.extend(found)
        for key, items in sources.items():
            bound[key].extend(items)
        unresolved.extend(unbound)
    methods = {}
    for row in rows:
        if row['kind'] not in METHODS:
            continue
        key = method_id(row)
        row['method_id'] = key
        items = bound[row['kind'], row['name']]
        # A listing is usable offline. Keep every alternative, including repositories.
        items.sort(key=lambda item: item['status'])
        methods[key] = {'status': items[0]['status'] if items else
                        'needs_attribution' if unresolved else 'not_found', 'sources': items}
    _reproductions(version, rows, methods, snapshot)
    rows.sort(key=lambda r: (r['source']['path'], r['source']['char_start'], r['kind'], r['name']))
    return {'processor': RULE_VERSION, 'source_version_id': version['id'], 'snapshot_id': version['snapshot_id'],
            'rows': rows, 'methods': methods, 'unattributed_implementations': unresolved}


def stage_graph(root, graph, snapshot, version):
    data = _build(graph, snapshot, version)
    digest = hash_text(canonical(data))
    immutable_json(managed_path(root, _path(digest)), data, compact=True)
    return {'processor': RULE_VERSION, 'sha256': digest}


def read_graph(root, version, binding):
    digest = binding['sha256']
    data = read_json(regular_managed_path(root, _path(digest)))
    if (hash_text(canonical(data)) != digest or data['processor'] != binding['processor']
            or data['source_version_id'] != version['id'] or data['snapshot_id'] != version['snapshot_id']):
        raise ValueError('DataGraph source or content binding mismatch')
    return data


def graphs(root, state):
    for identifier, active in sorted(state.get('generated_research', {}).items()):
        if binding := active.get('datagraph'):
            yield read_graph(root, state['versions'][identifier], binding)


def verify_graphs(root, state):
    for graph in graphs(root, state):
        proposals = graph['methods'].keys() & state.get('implementations', {}).keys()
        for key in proposals:
            from ..llm.implementation import read_proposal
            read_proposal(root, state, graph, key)
