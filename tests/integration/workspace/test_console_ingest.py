import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from qecgraph.console.ingest import Ingest
from qecgraph.console.jobs import Ledger
from qecgraph.core.transactions import writer_lock
from qecgraph.workspace import Workspace
from qecgraph.workspace_query import WorkspaceSession
from tests.support import enable_fixture_ai
from tests.unit.parsing.test_source_package import tar_bytes


TEX = (b'\\documentclass{article}\n\\begin{document}\n'
       b'\\section{A memory code}\nWe study a repetition decoder.\n\\end{document}\n')
TAR_GZIP = gzip.compress(tar_bytes({'paper.tex': TEX}), mtime=0)
OTHER_TEX = TEX.replace(b'repetition decoder', b'surface decoder')
TEX_GZIP = gzip.compress(OTHER_TEX, mtime=0)
PDF = b'%PDF-1.7\nA non-TeX source response\n'


class ConsoleIngestTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.target = self.root / 'workspace'

    def assert_archived_bytes(self, result, raw):
        digest = sha256(raw).hexdigest()
        self.assertEqual(result['sha256'], digest)
        self.assertEqual((self.target / 'archive' / 'blobs' / 'sha256' / digest).read_bytes(), raw)
        receipt = self.target / 'archive' / 'receipts' / (result['receipt_id'] + '.json')
        self.assertEqual(json.loads(receipt.read_bytes())['size_bytes'], len(raw))

    def test_pinned_submission_refresh_checks_version_and_preserves_conflicts(self):
        workspace = Workspace(self.target)
        name = 'quant-ph_9605021v1.tex'
        entry = {'id': 'quant-ph/9605021v1', 'title': 'A Memory Code', 'authors': ['A. Example'],
                 'published': '1996-05-03T09:00:00+00:00', 'updated': '1996-05-03T09:00:00+00:00'}
        first = workspace.ingest_raw([(name, TEX)], arxiv_submissions={name: entry})
        digest = first['inputs'][0]['archive_sha256']
        receipts = set(workspace.path('archive/receipts').iterdir())
        for change in ({'id': 'quant-ph/9605021v2'}, {'authors': 'A. Example'},
                       {'updated': '1996-05-01T09:00:00+00:00'}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'arXiv'):
                workspace.reprocess_raw([digest], refresh=True, arxiv_submissions={name: entry | change})
            self.assertEqual(workspace.registry.read()[1], first['release_id'])
        alternate = entry | {'title': 'Alternate Title'}
        for _ in range(2):
            _, materials = workspace.reprocess_raw([digest], refresh=True, arxiv_submissions={name: alternate})
            self.assertEqual(materials[digest]['arxiv_submissions'], [entry, alternate])
        self.assertEqual(set(workspace.path('archive/receipts').iterdir()), receipts)
        self.assertTrue(workspace.validate()['passed'])

    def manifest(self, rows):
        directory = self.root / 'samples'
        directory.mkdir(exist_ok=True)
        manifest = directory / 'manifest.json'
        manifest.write_text(json.dumps({'samples': rows}), encoding='utf-8')
        return manifest

    def sample(self, name, raw, identifier, kind):
        directory = self.root / 'samples' / 'packages'
        directory.mkdir(parents=True, exist_ok=True)
        (directory / name).write_bytes(raw)
        return {'title': name, 'package': f'packages/{name}', 'arxiv_id': identifier, 'format': kind,
                'sha256': sha256(raw).hexdigest(), 'size_bytes': len(raw)}

    def test_fresh_workspace_publishes_tar_and_single_tex_gzip_with_original_bytes(self):
        target = Ingest(self.target)
        results = target.import_papers([
            ('2401.00001v1', 'arXiv-2401.00001v1.tar.gz', TAR_GZIP),
            ('quant-ph/9605021v1', 'arXiv-quant-ph_9605021v1.tex.gz', TEX_GZIP),
        ])
        release, = {row['release'] for row in results.values()}
        workspace = Workspace(self.target)
        state, current = workspace.registry.read()
        self.assertEqual(release, current)
        self.assertEqual(len(state['materials']), 2)
        self.assertEqual(len(state['versions']), 2)
        self.assertFalse((self.target / 'human').exists())
        session = WorkspaceSession(self.target / 'machine', release, profile='research')
        for identifier, raw, text, kind in (
            ('2401.00001v1', TAR_GZIP, TEX, 'tar.gz'),
            ('quant-ph/9605021v1', TEX_GZIP, OTHER_TEX, 'gzip_tex'),
        ):
            with self.subTest(identifier=identifier):
                result = results[identifier]
                self.assertEqual(result['status'], 'imported', result)
                self.assertTrue(result['registered'] and result['readable'])
                self.assert_archived_bytes(result, raw)
                self.assertEqual(state['materials'][result['sha256']]['format'], kind)
                version = result['source_version_id']
                self.assertEqual(session.source_snapshot_id(version), result['snapshot_id'])
                graph, snapshot, _ = workspace.registry.source_graph(version, release)
                self.assertEqual((snapshot / 'sources' / graph['entry']).read_bytes(), text)

    def test_legacy_doc_entry_publishes_without_rewriting_source(self):
        text = TEX.replace(b'\\documentclass', b'\\documentstyle')
        archive = tar_bytes({'legacy.doc': text, 'notes.doc': b'\xd0\xcf\x11\xe0\0'})
        identifier = 'quant-ph/9808001v1'
        result = Ingest(self.target).import_papers([(identifier, 'source.tar', archive)])[identifier]
        self.assertEqual(result['status'], 'imported', result)
        workspace = Workspace(self.target)
        graph, snapshot, _ = workspace.registry.source_graph(result['source_version_id'], result['release'])
        self.assertEqual(graph['entry'], 'legacy.doc')
        self.assertEqual((snapshot / 'sources' / 'legacy.doc').read_bytes(), text)
        self.assert_archived_bytes(result, archive)

    def test_retry_after_failed_publish_reuses_only_exact_unpublished_receipts(self):
        ingest = Ingest(self.target)
        first = ('quant-ph/9702029v2', 'quant-ph_9702029v2.gz', TEX_GZIP)
        second = ('quant-ph/9702031v2', 'quant-ph_9702031v2.gz', TEX_GZIP)
        with patch.object(Workspace, '_publish_raw', side_effect=ValueError('Tools changed before publication')):
            self.assertEqual(ingest.import_papers([first])[first[0]]['status'], 'failed')
        receipts = self.target / 'archive' / 'receipts'
        previous, = receipts.iterdir()
        result = ingest.import_papers([first, second])
        self.assertEqual(result[first[0]]['status'], 'imported')
        self.assertEqual(result[first[0]]['receipt_id'], previous.stem)
        self.assertNotEqual(result[second[0]]['receipt_id'], previous.stem)
        self.assertEqual(len(list(receipts.iterdir())), 2)
        self.assert_archived_bytes(result[first[0]], TEX_GZIP)
        self.assert_archived_bytes(result[second[0]], TEX_GZIP)

    def test_existing_workspace_ignores_inbox_and_claims_with_a_provider_configured(self):
        workspace = Workspace(self.target)
        workspace.prepare()
        enable_fixture_ai(self.target)
        config = self.target / 'qecgraph.toml'
        original = config.read_text(encoding='utf-8')
        original = original.replace('[retrieval]\nenabled = false\nprovider = "local"',
                                    '[retrieval]\nenabled = true\nprovider = "openai_compatible"\n'
                                    'base_url = "https://example.invalid/v1"', 1)
        config.write_text(original.replace('allow_source_upload = false', 'allow_source_upload = true', 1),
                          encoding='utf-8')
        original_config = config.read_bytes()
        inbox = self.target / 'inputs'
        name = 'arXiv-2401.00001v1.tar.gz'
        pending = inbox / name
        pending.write_bytes(TEX_GZIP)
        job = inbox / '.processing' / ('a' * 32)
        job.mkdir(parents=True)
        (job / 'job.json').write_text(json.dumps({'name': name, 'claimed_at': '2025-01-01T00:00:00Z',
                                                 'keep_inputs': False}), encoding='utf-8')
        (job / 'payload').write_bytes(OTHER_TEX)
        private = self.root / 'private'
        private.mkdir()
        (private / 'personal.md').write_text('Private fixture', encoding='utf-8')
        (self.target / 'human').symlink_to(private, target_is_directory=True)

        with patch.object(Workspace, '_ai_client', side_effect=AssertionError('Model client invoked')), patch(
                'qecgraph.retrieval.external_embeddings', side_effect=AssertionError('Embedding provider invoked')):
            result = Ingest(self.target).import_papers([('2401.00001v1', name, TAR_GZIP)])['2401.00001v1']
        self.assertEqual(result['status'], 'imported', result)
        self.assertEqual(config.read_bytes(), original_config)
        self.assertEqual(pending.read_bytes(), TEX_GZIP)
        self.assertEqual((job / 'payload').read_bytes(), OTHER_TEX)
        self.assertFalse((job / 'commit.json').exists())
        self.assertEqual(list(private.iterdir()), [private / 'personal.md'])
        self.assert_archived_bytes(result, TAR_GZIP)
        self.assertEqual(set(workspace.registry.read()[0]['materials']), {result['sha256']})

    def test_sample_copy_and_pdf_control(self):
        sample = self.sample('source.tex.gz', TEX_GZIP, 'quant-ph/9605021v1', 'tex_gzip')
        control = self.sample('control.pdf', PDF, '2401.00001v1', 'pdf')
        manifest = self.manifest([sample, control])
        target = Ingest(self.target, manifest)
        self.assertEqual(target.samples(), [
            {'id': row['arxiv_id'], **{k: row[k] for k in ('size_bytes', 'title', 'sha256', 'format')}}
            for row in (sample, control)
        ])
        self.assertFalse(self.target.exists())
        output = target.import_samples([sample['arxiv_id'], control['arxiv_id'], '2401.00002v1'])
        self.assertEqual(output['2401.00002v1']['status'], 'failed')
        self.assertEqual(output[sample['arxiv_id']]['status'], 'imported', output)
        partial = output[control['arxiv_id']]
        self.assertEqual((partial['status'], partial['processing_status']), ('partial', 'unsupported_format'))
        self.assertTrue(partial['registered'])
        self.assertFalse(partial['readable'])
        self.assertEqual(partial['release'], output[sample['arxiv_id']]['release'])
        for row, raw in ((sample, TEX_GZIP), (control, PDF)):
            self.assertEqual((manifest.parent / row['package']).read_bytes(), raw)
            self.assert_archived_bytes(output[row['arxiv_id']], raw)

    def test_retry_uses_archived_bytes_with_new_entrypoint_and_respects_cap(self):
        packages = [self.sample(f'paper{i}.tar', tar_bytes({'a.tex': TEX, 'b.tex': OTHER_TEX + b' '*i}),
                                f'2401.0000{i}v1', 'tar') for i in (1, 2)]
        manifest = self.manifest(packages)
        workspace = Workspace(self.target)
        workspace.prepare()
        ingest = Ingest(self.target, manifest)
        ledger = Ledger(self.root / 'ledger', ingest, None)
        job = ledger.create({'kind': 'samples', 'ids': [r['arxiv_id'] for r in packages]})
        ledger.run_next()
        state, _ = workspace.registry.read()
        self.assertEqual({r['status'] for r in state['materials'].values()}, {'needs_entrypoint'})
        receipts = set(workspace.path('archive/receipts').iterdir())
        with workspace.path('qecgraph.toml').open('a') as config:
            config.write('\n[entrypoints]\n')
            for row in state['materials'].values():
                config.write(f'"{row["source_tree_hash"]}" = "a.tex"\n')
        with patch.object(ingest, 'import_samples', side_effect=AssertionError('unexpected original read')), \
                patch.object(Workspace, '_ai_client', side_effect=AssertionError('unexpected model call')):
            ledger.action(job, 'resume', 1)
            ledger.run_next()
            first, = ledger.status('qec')['jobs']
            self.assertEqual((first['state'], first['imported']), ('paused', 1))
            ledger.action(job, 'resume', 1)
            ledger.run_next()
        self.assertEqual(ledger.status('qec')['jobs'][0]['state'], 'complete')
        self.assertEqual(set(workspace.path('archive/receipts').iterdir()), receipts)
        self.assertTrue(workspace.validate()['passed'])
        with self.assertRaises(ValueError):
            workspace.reprocess_raw(['a'*64])

    def test_resuming_capped_job_retries_registered_partial_before_finishing(self):
        archive = tar_bytes({'a.tex': TEX, 'b.tex': OTHER_TEX})
        partial = self.sample('ambiguous.tar', archive, '2401.00001v1', 'tar')
        other = self.sample('other.tex.gz', TEX_GZIP, '2401.00002v1', 'tex_gzip')
        ingest = Ingest(self.target, self.manifest([partial, other]))
        ledger = Ledger(self.root / 'ledger', ingest, None)
        job = ledger.create({'kind': 'samples', 'ids': [partial['arxiv_id'], other['arxiv_id']], 'cap': 1})
        ledger.run_next()
        self.assertEqual(ledger.status('qec')['jobs'][0]['state'], 'paused')
        workspace = Workspace(self.target)
        state, _ = workspace.registry.read()
        tree = state['materials'][partial['sha256']]['source_tree_hash']
        with workspace.path('qecgraph.toml').open('a') as config:
            config.write(f'\n[entrypoints]\n"{tree}" = "a.tex"\n')

        ledger.action(job, 'resume', 2)
        ledger.run_next()
        status, = ledger.status('qec')['jobs']
        self.assertEqual((status['state'], status.get('imported')), ('complete', 2))
        self.assertEqual(len(list(workspace.path('archive/receipts').iterdir())), 2)

    def test_unresolved_archive_does_not_starve_remaining_capped_imports(self):
        control = self.sample('control.pdf', PDF, '2401.00001v1', 'pdf')
        other = self.sample('other.tex.gz', TEX_GZIP, '2401.00002v1', 'tex_gzip')
        ingest = Ingest(self.target, self.manifest([control, other]))
        ledger = Ledger(self.root / 'ledger', ingest, None)
        job = ledger.create({'kind': 'samples', 'ids': [control['arxiv_id'], other['arxiv_id']], 'cap': 1})
        ledger.run_next()

        with patch.object(ingest, 'reprocess', wraps=ingest.reprocess) as retry:
            ledger.action(job, 'resume')
            ledger.run_next()
            self.assertEqual(ledger.status('qec')['jobs'][0]['state'], 'paused')
            ledger.action(job, 'resume')
            ledger.run_next()
            retry.assert_called_once_with({control['arxiv_id']: control['sha256']})
        status, = ledger.status('qec')['jobs']
        self.assertEqual((status['state'], status.get('imported'), status.get('partial')), ('partial', 1, 1))

    def test_missing_registration_does_not_block_reprocessing_other_archives(self):
        archive = tar_bytes({'a.tex': TEX, 'b.tex': OTHER_TEX})
        partial = self.sample('ambiguous.tar', archive, '2401.00001v1', 'tar')
        missing = self.sample('control.pdf', PDF, '2401.00002v1', 'pdf')
        manifest = self.manifest([partial, missing])
        ingest = Ingest(self.target, manifest)
        ledger = Ledger(self.root / 'ledger', ingest, None)
        job = ledger.create({'kind': 'samples', 'ids': [partial['arxiv_id'], missing['arxiv_id']]})
        ledger.run_next()
        self.assertEqual(ledger.status('qec')['jobs'][0]['partial'], 2)

        workspace = Workspace(self.root / 'replacement')
        workspace.ingest_raw([('ambiguous.tar', archive)])
        state, _ = workspace.registry.read()
        tree = state['materials'][partial['sha256']]['source_tree_hash']
        with workspace.path('qecgraph.toml').open('a') as config:
            config.write(f'\n[entrypoints]\n"{tree}" = "a.tex"\n')
        ledger = Ledger(self.root / 'ledger', Ingest(workspace.root, manifest), None)
        ledger.action(job, 'resume')
        ledger.run_next()

        status, = ledger.status('qec')['jobs']
        self.assertEqual((status['state'], status.get('imported'), status.get('partial')), ('partial', 1, 1))
        state, _ = workspace.registry.read()
        self.assertEqual(set(state['materials']), {partial['sha256'], missing['sha256']})
        self.assertEqual(len(list(workspace.path('archive/receipts').iterdir())), 2)

    def test_tampered_and_linked_samples_are_rejected_before_publishing(self):
        sample = self.sample('source.tex.gz', TEX_GZIP, '2401.00001v1', 'tex_gzip')
        manifest = self.manifest([sample])
        path = manifest.parent / sample['package']
        path.write_bytes(bytes([TEX_GZIP[0] ^ 1]) + TEX_GZIP[1:])
        target = Ingest(self.target, manifest)
        result = target.import_samples([sample['arxiv_id']])[sample['arxiv_id']]
        self.assertEqual(result['status'], 'failed')
        self.assertIn('do not match', result['message'])
        external = self.root / 'outside.tex.gz'
        external.write_bytes(TEX_GZIP)
        path.unlink()
        path.symlink_to(external)
        self.assertEqual(target.import_samples([sample['arxiv_id']])[sample['arxiv_id']]['status'], 'failed')
        manifest = self.manifest([{**sample, 'package': 'packages/../outside.tex.gz'}])
        with self.assertRaisesRegex(ValueError, 'Unsafe sample package path'):
            Ingest(self.target, manifest).samples()
        self.assertFalse(self.target.exists())

    def test_invalid_explicit_input_and_busy_writer_are_nonmutating(self):
        target = Ingest(self.target)
        report = target.import_papers([('not an id', 'source.tex.gz', TEX_GZIP),
                                       ('2401.00001v1', '../source.tex.gz', TEX_GZIP)])
        self.assertEqual({item['status'] for item in report.values()}, {'failed'})
        self.assertFalse(self.target.exists())
        with writer_lock(self.target / '.qecgraph'):
            result = target.import_papers([('2401.00001v1', 'source.tex.gz', TEX_GZIP)])['2401.00001v1']
        self.assertEqual(result['status'], 'failed')
        self.assertIn('Another writer', result['message'])
        self.assertFalse((self.target / 'archive').exists())

    def test_publication_failure_keeps_archive_and_previous_release(self):
        target = Ingest(self.target)
        first_id, second_id = '2401.00001v1', '2401.00002v1'
        baseline = target.import_papers([(first_id, 'source.tar.gz', TAR_GZIP)])[first_id]
        with patch.object(Workspace, '_publish_archive', side_effect=ValueError('Fixture publication failure')):
            result = target.import_papers([(second_id, 'source.tex.gz', TEX_GZIP)])[second_id]
        workspace = Workspace(self.target)
        self.assertEqual(result['status'], 'failed', result)
        self.assertEqual(workspace.registry.read()[1], baseline['release'])
        archived = self.target / 'archive' / 'blobs' / 'sha256' / sha256(TEX_GZIP).hexdigest()
        self.assertEqual(archived.read_bytes(), TEX_GZIP)
        retried = target.import_papers([(second_id, 'source.tex.gz', TEX_GZIP)])[second_id]
        self.assertEqual(retried['status'], 'imported', retried)
        self.assertNotEqual(retried['release'], baseline['release'])
        self.assert_archived_bytes(retried, TEX_GZIP)
