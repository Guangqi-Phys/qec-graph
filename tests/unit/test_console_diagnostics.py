"""Task diagnostics must keep their exact evidence across ledger pages and upgrades."""
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from qecgraph.console.jobs import Ledger, _paper_issue


NOW = datetime(2026, 3, 1, tzinfo=timezone.utc)
DIGEST = 'a' * 64


class ConsoleDiagnosticTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.client = Mock()

    def ledger(self):
        return Ledger(self.directory, object(), self.client, clock=lambda: NOW)

    def test_legacy_items_are_classified_and_filtered_across_pages(self):
        with sqlite3.connect(self.directory / 'tasks.sqlite3') as db:
            db.execute("""CREATE TABLE items(
                job INTEGER,paper TEXT,title TEXT,published TEXT,authors TEXT,updated TEXT,
                state TEXT DEFAULT 'waiting',message TEXT DEFAULT '',sha256 TEXT,release TEXT,
                PRIMARY KEY(job,paper))""")
            db.executemany("""INSERT INTO items (job,paper,title,state,message,release)
                           VALUES (1,?,?,'partial',?,'legacy-release')""", [
                (f'2501.{n:05}v1', f'Fixture {n}',
                 'Original package archived. Tar missing a valid zero-block trailer' if n <= 34
                 else 'Original package archived. needs entrypoint')
                for n in range(1, 41)
            ])
        ledger = self.ledger()
        job_id = ledger.create({'kind': 'year', 'year': 2025})
        ledger._finish({'id': job_id, 'kind': 'year'}, 'partial', 'Some papers need attention.')
        job, = ledger.status('qec')['jobs']
        self.assertEqual(job['issues'], [
            {'key': 'archive_invalid', 'count': 34}, {'key': 'entrypoint', 'count': 6},
        ])
        self.assertEqual(job['availability']['archived'], 40)
        self.assertEqual(job['availability']['archived_only'], 40)
        self.assertEqual(job['availability']['readable'], 0)
        first = ledger.items(job_id, state='issue:archive_invalid')
        last = ledger.items(job_id, state='issue:archive_invalid', offset=30)
        self.assertEqual((first['total'], len(first['results']), len(last['results'])), (34, 30, 4))
        self.assertTrue(all(row['registered'] and not row['readable'] for row in last['results']))
        self.assertEqual(ledger.items(None, 'valid zero-block trailer', state='issue:archive_invalid')['total'], 34)
        self.assertEqual(ledger.items(job_id, state='issue:entrypoint')['total'], 6)
        self.assertEqual(ledger.items(job_id, state='partial')['total'], 40)

    def test_failure_before_discovery_keeps_phase_and_multiline_diagnostic(self):
        ledger = self.ledger()
        job_id = ledger.create({'kind': 'year', 'year': 2025})
        self.client.search.side_effect = RuntimeError('Incomplete arXiv page.\nServer did not return the final row.')
        self.assertTrue(ledger.run_next())
        job, = ledger.status('qec')['jobs']
        self.assertEqual((job['state'], job['phase'], job['issue']), ('failed', 'search', 'search_incomplete'))
        self.assertEqual(job['message'], 'Incomplete arXiv page.\nServer did not return the final row.')
        self.assertEqual((job['discovered'], job['issues']), (0, []))
        self.assertEqual(ledger.items(job_id)['total'], 0)

    def test_dependency_failure_stops_before_discovery_or_download(self):
        ledger = self.ledger()
        job_id = ledger.create({'kind': 'year', 'year': 2025})
        with patch('qecgraph.store.version', side_effect=PackageNotFoundError('pylatexenc')):
            self.assertTrue(ledger.run_next())
        job, = ledger.status('qec')['jobs']
        self.assertEqual((job['id'], job['state']), (job_id, 'failed'))
        self.assertIn('Missing extraction dependency pylatexenc', job['message'])
        self.client.search.assert_not_called()
        self.client.download.assert_not_called()

    def test_refresh_preserves_reprocessed_partial_and_pinned_parser_diagnostics(self):
        ledger = self.ledger()
        job_id = ledger.create({'kind': 'year', 'year': 2025})
        paper = '2501.01234v1'
        with ledger.connect(write=True) as db:
            db.execute("""INSERT INTO items (job,paper,title,state,message,sha256,release)
                       VALUES (?,?,?,'partial',?,?,'earlier-release')""",
                       (job_id, paper, 'Fixture', 'Original package archived. needs entrypoint', DIGEST))
        ledger._finish({'id': job_id, 'kind': 'year'}, 'partial', 'Some papers need attention.')
        material = {'status': 'parse_failed', 'processing_completed': False, 'source_version_conflict': False,
                    'source_version_id': 'source:kept', 'reason': 'Structural extraction is partial; see diagnostics',
                    'diagnostics': [{'code': 'missing_include', 'message': 'Included file differs.'}]}
        with patch.object(ledger, '_published_materials', return_value=({DIGEST: material}, 'repaired-release')) as read:
            ledger._refresh_partials({'id': job_id})
            result, = ledger.items(job_id, state='issue:parse_failed')['results']
            read.assert_called_with('repaired-release')
        self.assertEqual(result['state'], 'partial')
        self.assertEqual(result['release'], 'repaired-release')
        self.assertEqual(result['message'], material['reason'])
        self.assertTrue(result['registered'])
        self.assertTrue(result['readable'])
        self.assertEqual(result['diagnostics'], material['diagnostics'])
        self.client.search.assert_not_called()
        self.client.download.assert_not_called()

    def test_paused_task_explains_its_batch_limit(self):
        ledger = self.ledger()
        job_id = ledger.create({'kind': 'year', 'year': 2025})
        ledger._phase({'id': job_id}, 'download', '2501.01234v1')
        ledger._finish({'id': job_id, 'kind': 'year'}, 'paused', 'Batch limit reached')
        job, = ledger.status('qec')['jobs']
        self.assertEqual((job['issue'], job['phase'], job['current']),
                         ('batch_limit', 'download', '2501.01234v1'))

    def test_truncating_parser_diagnostics_keeps_errors_ahead_of_warnings(self):
        ledger = self.ledger()
        job_id = ledger.create({'kind': 'year', 'year': 2025})
        with ledger.connect(write=True) as db:
            db.execute("""INSERT INTO items (job,paper,state,sha256,release)
                          VALUES (?,'2501.01234v1','partial',?,'parser-release')""", (job_id, DIGEST))
        warnings = [{'severity': 'warning', 'message': f'Warning {index}'} for index in range(35)]
        errors = [{'severity': 'error', 'message': 'Missing include'},
                  {'severity': 'error', 'message': 'Incomplete structure'}]
        material = {'diagnostics': [*warnings, *errors]}
        with patch.object(ledger, '_published_materials', return_value=({DIGEST: material}, 'parser-release')):
            result, = ledger.items(job_id)['results']
        self.assertEqual(result['diagnostics'], errors + warnings[:28])
        self.assertEqual(result['diagnostics_omitted'], 7)

    def test_archive_entry_and_encoding_failures_get_specific_categories(self):
        self.assertEqual(_paper_issue('partial', 'No readable TeX document entry', 'needs_entrypoint', 'publish'),
                         'no_tex_entry')
        self.assertEqual(_paper_issue('partial', 'Unsupported encoding', 'parse_failed', 'publish'), 'encoding')
        self.assertEqual(_paper_issue('partial', '', 'unsupported_encoding', 'publish'), 'encoding')
