"""Candidate and record discovery. This view never implements exact scientific predicates."""
from __future__ import annotations

from collections import Counter, defaultdict

from ..core.errors import ToolError
from ..core.graph import canonical, hash_text
from .algorithm_extract import normalize_algorithm_name
from .datagraph import RULE_VERSION, graphs
from .entities import code_name, entities, hardware_metric, noise_name, reported_parameters
from .method_sources import METHODS
from .research import key, ref

DATA_KINDS = ('code', 'noise_model', 'hardware')
ALGEBRA_KINDS = ('distance', 'decoder', 'circuit_optimization')
KINDS = DATA_KINDS + ALGEBRA_KINDS + ('performance',)
VIEWS = ('list', 'stats', 'compare', 'evidence', 'implementation')
IMPLEMENTATIONS = ('author_listing', 'author_reference', 'needs_attribution', 'not_found',
                   'independent_reproduction', 'agent_proposed', 'insufficient_evidence')


def _implementation(session, graph, key, full):
    evidence = graph['methods'][key]
    status = evidence['status']
    if status == 'needs_attribution':
        return {'status': status, 'unassigned_sources': graph['unattributed_implementations']}
    if status == 'not_found' and key in session.state.get('implementations', {}):
        from ..llm.implementation import read_proposal
        result = read_proposal(session.machine, session.state, graph, key)
        if full:
            return result
        return {'status': result['status'], 'model': result['provenance']['model']}
    if not full or status != 'author_listing':
        return evidence
    items = []
    for item in evidence['sources']:
        source = item['source']
        node = session.knowledge.files[source['source_version_id'], source['path']]
        text = session.knowledge.file_text(node)
        if hash_text(text) != source['file_sha256']:
            raise ValueError('Implementation source hash mismatch')
        items.append({**item, 'text': text[source['char_start']:source['char_end']]})
    return {'status': status, 'sources': items}


def _from_graph(session, graph, kinds, full):
    implementations = {}
    for row in graph['rows']:
        if row['kind'] not in kinds:
            continue
        key = row.get('method_id')
        if key:
            if key not in implementations:
                implementations[key] = _implementation(session, graph, key, full)
            row = {**row, 'implementation': implementations[key]}
        yield row


def _observations(session):
    """Join only explicit record revisions, never a decoder or code name."""
    points, decoders = {}, defaultdict(list)
    for record in session.visible.values():
        if record['kind'] != 'performance_data_point':
            continue
        data = record['data']
        experiment = session.visible.get(key(data['experiment_ref'])) if data.get('experiment_ref') else None
        bindings = experiment['data'] if experiment else {}
        codes = [bindings['code_ref']['id']] if bindings.get('code_ref') else []
        conditions = {k: bindings.get(k) for k in ('code_ref', 'check_matrix_ref', 'decoder_ref',
                       'circuit_ref', 'noise_model_ref', 'source_ref')}
        conditions.update({k: data.get(k) for k in ('experiment_ref', 'noise_model_instance_ref', 'metric_ref')})
        point = {'record': ref(record), 'value': data['value'], 'codes': codes, 'conditions': conditions,
                 'metric': (data.get('metric_ref') or {}).get('id'), 'id': record['id']}
        points[key(ref(record))] = point
        if bindings.get('decoder_ref'):
            decoders[key(bindings['decoder_ref'])].append(point)
    return points, decoders


def _distance_row(session, row, data):
    binding = data.get('subject_ref')
    target = session.visible.get(key(binding)) if binding else None
    if target and target['kind'] == 'check_matrix':
        binding = target['data'].get('code_ref')
    elif not target or target['kind'] != 'quantum_code':
        binding = None
    return {**row, 'kind': 'distance', 'name': data['method'], 'relation': 'used_with',
            'codes': [binding['id']] if binding else [], 'code_ref': binding,
            'bounds': {k: data.get(k) for k in ('relation', 'lower_bound', 'upper_bound', 'sector',
                                               'metric_ref', 'subject_ref', 'conditions')}}


