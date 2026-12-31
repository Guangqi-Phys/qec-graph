"""CLI reports; live activity rendering is owned by progress.py."""
from __future__ import annotations

import json
import sys

from .. import __version__
from ..core.progress import hide
from .errors import QecError, UsageError
from .progress import CommandProgress, clean


def _input_problem(row):
    if row.get('cleanup_error') or row.get('retained_claim'):
        problem = row.get('cleanup_error') or 'input could not be restored'
    elif row.get('source_version_conflict'):
        problem = 'conflicting source version'
    elif not row.get('processing_completed'):
        problem = next((item['message'] for item in row.get('diagnostics', [])
                        if item['severity'] == 'error'), None)
        problem = problem or row.get('reason') or row['status'].replace('_', ' ')
        if reason := row.get('structure_recovery', {}).get('reason'):
            problem = reason.replace('_', ' ') + '; ' + problem
    elif row.get('ai_extraction', {}).get('errors'):
        problem = 'AI extraction pending; sync retries from the archive'
    else:
        return None
    name = row.get('input') or row.get('archive_sha256', '')[:12]
    return f'{name}: {problem}' if name else problem


def _sync_plan(result):
    if 'prepared' in result:
        return f"{len(result['prepared'])} prepared material bundles"
    return f"{len(result['inputs'])} inbox files, {result['pending_claims']} pending claims"


def workspace_summary(action, result, code):
    if result['status'] == 'already_initialized':
        return 'workspace already initialized', code
    if result['status'] == 'initialized':
        return 'edit [ai] in qecgraph.toml, put packages in inputs/, and run qec-graph sync', code
    if result['status'] == 'planned':
        return _sync_plan(result), code
    if action == 'validate':
        if not code:
            return '', 0
        issue = next((item for item in result.get('issues', []) if item.get('severity') != 'warning'), {})
        return issue.get('message') or issue.get('code') or 'workspace validation failed', code
    if action == 'status':
        materials = result['materials']
        counts = result['counts']
        problem = next(filter(None, (_input_problem(row) for row in materials if not row.get('quarantined'))), None)
        summary = f"{counts['processed']}/{counts['registered']} packages indexed"
        if held := counts['quarantined']:
            summary += f'; {held} quarantined'
        if problem:
            summary += f'; {problem}'
        return summary, code
    if code:
        inputs = result.get('sync', {}).get('inputs', []) + result.get('inputs', [])
        problem = next(filter(None, map(_input_problem, inputs)), None)
        human = result.get('human', {})
        if not problem and human.get('status') == 'superseded':
            return 'a newer release was published; run qec-graph human build to refresh the vault', code
        return (problem or human.get('error')
                or 'workspace updated; generated views are stale; run qec-graph human build --json for details'), code
    counts = result['counts']
    return f"{counts['processed']}/{counts['registered']} packages indexed", code

def print_json(result, *, compact=False, stream=None, flush=False):
    """Write one JSON value; compact mode keeps stream records on one line."""
    hide()
    print(json.dumps(result, ensure_ascii=False, indent=None if compact else 2),
          file=stream, flush=flush)


def print_doctor(result):
    hide()
    print(f"QEC Graph {__version__} · {result['workspace']}")
    for name, check in result['checks'].items():
        details = ', '.join(f'{key}={value}' for key, value in check.items()
                            if key not in {'status', 'message', 'release_id'})
        print(f"{name}: {check.get('message') or details or check['status']}")
    if result['release_id']:
        print(f"Release: {result['release_id']}")


def emit_report(result, *, quiet=False, exit_code=None, compact=False):
    """Write the report and derive the exit code when omitted."""
    if exit_code is None:
        if 'ok' in result:
            exit_code = 1 if not result['ok'] else 2 if result['data'].get('extraction_status') == 'partial' else 0
        else:
            exit_code = result.get('suggested_exit_code', 2 if result.get('extraction_status') == 'partial' else 0)
    if exit_code or not quiet:
        print_json(result, compact=compact, flush=compact)
    return exit_code


def report_error(error: QecError, command: str | None, *, json_mode: bool,
                 progress: CommandProgress | None = None) -> int:
    if json_mode:
        stream = sys.stderr if command == 'serve-mcp' else sys.stdout
        print_json(error.envelope(command), compact=True, stream=stream)
    elif progress:
        return progress.finish(str(error), error.exit_code, summary=True)
    elif isinstance(error, UsageError):
        print(f'error: {error}. {error.hint}', file=sys.stderr)
    else:
        # Preserve the existing error shape for scripts that use JSON-native
        # commands without requesting the versioned CLI envelope.
        print_json({'error': str(error)}, compact=True, stream=sys.stderr)
    return error.exit_code


def print_domain_graph(data):
    """A compact terminal comparison. JSON carries exact IDs and the complete evidence."""
    def labels(values):
        return ', '.join(map(clean, values)) or 'unknown'

    summary = data['summary']
    graph_name = {'data': 'DataGraph', 'algebra': 'AlgebraGraph', 'legacy': 'Legacy performance'}[data['graph']]
    print(f"{graph_name} | Release {data['knowledge_snapshot']} | {summary['occurrences']} occurrences | "
          f"{summary['source_versions']} source versions | {data['unindexed_versions']} unindexed | "
          f"{data['outdated_versions']} outdated")
    if data['graph'] == 'data':
        print('Kind  |  Entity  |  Occurrences  |  Versions')
        for row in data['results']:
            print('  |  '.join(map(clean, (row['kind'], row['name'], row['occurrences'], row['source_versions']))))
            if data['view'] == 'compare':
                _print_comparison_evidence(row, labels)
    else:
        _print_method_comparison(data, labels)
    if data['truncated']:
        print(f"More results available with --offset {data['continuation']}")
    print(data['semantics'])


def _print_method_comparison(data, labels):
    print('Kind  |  Method / label  |  Mentions  |  Other records  |  Versions  |  Applies to  |  Used with  |  Implementation')
    for row in data['results']:
        implementations = row.get('implementations_by_paper_version', {})
        mentions = row['by_origin'].get('source_rules', 0)
        print('  |  '.join(map(clean, (row['kind'], row['name'], mentions, row['occurrences'] - mentions, row['source_versions'],
                                     labels(row.get('applicable_to', [])), labels(row.get('used_with', [])),
                                     labels([f'{k} ({v})' for k, v in implementations.items()])))))
        if data['view'] == 'compare':
            _print_comparison_evidence(row, labels)
            for claim in row['distance_claims']:
                print('    Distance claim: ' + clean(claim))
            if row['omitted_distance_claims']:
                print(f"    {row['omitted_distance_claims']} further distance claims available in the evidence view")


def _print_comparison_evidence(row, labels):
    print('    Evidence: ' + labels(row['examples']))
    if row.get('conditions'):
        print('    Conditions: ' + labels(row['conditions']))
    for point in row['observations']:
        fields = ('metric', 'value_relation', 'value', 'value_unit', 'conditions', 'id')
        reported = ' '.join(str(point[k]) for k in fields if point.get(k) is not None)
        print('    ' + clean(reported))
    if row['omitted_observations']:
        print(f"    {row['omitted_observations']} further observations available in the evidence view")
