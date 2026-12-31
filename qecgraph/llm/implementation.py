"""Explicit, bounded QEC implementation proposals. No generated or author code is executed."""
from __future__ import annotations

import ast
from collections import defaultdict

from ..core.fs import SHA256_HEX, managed_path, regular_managed_path
from ..core.graph import canonical, hash_text, read_json
from ..core.transactions import immutable_json, writer_lock
from ..domain.datagraph import graphs
from .client import ResponseSchemaError
from .providers.base import Message
from .skills import load_skill


def _path(digest):
    if not SHA256_HEX.fullmatch(digest):
        raise ValueError('Invalid implementation digest')
    return f'implementations/{digest}.json'


def read_proposal(root, state, graph, key):
    digest = state['implementations'][key]
    data = read_json(regular_managed_path(root, _path(digest)))
    if (hash_text(canonical(data)) != digest or data['method_id'] != key
            or data['source_version_id'] != graph['source_version_id']
            or data['snapshot_id'] != graph['snapshot_id'] or data['processor'] != graph['processor']
            or graph['methods'][key]['status'] != 'not_found'):
        raise ValueError('Invalid implementation binding')
    return data


def _syntax(code):
    try:
        tree = ast.parse(code)
        compile(tree, '<proposed>', 'exec')
    except (SyntaxError, RecursionError, ValueError) as exc:
        raise ResponseSchemaError('Invalid proposed Python syntax') from exc
    # A quality screen only. Syntax checks cannot establish safe execution.
    blocked = {'eval', 'exec', '__import__', 'open', 'compile', 'input', 'breakpoint', 'globals', 'locals'}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)) or (isinstance(node, ast.Name) and node.id in blocked):
            raise ResponseSchemaError('Proposal requires imports, dynamic execution or external I/O')
    return tree


def _validate(data, evidence):
    if not data['items']:
        if not any(reason.strip() for reason in data['unresolved']):
            raise ResponseSchemaError('Abstention must explain the missing evidence')
        return
    item, = data['items']
    index = item['evidence_index']
    if (index >= len(evidence) or not item['quote'].strip()
            or item['quote'] not in evidence[index]['text'] or not item['limitations'].strip()):
        raise ResponseSchemaError('Expected an exact method quotation and scope limitations')
    if evidence[index]['text'].count(item['quote']) != 1:
        raise ResponseSchemaError('Implementation citation is ambiguous within its evidence window')
    tree = _syntax(item['code'])
    if not any(isinstance(n, ast.FunctionDef) and n.name == 'solve' for n in tree.body):
        raise ResponseSchemaError('A solve function is required')
    tests = _syntax(item['tests'])
    if not any(isinstance(n, ast.Assert) and any(isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
               and c.func.id == 'solve' for c in ast.walk(n.test)) for n in ast.walk(tests)):
        raise ResponseSchemaError('Expected an assertion exercising solve')


