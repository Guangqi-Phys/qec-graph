"""Audit year-backfill ledger coverage against a pinned machine release."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qecgraph.console.arxiv import MAX_QUERY_RESULTS, SCOPES, valid_id  # noqa: E402
from qecgraph.console.jobs import FIRST_YEAR, PAGE, _paper_issue, stamp  # noqa: E402
from qecgraph.core.fs import SHA256_HEX, managed_path, read_regular, regular_managed_path  # noqa: E402
from qecgraph.core.graph import strict_json_loads  # noqa: E402
from qecgraph.domain.datagraph import RULE_VERSION, read_graph  # noqa: E402
from qecgraph.registry import Registry  # noqa: E402
from qecgraph.source.arxiv_id import validate_submission  # noqa: E402
from qecgraph.workspace import JOB  # noqa: E402
from qecgraph.workspace_query import WorkspaceSession  # noqa: E402

PACKAGE_SUFFIXES = {'.tar.gz', '.tar', '.gz', '.zip', '.tex', '.pdf', '.ps'}
READ_ERRORS = (OSError, ValueError, TypeError, KeyError, sqlite3.Error)


def date(value, *, minute=False):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() != timedelta(0) or (minute and (parsed.second or parsed.microsecond)):
        raise ValueError('Expected UTC date at ledger precision')
    return parsed


def read_ledger(ledger, first, last, scope):
    """Read one SQLite transaction so concurrent page commits cannot split a check."""
    with closing(sqlite3.connect(ledger.as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        integrity = [row[0] for row in db.execute('PRAGMA integrity_check')]
        jobs = db.execute("""SELECT id,start,end,state FROM jobs WHERE kind='year' AND scope=?
                            AND substr(start,1,4) BETWEEN ? AND ? ORDER BY start,id""",
                          (scope, str(first), str(last))).fetchall()
        for job in jobs:
            identifier = (job['id'],)
            windows = db.execute('SELECT * FROM windows WHERE job=? ORDER BY start', identifier).fetchall()
            memberships = db.execute('SELECT * FROM window_items WHERE job=? ORDER BY rowid', identifier).fetchall()
            items = db.execute('SELECT * FROM items WHERE job=? ORDER BY rowid', identifier).fetchall()
            yield integrity, job, windows, memberships, items
        if not jobs:
            yield integrity, None, (), (), ()


def audit_job(report, job, windows, memberships, items, state, registry, papers, checked, archive=None):
    findings = report['findings']

    def flag(code, *, paper=None, window=None, detail=None):
        findings.append({'code': code, **({'paper': paper} if paper else {}),
                         **({'window': window} if window else {}),
                         **({'detail': detail} if detail else {})})

    by_id = {row['paper']: row for row in items}
    by_window = defaultdict(list)
    for row in memberships:
        by_window[row['start']].append(row['paper'])
    if set(by_window) - {w['start'] for w in windows}:
        flag('unknown_window_membership')
    member_counts = Counter(row['paper'] for row in memberships)
    start, end = report['year'], report['year'] + 1
    expected_start, expected_end = (datetime(year, 1, 1, tzinfo=timezone.utc) for year in (start, end))
    if (job['start'], job['end']) != (stamp(expected_start), stamp(expected_end)):
        flag('invalid_job_bounds')
    frontier = expected_start
    for window in windows:
        begin, pos, total = window['start'], window['pos'], window['total']
        members = by_window[begin]
        report['windows'].append({'start': begin, 'end': window['end'], 'position': pos, 'total': total,
                                  'memberships': len(members), 'restarts': window['restarts']})
        try:
            lower, upper = date(begin, minute=True), date(window['end'], minute=True)
            if lower != frontier or not lower < upper <= expected_end:
                flag('invalid_window_partition', window=begin)
            frontier = upper
            dates = [date(by_id[paper]['published']) for paper in members]
            if not all(lower <= timestamp < upper for timestamp in dates) or dates != sorted(dates):
                flag('invalid_submission_order_or_bounds', window=begin)
        except (KeyError, ValueError, TypeError):
            flag('invalid_window_membership_or_date', window=begin)

        if not isinstance(pos, int) or len(members) != pos:
            flag('window_position_mismatch', window=begin)
        elif total is None:
            flag('window_not_discovered' if pos == 0 else 'unknown_window_total', window=begin)
        elif not isinstance(total, int) or not 0 <= pos <= total <= MAX_QUERY_RESULTS:
            flag('invalid_window_total', window=begin)
        elif pos != total:
            flag('incomplete_window' if pos % PAGE == 0 else 'invalid_page_boundary', window=begin)
    if frontier != expected_end:
        flag('incomplete_window_partition')

    report['states'] = dict(Counter(row['state'] for row in items))
    report['submission_records'] = 0
    report['materials'] = {}
    for row in items:
        paper, status = row['paper'], row['state']
        if not valid_id(paper):
            flag('invalid_arxiv_id', paper=paper)
        if member_counts[paper] != 1:
            flag('duplicate_window_membership' if member_counts[paper] else 'item_outside_active_pages', paper=paper)
        material = state.get('materials', {}).get(row['sha256'])
        # Older ledgers predate structured Atom metadata. Never split their
        # comma-joined author strings or infer submission dates from ID prefixes.
        if 'arxiv_metadata' in row.keys() and row['arxiv_metadata'] is not None:
            report['submission_records'] += 1
            try:
                entry = strict_json_loads(row['arxiv_metadata'])
                if material:
                    name = next((name for name in material['original_names']
                                 if matches_package_name(name, paper)), None)
                    validate_submission(name, entry)
                if (entry['id'] != paper or any(entry[k] != row[k] for k in ('published', 'updated', 'title'))
                        or ', '.join(entry['authors']) != row['authors']):
                    flag('ledger_submission_mismatch', paper=paper)
                if material and entry not in material.get('arxiv_submissions', ()):
                    flag('missing_registered_submission', paper=paper)
                visible = papers.get(material.get('source_version_id')) if material else None
                if visible and any(visible.get(field) != entry[key] for field, key in (
                        ('arxiv_title', 'title'), ('arxiv_submitted_at', 'published'), ('arxiv_authors', 'authors'))
                        if entry[key]):
                    flag('console_submission_mismatch', paper=paper)
            except (KeyError, TypeError, ValueError, RecursionError):
                flag('invalid_submission_metadata', paper=paper)
        if status in {'failed', 'partial'}:
            flag(_paper_issue(status, row['message'], row['processing_status'], row['phase']),
                 paper=paper, detail=row['message'])
        if archive is not None and (material is not None or row['receipt_id']):
            names = material['original_names'] if material is not None else None
            for code, detail in verify_archive(archive, row, names, checked['blobs']):
                flag(code, paper=paper, detail=detail)
        if material is None:
            if status in {'imported', 'skipped'} or row['registered'] or row['readable']:
                flag('missing_registered_material', paper=paper)
            continue

        version = material.get('source_version_id')
        report['materials'][paper] = {'status': material['status'], 'format': material.get('format'),
                                      'registered': True, 'readable': version in papers,
                                      'source_version_id': version}
        if material['archive_sha256'] != row['sha256']:
            flag('archive_digest_mismatch', paper=paper)
        if not any(matches_package_name(name, paper) for name in material['original_names']):
            flag('package_name_mismatch', paper=paper)
        if row['release']:
            try:
                original = checked['releases'].get(row['release'])
                if original is None:
                    original, fixed = registry.read(row['release'])
                    checked['releases'][fixed] = original
                recorded = original.get('materials', {}).get(row['sha256'])
                if recorded is None or recorded.get('source_version_id') != row['source_version_id']:
                    flag('recorded_release_binding_mismatch', paper=paper)
            except READ_ERRORS as exc:
                flag('recorded_release_unreadable', paper=paper, detail=str(exc))
        elif status in {'imported', 'skipped'}:
            flag('missing_recorded_release', paper=paper)
        if row['source_version_id'] and version != row['source_version_id']:
            flag('current_source_version_changed', paper=paper)
        if status in {'imported', 'skipped'} and (version is None or not material['processing_completed']
                                                  or material['source_version_conflict']):
            flag('success_without_completed_source', paper=paper)
        if version and version not in papers:
            flag('missing_console_paper', paper=paper)
        if version in papers:
            metadata = papers[version]
            identifier = metadata['arxiv_id']
            report['materials'][paper].update(arxiv_id=identifier, published_date=metadata['published_date'])
            if identifier is None:
                flag('missing_console_arxiv_id', paper=paper)
            elif identifier not in {paper, re.sub(r'v[1-9][0-9]*$', '', paper)}:
                flag('console_arxiv_id_mismatch', paper=paper, detail=identifier)
        if version and version not in checked['sources']:
            checked['sources'][version] = verify_source(registry, state, version)
        for code, detail in checked['sources'].get(version, ()):
            flag(code, paper=paper, detail=detail)
    if job['state'] not in {'complete', 'partial'}:
        flag('task_not_finished', detail=job['state'])
    if job['state'] == 'complete' and (not windows or any(w['total'] != w['pos'] for w in windows)
                                       or any(row['state'] not in {'imported', 'skipped'} for row in items)):
        flag('task_marked_complete_early')


def matches_package_name(name, paper):
    if not isinstance(name, str) or not valid_id(paper):
        return False
    base = paper.replace('/', '_')
    return name.startswith(base + '.') and name[len(base):] in PACKAGE_SUFFIXES


def verify_archive(root, row, names, blobs):
    digest = row['sha256']
    if not isinstance(digest, str) or not SHA256_HEX.fullmatch(digest):
        return [('archive_blob_invalid', 'Expected a SHA-256 ledger digest')]

    if digest not in blobs:
        try:
            blob = regular_managed_path(root, 'blobs/sha256/' + digest)
            raw = read_regular(blob, 128 << 20)
            checksum = sha256(raw).hexdigest()
            blobs[digest] = (len(raw), None if checksum == digest else 'Archived source hash mismatch')
        except READ_ERRORS as exc:
            blobs[digest] = (None, str(exc))
    size, error = blobs[digest]
    findings = [('archive_blob_invalid', error)] if error else []

    receipt_id = row['receipt_id']
    if not receipt_id:
        return findings
    try:
        if not isinstance(receipt_id, str) or not JOB.fullmatch(receipt_id):
            raise ValueError('Invalid archive receipt ID')
        receipt_path = regular_managed_path(root, 'receipts/' + receipt_id + '.json')
        receipt = strict_json_loads(read_regular(receipt_path, 1 << 20).decode('utf-8'), source=str(receipt_path))
        if not isinstance(receipt, dict):
            raise ValueError('Archive receipt must be a JSON object')
        if receipt.get('id') != receipt_id or receipt.get('archive_sha256') != digest:
            raise ValueError('Archive receipt ID or SHA-256 mismatch')
        if (type(receipt.get('size_bytes')) is not int or receipt['size_bytes'] < 0
                or (size is not None and receipt['size_bytes'] != size)):
            raise ValueError('Archive receipt size does not match blob bytes')
        name = receipt.get('original_name')
        if not matches_package_name(name, row['paper']) or (names is not None and name not in names):
            raise ValueError('Archive receipt source filename does not match the ledger and material')
    except READ_ERRORS as exc:
        findings.append(('archive_receipt_invalid', str(exc)))
    return findings


def verify_source(registry, state, version):
    findings = []
    try:
        registry.validate_source_snapshot(state['versions'][version])
    except READ_ERRORS as exc:
        findings.append(('snapshot_invalid', str(exc)))
    binding = state.get('generated_research', {}).get(version, {}).get('datagraph')
    if not binding or binding.get('processor') != RULE_VERSION:
        findings.append(('missing_current_datagraph', RULE_VERSION))
    else:
        try:
            read_graph(registry.root, state['versions'][version], binding)
        except READ_ERRORS as exc:
            findings.append(('datagraph_invalid', str(exc)))
    return findings


def audit(machine, ledger, first, last, scope, release=None, *, archive=None):
    if machine.is_symlink():
        raise ValueError('The machine directory cannot be a symlink')
    registry = Registry(machine)
    report = {'scope': scope, 'release': None, 'years': [], 'findings': [],
              'coverage_basis': 'Local ordered membership and cumulative page positions; '
                                'the ledger has no original page responses for provider comparison.'}
    if archive is None or not archive.is_dir():
        report['findings'].append({'code': 'archive_unverified',
                                   'detail': 'No workspace archive was supplied for these inputs'})
        archive = None
    years = set()
    # Copy out the ledger rows before scanning files, so the reader does not
    # hold a SQLite read transaction open during snapshot validation.
    ledger_rows = list(read_ledger(ledger, first, last, scope))
    integrity = ledger_rows[0][0]
    if integrity != ['ok']:
        report['findings'].append({'code': 'ledger_integrity', 'detail': integrity})
    state, report['release'] = registry.read(release)
    papers = WorkspaceSession(machine, release_id=report['release'], profile='research').knowledge.papers
    checked = {'sources': {}, 'blobs': {}, 'releases': {report['release']: state}}
    for _, job, windows, memberships, items in ledger_rows:
        if job is None:
            continue
        year = int(job['start'][:4])
        years.add(year)
        info = {'year': year, 'job': job['id'], 'state': job['state'], 'windows': [], 'findings': []}
        report['years'].append(info)
        audit_job(info, job, windows, memberships, items, state, registry, papers, checked, archive)

    for year in sorted(set(range(first, last + 1)) - years):
        report['findings'].append({'code': 'missing_year_task', 'year': year})
    report['archive_blobs_checked'] = len(checked['blobs'])
    report['source_versions_checked'] = len(checked['sources'])
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path('~/Workspace/QEC-database'))
    parser.add_argument('--machine', type=Path, help='use a copied machine tree with --ledger; archive is unverified')
    parser.add_argument('--ledger', type=Path, help='use a separately copied tasks.sqlite3')
    parser.add_argument('--release', help='audit a specific immutable registry revision')
    parser.add_argument('--first', type=int, default=FIRST_YEAR)
    parser.add_argument('--last', type=int, default=2000)
    parser.add_argument('--scope', choices=sorted(SCOPES), default='qec')
    args = parser.parse_args(argv)
    if not FIRST_YEAR <= args.first <= args.last < 9999:
        parser.error('expected an increasing range of supported calendar years')
    if bool(args.machine) != bool(args.ledger):
        parser.error('--machine and --ledger must be supplied together for a detached audit')
    root = args.workspace.expanduser().resolve() if args.machine is None else None
    try:
        machine = (args.machine or root / 'machine').expanduser().absolute()
        if args.ledger:
            ledger_path = args.ledger.expanduser().absolute()
            ledger = regular_managed_path(ledger_path.parent.resolve(), ledger_path.name)
        else:
            ledger = regular_managed_path(root, '.qecgraph/console/tasks.sqlite3')
        archive = managed_path(root, 'archive') if root is not None else None
        report = audit(machine, ledger, args.first, args.last, args.scope, args.release, archive=archive)
    except READ_ERRORS as exc:
        report = {'findings': [{'code': 'audit_unavailable', 'detail': str(exc)}], 'years': []}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if report['findings'] or any(year['findings'] for year in report['years']) else 0


if __name__ == '__main__':
    sys.exit(main())
