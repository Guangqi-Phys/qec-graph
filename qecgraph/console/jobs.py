"""Single-worker imports and AI jobs. The ledger is separate from immutable machine releases."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from threading import Event

from ..core.fs import read_regular
from ..core.transactions import atomic_bytes
from ..source.package import Limits
from ..workspace import Workspace
from . import ai
from .arxiv import ArxivError, MAX_QUERY_RESULTS, SCOPES, package_name, valid_id

UTC = timezone.utc
MINUTE = timedelta(minutes=1)
FIRST_YEAR = 1991
PAGE = 100
YEAR_PUBLICATION_SIZE = 20
PUBLICATION_BYTE_TARGET = 64 << 20
_WINDOW_RESTARTS = 2
_STAGED = re.compile(r'pending-[0-9]+-[0-9a-f]{64}|\.pending-[0-9]+-[0-9a-f]{64}[a-z0-9_]{8}')
_ACTIVE = ('queued', 'running', 'pausing')
_ISSUE_STATES = ('partial', 'failed')
_ITEM_FIELDS = {'source_version_id': 'TEXT', 'phase': 'TEXT', 'processing_status': 'TEXT',
                'registered': 'INTEGER', 'readable': 'INTEGER', 'receipt_id': 'TEXT',
                'arxiv_metadata': 'TEXT'}
_ARXIV_METADATA_FIELDS = ('id', 'title', 'authors', 'published', 'updated')
_ISSUE_EXPRESSION = 'console_issue(state, message, processing_status, phase)'
_ISSUE_RULES = (
    ('source_conflict', r'source version conflict|conflicting source version'),
    ('integrity', r'\bsha-?256\b|(?:checksum|hash) mismatch|sample bytes do not match'),
    ('package_limit', r'limit exceeded|(?:archive|package|member) .*exceeds .*limit|too many archive members'),
    ('archive_invalid', r'damaged archive|unsafe archive|malformed archive|zero.block trailer|'
                        r'(?:tar|zip|gzip) (?:is |has |missing |contains |uses |archive )|'
                        r'invalid (?:tar|zip|gzip)|path traversal|size limit|package (?:exceeds|is too large)'),
    ('no_tex_entry', r'no readable tex document entry'),
    ('encoding', r'unsupported encoding'),
    ('entrypoint', r'needs entry\s?point|entry\s?point .*ambig|configured entry not found'),
    ('postscript', r'postscript document supplied without tex source'),
    ('pdf_only', r'pdf document supplied without tex source'),
    ('withdrawn', r'arxiv reports this version as withdrawn'),
    ('source_unavailable', r'unsupported format|no recognizable standalone tex|arxiv did not return a recognized '
                           r'source package|(?:source|package) (?:is )?(?:unavailable|not found)|\bhttp (403|404|410)\b'),
    ('parse_failed', r'parse failed|structural extraction is partial|parser error'),
    ('rate_limited', r'\bhttp 429\b|rate limit|requested a pause'),
    ('search_incomplete', r'arxiv result limit|arxiv .*page|duplicate .*results|window .*changed|search results changed'),
    ('network', r'could not complete the connection|timeout|timed out|\bhttp (408|500|502|503|504)\b'),
)
_ISSUE_PATTERNS = tuple((key, re.compile(pattern, re.I)) for key, pattern in _ISSUE_RULES)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY, scope TEXT NOT NULL, kind TEXT NOT NULL, start TEXT, end TEXT,
  created TEXT NOT NULL, changed TEXT NOT NULL, state TEXT NOT NULL, cap INTEGER NOT NULL,
  phase TEXT DEFAULT '', message TEXT DEFAULT '', release TEXT, current TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS windows(
  job INTEGER, start TEXT, end TEXT, pos INTEGER DEFAULT 0, total INTEGER, restarts INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(job, start)
);
CREATE TABLE IF NOT EXISTS window_items(job INTEGER, start TEXT, paper TEXT, PRIMARY KEY(job, start, paper));
CREATE TABLE IF NOT EXISTS items(
  job INTEGER, paper TEXT, title TEXT, published TEXT, authors TEXT, updated TEXT,
  state TEXT DEFAULT 'waiting', message TEXT DEFAULT '', sha256 TEXT, release TEXT, source_version_id TEXT,
  phase TEXT, processing_status TEXT, registered INTEGER, readable INTEGER, receipt_id TEXT, arxiv_metadata TEXT,
  PRIMARY KEY(job, paper)
);
CREATE INDEX IF NOT EXISTS items_paper ON items(paper, state);
CREATE INDEX IF NOT EXISTS items_waiting ON items(job, state);
CREATE TABLE IF NOT EXISTS checkpoints(scope TEXT PRIMARY KEY, end TEXT NOT NULL);
"""