def _evidence(registry, version, rows, budget):
    files = {}
    result = []
    for row in rows:
        source = row['evidence']
        path = source['path']
        if path not in files:
            file = regular_managed_path(registry.root, version['snapshot_path'] + '/sources/' + path)
            files[path] = file.read_bytes().decode('utf-8')
            if hash_text(files[path]) != source['file_sha256']:
                raise ValueError('Implementation input hash mismatch')
        text = files[path]
        a, b = source['char_start'], source['char_end']
        if text[a:b] != row['quote']:
            raise ValueError('Implementation input citation mismatch')
        if any(e['path'] == path and e['start'] <= a and b <= e['end'] for e in result):
            continue
        radius = max(0, min(1800, (budget - (b - a) - 256) // 2))
        start, end = max(0, a - radius), min(len(text), b + radius)
        item = {'path': path, 'sha256': source['file_sha256'], 'start': start, 'end': end,
                'text': text[start:end], 'mention': row['literal']}
        cost = len(canonical(item)) + 2
        if cost > budget:
            break
        result.append(item)
        budget -= cost
    return result


def _generate(registry, state, graph, key, rows, client):
    skill = load_skill('implement_qec')
    version = state['versions'][graph['source_version_id']]
    request = {'method': rows[0]['name'], 'kind': rows[0]['kind']}
    budget = client.config.max_input_chars - len(skill.system_prompt) - len(canonical(request)) - 64
    evidence = _evidence(registry, version, rows, budget)
    if not evidence:
        raise ValueError('No complete method evidence fits the AI input budget')
    messages = [Message('system', skill.system_prompt),
                Message('user', canonical({**request, 'untrusted_evidence': evidence}))]
    response = client.complete_json(messages, skill.schema, validate=lambda data: _validate(data, evidence))
    result = {'format': 'qecgraph.implementation/1', 'method_id': key, 'processor': graph['processor'],
              'source_version_id': version['id'], 'snapshot_id': version['snapshot_id'],
              'review_status': 'proposed', 'execution': 'not_run',
              'status': 'agent_proposed' if response.data['items'] else 'insufficient_evidence',
              'unresolved': response.data['unresolved'], 'evidence_windows': len(evidence),
              'provenance': {'skill': skill.name, 'skill_version': skill.version,
                             'provider': client.config.provider, 'model': response.model,
                             'prompt_sha256': response.prompt_sha256, 'request_id': response.request_id,
                             'usage': response.usage}}
    if response.data['items']:
        item, = response.data['items']
        window = evidence[item['evidence_index']]
        quote = item['quote']
        start = window['start'] + window['text'].index(quote)
        result.update(item, source={'path': window['path'], 'file_sha256': window['sha256'],
                                    'char_start': start, 'char_end': start + len(quote)})
    return result


def _jobs(root, state, method_id):
    for graph in graphs(root, state):
        by_method = defaultdict(list)
        for row in graph['rows']:
            if 'method_id' in row:
                by_method[row['method_id']].append(row)
        for key, rows in by_method.items():
            if method_id and key != method_id:
                continue
            status = graph['methods'][key]['status']
            if status == 'not_found' and key in state.get('implementations', {}):
                status = read_proposal(root, state, graph, key)['status']
            yield graph, key, rows, status


def _publish(workspace, previous, config, pending):
    registry = workspace.registry
    with writer_lock(registry.root):
        state, current = registry.read()
        if previous != current or workspace.config() != config:
            raise ValueError('Workspace or AI settings changed during implementation; retry')
        for key, data in pending.items():
            digest = hash_text(canonical(data))
            immutable_json(managed_path(registry.root, _path(digest)), data, compact=True)
            state.setdefault('implementations', {})[key] = digest
        return registry._publish(state)


def _authorized_client(workspace, config, client):
    settings = config.get('ai', {})
    if settings.get('enabled', True) is not True or settings.get('allow_source_upload') is not True:
        raise ValueError('AI requires explicit source upload permission and [ai].enabled')
    client = client or workspace._ai_client()
    if client is None:
        raise ValueError(workspace._ai_skip_reason)
    return client


def implement_methods(workspace, *, method_id=None, limit=None, dry_run=False, client=None):
    if limit is not None and limit < 1:
        raise ValueError('The method limit must be positive')
    registry = workspace.registry
    state, release = registry.read()
    pending, decisions = {}, []
    config = None
    for graph, key, rows, status in _jobs(registry.root, state, method_id):
        decision = {'method_id': key, 'name': rows[0]['name'], 'kind': rows[0]['kind'],
                    'source_version_id': graph['source_version_id'], 'status': status}
        decisions.append(decision)
        if status != 'not_found' or dry_run:
            continue
        if limit is not None and len(pending) >= limit:
            decision['status'] = 'deferred'
            continue
        if config is None:
            config = workspace.config()
            client = _authorized_client(workspace, config, client)
        data = _generate(registry, state, graph, key, rows, client)
        pending[key] = data
        decision['status'] = data['status']
    if method_id and not decisions:
        raise ValueError('Method not registered in the current release')
    if pending:
        release = _publish(workspace, release, config, pending)
    return {'status': 'planned' if dry_run else 'completed', 'release_id': release,
            'methods': decisions, 'published': len(pending), 'execution': 'not_run'}
