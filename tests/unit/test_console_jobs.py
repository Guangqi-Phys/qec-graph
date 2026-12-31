import hashlib
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from qecgraph.console import jobs


NOW = datetime(2025, 1, 15, 10, 30, tzinfo=UTC)
TEX = b'\\documentclass{article}\n\\begin{document}Synthetic QEC source\\end{document}\n'


def paper(identifier, published, updated=None):
    return {'id': identifier, 'title': 'Test paper ' + identifier, 'authors': ['Example Author'],
            'published': published.isoformat(), 'updated': (updated or published).isoformat()}


class FakeArxiv:
    def __init__(self):
        self.feeds = {}
        self.searches = []
        self.downloads = []
        self.failing_pages = set()
        self.failing_downloads = set()

    def search(self, scope, start, end, offset, limit):
        self.searches.append((scope, start, end, offset, limit))
        if (scope, offset) in self.failing_pages:
            raise RuntimeError('Temporary Atom error')
        rows = sorted((row for row in self.feeds.get(scope, [])
                       if start <= datetime.fromisoformat(row['published']) < end),
                      key=lambda row: row['published'])
        return rows[offset:offset + limit], len(rows)

    def download(self, identifier):
        self.downloads.append(identifier)
        if identifier in self.failing_downloads:
            raise OSError('Source is temporarily unavailable')
        return TEX + f'% Source {identifier}\n'.encode()


class FakePublisher:
    def __init__(self):
        self.imports = []
        self.interrupt = False

    def import_papers(self, batch):
        if self.interrupt:
            raise KeyboardInterrupt
        self.imports.extend(batch)
        return {identifier: {'status': 'imported', 'release': 'release-' + identifier,
                             'sha256': hashlib.sha256(raw).hexdigest()}
                for identifier, _, raw in batch}


class ConsoleJobTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.client = FakeArxiv()
        self.publisher = FakePublisher()
        self.now = NOW
        self.ledger = self.open_ledger()

    def open_ledger(self):
        return jobs.Ledger(self.directory, self.publisher, self.client, clock=lambda: self.now)

    def job(self, identifier, scope='qec'):
        return next(job for job in self.ledger.status(scope)['jobs'] if job['id'] == identifier)

    def test_earliest_year_and_empty_year_are_reported(self):
        first = self.ledger.status('qec')['first_year']
        self.assertEqual(first, 1991)
        with self.assertRaises(ValueError):
            self.ledger.create({'kind': 'year', 'year': first - 1})
        job = self.ledger.create({'kind': 'year', 'year': first})
        self.ledger.run_next()
        self.assertEqual(self.job(job)['state'], 'complete')
        self.assertEqual(self.job(job)['discovered'], 0)
        self.assertEqual(self.client.searches[0][1:3], (datetime(1991, 1, 1, tzinfo=UTC),
                                                         datetime(1992, 1, 1, tzinfo=UTC)))

    def test_year_byte_target_flushes_without_consuming_unprocessed_items(self):
        start = datetime(2024, 1, 1, tzinfo=UTC)
        rows = [paper(f'2401.{i:05d}v1', start + timedelta(days=i)) for i in range(1, 26)]
        self.client.feeds['qec'] = rows
        job = self.ledger.create({'kind': 'year', 'year': 2024, 'cap': 22})
        with patch.object(self.publisher, 'import_papers', wraps=self.publisher.import_papers) as publish:
            self.ledger.run_next()
            self.assertEqual([len(c.args[0]) for c in publish.call_args_list], [20, 2])
            self.assertEqual(self.job(job)['state'], 'paused')
            self.ledger.action(job, 'resume', cap=3)
            with patch.object(jobs, 'PUBLICATION_BYTE_TARGET', 1):
                self.ledger.run_next()
            self.assertEqual([len(c.args[0]) for c in publish.call_args_list[2:]], [1, 1, 1])
        self.assertEqual(self.client.downloads, [r['id'] for r in rows])
        self.assertEqual(self.job(job)['imported'], 25)
        self.assertEqual(self.job(job)['state'], 'complete')

    def test_year_pause_and_resume_use_the_saved_page_position(self):
        start = datetime(2024, 1, 1, tzinfo=UTC)
        rows = [paper(f'2401.{i:05d}v1', start + timedelta(days=i)) for i in range(1, 4)]
        self.client.feeds['qec'] = rows
        request = {'kind': 'year', 'year': 2024, 'cap': 1}
        job = self.ledger.create(request)
        with patch.object(jobs, 'PAGE', 2):
            self.assertTrue(self.ledger.run_next())
            self.assertEqual(self.job(job)['state'], 'paused')
            self.assertEqual(self.client.downloads, [rows[0]['id']])
            with self.assertRaises(ValueError):
                self.ledger.create(request)
            self.ledger = self.open_ledger()
            self.ledger.action(job, 'resume', cap=2)
            self.assertTrue(self.ledger.run_next())
        self.assertEqual(self.job(job)['state'], 'complete')
        self.assertEqual([call[3] for call in self.client.searches], [0, 2])
        self.assertEqual(self.client.searches[0][1:3], (start, datetime(2025, 1, 1, tzinfo=UTC)))
        self.assertEqual(self.client.downloads, [row['id'] for row in rows])
        self.assertEqual(self.job(job)['imported'], 3)
        self.assertIsNone(self.ledger.status('qec')['checkpoint'])

    def test_dense_query_is_split_at_a_shared_utc_minute_boundary(self):
        start = datetime(2025, 1, 2, tzinfo=UTC)
        midpoint = start + timedelta(hours=12)
        end = start + timedelta(days=1)
        left = [paper(f'2501.{i:05d}v1', start + timedelta(seconds=i)) for i in range(1, 502)]
        right = [paper(f'2501.{i:05d}v1', midpoint + timedelta(seconds=i - 502)) for i in range(502, 1002)]
        self.client.feeds['qec'] = [*left, *right]
        job = self.ledger.create({'kind': 'range', 'start': '2025-01-02', 'end': '2025-01-02', 'cap': 1})
        self.assertTrue(self.ledger.run_next())
        self.assertEqual(self.job(job)['state'], 'paused')
        self.assertEqual([call[1:4] for call in self.client.searches], [(start, end, 0), (start, midpoint, 0)])
        with self.ledger.connect() as db:
            windows = db.execute('SELECT start,end FROM windows WHERE job=? ORDER BY start', (job,)).fetchall()
        self.assertEqual([tuple(datetime.fromisoformat(point) for point in row) for row in windows],
                         [(start, midpoint), (midpoint, end)])
        self.assertEqual(right[0]['published'], midpoint.isoformat())
        self.assertEqual(self.client.downloads, [left[0]['id']])

    def test_search_failure_keeps_the_saved_offset_for_retry(self):
        year = datetime(2024, 1, 1, tzinfo=UTC)
        rows = [paper(f'2401.{i:05d}v1', year + timedelta(days=i)) for i in range(1, 4)]
        self.client.feeds['qec'] = rows
        self.client.failing_pages.add(('qec', 2))
        job = self.ledger.create({'kind': 'year', 'year': 2024, 'cap': 3})
        with patch.object(jobs, 'PAGE', 2):
            self.assertTrue(self.ledger.run_next())
            self.assertEqual(self.job(job)['state'], 'failed')
            self.assertIn('Temporary Atom error', self.job(job)['message'])
            self.assertEqual(self.job(job)['imported'], 2)
            self.client.failing_pages.clear()
            self.ledger.action(job, 'resume')
            self.assertTrue(self.ledger.run_next())
        self.assertEqual(self.job(job)['state'], 'complete')
        self.assertEqual([call[3] for call in self.client.searches], [0, 2, 2])
        self.assertEqual(self.client.downloads, [row['id'] for row in rows])

    def test_live_checkpoint_waits_until_failed_download_is_recovered(self):
        first = paper('2501.00001v1', self.now - timedelta(days=1))
        self.client.feeds['qec'] = [first]
        job = self.ledger.create({'kind': 'live'})
        self.assertTrue(self.ledger.run_next())
        checkpoint = self.ledger.status('qec')['checkpoint']
        self.assertEqual(datetime.fromisoformat(checkpoint), NOW)
        self.assertEqual(self.client.searches[0][1:3], (NOW - timedelta(days=7), NOW))
        self.assertEqual(self.job(job)['state'], 'complete')
        self.now += timedelta(days=2)
        failed = paper('2501.00002v1', self.now - timedelta(days=1))
        recovered = paper('2501.00003v1', self.now - timedelta(hours=6))
        self.client.feeds['qec'] += [failed, recovered]
        self.client.failing_downloads.add(failed['id'])
        new_job = self.ledger.create({'kind': 'live'})
        self.assertTrue(self.ledger.run_next())
        self.assertEqual(self.client.searches[-1][1:3], (NOW - timedelta(days=3), self.now))
        self.assertEqual(self.job(new_job)['state'], 'partial')
        self.assertEqual(self.ledger.status('qec')['checkpoint'], checkpoint)
        self.assertEqual(self.job(new_job)['skipped'], 1)
        self.assertEqual(self.job(new_job)['imported'], 1)
        self.assertEqual(self.job(new_job)['failed'], 1)
        self.client.failing_downloads.clear()
        self.ledger.action(new_job, 'resume')
        self.assertTrue(self.ledger.run_next())
        self.assertEqual(self.job(new_job)['state'], 'complete')
        self.assertEqual(datetime.fromisoformat(self.ledger.status('qec')['checkpoint']), self.now)
        self.assertEqual(self.client.downloads, [first['id'], failed['id'], recovered['id'], failed['id']])

    def test_interruption_after_source_download_recovers_without_redownload(self):
        source = paper('2501.00001v1', self.now - timedelta(days=1))
        self.client.feeds['qec'] = [source]
        self.publisher.interrupt = True
        job = self.ledger.create({'kind': 'live'})
        with self.assertRaises(KeyboardInterrupt):
            self.ledger.run_next()
        self.assertEqual(self.job(job)['state'], 'running')
        self.assertIsNone(self.ledger.status('qec')['checkpoint'])
        self.ledger = self.open_ledger()
        self.assertEqual(self.job(job)['state'], 'paused')
        self.publisher.interrupt = False
        self.ledger.action(job, 'resume')
        self.assertTrue(self.ledger.run_next())
        self.assertEqual(self.job(job)['state'], 'complete')
        self.assertEqual(self.client.downloads, [source['id']])
        self.assertEqual(len(self.client.searches), 1)
        self.assertEqual(self.publisher.imports[0][0:2], (source['id'], source['id'] + '.tex'))
        self.assertEqual(self.publisher.imports[0][2], TEX + b'% Source 2501.00001v1\n')

    def test_scopes_keep_separate_checkpoints_and_deduplicate_exact_versions(self):
        published = self.now - timedelta(days=2)
        first = paper('2501.00001v1', published)
        revised = paper('2501.00001v2', published, published + timedelta(days=1))
        unique = paper('2501.00002v1', published + timedelta(hours=2))
        self.client.feeds = {'qec': [first], 'quant-ph': [first, unique], 'all': [revised, unique]}
        checkpoints = {}
        job_ids = {}
        for scope in ('qec', 'quant-ph', 'all'):
            self.assertIsNone(self.ledger.status(scope)['checkpoint'])
            job_ids[scope] = self.ledger.create({'kind': 'live', 'scope': scope})
            self.assertTrue(self.ledger.run_next())
            checkpoints[scope] = self.now
            self.assertEqual(self.job(job_ids[scope], scope)['state'], 'complete')
            self.now += timedelta(days=1)
        for scope, end in checkpoints.items():
            self.assertEqual(datetime.fromisoformat(self.ledger.status(scope)['checkpoint']), end)
        self.assertEqual(self.job(job_ids['quant-ph'], 'quant-ph')['skipped'], 1)
        self.assertEqual(self.job(job_ids['all'], 'all')['skipped'], 1)
        self.assertEqual([call[0] for call in self.client.searches], ['qec', 'quant-ph', 'all'])
        self.assertEqual(self.client.downloads, [first['id'], unique['id'], revised['id']])


if __name__ == '__main__':
    unittest.main()