def minute_now():
    return datetime.now(UTC).replace(second=0, microsecond=0)


def stamp(value):
    return value.astimezone(UTC).isoformat(timespec='minutes')


def parse(value):
    return datetime.fromisoformat(value)


def day(value):
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError('Expected calendar dates in YYYY-MM-DD format')
    return datetime.strptime(value, '%Y-%m-%d').replace(tzinfo=UTC)


def _cap(value):
    if type(value) is not int or not 1 <= value <= 100:
        raise ValueError('Choose a batch size between 1 and 100')
    return value


def _bounds(request, now, checkpoint):
    kind = request['kind']
    if kind == 'year':
        year = request.get('year')
        if type(year) is not int or not FIRST_YEAR <= year <= now.year:
            raise ValueError('Invalid year')
        start = datetime(year, 1, 1, tzinfo=UTC)
        end = datetime(year + 1, 1, 1, tzinfo=UTC)
    elif kind == 'range':
        start = day(request.get('start'))
        end = day(request.get('end')) + timedelta(days=1)
        if end.date() > (now + timedelta(days=1)).date():
            raise ValueError('End date cannot be in the future')
    elif kind == 'live':
        # Late announcements can have an earlier submission date. Re-scan the overlap by ID.
        start = parse(checkpoint) - timedelta(days=3) if checkpoint else now - timedelta(days=7)
        end = now
    else:
        raise ValueError('Invalid import mode')
    if not FIRST_YEAR <= start.year or start >= min(now, end):
        raise ValueError(f'Time window must be nonempty and start in {FIRST_YEAR} or later')
    return stamp(start), stamp(min(now, end))


def _counts(db, job):
    counts = {r[0]: r[1] for r in db.execute(
        'SELECT state, count(*) FROM items WHERE job=? GROUP BY state', (job,))}
    counts['discovered'] = sum(counts.values())
    counts['processed'] = counts['discovered'] - counts.get('waiting', 0)
    w = db.execute('SELECT count(*), count(total), sum(total) FROM windows WHERE job=?', (job,)).fetchone()
    counts['expected'] = (max(w[2], counts['discovered']) if w[0] == w[1] else None) if w[0] else counts['discovered']
    return counts


def _coverage(db, job):
    intervals = []
    for window in db.execute('SELECT * FROM windows WHERE job=? ORDER BY start', (job,)):
        first, last = parse(window['start']), parse(window['end'])
        rows = db.execute("""SELECT items.published,items.state FROM window_items
                             JOIN items USING (job,paper) WHERE window_items.job=? AND start=?
                             ORDER BY window_items.rowid""", (job, window['start'])).fetchall()
        frontier = first
        issues = set()
        if window['total'] is not None and len(rows) == window['pos']:
            try:
                dates = [parse(row['published']) for row in rows]
                ordered = all(first <= date < last for date in dates) and dates == sorted(dates)
            except (TypeError, ValueError):
                ordered = False
            if ordered:
                complete = window['pos'] == window['total']
                minutes = [date.astimezone(UTC).replace(second=0, microsecond=0) for date in dates]
                settled = {'imported', 'skipped'}
                if complete:
                    problem_states = {'failed', 'partial'}
                    issues = {d for d, row in zip(minutes, rows) if row['state'] in problem_states}
                    settled.update(problem_states)
                frontier = next((d for d, row in zip(minutes, rows) if row['state'] not in settled),
                                last if complete else minutes[-1] if minutes else first)
        boundaries = sorted({first, frontier, last, *issues, *(minute + MINUTE for minute in issues)})
        for start, end in zip(boundaries, boundaries[1:]):
            state = 'issue' if start in issues else 'complete' if start < frontier else 'pending'
            intervals.append({'start': stamp(start), 'end': stamp(end), 'state': state})
    return intervals


def _error(exc):
    safe = str(exc).strip() or type(exc).__name__
    return safe if len(safe) <= 4096 else safe[:4096] + '\n[Diagnostic truncated]'


def _diagnosis(message, processing_status='', phase=''):
    if phase == 'ai':
        return 'ai'
    text = (processing_status or '').replace('_', ' ') + '\n' + (message or '')
    default = {'download': 'download_failed', 'search': 'search_failed', 'publish': 'publish_failed',
               'reparse': 'publish_failed'}
    return next((key for key, pattern in _ISSUE_PATTERNS if pattern.search(text)), default.get(phase, 'unclassified'))


def _paper_issue(state, message, processing_status, phase):
    return _diagnosis(message, processing_status, phase) if state in _ISSUE_STATES else None


