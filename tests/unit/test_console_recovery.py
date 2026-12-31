from datetime import timedelta
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from qecgraph.console import jobs
from qecgraph.console.arxiv import ArxivError
from qecgraph.console.ingest import Ingest
from qecgraph.console.server import Application
from qecgraph.llm.config import DEFAULT_MODEL
from qecgraph.workspace import Workspace
from tests.unit.test_console_jobs import FakeArxiv, FakePublisher, NOW, TEX, paper


class ConsoleRecoveryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.client = FakeArxiv()
        self.publisher = FakePublisher()
        self.ledger = self.open_ledger()
        self.papers = [paper(f'2501.{index:05d}v1', NOW - timedelta(days=5 - index)) for index in range(1, 5)]
        self.ids = [row['id'] for row in self.papers]

    def open_ledger(self):
        return jobs.Ledger(self.root / 'tasks', self.publisher, self.client, clock=lambda: NOW)

    def create(self, scope='qec', cap=10):
        return self.ledger.create({'kind': 'live', 'scope': scope, 'cap': cap})

    def status(self, job):
        return next(row for row in self.ledger.status('qec')['jobs'] if row['id'] == job)

    def items(self, job):
        return {row['paper']: row for row in self.ledger.items(job)['results']}

    @patch('qecgraph.console.ai.which', return_value='/bin/codex')
    @patch('qecgraph.llm.providers.codex.CodexProvider.complete')
    def test_ai_job_requires_new_selection_after_interruption_or_release_change(self, provider, _which):
        workspace = Workspace(self.root / 'main')
        workspace.prepare()
        config = workspace.path('qecgraph.toml')
        config.write_text(config.read_text().replace('provider = "openrouter"', 'provider = "codex"')
                          .replace(f'model = "{DEFAULT_MODEL}"', 'model = "gpt-6.2-sol"')
                          .replace('allow_source_upload = false', 'allow_source_upload = true'))
        release = workspace.ingest_raw([('one.tex', TEX)])['release_id']
        self.publisher = Ingest(workspace.root)
        self.ledger = self.open_ledger()
        app = Application(self.ledger, workspace.path('machine'))
        body = {'kind': 'ai', 'dataset': 'main', 'release': release, 'sha256': sha256(TEX).hexdigest()}
        first = app.post('/api/jobs', body)['job']
        with self.assertRaisesRegex(ValueError, 'active task'):
            app.post('/api/jobs', body)
        self.ledger = self.open_ledger()
        self.assertEqual(self.status(first)['state'], 'failed')
        self.assertEqual(self.ledger.items(first)['results'][0]['issue'], 'ai')
        with self.assertRaisesRegex(ValueError, 'current paper'):
            self.ledger.action(first, 'resume')
        self.assertFalse(self.ledger.run_next())
        second = Application(self.ledger, workspace.path('machine')).post('/api/jobs', body)['job']
        workspace.ingest_raw([('two.tex', TEX + b'\n% another paper')])
        self.assertTrue(self.ledger.run_next())
        self.assertEqual(self.status(second)['state'], 'failed')
        self.assertIn('release changed', self.status(second)['message'])
        self.assertEqual(self.ledger.items(None)['total'], 0)
        provider.assert_not_called()

    def test_cross_page_duplicate_is_rechecked_without_a_duplicate_download(self):
        self.client.feeds['qec'] = self.papers[:3]
        search = self.client.search

        def moving_page(scope, start, end, offset, limit):
            result = search(scope, start, end, offset, limit)
            return ([self.papers[1]], 3) if len(self.client.searches) == 2 else result

        job = self.create()
        with patch.object(jobs, 'PAGE', 2), patch.object(self.client, 'search', side_effect=moving_page):
            self.ledger.run_next()
        self.assertEqual([call[3] for call in self.client.searches], [0, 2, 0, 2])
        self.assertEqual(self.status(job)['state'], 'complete')
        self.assertEqual(self.client.downloads, self.ids[:3])

    def test_unstable_total_is_bounded_and_resume_collects_the_new_results(self):
        self.client.feeds['qec'] = self.papers
        search = self.client.search

        def changing_total(scope, start, end, offset, limit):
            rows, total = search(scope, start, end, offset, limit)
            return rows, total if offset else total - 1

        job = self.create()
        with patch.object(jobs, 'PAGE', 2):
            with patch.object(self.client, 'search', side_effect=changing_total):
                self.ledger.run_next()
            self.assertEqual(self.status(job)['state'], 'failed')
            self.assertIsNone(self.ledger.status('qec')['checkpoint'])
            self.assertEqual([call[3] for call in self.client.searches], [0, 2] * 3)
            self.ledger.action(job, 'resume')
            self.ledger.run_next()
        self.assertEqual(self.status(job)['state'], 'complete')
        self.assertEqual(self.client.downloads, self.ids)

    def test_short_page_keeps_cursor_and_unseen_time_unconfirmed(self):
        self.client.feeds['qec'] = self.papers[:3]
        search = self.client.search

        def short_page(scope, start, end, offset, limit):
            rows, total = search(scope, start, end, offset, limit)
            return ([] if offset else rows), total

        job = self.create()
        with patch.object(jobs, 'PAGE', 2):
            with patch.object(self.client, 'search', side_effect=short_page):
                self.ledger.run_next()
            status = self.status(job)
            self.assertEqual(status['state'], 'failed')
            cutoff = jobs.stamp(jobs.parse(self.papers[1]['published']))
            self.assertEqual(status['coverage'], [
                {'start': status['start'], 'end': cutoff, 'state': 'complete'},
                {'start': cutoff, 'end': status['end'], 'state': 'pending'},
            ])
            self.ledger.action(job, 'resume')
            self.ledger.run_next()
        self.assertEqual([call[3] for call in self.client.searches], [0, 2, 2])
        self.assertEqual(self.status(job)['state'], 'complete')

    def test_pending_item_reuses_an_import_completed_by_another_task(self):
        self.client.feeds = {'qec': self.papers[:2], 'quant-ph': [self.papers[1]]}
        first = self.create(cap=1)
        later = self.create(scope='quant-ph')
        handler = self.publisher.import_papers

        def identified(batch):
            return {key: {**value, 'source_version_id': 'source:' + key} for key, value in handler(batch).items()}

        with patch.object(self.publisher, 'import_papers', side_effect=identified):
            self.ledger.run_next()
            self.assertEqual(self.items(first)[self.ids[1]]['state'], 'waiting')
            self.ledger.run_next()
            self.assertEqual(self.status(later)['state'], 'complete')
            self.ledger.action(first, 'resume')
            self.ledger.run_next()
        item = self.items(first)[self.ids[1]]
        self.assertEqual((item['state'], item['source_version_id']), ('skipped', 'source:' + self.ids[1]))
        self.assertEqual(self.client.downloads, self.ids[:2])

    def test_missing_import_result_fails_once_and_registered_partial_is_not_resubmitted(self):
        self.client.feeds['qec'] = self.papers[:3]
        job = self.create()
        handler = self.publisher.import_papers

        def incomplete(batch):
            result = handler(batch)
            result[self.ids[0]].update(status='partial', registered=True)
            result.pop(self.ids[1])
            return result

        with patch.object(self.publisher, 'import_papers', side_effect=incomplete) as import_papers:
            self.ledger.run_next()
            import_papers.assert_called_once()
        self.assertEqual(self.status(job)['state'], 'partial')
        self.assertEqual(self.items(job)[self.ids[1]]['state'], 'failed')
        self.assertIn('no valid result', self.items(job)[self.ids[1]]['message'])
        self.assertFalse(self.ledger._staging_path(job, self.ids[0]).exists())
        self.ledger.action(job, 'resume')
        self.ledger.run_next()
        self.assertEqual([package[0] for package in self.publisher.imports], self.ids[:3] + [self.ids[1]])
        self.assertEqual(self.client.downloads, self.ids[:3])

    def test_rate_limit_stops_batch_and_resume_uses_staged_source(self):
        self.client.feeds['qec'] = self.papers[:3]
        job = self.create()
        download = self.client.download

        def rate_limited(identifier):
            if identifier == self.ids[1]:
                raise ArxivError('Rate limited', status=429, retryable=True)
            return download(identifier)

        with patch.object(self.client, 'download', side_effect=rate_limited) as request:
            self.ledger.run_next()
            self.assertEqual([call.args[0] for call in request.call_args_list], self.ids[:2])
        self.assertEqual(self.status(job)['state'], 'failed')
        self.assertEqual({item['state'] for item in self.items(job).values()}, {'waiting'})
        self.assertEqual(self.publisher.imports, [])
        self.assertTrue(self.ledger._staging_path(job, self.ids[0]).exists())
        self.ledger.action(job, 'resume')
        self.ledger.run_next()
        self.assertEqual(self.client.downloads, self.ids[:3])

    def test_pause_defers_publication_and_cancel_cleans_managed_staging(self):
        self.client.feeds['qec'] = self.papers[:2]
        job = self.create()
        download = self.client.download

        def pause_during_download(identifier):
            self.ledger.action(job, 'pause')
            return download(identifier)

        with patch.object(self.client, 'download', side_effect=pause_during_download):
            self.ledger.run_next()
        status = self.status(job)
        self.assertEqual(status['state'], 'paused')
        cutoff = jobs.stamp(jobs.parse(self.papers[0]['published']))
        self.assertEqual(status['coverage'], [
            {'start': status['start'], 'end': cutoff, 'state': 'complete'},
            {'start': cutoff, 'end': status['end'], 'state': 'pending'},
        ])
        self.assertEqual(self.publisher.imports, [])
        path = self.ledger._staging_path(job, self.ids[0])
        self.assertTrue(path.exists())
        self.ledger.action(job, 'cancel')
        self.assertFalse(path.exists())

    def test_already_committed_workspace_publication_survives_ledger_interruption(self):
        self.client.feeds['qec'] = self.papers[:1]
        self.publisher = Ingest(self.root / 'workspace')
        self.ledger = self.open_ledger()
        job = self.create()
        publisher = self.publisher.import_papers

        def interrupted_after_publish(batch, **kwargs):
            result = publisher(batch, **kwargs)
            self.assertEqual(result[self.ids[0]]['status'], 'imported')
            raise KeyboardInterrupt

        with patch.object(self.publisher, 'import_papers', side_effect=interrupted_after_publish):
            with self.assertRaises(KeyboardInterrupt):
                self.ledger.run_next()
        self.ledger = self.open_ledger()
        self.ledger.action(job, 'resume')
        with patch.object(self.publisher, 'import_papers') as publish:
            self.ledger.run_next()
            publish.assert_not_called()
        row = self.items(job)[self.ids[0]]
        self.assertEqual(row['state'], 'imported')
        self.assertIsNotNone(row['source_version_id'])
        self.assertEqual(self.client.downloads, self.ids[:1])

    def test_arxiv_metadata_preserves_author_boundaries_across_resume(self):
        self.papers[1]['authors'] = ['Surname, Given', 'Another Author']
        self.client.feeds['qec'] = self.papers[:2]
        self.publisher = Ingest(self.root / 'workspace')
        self.ledger = self.open_ledger()
        job = self.create(cap=1)
        with patch.object(Workspace, 'ingest_raw', side_effect=ValueError('Fixture publication failure')):
            self.ledger.run_next()
        self.assertEqual(self.status(job)['state'], 'paused')
        self.ledger = self.open_ledger()
        self.ledger.action(job, 'resume', cap=2)
        with patch.object(Workspace, 'ingest_raw', side_effect=ValueError('Fixture publication failure')) as ingest:
            self.ledger.run_next()
        metadata = ingest.call_args.kwargs['arxiv_submissions']
        self.assertEqual(metadata, {row['id'] + '.tex': row for row in self.papers[:2]})
        self.assertEqual(self.client.downloads, self.ids[:2])

    def test_legacy_authors_string_is_not_forwarded_as_arxiv_metadata(self):
        self.publisher = Ingest(self.root / 'workspace')
        self.ledger = self.open_ledger()
        job = self.create()
        with self.ledger.connect(write=True) as db:
            db.execute('UPDATE windows SET total=0 WHERE job=?', (job,))
            db.execute('INSERT INTO items(job,paper,title,authors) VALUES(?,?,?,?)',
                       (job, self.ids[0], 'Fixture title', 'Surname, Given, Another Author'))
        with patch.object(Workspace, 'ingest_raw', side_effect=ValueError('Fixture publication failure')) as ingest:
            self.ledger.run_next()
        ingest.assert_called_once()
        self.assertNotIn('arxiv_submissions', ingest.call_args.kwargs)

    def test_old_task_does_not_skip_an_archive_missing_from_the_current_workspace(self):
        self.client.feeds['qec'] = self.papers[:1]
        self.client.feeds['quant-ph'] = self.papers[:1]
        self.publisher = Ingest(self.root / 'original')
        self.ledger = self.open_ledger()
        first = self.create()
        self.ledger.run_next()
        self.assertEqual(self.status(first)['state'], 'complete')

        self.publisher = Ingest(self.root / 'replacement')
        self.ledger = self.open_ledger()
        Workspace(self.publisher.workspace).ingest_raw([('unrelated.tex', TEX + b'\n% unrelated')])
        second = self.create(scope='quant-ph')
        self.ledger.run_next()
        item = self.items(second)[self.ids[0]]
        self.assertEqual(item['state'], 'imported')
        state, release = Workspace(self.publisher.workspace).registry.read()
        self.assertEqual(item['release'], release)
        self.assertIn(item['sha256'], state['materials'])
        self.assertEqual(self.client.downloads, [self.ids[0], self.ids[0]])

    def test_legacy_schema_and_raw_orphans_are_recovered(self):
        directory = self.root / 'legacy'
        directory.mkdir()
        old_schema = jobs._SCHEMA.replace(', source_version_id TEXT', '').replace(
            ', restarts INTEGER NOT NULL DEFAULT 0', '').replace(', arxiv_metadata TEXT', '')
        with sqlite3.connect(directory / 'tasks.sqlite3') as db:
            db.executescript(old_schema)
            start = jobs.stamp(NOW - timedelta(days=7))
            end = jobs.stamp(NOW)
            db.execute("INSERT INTO jobs(id,scope,kind,start,end,created,changed,state,cap) VALUES"
                       "(1,'qec','live',?,?,?,?,'running',10)", (start, end, end, end))
            db.execute('INSERT INTO windows(job,start,end,pos,total) VALUES(1,?,?,1,2)', (start, end))
            db.execute('INSERT INTO items(job,paper,title) VALUES(1,?,?)', (self.ids[0], 'First paper'))
        staged = directory / f'pending-1-{sha256(self.ids[0].encode()).hexdigest()}'
        staged.write_bytes(TEX)
        stray = directory / ('pending-9-' + 'a' * 64)
        temporary = directory / ('.' + staged.name + 'abc123de')
        foreign = directory / 'other.txt'
        for path in (stray, temporary, foreign):
            path.write_bytes(b'fixture')
        self.client.feeds['qec'] = self.papers[:2]
        self.ledger = jobs.Ledger(directory, self.publisher, self.client, clock=lambda: NOW)
        self.assertIsNone(self.items(1)[self.ids[0]]['source_version_id'])
        with self.ledger.connect() as db:
            self.assertIsNone(db.execute('SELECT arxiv_metadata FROM items').fetchone()[0])
        self.assertTrue(staged.exists() and foreign.exists())
        self.assertFalse(stray.exists() or temporary.exists())
        self.ledger.action(1, 'resume')
        self.ledger.run_next()
        self.assertEqual(self.status(1)['state'], 'complete')
        self.assertEqual([call[3] for call in self.client.searches], [0])
        self.assertEqual(self.client.downloads, self.ids[1:2])
        self.assertFalse(staged.exists())

    def test_calendar_distinguishes_searched_empty_and_unqueried_windows(self):
        job = self.create()
        status = self.status(job)
        cutoff = jobs.stamp(NOW - timedelta(days=3))
        with self.ledger.connect(write=True) as db:
            db.execute('UPDATE windows SET end=?,total=0 WHERE job=?', (cutoff, job))
            db.execute('INSERT INTO windows(job,start,end) VALUES(?,?,?)', (job, cutoff, status['end']))
        self.assertEqual(self.status(job)['coverage'], [
            {'start': status['start'], 'end': cutoff, 'state': 'complete'},
            {'start': cutoff, 'end': status['end'], 'state': 'pending'},
        ])

    def test_complete_window_limits_failed_and_partial_papers_to_their_utc_minute(self):
        failed_at = jobs.parse(self.papers[1]['published'])
        self.papers[2] = paper(self.ids[2], failed_at + timedelta(seconds=25))
        self.client.feeds['qec'] = self.papers
        job = self.create()
        publish = self.publisher.import_papers

        def with_issues(batch):
            result = publish(batch)
            result[self.ids[1]].update(status='failed')
            result[self.ids[2]].update(status='partial')
            return result

        with patch.object(self.publisher, 'import_papers', side_effect=with_issues):
            self.ledger.run_next()
        status = self.status(job)
        issue_start = jobs.stamp(failed_at)
        issue_end = jobs.stamp(failed_at + timedelta(minutes=1))
        self.assertEqual(status['state'], 'partial')
        self.assertEqual(self.items(job)[self.ids[3]]['state'], 'imported')
        self.assertEqual(status['coverage'], [
            {'start': status['start'], 'end': issue_start, 'state': 'complete'},
            {'start': issue_start, 'end': issue_end, 'state': 'issue'},
            {'start': issue_end, 'end': status['end'], 'state': 'complete'},
        ])
        self.assertIsNone(self.ledger.status('qec')['checkpoint'])

    def test_issue_in_incomplete_window_does_not_confirm_unseen_time(self):
        self.client.feeds['qec'] = self.papers
        self.client.failing_downloads.add(self.ids[1])
        self.client.failing_pages.add(('qec', 2))
        job = self.create()
        with patch.object(jobs, 'PAGE', 2):
            self.ledger.run_next()
        status = self.status(job)
        cutoff = jobs.stamp(jobs.parse(self.papers[1]['published']))
        self.assertEqual(status['state'], 'failed')
        self.assertEqual(status['coverage'], [
            {'start': status['start'], 'end': cutoff, 'state': 'complete'},
            {'start': cutoff, 'end': status['end'], 'state': 'pending'},
        ])
        self.assertIsNone(self.ledger.status('qec')['checkpoint'])