def _record_rows(session, graph):
    """Explicit and AI records retain their exact revision; label grouping does not merge IDs."""
    points, decoders = _observations(session) if graph != 'data' else ({}, {})
    for record in session.visible.values():
        data = record['data']
        kind = record['kind']
        if kind == 'ai_extraction' and data['extraction_kind'] != 'data':
            continue
        sources = {e['source_ref']['id'] for e in record['field_evidence'].values() if e.get('source_ref')}
        row = {'id': record['id'], 'record': ref(record), 'origin': 'research_record',
               'status': data.get('review_status', 'unknown'), 'source_versions': sorted(sources),
               'name': str(data.get('name') or record['id']), 'codes': [], 'data': data}
        if kind == 'ai_extraction' and data['extraction_kind'] == 'data':
            item = data['extracted']
            info = {**row, 'origin': 'ai_extracted', 'status': 'proposed', 'source_versions': [data['source_ref']['id']],
                    'codes': [item['code']] if item.get('code') else []}
            observation = {'metric': item['metric'], 'value': item['value'], 'value_unit': item.get('unit'),
                           'conditions': {k: item.get(k) for k in ('noise_model', 'decoder', 'conditions')}}
            if graph == 'data':
                for field, subject in (('code', code_name), ('noise_model', noise_name)):
                    if not item.get(field) or not subject(item[field]):
                        continue
                    # Keep the link to the original observation without presenting
                    # an unrelated performance metric as an entity attribute.
                    selected = {field: item[field], 'source_refs': item['source_refs']}
                    parameters = reported_parameters(item) if field == 'code' else {}
                    if parameters:
                        selected.update(metric=item['metric'], value=item['value'])
                    yield {**info, 'kind': field, 'name': item[field], 'literal': item[field],
                           **parameters, 'data': {**data, 'extracted': selected}}
                if hardware_metric(item):
                    conditions = {k: item[k] for k in ('decoder', 'noise_model') if item.get(k)}
                    yield {**info, **observation, 'kind': 'hardware', 'name': item['metric'],
                           'conditions': {**conditions, **item.get('conditions', {})}}
                continue
            if graph == 'algebra' and item.get('decoder') and item['decoder'].strip().casefold() not in (
                    'none', 'unknown', 'n/a', 'no decoder', 'no error correction'):
                yield {**info, 'kind': 'decoder', 'name': normalize_algorithm_name(item['decoder'], 'decoder'),
                       'relation': 'used_with', 'observations': [{**observation, 'record': ref(record),
                                                                'id': record['id'], 'codes': info['codes']}]}
            if graph == 'legacy':
                yield {**info, **observation, 'kind': 'performance', 'name': item['metric']}
        elif kind == 'decoder' and graph == 'algebra':
            findings = decoders[key(ref(record))]
            yield {**row, 'kind': 'decoder', 'observations': findings,
                   'codes': sorted({c for point in findings for c in point['codes']}),
                   'relation': 'used_with' if findings else None}
        elif kind == 'quantum_code':
            yield {**row, 'kind': 'code', 'n': data['n'], 'k': data['k']}
        elif kind in ('noise_model', 'hardware_model'):
            yield {**row, 'kind': 'noise_model' if kind == 'noise_model' else 'hardware'}
        elif kind in ('code_parameters_mention', 'noise_model_instance', 'experiment') and graph == 'data':
            # A reference can link a paper to a registered object without making
            # a new object from the parameter tuple or experimental coordinates.
            fields = {'code_parameters_mention': ('code_ref',), 'noise_model_instance': ('model_ref',),
                      'experiment': ('code_ref', 'noise_model_ref', 'hardware_ref')}
            for field in fields[kind]:
                if not data.get(field):
                    continue
                target = session.visible.get(key(data[field]))
                if not target:
                    continue
                subject = {'quantum_code': 'code', 'noise_model': 'noise_model',
                           'hardware_model': 'hardware'}.get(target['kind'])
                if subject:
                    yield {**row, 'kind': subject, 'entity_ref': ref(target),
                           'name': str(target['data'].get('name') or target['id'])}
        elif kind == 'algorithm':
            category = data.get('algorithm_kind') or data.get('kind')
            if category in ALGEBRA_KINDS:
                yield {**row, 'kind': category}
        elif kind == 'distance_estimate' and isinstance(data.get('method'), str) and data['method'].strip():
            yield _distance_row(session, row, data)
        elif kind == 'performance_data_point' and graph == 'legacy':
            yield {**row, 'kind': 'performance', **points[key(ref(record))]}


def _versions(row):
    return row.get('source_versions', []) if 'source' not in row else [row['source']['source_version_id']]