def _task_issue(job):
    if job['state'] in _ISSUE_STATES:
        if job['kind'] == 'ai':
            return 'ai'
        return 'partial' if job['state'] == 'partial' else _diagnosis(job['message'], phase=job['phase'])
    if job['state'] == 'paused':
        message = job['message'] or ''
        return ('batch_limit' if message == 'Batch limit reached'
                else 'interrupted' if message.startswith('Interrupted') else 'paused')
    return None


def _availability(state, registered, readable, source_version, release):
    """Keep missing facts in old rows unknown unless their outcome supplies a binding."""
    if registered is None and (source_version or state in ('imported', 'skipped') or (state == 'partial' and release)):
        registered = True
    if registered is None and state == 'failed' and not release:
        registered = False
    if readable is None and source_version:
        readable = True
    if readable is None and ((registered is not None and not registered) or (state == 'partial' and release)):
        readable = False
    return tuple(None if value is None else bool(value) for value in (registered, readable))


def _availability_counts(db, job):
    totals = dict.fromkeys(('archived', 'readable', 'archived_only', 'archive_unknown', 'readability_unknown'), 0)
    groups = db.execute("""SELECT state, registered, readable, source_version_id IS NOT NULL, release IS NOT NULL,
                          count(*) FROM items WHERE job=? AND (state!='waiting' OR registered IS NOT NULL OR
                          readable IS NOT NULL OR source_version_id IS NOT NULL) GROUP BY 1,2,3,4,5""", (job,))
    for state, registered, readable, source_version, release, count in groups:
        archived, visible = _availability(state, registered, readable, source_version, release)
        totals['archived'] += count * (archived is True)
        totals['readable'] += count * (visible is True)
        totals['archived_only'] += count * (archived is True and visible is False)
        totals['archive_unknown'] += count * (archived is None)
        totals['readability_unknown'] += count * (visible is None)
    return totals


def _issue_counts(db, job):
    return [{'key': key, 'count': count} for key, count in db.execute(
        f"""SELECT {_ISSUE_EXPRESSION}, count(*) FROM items WHERE job=? AND state IN ('partial','failed')
            GROUP BY 1 ORDER BY 2 DESC, 1""", (job,))]


def _item_details(row):
    row.pop('arxiv_metadata', None)
    row['issue'] = _paper_issue(row['state'], row['message'], row['processing_status'], row['phase'])
    row['registered'], row['readable'] = _availability(row['state'], row['registered'], row['readable'],
                                                        row['source_version_id'], row['release'])
    return row


def _store_item(db, job, paper, result, phase):
    db.execute("""UPDATE items SET state=?,message=?,release=coalesce(?,release),sha256=coalesce(?,sha256),
                  source_version_id=coalesce(?,source_version_id),phase=coalesce(?,phase),processing_status=?,
                  registered=coalesce(?,registered),readable=coalesce(?,readable),
                  receipt_id=coalesce(?,receipt_id) WHERE job=? AND paper=?""",
               (result['status'], result.get('message', ''), result.get('release'), result.get('sha256'),
                result.get('source_version_id'), phase, result.get('processing_status'),
                result.get('registered'), result.get('readable'), result.get('receipt_id'), job, paper))


def _upgrade_ledger(db):
    columns = {row['name'] for row in db.execute('PRAGMA table_info(items)')}
    for key, type_name in _ITEM_FIELDS.items():
        if key not in columns:
            db.execute(f'ALTER TABLE items ADD COLUMN {key} {type_name}')
    if 'restarts' not in {row['name'] for row in db.execute('PRAGMA table_info(windows)')}:
        db.execute('ALTER TABLE windows ADD COLUMN restarts INTEGER NOT NULL DEFAULT 0')
        # The old cursor cannot distinguish previously seen IDs from cross-page repeats.
        db.execute("""UPDATE windows SET pos=0,total=NULL WHERE pos>0 AND job IN
                      (SELECT id FROM jobs WHERE state NOT IN ('complete','cancelled'))""")


