import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from qecgraph.llm.config import AIConfigError, load_ai_config
from qecgraph.llm.providers.factory import build_provider


class CodexConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def config(self, settings='', *, name='codex', model='model = "gpt-6.2-sol"\n'):
        (self.root / 'qecgraph.toml').write_text(
            f'[ai]\nprovider = "{name}"\n{model}[ai.providers.{name}]\n{settings}',
            encoding='utf-8',
        )
        return load_ai_config(self.root)

    def test_factory_selects_codex_adapter_without_resolving_an_api_key(self):
        config = self.config()
        self.assertEqual(config.model, 'gpt-6.2-sol')
        with patch('qecgraph.llm.providers.factory.CodexProvider') as codex, \
                patch('qecgraph.llm.providers.factory.CliProvider') as generic:
            self.assertIs(build_provider(config, environ={}), codex.return_value)
            codex.assert_called_once_with('codex', command='codex', env={})
            generic.assert_not_called()

    def test_absolute_codex_path_is_preserved(self):
        config = self.config('command = "/opt/local/bin/codex"')
        self.assertEqual(config.require_ready({}).command, '/opt/local/bin/codex')

    def test_codex_requires_an_explicit_model(self):
        with self.assertRaisesRegex(AIConfigError, r'\.model is required for Codex'):
            self.config(model='')

    def test_codex_rejects_configuration_overrides(self):
        for settings in (
            'kind = "openai"',
            'command = "claude"',
            'command = "./codex"',
            'args = ["--model", "other-model"]',
            'api_key = ""',
            'api_key_env = "OPENAI_API_KEY"',
            'base_url = "https://example.invalid"',
        ):
            with self.subTest(settings=settings), self.assertRaises(AIConfigError):
                self.config(settings)

    def test_codex_binary_cannot_use_generic_cli_adapter(self):
        for command in ('codex', '/opt/local/bin/codex', './codex'):
            with self.subTest(command=command), self.assertRaisesRegex(
                    AIConfigError, r'requires \[ai.providers.codex\]'):
                self.config(f'kind = "cli"\ncommand = "{command}"', name='generic')