def _contains(row, query):
    values = [row['name'], _normalized(row['name'], row['kind']), row.get('literal', ''), row['id'], *row['codes']]
    for mention in row.get('mentions', ()):
        values.extend((mention['name'], mention.get('literal', ''), mention['id']))
    if row['kind'] == 'hardware':
        values.extend([row.get('value', ''), row.get('value_unit', ''), row.get('conditions', '')])
    if row.get('method_id'):
        values.append(row['method_id'])
    terms = {query.casefold(), _normalized(query, row['kind']).casefold()}
    return any(term in str(value).casefold() for value in values for term in terms)


def _normalized(name, kind):
    if kind == 'code':
        return code_name(name) or name
    if kind == 'noise_model':
        return noise_name(name) or name
    return normalize_algorithm_name(name, kind)


def _names(names, kind):
    return {_normalized(s, kind).casefold() for s in names}


def _code_label(label):
    label = (code_name(label) or label).casefold()
    return label[:-1] if label.endswith(' codes') else label


def _matches(row, args):
    if args.get('kind') and args['kind'] != row['kind']:
        return False
    if args.get('source_version_id') and args['source_version_id'] not in _versions(row):
        return False
    if (args.get('identifier') and args['identifier'] not in (row['id'], row.get('method_id'))
            and not any(m['id'] == args['identifier'] for m in row.get('mentions', []))):
        return False
    if args.get('implementation') and args['implementation'] != row.get('implementation', {}).get('status'):
        return False
    if args.get('names') and _normalized(row['name'], row['kind']).casefold() not in _names(args['names'], row['kind']):
        return False
    labels = [row['name']] if row['kind'] == 'code' else row['codes']
    if args.get('code') and _code_label(args['code']) not in {_code_label(s) for s in labels}:
        return False
    if args.get('relation') and args['relation'] != row.get('relation'):
        return False
    if any(row.get(k) != args[k] for k in ('n', 'k', 'd') if k in args):
        return False
    return not args.get('query') or _contains(row, args['query'].strip())


def _summary(rows):
    versions = {v for r in rows for v in _versions(r)}
    return {'occurrences': len(rows), 'source_versions': len(versions),
            'distinct_labels': len({(r['kind'], r['name']) for r in rows}),
            'by_kind': dict(sorted(Counter(r['kind'] for r in rows).items())),
            'by_origin': dict(sorted(Counter(r['origin'] for r in rows).items()))}


def _compare(items):
    observations = []
    for row in items:
        observations.extend(row.get('observations', []))
        if row['kind'] in ('performance', 'hardware') and 'value' in row:
            observations.append({k: row[k] for k in ('id', 'metric', 'value', 'value_unit', 'value_relation',
                                'conditions', 'codes', 'source', 'record') if k in row})
    conditions = {canonical(r['conditions']): r['conditions'] for r in observations if r.get('conditions')}
    claims = [{'record': r['record'], **r['bounds']} for r in items if 'bounds' in r]
    return {'versions': sorted({v for r in items for v in _versions(r)}),
            'distance_claims': claims[:5], 'omitted_distance_claims': max(0, len(claims) - 5),
            'conditions': [conditions[k] for k in sorted(conditions)[:5]],
            'omitted_conditions': max(0, len(conditions) - 5),
            'observations': observations[:5], 'omitted_observations': max(0, len(observations) - 5),
            'examples': [r['id'] for r in items[:3]], 'omitted_examples': max(0, len(items) - 3)}


def group_evidence(rows, compare):
    """Keep DataGraph entity boundaries, group method observations by label."""
    groups = defaultdict(list)
    for row in rows:
        if 'mentions' in row:
            items = row['mentions']
            result = {'kind': row['kind'], 'name': row['name'], **_summary(items),
                      'entity_id': row['id'], 'example_id': row['id'], 'distinct_labels': 1}
            if compare:
                result.update(_compare(items))
            yield result
            continue
        groups[row['kind'], row['name']].append(row)
    for (kind, name), items in sorted(groups.items()):
        result = {'kind': kind, 'name': name, **_summary(items), 'example_id': items[0]['id']}
        if kind in METHODS:
            result['applicable_to'] = sorted({c for r in items if r.get('relation') == 'applies_to' for c in r['codes']})
            result['used_with'] = sorted({c for r in items if r.get('relation') == 'used_with' for c in r['codes']})
            methods = {r['method_id']: r['implementation']['status'] for r in items if 'method_id' in r}
            result['implementations_by_paper_version'] = dict(sorted(Counter(methods.values()).items()))
            result['example_method_id'] = next(iter(methods), None)
            result['unknown_applicability'] = sum(not r['codes'] for r in items)
        if compare:
            result.update(_compare(items))
        yield result