class Ledger:
    """The caller holds writer_lock(directory) over the server lifetime."""

    def __init__(self, directory: Path, ingest, client, clock=minute_now):
        self.directory = directory
        self.ingest = ingest
        self.client = client
        self.clock = clock
        self.wake = Event()
        self.stop = Event()
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / 'tasks.sqlite3'
        if self.path.is_symlink():
            raise ValueError('Invalid console ledger path')
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(_SCHEMA)
            db.execute('BEGIN IMMEDIATE')
            _upgrade_ledger(db)
            db.execute("""UPDATE jobs SET state='paused', message='Interrupted before completion. Resume to continue.'
                          WHERE state IN ('queued','running','pausing')""")
            db.execute("""UPDATE jobs SET state='failed',message='Interrupted. Reload the paper to check AI progress.'
                          WHERE kind='ai' AND state='paused'""")
            db.execute("""UPDATE items SET state='failed',message='Interrupted. Reload the paper to check AI progress.'
                          WHERE phase='ai' AND state='waiting' AND job IN (SELECT id FROM jobs WHERE state='failed')""")
        self._clean_staging()

    @contextmanager
    def connect(self, *, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.create_function('console_issue', 4, _paper_issue, deterministic=True)
        try:
            with db:
                if write:
                    db.execute('BEGIN IMMEDIATE')
                yield db
        finally:
            db.close()

    def _samples(self, request):
        ids = request.get('ids')
        if not isinstance(ids, list) or not 1 <= len(ids) <= 100 or not all(isinstance(k, str) for k in ids):
            raise ValueError('Select 1 to 100 sample packages')
        samples = {s['id']: s for s in self.ingest.samples()}
        if not set(ids) <= samples.keys():
            raise ValueError('Unknown sample package')
        return [samples[k] for k in dict.fromkeys(ids)]

    def create(self, request):
        cap = _cap(request.get('cap', 10))
        kind = request.get('kind')
        now = self.clock()
        scope = request.get('scope', 'qec')
        if not isinstance(scope, str) or scope not in SCOPES:
            raise ValueError('Unknown search scope')
        samples = self._samples(request) if kind == 'samples' else []
        with self.connect(write=True) as db:
            if samples:
                start = end = None
                scope = 'samples'
            else:
                previous = db.execute('SELECT end FROM checkpoints WHERE scope=?', (scope,)).fetchone()
                start, end = _bounds(request, now, previous[0] if previous else None)
            self._check_duplicate(db, scope, kind, start)
            job = db.execute("""INSERT INTO jobs(scope,kind,start,end,created,changed,state,cap)
                                VALUES(?,?,?,?,?,?,'queued',?)""",
                             (scope, kind, start, end, stamp(now), stamp(now), cap)).lastrowid
            if samples:
                db.executemany('INSERT INTO items(job,paper,title,sha256) VALUES(?,?,?,?)',
                               [(job, row['id'], row['title'], row.get('sha256')) for row in samples])
            else:
                db.execute('INSERT INTO windows(job,start,end) VALUES(?,?,?)', (job, start, end))
        self.wake.set()
        return job

    def _check_duplicate(self, db, scope, kind, start):
        rows = db.execute("""SELECT * FROM jobs WHERE scope=? AND kind=?
                             AND state IN ('queued','running','pausing','paused','failed','partial')""",
                          (scope, kind))
        for row in rows:
            if kind == 'live' or (kind == 'year' and row['start'] == start):
                raise ValueError(f"Resume or cancel task #{row['id']} before creating the same task")
            if row['state'] in _ACTIVE and row['start'] == start:
                raise ValueError('This import is already scheduled')

    def action(self, job, action, cap=None):
        with self.connect(write=True) as db:
            row = db.execute('SELECT * FROM jobs WHERE id=?', (job,)).fetchone()
            if not row:
                raise ValueError('Unknown task')
            state = row['state']
            if row['kind'] == 'ai' and action != 'cancel':
                raise ValueError('Start a new AI request from the current paper details')
            if action == 'pause' and state in ('running', 'queued'):
                target = 'pausing' if state == 'running' else 'paused'
            elif action == 'cancel' and state in ('queued', 'paused', 'failed', 'partial'):
                target = 'cancelled'
            elif action == 'resume' and state in ('paused', 'failed', 'partial'):
                target = 'queued'
                if hasattr(self.ingest, 'reprocess'):
                    db.execute("""UPDATE items SET state='waiting',phase='reparse'
                                  WHERE job=? AND state='partial' AND sha256 IS NOT NULL
                                  AND release IS NOT NULL AND (?='partial' OR phase IS NOT 'reparse')""",
                               (job, state))
                db.execute("""UPDATE items SET state='waiting', message=''
                              WHERE job=? AND (state='failed' OR (state='partial' AND release IS NULL))""", (job,))
                db.execute('UPDATE windows SET restarts=0 WHERE job=?', (job,))
            else:
                raise ValueError('Invalid transition for this task')
            message = 'Paused before processing started' if target == 'paused' else ''
            db.execute('UPDATE jobs SET state=?,cap=?,message=?,changed=? WHERE id=?',
                       (target, _cap(cap if cap is not None else row['cap']), message, stamp(self.clock()), job))
        if target == 'cancelled':
            self._clean_staging(job)
        self.wake.set()

    def status(self, scope):
        if scope not in SCOPES:
            raise ValueError('Unknown search scope')
        with self.connect() as db:
            db.execute('BEGIN')
            jobs = [dict(r) for r in db.execute('SELECT * FROM jobs ORDER BY id DESC')]
            for job in jobs:
                job.update(_counts(db, job['id']))
                job['issue'] = _task_issue(job)
                job['issues'] = _issue_counts(db, job['id']) if job.get('partial') or job.get('failed') else []
                job['availability'] = _availability_counts(db, job['id'])
                if job['start'] and job['state'] != 'complete':
                    job['coverage'] = _coverage(db, job['id'])
            previous = db.execute('SELECT end FROM checkpoints WHERE scope=?', (scope,)).fetchone()
        return {'scope': scope, 'jobs': jobs, 'now': stamp(self.clock()), 'first_year': FIRST_YEAR,
                'checkpoint': previous[0] if previous else None, 'scopes': SCOPES}

    def items(self, job, query='', offset=0, state=''):
        sql = """ FROM items WHERE (instr(lower(coalesce(title,'')),lower(?)) OR
                  instr(lower(paper),lower(?)) OR instr(lower(coalesce(message,'')),lower(?)))"""
        args = [query, query, query]
        if job is not None:
            sql += ' AND job=?'
            args.append(job)
        else:
            sql += " AND coalesce(phase,'')!='ai'"
        if state.startswith('issue:'):
            sql += f" AND state IN ('partial','failed') AND {_ISSUE_EXPRESSION}=?"
            args.append(state.removeprefix('issue:'))
        elif state:
            sql += ' AND state=?'
            args.append(state)
        with self.connect() as db:
            db.execute('BEGIN')
            total = db.execute('SELECT count(*)' + sql, args).fetchone()[0]
            rows = db.execute('SELECT *' + sql + ' ORDER BY job DESC,rowid LIMIT 30 OFFSET ?', [*args, offset])
            results = [_item_details(dict(row)) for row in rows]
        self._attach_diagnostics(results)
        return {'total': total, 'results': results}

    def _attach_diagnostics(self, rows):
        releases = {}
        for row in rows:
            if row.get('phase') == 'ai':
                continue
            if row['state'] not in _ISSUE_STATES or not row.get('release') or not row.get('sha256'):
                continue
            release = row['release']
            if release not in releases:
                try:
                    releases[release], _ = self._published_materials(release)
                except (OSError, ValueError, KeyError):
                    releases[release] = {}
            material = releases[release].get(row['sha256'], {})
            diagnostics = material.get('diagnostics') or []
            if len(diagnostics) > 30:
                diagnostics = sorted(diagnostics, key=lambda item: item.get('severity') != 'error')
            row.update(archive_reason=material.get('reason'),
                       entrypoint_candidates=material.get('entrypoint_candidates', []),
                       diagnostics=diagnostics[:30], diagnostics_omitted=max(0, len(diagnostics) - 30))

    def samples(self):
        rows = self.ingest.samples()
        with self.connect() as db:
            already = {r[0]: r[1] for r in db.execute(
                "SELECT paper,sha256 FROM items WHERE state IN ('imported','skipped') ORDER BY rowid")}
        return [{**r, 'imported': already.get(r['id']) == r['sha256']} for r in rows]

    def serve(self):
        while not self.stop.is_set():
            self.wake.clear()
            if not self.run_next():
                self.wake.wait(10)

    def run_next(self):
        with self.connect(write=True) as db:
            if self.stop.is_set() or db.execute("SELECT 1 FROM jobs WHERE state IN ('running','pausing') LIMIT 1").fetchone():
                return False
            r = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY id LIMIT 1").fetchone()
            if not r:
                return False
            job = dict(r)
            db.execute("UPDATE jobs SET state='running',phase=? WHERE id=?",
                       ('ai' if job['kind'] == 'ai' else 'starting', job['id']))
        if job['kind'] == 'ai':
            self._run_ai(job)
            return True
        try:
            self._run(job)
        except Exception as exc:
            self._finish(job, 'failed', _error(exc))
        return True

    def _run_ai(self, job):
        try:
            status, release, message = ai.run(self, job)
        except Exception:
            status, release, message = 'failed', job['release'], 'Could not verify the AI task or workspace release.'
        with self.connect(write=True) as db:
            db.execute('UPDATE items SET state=?,release=?,message=? WHERE job=?',
                       (status, release, message, job['id']))
            db.execute('UPDATE jobs SET state=?,release=?,message=?,changed=? WHERE id=?',
                       (status, release, message, stamp(self.clock()), job['id']))

    def _finish(self, job, state, message=''):
        with self.connect(write=True) as db:
            current = db.execute('SELECT state FROM jobs WHERE id=?', (job['id'],)).fetchone()[0]
            if state != 'paused' and (current == 'pausing' or self.stop.is_set()):
                state = 'paused'
                message = 'Paused at a safe checkpoint' + ('\n' + message if message else '')
            db.execute('UPDATE jobs SET state=?,message=?,changed=? WHERE id=?',
                       (state, message, stamp(self.clock()), job['id']))
            if state == 'complete':
                db.execute("UPDATE jobs SET current='',phase='' WHERE id=?", (job['id'],))
            if job['kind'] == 'live' and state == 'complete':
                db.execute("""INSERT INTO checkpoints VALUES(?,?) ON CONFLICT(scope)
                              DO UPDATE SET end=max(end, excluded.end)""", (job['scope'], job['end']))

    def _phase(self, job, phase, current=''):
        with self.connect(write=True) as db:
            db.execute('UPDATE jobs SET phase=?,current=?,changed=? WHERE id=?',
                       (phase, current, stamp(self.clock()), job['id']))

    def _run(self, job):
        from ..store import extraction_dependencies

        extraction_dependencies()
        remaining = job['cap']
        # A historical backfill can amortize release validation across more
        # small papers. The requested cap still bounds each run.
        batch_size = YEAR_PUBLICATION_SIZE if job['kind'] == 'year' else 5
        self._refresh_partials(job)
        while True:
            with self.connect() as db:
                state = db.execute('SELECT state FROM jobs WHERE id=?', (job['id'],)).fetchone()[0]
                pending = db.execute("SELECT * FROM items WHERE job=? AND state='waiting' ORDER BY rowid LIMIT ?",
                                     (job['id'], max(1, min(remaining, batch_size)))).fetchall()
                window = db.execute("""SELECT * FROM windows WHERE job=? AND (total IS NULL OR pos<total)
                                       ORDER BY start LIMIT 1""", (job['id'],)).fetchone()
            if state == 'pausing' or self.stop.is_set():
                return self._finish(job, 'paused', 'Paused at a safe checkpoint')
            if not pending and not window:
                return self._conclude(job)
            if remaining <= 0:
                return self._finish(job, 'paused', 'Batch limit reached')
            if pending:
                remaining -= self._import(job, pending)
            else:
                self._discover(job, window)

    def _conclude(self, job):
        with self.connect() as db:
            counts = _counts(db, job['id'])
        if counts.get('failed') or counts.get('partial'):
            return self._finish(job, 'partial', 'Some papers need attention. The checkpoint was not advanced.')
        self._finish(job, 'complete')

    def _discover(self, job, window):
        start, end = parse(window['start']), parse(window['end'])
        self._phase(job, 'search', window['start'] + ' — ' + window['end'])
        limit = min(PAGE, MAX_QUERY_RESULTS - window['pos'])
        rows, total = self.client.search(job['scope'], start, end, window['pos'], limit)
        if total < 0 or len(rows) != min(limit, max(0, total - window['pos'])):
            raise ValueError('Incomplete arXiv page. Resume to retry the same page.')
        with self.connect(write=True) as db:
            if total > 1000 and end - start > MINUTE:
                split = stamp(start + MINUTE * ((end - start) // MINUTE // 2))
                db.execute('DELETE FROM window_items WHERE job=? AND start=?', (job['id'], window['start']))
                db.execute('UPDATE windows SET end=?,pos=0,total=NULL,restarts=0 WHERE job=? AND start=?',
                           (split, job['id'], window['start']))
                db.execute('INSERT INTO windows(job,start,end) VALUES(?,?,?)', (job['id'], split, window['end']))
                return
            if total > MAX_QUERY_RESULTS:
                raise ValueError('One minute exceeds the arXiv result limit')
            if window['total'] is not None and total != window['total']:
                return self._restart_window(db, job, window)
            self._page(db, job, window, rows, total)

    def _restart_window(self, db, job, window):
        if window['restarts'] >= _WINDOW_RESTARTS:
            raise ValueError('arXiv results changed across pages. Resume to recheck the window.')
        db.execute('DELETE FROM window_items WHERE job=? AND start=?', (job['id'], window['start']))
        db.execute('UPDATE windows SET pos=0,total=NULL,restarts=restarts+1 WHERE job=? AND start=?',
                   (job['id'], window['start']))

    def _page(self, db, job, window, rows, total):
        identifiers = [row['id'] for row in rows]
        if len(set(identifiers)) != len(rows) or any(not valid_id(paper) for paper in identifiers):
            raise ValueError('Invalid or duplicate arXiv identifiers on page')
        window_key = (job['id'], window['start'])
        if identifiers:
            placeholders = ','.join('?' for _ in identifiers)
            repeat = db.execute(f'SELECT 1 FROM window_items WHERE job=? AND start=? AND paper IN ({placeholders})',
                                (*window_key, *identifiers)).fetchone()
            if repeat:
                return self._restart_window(db, job, window)
            db.executemany('INSERT INTO window_items VALUES(?,?,?)', [(*window_key, paper) for paper in identifiers])
        for row in rows:
            metadata = (json.dumps({key: row[key] for key in _ARXIV_METADATA_FIELDS}, ensure_ascii=False)
                        if isinstance(row['authors'], list) else None)
            db.execute("""INSERT INTO items(job,paper,title,published,authors,updated,arxiv_metadata)
                          VALUES(?,?,?,?,?,?,?) ON CONFLICT(job,paper) DO UPDATE
                          SET arxiv_metadata=coalesce(items.arxiv_metadata,excluded.arxiv_metadata)""",
                       (job['id'], row['id'], row['title'], row['published'], ', '.join(row['authors']),
                        row['updated'], metadata))
        db.execute('UPDATE windows SET total=?,pos=pos+? WHERE job=? AND start=?',
                   (total, len(rows), *window_key))

    @staticmethod
    def _previous_import(db, paper, digest):
        return db.execute("""SELECT * FROM items WHERE paper=? AND state='imported'
                             AND (? IS NULL OR sha256=?) ORDER BY rowid DESC LIMIT 1""",
                          (paper, digest, digest)).fetchone()

    def _published_materials(self, release=None):
        target = getattr(self.ingest, 'workspace', None)
        if target is None:
            return {}, None
        workspace = Workspace(target)
        if not release and not workspace.path('machine/CURRENT.json').is_file():
            return {}, None
        state, release = workspace.registry.read(release, verify=False)
        return state.get('materials', {}), release

    @staticmethod
    def _material_result(material, release, digest):
        complete = material['processing_completed'] and not material['source_version_conflict']
        return {'status': 'imported' if complete else 'partial', 'registered': True, 'release': release,
                'sha256': digest, 'source_version_id': material.get('source_version_id'),
                'readable': bool(material.get('source_version_id')), 'processing_status': material['status'],
                'message': ('Recovered an existing source publication' if complete else
                            material.get('reason') or material['status'].replace('_', ' '))}

    def _refresh_partials(self, job):
        with self.connect() as db:
            rows = db.execute("SELECT paper,sha256 FROM items WHERE job=? AND state='partial' AND sha256 IS NOT NULL",
                              (job['id'],)).fetchall()
        if not rows:
            return
        materials, release = self._published_materials()
        results = {}
        for row in rows:
            if material := materials.get(row['sha256']):
                results[row['paper']] = self._material_result(material, release, row['sha256'])
        self._record(job, results, preserve_phase=True)

    def _remaining_submissions(self, job, rows):
        completed, outstanding = {}, []
        has_workspace = getattr(self.ingest, 'workspace', None) is not None
        with self.connect() as db:
            previous_imports = [
                self._previous_import(db, row['paper'], row['sha256'])
                if job['kind'] != 'samples' or row['sha256'] else None
                for row in rows
            ]
        materials, release = self._published_materials() if (
            any(previous_imports) or any(row['sha256'] for row in rows)) else ({}, None)
        for row, previous in zip(rows, previous_imports, strict=True):
            paper, digest = row['paper'], row['sha256']
            if previous and not has_workspace:
                completed[paper] = {'status': 'skipped', 'message': 'Already imported',
                                    **{key: previous[key] for key in ('sha256', 'release', 'source_version_id')}}
                continue
            previous_digest = previous['sha256'] if previous else None
            if previous_digest in materials:
                result = self._material_result(materials[previous_digest], release, previous_digest)
                if result['status'] == 'imported':
                    completed[paper] = {**result, 'status': 'skipped', 'message': 'Already imported'}
                    continue
            if digest in materials:
                completed[paper] = self._material_result(materials[digest], release, digest)
            else:
                outstanding.append(row)
        self._record(job, completed)
        return outstanding

    def _import(self, job, rows):
        if self._paused(job):
            return 0
        retry = {row['paper']: row['sha256'] for row in rows if row['phase'] == 'reparse'}
        if retry and getattr(self.ingest, 'workspace', None) is not None:
            materials, _ = self._published_materials()
            retry = {paper: digest for paper, digest in retry.items() if digest in materials}
        if retry:
            self._phase(job, 'reparse', next(iter(retry)))
            self._record(job, self.ingest.reprocess(retry), list(retry))
            return len(retry)
        rows = self._remaining_submissions(job, rows)
        if not rows:
            return 0
        if job['kind'] == 'samples':
            if self._paused(job):
                return 0
            self._phase(job, 'publish', rows[0]['paper'])
            papers = [row['paper'] for row in rows]
            self._record(job, self.ingest.import_samples(papers), papers)
            return len(papers)
        return self._download_batch(job, rows)

    def _download_batch(self, job, rows):
        batch = []
        size = 0
        arxiv_submissions = {}
        count = 0
        for row in rows:
            if size >= PUBLICATION_BYTE_TARGET or self._paused(job):
                break
            paper = row['paper']
            self._phase(job, 'download', paper)
            try:
                raw = self._download(job, row)
                name = package_name(paper, raw)
                if row['arxiv_metadata']:
                    arxiv_submissions[name] = json.loads(row['arxiv_metadata'])
                batch.append((paper, name, raw))
                size += len(raw)
            except (OSError, ValueError, RuntimeError) as exc:
                if isinstance(exc, ArxivError) and exc.retryable:
                    raise
                self._record(job, {paper: {'status': 'failed', 'message': _error(exc)}})
            count += 1
        if batch and not self._paused(job):
            self._phase(job, 'publish', batch[0][0])
            import_arxiv = getattr(self.ingest, 'import_arxiv_papers', None)
            results = (import_arxiv(batch, arxiv_submissions) if import_arxiv and arxiv_submissions
                       else self.ingest.import_papers(batch))
            self._record(job, results, [paper for paper, _, _ in batch])
        return count

    def _paused(self, job):
        with self.connect() as db:
            state = db.execute('SELECT state FROM jobs WHERE id=?', (job['id'],)).fetchone()[0]
        return self.stop.is_set() or state == 'pausing'

    def _staging_path(self, job, paper):
        return self.directory / f'pending-{job}-{sha256(paper.encode()).hexdigest()}'

    @staticmethod
    def _remove_staged(path):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # A later startup can retry the removal.

    def _clean_staging(self, job=None):
        if job is not None:
            for path in self.directory.glob(f'*pending-{job}-*'):
                if _STAGED.fullmatch(path.name):
                    self._remove_staged(path)
            return
        with self.connect() as db:
            active = db.execute("""SELECT items.job,items.paper FROM items JOIN jobs ON jobs.id=items.job
                                   WHERE jobs.state NOT IN ('complete','cancelled') AND
                                   (items.state IN ('waiting','failed') OR
                                    (items.state='partial' AND items.release IS NULL))""").fetchall()
        keep = {self._staging_path(row['job'], row['paper']) for row in active}
        for path in self.directory.iterdir():
            if _STAGED.fullmatch(path.name) and path not in keep:
                self._remove_staged(path)

    def _download(self, job, row):
        paper = row['paper']
        path = self._staging_path(job['id'], paper)
        try:
            data = read_regular(path, Limits().input_bytes)
        except FileNotFoundError:
            data = None
        digest = sha256(data).hexdigest() if data is not None else None
        if data is not None:
            try:
                package_name(paper, data)
                if row['sha256'] and digest != row['sha256']:
                    raise ValueError('Pending source hash mismatch')
            except (ValueError, RuntimeError):
                path.unlink()
                data = None
        if data is None:
            data = self.client.download(paper)
            package_name(paper, data)
            digest = sha256(data).hexdigest()
            if row['sha256'] and digest != row['sha256']:
                raise ValueError('Downloaded source no longer matches its recorded SHA-256')
            atomic_bytes(path, data)
        with self.connect(write=True) as db:
            db.execute('UPDATE items SET sha256=? WHERE job=? AND paper=?',
                       (digest, job['id'], paper))
        return data

    def _record(self, job, results, requested=None, *, preserve_phase=False):
        if requested is None:
            requested = list(results)
        if not requested:
            return
        remove = []
        with self.connect(write=True) as db:
            phase = None if preserve_phase else db.execute(
                'SELECT phase FROM jobs WHERE id=?', (job['id'],)).fetchone()[0]
            for paper in requested:
                result = results.get(paper) if isinstance(results, dict) else None
                if not isinstance(result, dict) or result.get('status') not in ('imported', 'skipped', 'partial', 'failed'):
                    result = {'status': 'failed', 'message': 'Import returned no valid result for this package'}
                _store_item(db, job['id'], paper, result, phase)
                if result.get('release'):
                    db.execute('UPDATE jobs SET release=? WHERE id=?', (result['release'], job['id']))
                if result['status'] in ('imported', 'skipped') or (result['status'] == 'partial' and result.get('release')):
                    remove.append(self._staging_path(job['id'], paper))
        for path in remove:
            self._remove_staged(path)
