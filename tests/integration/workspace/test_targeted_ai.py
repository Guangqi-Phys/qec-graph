import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from qecgraph.llm.config import DEFAULT_MODEL
from qecgraph.llm.errors import ProviderError
from qecgraph.llm.providers.base import Completion
from qecgraph.source.package import unpack
from qecgraph.workspace import Workspace
from tests.unit.parsing.test_source_package import TEX


class TargetedAITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = Workspace(self.root)
        self.workspace.prepare()
        self.config = self.root / 'qecgraph.toml'
        self.configure('provider = "openrouter"', 'provider = "codex"')
        self.configure(f'model = "{DEFAULT_MODEL}"', 'model = "gpt-6.2-sol"')
        self.configure('allow_source_upload = false', 'allow_source_upload = true')
        if '[ai.providers.codex]' not in self.config.read_text():
            with self.config.open('a') as config:
                config.write('\n[ai.providers.codex]\nkind = "cli"\ncommand = "codex"\n')
        selected = TEX.replace(b'Hello', b'Selected manuscript')
        other = TEX.replace(b'Hello', b'Unrelated manuscript')
        report = self.workspace.ingest_raw([('selected.tex', selected), ('other.tex', other)])
        self.release = report['release_id']
        self.selected = hashlib.sha256(selected).hexdigest()
        self.other = hashlib.sha256(other).hexdigest()
        self.answer = Completion('{"items":[],"unresolved":[]}', 'gpt-6.2-sol')

    def configure(self, old, new):
        self.config.write_text(self.config.read_text().replace(old, new))

    def test_selected_archive_uses_codex_and_preserves_other_material_and_inbox(self):
        inbox = self.root / 'inputs' / 'untouched.tex'
        inbox.write_bytes(TEX)
        before, _ = self.workspace.registry.read()
        with patch('qecgraph.llm.providers.codex.CodexProvider.complete', return_value=self.answer) as provider:
            report = self.workspace.extract_registered_ai(self.selected, expected_release=self.release)
            self.assertEqual(provider.call_count, 4)
            for call in provider.call_args_list:
                self.assertEqual(call.kwargs['model'], 'gpt-6.2-sol')
                self.assertIn('Selected manuscript', call.args[0][1].content)
                self.assertNotIn('Unrelated manuscript', call.args[0][1].content)
            provider.reset_mock()
            repeated = self.workspace.extract_registered_ai(self.selected, expected_release=report['release_id'])
            provider.assert_not_called()
        self.assertEqual((report['status'], report['completed'], report['total'], report['errors']),
                         ('complete', 4, 4, []))
        self.assertEqual(repeated, report)
        after, active = self.workspace.registry.read()
        self.assertNotEqual(active, self.release)
        self.assertEqual(after['materials'][self.other], before['materials'][self.other])
        self.assertEqual(inbox.read_bytes(), TEX)
        operational = json.loads((self.root / 'machine/operational/status.json').read_text())
        self.assertEqual(operational['human']['target_release_id'], active)
        self.assertEqual(operational['human']['status'], 'human_stale')

    def test_invalid_scope_model_and_upload_reject_without_a_call(self):
        with patch('qecgraph.llm.providers.codex.CodexProvider.complete') as provider:
            with self.assertRaisesRegex(ValueError, 'release changed'):
                self.workspace.extract_registered_ai(self.selected, expected_release='0' * 64)
            with self.assertRaisesRegex(ValueError, 'processed archive'):
                self.workspace.extract_registered_ai('0' * 64, expected_release=self.release)
            self.configure('model = "gpt-6.2-sol"', 'model = "another-model"')
            with self.assertRaisesRegex(ValueError, 'model gpt-6.2-sol'):
                self.workspace.extract_registered_ai(self.selected, expected_release=self.release)
            self.configure('model = "another-model"', 'model = "gpt-6.2-sol"')
            self.configure('allow_source_upload = true', 'allow_source_upload = false')
            with self.assertRaisesRegex(ValueError, 'allow_source_upload'):
                self.workspace.extract_registered_ai(self.selected, expected_release=self.release)
            provider.assert_not_called()

    def test_revocation_during_first_provider_call_stops_remaining_calls_and_publication(self):
        def revoke(*args, **kwargs):
            self.configure('allow_source_upload = true', 'allow_source_upload = false')
            return self.answer

        with patch('qecgraph.llm.providers.codex.CodexProvider.complete', side_effect=revoke) as provider:
            report = self.workspace.extract_registered_ai(self.selected, expected_release=self.release)
            provider.assert_called_once()
        self.assertEqual((report['status'], report['completed'], report['release_id']),
                         ('partial', 0, self.release))
        self.assertTrue(report['errors'])
        state, release = self.workspace.registry.read()
        self.assertEqual(release, self.release)
        self.assertNotIn('ai_extraction', state['materials'][self.selected])

    def test_conflicting_published_versions_reject_extraction(self):
        first = TEX.replace(b'Hello', b'First conflicted manuscript')
        second = TEX.replace(b'Hello', b'Second conflicted manuscript')
        with self.config.open('a') as config:
            for raw in (first, second):
                config.write(f'\n[sources."{unpack(raw).digest}"]\nwork_id = "work:shared"\nupstream_version = "v1"\n')
        report = self.workspace.ingest_raw([('first.tex', first), ('second.tex', second)])
        with patch('qecgraph.llm.providers.codex.CodexProvider.complete') as provider:
            with self.assertRaisesRegex(ValueError, 'source version conflict'):
                self.workspace.extract_registered_ai(hashlib.sha256(first).hexdigest(),
                                                     expected_release=report['release_id'])
            provider.assert_not_called()

    def test_partial_publication_counts_only_successful_skills_and_hides_remote_error(self):
        with patch('qecgraph.llm.providers.codex.CodexProvider.complete',
                   side_effect=[ProviderError('Codex CLI exited 1. REMOTE PRIVATE DETAIL'), *([self.answer] * 3)]):
            report = self.workspace.extract_registered_ai(self.selected, expected_release=self.release)
        self.assertEqual((report['status'], report['completed'], report['total']), ('partial', 3, 4))
        self.assertEqual(report['errors'], ['extract_theorems: Codex CLI failed. Check the installation and login.'])
        self.assertNotEqual(report['release_id'], self.release)

    def test_concurrent_release_stops_requests_and_returns_current_release(self):
        def publish_other(*args, **kwargs):
            self.workspace.ingest_raw([('third.tex', TEX.replace(b'Hello', b'Third manuscript'))])
            return self.answer

        with patch('qecgraph.llm.providers.codex.CodexProvider.complete', side_effect=publish_other) as provider:
            report = self.workspace.extract_registered_ai(self.selected, expected_release=self.release)
            provider.assert_called_once()
        state, active = self.workspace.registry.read()
        self.assertEqual((report['status'], report['completed'], report['release_id']), ('partial', 0, active))
        self.assertNotEqual(active, self.release)
        self.assertNotIn('ai_extraction', state['materials'][self.selected])

    def test_operational_status_failure_does_not_leak_raw_exception(self):
        with (patch('qecgraph.llm.providers.codex.CodexProvider.complete', return_value=self.answer),
              patch.object(self.workspace, '_write_operational_status', side_effect=OSError('PRIVATE DETAIL'))):
            report = self.workspace.extract_registered_ai(self.selected, expected_release=self.release)
        self.assertEqual((report['status'], report['completed']), ('partial', 4))
        self.assertEqual(report['errors'], ['AI proposals were published but the operational status could not be updated'])
        self.assertEqual(self.workspace.registry.read()[1], report['release_id'])
        self.assertNotEqual(report['release_id'], self.release)