def _results(rows, view, args):
    if view in ('stats', 'compare'):
        return list(group_evidence(rows, view == 'compare'))
    if view == 'implementation':
        return list({r['method_id']: {'method_id': r['method_id'], 'kind': r['kind'], 'name': r['name'],
                                       'source': r['source'], 'implementation': r['implementation']}
                     for r in rows if r.get('method_id')}.values())
    if view == 'evidence':
        start = args.get('mention_offset', 0)
        end = start + args.get('mention_limit', 5)
        return [{**row, 'mentions': row['mentions'][start:end],
                 'mention_continuation': end if end < len(row['mentions']) else None}
                if 'mentions' in row else row for row in rows]
    return [{k: v for k, v in row.items() if k not in ('quote', 'evidence', 'edges', 'data', 'implementation', 'mentions')}
            | ({'implementation': row['implementation']['status']} if 'implementation' in row else {})
            for row in rows]


def query(session, args):
    version = args.get('source_version_id')
    if version:
        session.knowledge.version(version)
    view = args.get('view', 'list')
    selected = args.get('graph')
    if not selected:
        if args.get('kind') == 'performance':
            selected = 'legacy'
        elif (args.get('kind') in ALGEBRA_KINDS or view == 'implementation'
              or args.get('implementation') or args.get('relation')
              or args.get('identifier', '').startswith(('method:', 'reproduction:'))):
            selected = 'algebra'
        else:
            selected = 'data'
    kinds = {'data': DATA_KINDS, 'algebra': ALGEBRA_KINDS, 'legacy': ('performance',)}[selected]
    if args.get('kind') and args['kind'] not in kinds:
        raise ToolError('INVALID_ARGUMENT', 'Kind is not available in this graph')
    if selected != 'algebra' and (view == 'implementation' or args.get('implementation') or args.get('relation')):
        raise ToolError('INVALID_ARGUMENT', 'Method filters require AlgebraGraph')
    if any(k in args for k in ('mention_limit', 'mention_offset')) and (selected != 'data' or view != 'evidence'):
        raise ToolError('INVALID_ARGUMENT', 'Mention pagination requires DataGraph evidence')
    indexed = set()
    outdated = set()
    rows = []
    for graph in graphs(session.machine, session.state):
        indexed.add(graph['source_version_id'])
        if graph['processor'] != RULE_VERSION:
            outdated.add(graph['source_version_id'])
        if version and version != graph['source_version_id']:
            continue
        rows.extend(_from_graph(session, graph, kinds, view == 'implementation'))
    rows.extend(r for r in _record_rows(session, selected)
                if r['kind'] in kinds and (selected == 'data' or not version or version in _versions(r)))
    if selected == 'data':
        rows = list(entities(rows, version))
    rows = [r for r in rows if _matches(r, args)]
    available = {version} if version else set(session.state['versions'])
    if view == 'compare' and args.get('names'):
        known = {(_normalized(r['name'], r['kind']).casefold(), r['kind']) for r in rows}
        missing = [n for n in args['names'] if not any(
            (_normalized(n, kind).casefold(), kind) in known for kind in kinds)]
        if missing:
            raise ToolError('NOT_FOUND', 'No matching evidence for one or more names', {'missing': missing})
    results = _results(rows, view, args)
    page = session._paginate(results, args, min(20, session.graph.max_results))
    summary = _summary(rows)
    if selected == 'data':
        summary.update(entities=len(rows), occurrences=sum(r['occurrences'] for r in rows))
    return {**page, 'view': view, 'graph': selected, 'summary': summary,
            'unindexed_versions': len(available - indexed),
            'outdated_versions': len(available & outdated),
            'semantics': ('DataGraph groups identified instances and noise templates with source-bound evidence. '
                          'Hardware measurements stay distinct. Parameter tuples alone do not identify a code.'
                          if selected == 'data' else
                          'Source mentions and records grouped by label. Unknown applicability is not exclusion. '
                          'No verified bound, equivalence, interpolation or performance ranking is inferred.')}
