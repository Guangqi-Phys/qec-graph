"""Configuration and secret resolution for optional AI providers."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import tomllib
from typing import Mapping

CONFIG_NAME = 'qecgraph.toml'
DEFAULT_PROVIDER = 'openrouter'
DEFAULT_MODEL = 'deepseek/deepseek-v4.1-flash-1017'
PROVIDER_KINDS = frozenset({'openai', 'anthropic', 'openai_compatible', 'cli'})
DEFAULT_PROVIDERS = {
    'openai': {
        'kind': 'openai',
        'base_url': 'https://api.openai.com/v1',
        'api_key_env': 'OPENAI_API_KEY',
    },
    'anthropic': {
        'kind': 'anthropic',
        'base_url': 'https://api.anthropic.com',
        'api_key_env': 'ANTHROPIC_API_KEY',
    },
    'openrouter': {
        'kind': 'openai_compatible',
        'base_url': 'https://openrouter.ai/api/v1',
        'api_key_env': 'OPENROUTER_API_KEY',
    },
    'claude_code': {
        'kind': 'cli',
        'command': 'claude',
        'api_key_env': 'ANTHROPIC_API_KEY',
        'args': ['-p', '--output-format', 'json'],
    },
    'codex': {
        'kind': 'cli',
        'command': 'codex',
    },
}


class AIConfigError(ValueError):
    """AI configuration is missing or invalid."""


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    kind: str
    base_url: str | None = None
    api_key: str | None = None
    api_key_env: str | None = None
    command: str | None = None
    args: tuple[str, ...] = ()
    reasoning_effort: str | None = None

    def resolved_key(self, environ: Mapping[str, str] | None = None) -> str | None:
        environ = os.environ if environ is None else environ
        if self.api_key:
            return self.api_key
        if self.api_key_env:
            return environ.get(self.api_key_env) or None
        return None

    def _validate_codex(self) -> None:
        command = Path(self.command or '')
        if self.name != 'codex':
            if self.kind == 'cli' and command.name == 'codex':
                raise AIConfigError('the Codex CLI requires [ai.providers.codex]')
            return
        if self.kind != 'cli':
            raise AIConfigError('[ai.providers.codex].kind must be "cli"')
        if self.command != 'codex' and not (command.is_absolute() and command.name == 'codex'):
            raise AIConfigError('[ai.providers.codex].command must be "codex" or an absolute path to codex')
        if self.args:
            raise AIConfigError('[ai.providers.codex].args must be empty')
        if any(value is not None for value in
               (self.api_key, self.api_key_env, self.base_url, self.reasoning_effort)):
            raise AIConfigError('[ai.providers.codex] only supports kind, command, and empty args')


@dataclass(frozen=True)
class AIConfig:
    enabled: bool
    provider: str
    model: str
    timeout_seconds: float
    max_retries: int
    max_cost_usd: float
    max_input_chars: int
    allow_source_upload: bool
    providers: dict[str, ProviderConfig] = field(default_factory=dict)
    max_parallel_packages: int = 1
    structure_fallback: bool = True
    extract_proposals: bool = True
    max_batch_requests: int = 128
    max_batch_cost_usd: float = 20.0

    @property
    def selected(self) -> ProviderConfig:
        try:
            return self.providers[self.provider]
        except KeyError as exc:
            raise AIConfigError(f"[ai].provider must name one of: {', '.join(sorted(self.providers))}") from exc

    def require_ready(self, environ: Mapping[str, str] | None = None) -> ProviderConfig:
        if not self.enabled:
            raise AIConfigError('[ai].enabled is false')
        if not self.model.strip():
            raise AIConfigError('[ai].model is empty; set the provider model ID')
        provider = self.selected
        provider._validate_codex()
        if provider.kind == 'cli':
            if not provider.command:
                raise AIConfigError(f'[ai.providers.{self.provider}].command is empty')
        elif not provider.resolved_key(environ):
            hint = provider.api_key_env or 'api_key'
            raise AIConfigError(f'missing API key for provider {self.provider!r}; set {hint}')
        return provider


def _provider_table(name, raw):
    if not isinstance(raw, dict):
        raise AIConfigError(f'[ai.providers.{name}] must be a table')
    if name == 'codex' and raw.keys() - {'kind', 'command', 'args'}:
        raise AIConfigError('[ai.providers.codex] only supports kind, command, and empty args')
    defaults = DEFAULT_PROVIDERS.get(name, {})
    value = {**defaults, **raw}
    kind = value.get('kind')
    if kind not in PROVIDER_KINDS:
        raise AIConfigError(f'[ai.providers.{name}].kind must be one of: {", ".join(sorted(PROVIDER_KINDS))}')
    for key in ('base_url', 'api_key', 'api_key_env', 'command'):
        if key in value and not isinstance(value[key], str):
            raise AIConfigError(f'[ai.providers.{name}].{key} must be a string')
    args = value.get('args', [])
    if not isinstance(args, list) or not all(isinstance(item, str) for item in args):
        raise AIConfigError(f'[ai.providers.{name}].args must be an array of strings')
    if kind != 'cli' and not value.get('base_url'):
        raise AIConfigError(f'[ai.providers.{name}].base_url is required')
    if kind == 'cli' and not value.get('command'):
        raise AIConfigError(f'[ai.providers.{name}].command is required')
    effort = value.get('reasoning_effort')
    if effort is not None and (not isinstance(effort, str) or kind not in {'openai', 'openai_compatible'} or
                              effort not in {'none', 'minimal', 'low', 'medium', 'high'}):
        raise AIConfigError(f'[ai.providers.{name}].reasoning_effort is unsupported')
    provider = ProviderConfig(name=name, kind=kind, base_url=value.get('base_url'),
                              api_key=value.get('api_key') or None,
                              api_key_env=value.get('api_key_env') or None,
                              command=value.get('command'), args=tuple(args), reasoning_effort=effort)
    provider._validate_codex()
    return provider


def load_ai_config(root, environ: Mapping[str, str] | None = None) -> AIConfig:
    path = Path(root) / CONFIG_NAME
    try:
        data = tomllib.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError as exc:
        raise AIConfigError(f'{CONFIG_NAME} was not found; run qec-graph init first') from exc
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise AIConfigError(f'could not read [ai] configuration: {exc}') from exc
    raw = data.get('ai')
    if not isinstance(raw, dict):
        raise AIConfigError('[ai] is missing; add an [ai] table to qecgraph.toml')
    providers_raw = raw.get('providers') or {}
    if not isinstance(providers_raw, dict) or not providers_raw:
        raise AIConfigError('[ai.providers] is missing')
    providers = {name: _provider_table(name, value) for name, value in providers_raw.items()}
    def flag(name, default):
        value = raw.get(name, default)
        if not isinstance(value, bool):
            raise AIConfigError(f'[ai].{name} must be a boolean')
        return value

    enabled = flag('enabled', True)
    provider = raw.get('provider', DEFAULT_PROVIDER)
    if not isinstance(provider, str) or not provider:
        raise AIConfigError('[ai].provider must be a nonempty string')
    if provider == 'codex' and 'model' not in raw:
        raise AIConfigError('[ai].model is required for Codex')
    model = raw.get('model', DEFAULT_MODEL)
    if not isinstance(model, str):
        raise AIConfigError('[ai].model must be a string')
    def number(name, default, minimum, *, integer=False):
        value = raw.get(name, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < minimum:
            raise AIConfigError(f'[ai].{name} has an invalid value')
        if integer and not isinstance(value, int):
            raise AIConfigError(f'[ai].{name} must be an integer')
        return value

    parsed = {
        'timeout_seconds': number('timeout_seconds', 180, 1),
        'max_retries': number('max_retries', 2, 0, integer=True),
        'max_cost_usd': number('max_cost_usd', 5.0, 0),
        'max_input_chars': number('max_input_chars', 200000, 1000, integer=True),
        'max_parallel_packages': number('max_parallel_packages', 1, 1, integer=True),
        'max_batch_requests': number('max_batch_requests', 128, 1, integer=True),
        'max_batch_cost_usd': number('max_batch_cost_usd', 20.0, 0),
    }
    if parsed['max_parallel_packages'] > 16:
        raise AIConfigError('[ai].max_parallel_packages must be at most 16')
    return AIConfig(enabled=enabled, provider=provider, model=model,
                    timeout_seconds=float(parsed['timeout_seconds']),
                    max_retries=parsed['max_retries'], max_cost_usd=float(parsed['max_cost_usd']),
                    max_input_chars=parsed['max_input_chars'], allow_source_upload=flag('allow_source_upload', False),
                    max_batch_requests=parsed['max_batch_requests'], max_batch_cost_usd=float(parsed['max_batch_cost_usd']),
                    providers=providers, max_parallel_packages=parsed['max_parallel_packages'],
                    structure_fallback=flag('structure_fallback', True),
                    extract_proposals=flag('extract_proposals', True))


def render_config_template(workspace_id):
    """Return the initial TOML with provider defaults and empty API keys."""
    return f'''format = "qecgraph.workspace"
workspace_id = "{workspace_id}"

# Optional offline retrieval projection. Local vectors need no API or model download.
[retrieval]
enabled = false
provider = "local"
model = "qecgraph-word-char-hash"
model_revision = "1"
dimensions = 512
chunk_chars = 2048
allow_source_upload = false

# Fill in your OpenRouter API key below or set OPENROUTER_API_KEY before sync.
# Set enabled = false to disable AI, or extract_proposals = false to skip proposals.
[ai]
enabled = true
provider = "{DEFAULT_PROVIDER}"
model = "{DEFAULT_MODEL}"
timeout_seconds = 180
max_retries = 2
max_cost_usd = 5.0
max_batch_requests = 128
max_batch_cost_usd = 20.0
max_input_chars = 200000
max_parallel_packages = 1
# Explicitly enable before sending registered source text to an AI provider.
allow_source_upload = false
structure_fallback = true
extract_proposals = true

[ai.providers.openai]
kind = "openai"
base_url = "https://api.openai.com/v1"
api_key_env = "OPENAI_API_KEY"
api_key = ""

[ai.providers.anthropic]
kind = "anthropic"
base_url = "https://api.anthropic.com"
api_key_env = "ANTHROPIC_API_KEY"
api_key = ""

[ai.providers.openrouter]
kind = "openai_compatible"
base_url = "https://openrouter.ai/api/v1"
api_key_env = "OPENROUTER_API_KEY"
api_key = ""

[ai.providers.claude_code]
kind = "cli"
command = "claude"
api_key_env = "ANTHROPIC_API_KEY"
api_key = ""
args = ["-p", "--output-format", "json"]

# Uses the configured Codex CLI session.
# Set provider = "codex" and model = "gpt-6.2-sol" in [ai] to select GPT-6.2 Sol.
[ai.providers.codex]
kind = "cli"
command = "codex"
'''
