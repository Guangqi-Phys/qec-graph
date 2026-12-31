"""Local workspace, immutable archive receipts and one batch publication pointer."""
from __future__ import annotations

from contextlib import nullcontext
from contextvars import copy_context
from datetime import datetime, timezone
import errno
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile
import tomllib
import uuid

from . import PARSER_VERSION
from .source.extraction import RULE_VERSION, proposals
from .domain.research_store import stage_records
from .core.progress import ProgressStep, outcome, phase, task, track
from .core.graph import canonical, hash_text, read_json
from .core.fs import (SHA256_HEX as HEX, check_machine_tree, managed_path as _managed, read_regular as _read_regular,
                      hash_regular as _hash_regular, matches_regular as _matches_regular,
                      read_operational_status as read_operational_status)
from .registry import Registry
from .source.entry import select_main_document
from .source.package import Limits, PackageError, SourceTree, unpack
from .store import extraction_semantics, extraction_tool_identity, ingest, source_span_index
from .core.transactions import ManagedDataError, atomic_bytes, atomic_json, immutable_json, writer_lock
from .llm.config import render_config_template

CONFIG = 'qecgraph.toml'
FORMAT = 'qecgraph.workspace'
PROCESSOR = f'archive-structure-v2:parser-{PARSER_VERSION}:{RULE_VERSION}'
JOB = re.compile(r'[0-9a-f]{32}')
AI_EXTRACTION_SKILLS = ('extract_theorems', 'extract_assumptions', 'extract_data', 'extract_thoughts')


def _ai_complete(outcome):
    return ({item['skill'] for item in outcome.get('written', []) if item.get('proposal_sha256')} == set(AI_EXTRACTION_SKILLS)
            and not outcome.get('errors'))


def _material_counts(materials, proposals):
    return {
        'registered': len(materials),
        'processed': sum(material['processing_completed'] for material in materials.values()),
        'conflicting': sum(material['source_version_conflict'] for material in materials.values()),
        'code_mention_proposals': sum(proposal['code_parameters_mentions'] for proposal in proposals.values()),
    }


def _ai_failure_message(detail):
    detail = detail.casefold()
    if 'timed out' in detail or 'timeout' in detail:
        return 'Codex timed out'
    if 'budget' in detail or 'cost limit' in detail or 'request limit' in detail:
        return 'AI request budget was exhausted'
    if 'reported a different model' in detail:
        return 'Codex did not report the requested model'
    if 'cli exited' in detail or 'could not run codex cli' in detail or 'login' in detail:
        return 'Codex CLI failed. Check the installation and login.'
    if 'schema' in detail or 'invalid json' in detail or 'source reference' in detail:
        return 'The response failed schema or source evidence validation'
    if 'registered source' in detail or 'authored source section' in detail:
        return 'AI could not extract from the registered source'
    return 'AI extraction did not complete'


class _ReleasePinnedProvider:
    def __init__(self, provider, check):
        self.provider = provider
        self.check = check

    def __getattr__(self, name):
        return getattr(self.provider, name)

    def complete(self, *args, **kwargs):
        self.check()
        return self.provider.complete(*args, **kwargs)


def now():
    return datetime.now(timezone.utc).isoformat()



def _inbox_name(name):
    if not name or Path(name).name != name or name in ('.', '..') or name.startswith('.'):
        raise ValueError('Expected a file name directly inside inputs/')
    return name


def _move_input(source, destination):
    # Exclusive destination creation also makes a retry after linking safe.
    if source.is_symlink():
        try:
            destination.symlink_to(os.readlink(source))
        except FileExistsError:
            return False
    else:
        try:
            os.link(source, destination, follow_symlinks=False)
        except FileExistsError:
            if not os.path.samestat(source.lstat(), destination.lstat()):
                return False
    source.unlink()
    return True


def locate(path=None, *, default=None):
    if path is not None:
        return Path(path).expanduser().resolve()
    start = Path.cwd()
    local = next((p for p in (start, *start.parents) if (p / CONFIG).is_file()), None)
    return local or (Path(default).expanduser().resolve() if default else start)


class WorkspaceConfigError(ManagedDataError):
    def __init__(self, path, message, *, location=None):
        self.location = {}
        if location is not None:
            line, column = location
            self.location = {'line': line, 'column': column}
            message += f' at line {line}, column {column}'
        super().__init__(path, message)


class InputDestinationExists(ValueError):
    def __init__(self, source, destination):
        self.source, self.destination = source, destination
        super().__init__(f'Input already exists at the destination: {destination}')


def _toml_location(exc, text):
    line, column = getattr(exc, 'lineno', None), getattr(exc, 'colno', None)
    if line is not None and column is not None:
        return line, column
    # Before Python 3.14, tomllib reports the position in its message only.
    message = str(exc)
    if match := re.search(r'\(at line (\d+), column (\d+)\)$', message):
        return int(match[1]), int(match[2])
    if message.endswith('(at end of document)'):
        lines = text.replace('\r\n', '\n').split('\n')
        return len(lines), len(lines[-1]) + 1
    return None


def init_directory_error(root):
    """Return why *root* is not a clean new workspace, or None when it is."""
    root = Path(root)
    if root.exists() and not root.is_dir():
        return 'cannot initialize: the target path is not a directory'
    if not root.exists():
        return None
    entries = sorted((path for path in root.iterdir() if not path.name.startswith('.')),
                     key=lambda path: path.name)
    other = [path.name for path in entries if path.name != 'inputs']
    if other:
        shown = ', '.join(other[:8]) + ('...' if len(other) > 8 else '')
        return ('cannot initialize: the target directory contains other entries: '
                f'{shown}; use an empty directory or one containing only inputs/')
    inputs = root / 'inputs'
    if inputs.exists() or inputs.is_symlink():
        if inputs.is_symlink() or not inputs.is_dir():
            return 'cannot initialize: inputs must be a real directory'
    return None


class Workspace:
    def __init__(self, root=None):
        self.root = locate(root)
        self.registry = Registry(self.path('machine'))

    def path(self, relative):
        return _managed(self.root, relative)

    def config(self):
        path = self.path(CONFIG)
        try:
            text = path.read_bytes().decode('utf-8')
            cfg = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise WorkspaceConfigError(path, 'The workspace configuration is not valid TOML',
                                       location=_toml_location(exc, text)) from exc
        except UnicodeDecodeError as exc:
            raise WorkspaceConfigError(path, 'The workspace configuration is not valid UTF-8') from exc
        if cfg.get('format') != FORMAT or not isinstance(cfg.get('workspace_id'), str):
            raise WorkspaceConfigError(path, 'Invalid workspace configuration')
        if set(cfg) - {'format', 'workspace_id', 'limits', 'entrypoints', 'sources', 'ai', 'retrieval', 'encodings'}:
            raise WorkspaceConfigError(path, 'Unsupported workspace settings')
        for field in ('limits', 'entrypoints', 'sources', 'ai', 'retrieval', 'encodings'):
            if not isinstance(cfg.get(field, {}), dict):
                raise WorkspaceConfigError(path, f'{field} must be a table')
        from .retrieval import configuration
        self._check_encoding_config(path, cfg.get('encodings', {}))
        try:
            configuration(cfg.get('retrieval', {}))
        except ValueError as exc:
            raise WorkspaceConfigError(path, str(exc)) from exc
        try:
            Limits(**cfg.get('limits', {}))
        except TypeError as exc:
            raise WorkspaceConfigError(path, 'Unknown workspace limit') from exc
        except ValueError as exc:
            raise WorkspaceConfigError(path, str(exc)) from exc
        for key, entry in cfg.get('entrypoints', {}).items():
            if not HEX.fullmatch(key) or not isinstance(entry, str) or not entry:
                raise WorkspaceConfigError(path, 'Entry overrides use source tree hashes and exact relative member names')
        for key, source in cfg.get('sources', {}).items():
            if (not HEX.fullmatch(key) or not isinstance(source, dict)
                    or set(source) - {'work_id', 'upstream_version', 'title', 'canonical_url'}
                    or not isinstance(source.get('work_id'), str) or not source['work_id'].strip()
                    or not all(isinstance(x, str) and x.strip() for x in source.values())):
                raise WorkspaceConfigError(path, 'Invalid explicit source metadata')
            if 'canonical_url' in source:
                from .knowledge import public_url
                if not public_url(source['canonical_url']):
                    raise WorkspaceConfigError(path, 'canonical_url must be a public HTTP(S) citation URL')
        return cfg

    @staticmethod
    def _check_encoding_config(path, encodings):
        from .source.encoding import supported_encoding
        for digest, encoding in encodings.items():
            if not HEX.fullmatch(digest) or not isinstance(encoding, str) or not supported_encoding(encoding):
                raise WorkspaceConfigError(path, 'Encoding overrides use archive SHA-256 and a supported TeX encoding')

    def init(self, *, no_ingest=False, keep_inputs=False, progress=None):
        if progress:
            progress(0, 1, 'Initializing workspace')
        self.root.mkdir(parents=True, exist_ok=True)
        with writer_lock(self.path('.qecgraph')):
            target = self.path(CONFIG)
            configured = target.exists()
            cfg = self.config() if configured else None
            if cfg is not None and self.path('machine/CURRENT.json').is_file():
                return {'status': 'already_initialized', 'workspace_id': cfg['workspace_id'], 'next': 'qec-graph sync'}
            for path in ('inputs/.processing', 'archive/blobs/sha256', 'archive/receipts', 'sources', 'machine'):
                self.path(path).mkdir(parents=True, exist_ok=True)
            if not configured:
                workspace_id = 'workspace:' + uuid.uuid4().hex
                atomic_bytes(target, f'format = "{FORMAT}"\nworkspace_id = "{workspace_id}"\n'.encode())
                cfg = self.config()
            return self._run(cfg, scan_inputs=not no_ingest, rebuild=False,
                             keep_inputs=no_ingest or keep_inputs, progress=progress, workspace_locked=True)

    def prepare(self):
        """Create inputs/ and the AI configuration, without extracting anything."""
        configured = self.path(CONFIG).is_file()
        if not configured:
            problem = init_directory_error(self.root)
            if problem:
                raise ValueError(problem)
        else:
            inputs = self.path('inputs')
            if (inputs.exists() or inputs.is_symlink()) and (inputs.is_symlink() or not inputs.is_dir()):
                raise ValueError('cannot initialize: inputs must be a real directory')
        self.root.mkdir(parents=True, exist_ok=True)
        self.path('inputs').mkdir(parents=True, exist_ok=True)
        target = self.path(CONFIG)
        if not target.exists():
            atomic_bytes(target, render_config_template('workspace:' + uuid.uuid4().hex).encode())
        try:
            target.chmod(0o600)
        except OSError:
            pass
        cfg = self.config()
        if self.path('machine/CURRENT.json').is_file():
            return {'status': 'already_initialized', 'workspace_id': cfg['workspace_id'],
                    'next': 'qec-graph sync'}
        return {'status': 'initialized', 'workspace_id': cfg['workspace_id'],
                'next': 'qec-graph sync',
                'message': 'Edit [ai] in qecgraph.toml, put source packages in inputs/, and run qec-graph sync.'}

    def _ai_client(self):
        from .llm.client import LLMClient
        from .llm.config import AIConfigError, load_ai_config
        from .llm.providers.cli import is_claude

        try:
            config = load_ai_config(self.root)
            if not config.allow_source_upload:
                self._ai_skip_reason = 'Source upload disabled; set [ai].allow_source_upload = true to enable AI'
                return None
            provider = config.require_ready()
            if provider.kind == 'cli' and is_claude(provider.name, provider.command) and not provider.resolved_key():
                self._ai_skip_reason = 'CLI provider credentials are unavailable'
                return None
            self._ai_skip_reason = None
            return LLMClient(config, cache_dir=self.path('.qecgraph/ai-cache'))
        except AIConfigError:
            self._ai_skip_reason = 'AI disabled, unconfigured or missing credentials; inspect qec-graph ai status'
            return None

    def _resolve_normalization(self, client, tree, prior):
        from .llm.artifacts import load_normalization, normalization_binding, write_normalization
        from .llm.normalize import NormalizationError, normalize_package

        if prior.get('normalization_manifest_sha256'):
            source, _ = load_normalization(self.registry.root, prior, tree=tree)
            binding = {field: prior[field] for field in (
                'normalization_id', 'normalization_sha256', 'normalization_manifest_sha256')}
            return SourceTree(tree.format, {**tree.files, 'main.tex': source.data}), binding
        if client is None:
            raise NormalizationError('Select an explicit entry point or configure AI normalization')
        with task('AI checking TeX entry point', retain=True):
            normalized = normalize_package(tree, client)
        artifact, manifest = write_normalization(self.registry.root, normalized, tree)
        return (SourceTree(tree.format, {**tree.files, 'main.tex': normalized.source.data}),
                normalization_binding(artifact, manifest))

    def _current_ai_outcome(self, material):
        """Reuse proposals that meet the current output contract."""
        from .llm.extract import ExtractionError, proposal_payload
        from .llm.review import read_bound_proposal

        previous = material.get('ai_extraction', {})
        written = []
        for binding in previous.get('written', []):
            if not binding.get('proposal_sha256'):
                continue
            proposal = read_bound_proposal(self.registry, binding, material)
            try:
                proposal_payload(proposal)
            except ExtractionError:
                continue
            written.append(binding)
        return {**previous, 'written': written}

    @task('Preparing AI source evidence')
    def _extract_ai(self, client, material, previous, limits, version, reusable=(), on_skill_done=None):
        import copy
        from .llm.client import LLMResult
        from .llm.extract import ExtractionError, ExtractionResult, proposal_payload, validate_source_refs
        from .llm.redact import redact
        from .llm.review import read_bound_proposal

        try:
            graph, snapshot, _ = self.registry._load_verified_source(version)
            normalized, additional, sections = self._ai_evidence(graph, snapshot, material, limits)
        except (OSError, ValueError, RuntimeError, KeyError):
            with task('Extracting AI content', total=len(AI_EXTRACTION_SKILLS), unit='tasks', retain=True) as failed:
                failed.outcome('failed', detail='AI extraction could not read its registered source')
            outcome('failed', detail='AI extraction could not read its registered source')
            return [], [{'error': 'AI extraction could not read its registered source'}]

        failed_skills = {error.get('skill') for error in previous.get('errors', [])}
        completed = {item['skill'] for item in previous.get('written', [])} - failed_skills
        sources = {material['entrypoint']: normalized, **additional}
        saved_sections = self._partial_sections(material, previous, failed_skills)
        results, errors = [], []
        evidence = {path: source.sha256 for path, source in sources.items()}
        for binding, old_snapshot in reusable:
            if binding['skill'] in completed:
                continue
            try:
                proposal = copy.deepcopy(read_bound_proposal(
                    self.registry, binding, {**material, 'source_snapshot_id': old_snapshot}))
                # A tool-only snapshot change may keep every evidence byte the
                # same. Rebind proposals only, never reviews, after checking the
                # full file closure and validating citations against this source.
                prior_sources = proposal.get('evidence_sources', [])
                if (len(prior_sources) != len(evidence)
                        or {row['path']: row['sha256'] for row in prior_sources} != evidence):
                    continue
                data = proposal_payload(proposal)
                validate_source_refs(normalized, material['entrypoint'], binding['skill'], data,
                                     additional_sources=additional)
            except (OSError, ValueError, KeyError, TypeError, ExtractionError):
                continue
            provenance = proposal['provenance']
            provenance.setdefault('source_rebindings', []).append({
                'snapshot_id': old_snapshot, 'proposal_path': binding['path'],
                'proposal_sha256': binding['proposal_sha256'],
                'reason': 'Identical source files; citations revalidated for the new snapshot'})
            ai_result = LLMResult(data=data, text=canonical(data), model=provenance['model'],
                                  usage=provenance['usage'], request_id=provenance.get('request_id'),
                                  attempts=0, cached=provenance['cached'], run_id=provenance['run_id'],
                                  prompt_sha256=provenance['prompt_sha256'])
            results.append(ExtractionResult(binding['skill'], data, proposal, ai_result))
            completed.add(binding['skill'])
        if client is None:
            # A local refresh can only revalidate existing, source-bound proposals.
            return results, errors
        labels = dict(zip(AI_EXTRACTION_SKILLS, ('Theorems', 'Assumptions', 'Data', 'Research thoughts')))
        steps = tuple(ProgressStep(skill, label) for skill, label in labels.items())
        with task('Extracting AI content', total=len(steps), unit='tasks', kind='ai_plan', steps=steps, retain=True) as plan:
            for skill, label in labels.items():
                plan.step(skill, 'running')
                with task(label, kind='ai_step') as activity:
                    if skill in completed:
                        detail = 'Reusing source-bound proposal; no new request'
                        activity.outcome('reused', detail=detail)
                        plan.step(skill, 'reused', detail=detail)
                        plan.advance()
                        if on_skill_done:
                            on_skill_done()
                        continue
                    try:
                        result, pending = self._extract_skill(
                            normalized, client, skill, material['entrypoint'], additional, sections, saved_sections.get(skill))
                    except (OSError, ValueError, RuntimeError) as exc:
                        error = redact(str(exc), client.secrets)
                        errors.append({'skill': skill, 'error': error})
                        activity.outcome('failed', detail=error)
                        plan.step(skill, 'failed', detail=error)
                    else:
                        errors.extend({'skill': skill, **failure} for failure in pending)
                        results.append(result)
                        state = 'reused' if result.ai_result.cached else 'finished'
                        detail = (f'{len(result.data.get("items", []))} items | '
                                  f'{len(result.data.get("unresolved", []))} unresolved | proposed')
                        activity.outcome(state, detail=detail)
                        plan.step(skill, state, detail=detail)
                        plan.advance()
                        if on_skill_done:
                            on_skill_done()
            if errors:
                plan.outcome('partial', detail='; '.join(f'{labels[item["skill"]]}: {item["error"]}' for item in errors))
        if errors:
            outcome('partial')
        return results, errors

    def _ai_evidence(self, graph, snapshot, material, limits):
        from .llm.artifacts import load_normalization
        from .llm.extract import authored_sections
        from .workspace_prepared import prepared_ai_source

        if graph.get('prepared'):
            source, sections = prepared_ai_source(self, graph, snapshot, material)
            return source, {}, sections
        digest = material['archive_sha256']
        raw = self._archive_bytes(digest)
        mappings = material.get('encoding_mappings', {})
        entry_codec = mappings.get(material['entrypoint'], {}).get('encoding')
        tree = unpack(raw, limits, encoding=entry_codec)
        if tree.digest != material['source_tree_hash']:
            raise ValueError('Archived source tree mismatch')
        if material.get('normalization_id'):
            normalized, _ = load_normalization(self.registry.root, material, tree=tree)
        else:
            normalized = self._ai_original(tree, material['entrypoint'], mappings)
        # Use the selected entry's registered file closure, not every .tex
        # in an archive: unrelated manuscripts must not enter the request.
        additional = {}
        for node in graph['nodes']:
            if node['kind'] != 'source_file' or Path(node['data']['path']).suffix.lower() != '.tex':
                continue
            path = node['data']['path']
            source = normalized if path == material['entrypoint'] else self._ai_original(
                tree, path, mappings)
            if source.sha256 != node['data']['sha256']:
                raise ValueError('AI evidence differs from its registered source')
            if path != material['entrypoint']:
                additional[path] = source
        return normalized, additional, list(authored_sections(graph, {material['entrypoint']: normalized, **additional}))

    @staticmethod
    def _ai_original(tree, path, mappings):
        from dataclasses import replace
        from .llm.normalize import original_document
        from .source.encoding import project_tex_files

        if path not in mappings:
            return original_document(tree, path)
        files, _ = project_tex_files({path: tree.files[path]}, mappings[path]['encoding'])
        source = original_document(SourceTree(tree.format, files), path)
        return replace(source, source_tree_hash=tree.digest)

    def _partial_sections(self, material, previous, failed_skills):
        from .llm.review import read_bound_proposal

        return {binding['skill']: read_bound_proposal(self.registry, binding, material)
                for binding in previous.get('written', []) if binding['skill'] in failed_skills}

    @staticmethod
    def _extract_skill(normalized, client, skill, entry, additional, sections, saved):
        from .llm.client import InputBudgetExceeded
        from .llm.extract import extract, extract_sections

        if saved is None:
            try:
                return extract(normalized, client, skill, projection_path=entry,
                               additional_sources=additional), []
            except InputBudgetExceeded:
                pass
        result, pending = extract_sections(normalized, client, skill, entry, additional, sections, saved)
        if result is None:
            detail = pending[0]['error'] if pending else 'No usable authored source section'
            raise InputBudgetExceeded(detail)
        return result, pending

    def _stage_ai(self, identity, previous, results, errors):
        source_version_id, snapshot_id = identity
        written = [item for item in previous.get('written', []) if item.get('proposal_sha256')]
        for result in results:
            skill, run_id = result.skill, result.ai_result.run_id
            proposal = {**result.proposal, 'source_version_id': source_version_id, 'snapshot_id': snapshot_id}
            try:
                if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', run_id):
                    raise ValueError('Invalid AI extraction run ID')
                target = self.path(f'machine/ai/proposals/{hash_text(source_version_id)}/{snapshot_id}/{skill}-{run_id}.json')
                immutable_json(target, proposal)
            except (OSError, ValueError):
                errors.append({'skill': skill, 'error': 'AI proposal could not be stored'})
            else:
                written = [binding for binding in written if binding['skill'] != skill]
                written.append({'skill': skill, 'path': target.relative_to(self.registry.root).as_posix(),
                                'run_id': run_id, 'proposal_sha256': hash_text(canonical(proposal))})
        return {'status': 'pending' if errors else 'complete', 'written': written, 'errors': errors}

    def _refresh_proposals(self, prior, material, limits, version):
        previous = prior['ai_extraction']
        bindings = previous.get('written', [])
        if not bindings:
            return previous
        identity = material['source_version_id'], material['source_snapshot_id']
        reusable = [(binding, prior['source_snapshot_id']) for binding in bindings
                    if binding.get('proposal_sha256')]
        results, errors = self._extract_ai(None, material, {}, limits, version, reusable)
        if errors or len(results) != len(bindings):
            raise ValueError('Cannot refresh without revalidating all existing source-bound proposals')
        refreshed = self._stage_ai(identity, {}, results, list(previous.get('errors', [])))
        if len(refreshed['written']) != len(bindings):
            raise ValueError('Could not preserve all source-bound proposals during refresh')
        return refreshed

    def _complete_ai(self, client, materials, digests, versions, previous, limits):
        from concurrent.futures import ThreadPoolExecutor, as_completed

        jobs = {}
        for digest in sorted(digests):
            material = materials[digest]
            if not material.get('processing_completed'):
                continue
            identity = material['source_version_id'], material['source_snapshot_id']
            if (versions[identity[0]]['snapshot_id'] == identity[1]
                    and not _ai_complete(previous.get(identity, {}))):
                jobs.setdefault(identity, material)

        reusable = {
            identity: [(binding, old_snapshot) for (source_id, old_snapshot), outcome in previous.items()
                       if source_id == identity[0] and old_snapshot != identity[1]
                       for binding in outcome.get('written', []) if binding.get('proposal_sha256')]
            for identity in jobs
        }

        def extract_one(identity):
            material = jobs[identity]
            name = next(iter(material.get('original_names', [])), material['archive_sha256'][:12])
            with task(name, kind='package') as package:
                result = self._extract_ai(client, material, previous.get(identity, {}), limits,
                                          versions[identity[0]], reusable[identity], on_skill_done=batch.advance)
                if result[1]:
                    package.outcome('partial')
                return result

        workers = min(client.config.max_parallel_packages, len(jobs))
        if not jobs:
            return
        with task('Extracting AI content', total=len(jobs) * len(AI_EXTRACTION_SKILLS),
                  unit='AI tasks', retain=True) as batch:
            if workers > 1:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    pending = {pool.submit(copy_context().run, extract_one, identity): identity for identity in jobs}
                    for future in as_completed(pending):
                        identity = pending.pop(future)
                        previous[identity] = self._stage_ai(identity, previous.get(identity, {}), *future.result())
                        if previous[identity]['status'] == 'pending':
                            batch.outcome('partial')
            else:
                for identity in jobs:
                    previous[identity] = self._stage_ai(identity, previous.get(identity, {}), *extract_one(identity))
                    if previous[identity]['status'] == 'pending':
                        batch.outcome('partial')

    def sync(self, *, dry_run=False, keep_inputs=False, progress=None, prepared=()):
        prepared = prepared or self._prepared_inbox()
        if prepared:
            return self._sync_prepared(prepared, dry_run=dry_run, progress=progress)
        if dry_run:
            cfg = self.config()
            return {'status': 'planned', 'inputs': [p.name for p in self._inbox()],
                    'pending_claims': sum(1 for _ in self._pending_jobs()),
                    'ai_estimate': {'source_upload_enabled': cfg.get('ai', {}).get('allow_source_upload', False),
                        'max_batch_requests': cfg.get('ai', {}).get('max_batch_requests', 128), 'cost_usd': None,
                        'scope': 'Four extraction tasks per eligible source; cache, recovery, corrections and retries vary. '
                                 'No provider request or dollar estimate is made during dry-run.'}}
        return self._run(self.config(), scan_inputs=True, rebuild=False, keep_inputs=keep_inputs,
                         progress=progress, ai_client=self._ai_client())

    def ingest_raw(self, packages, *, arxiv_submissions=None):
        """Archive explicit (name, bytes) submissions and publish them offline."""
        with writer_lock(self.path('.qecgraph')):
            if not self.path(CONFIG).exists():
                self.prepare()
            cfg = self.config()
            current = self.path('machine/CURRENT.json')
            if not current.is_file() and self.path('machine/operational/status.json').exists():
                raise ValueError('Published workspace is missing its release pointer')
            limits = Limits(**cfg.get('limits', {}))
            for path in ('archive/blobs/sha256', 'archive/receipts', 'sources', 'machine'):
                self.path(path).mkdir(parents=True, exist_ok=True)
            rows, digests = self._archive_submissions(packages, limits.input_bytes)
            if not digests:
                return {'release_id': self.registry.read()[1] if current.is_file() else None, 'inputs': rows}
            metadata = {row['input']: arxiv_submissions[row['input']] for row in rows
                        if row.get('receipt_id') and row['input'] in (arxiv_submissions or {})}
            release, materials, warning = self._publish_raw(cfg, digests, limits, arxiv_submissions=metadata)
            for row in rows:
                if row.get('receipt_id'):
                    row.update(materials[row['archive_sha256']], source_registered=True)
            return {'release_id': release, 'inputs': rows, **({'warning': warning} if warning else {})}

    def reprocess_raw(self, digests, *, refresh=False, arxiv_submissions=None):
        """Retry failed archives offline. With refresh, also check successful ones for changed rules."""
        with writer_lock(self.path('.qecgraph')):
            cfg = self.config()
            state, release = self.registry.read()
            materials = state.get('materials', {})
            requested = set(digests)
            if not requested or not requested <= materials.keys():
                raise ValueError('Retry requires registered archive hashes')
            retry = {key for key in requested if refresh or not materials[key]['processing_completed']}
            if retry:
                for key in retry:
                    self._archive_bytes(key)
                release, materials, _ = self._publish_raw(cfg, retry, Limits(**cfg.get('limits', {})),
                                                          arxiv_submissions=arxiv_submissions, refresh=refresh)
            return release, {key: materials[key] for key in requested}

    def _registered_ai_source(self, digest, expected_release):
        if not isinstance(digest, str) or not HEX.fullmatch(digest):
            raise ValueError('AI extraction requires a registered archive SHA-256')
        if not isinstance(expected_release, str) or not HEX.fullmatch(expected_release):
            raise ValueError('AI extraction requires a pinned release ID')
        try:
            state, release = self.registry.read()
        except (OSError, ValueError):
            raise ValueError('The current machine release could not be read') from None
        if release != expected_release:
            raise ValueError('The machine release changed. Reload the paper before requesting AI extraction.')
        material = state.get('materials', {}).get(digest, {})
        identity = material.get('source_version_id'), material.get('source_snapshot_id')
        version, snapshot = identity
        if (not material.get('processing_completed') or not snapshot
                or state['versions'].get(version, {}).get('snapshot_id') != snapshot):
            raise ValueError('AI extraction requires a processed archive with an active source snapshot')
        if material.get('source_version_conflict'):
            raise ValueError('Resolve the registered source version conflict before AI extraction')
        return state, material, identity

    def _registered_ai_config(self):
        from .llm.config import AIConfigError, load_ai_config

        try:
            cfg = self.config()
            ai = load_ai_config(self.root)
        except (OSError, AIConfigError, ManagedDataError):
            raise ValueError('A valid Codex AI configuration is required') from None
        raw = cfg.get('ai', {})
        required = ('codex', 'gpt-6.2-sol')
        if (raw.get('provider'), raw.get('model')) != required or (ai.provider, ai.model) != required:
            raise ValueError('AI extraction requires the Codex provider and model gpt-6.2-sol')
        if raw.get('enabled', True) is not True or not ai.enabled:
            raise ValueError('Enable [ai].enabled to run AI extraction')
        upload_flags = (raw.get('allow_source_upload'), raw.get('extract_proposals', True),
                        ai.allow_source_upload, ai.extract_proposals)
        if not all(flag is True for flag in upload_flags):
            raise ValueError('Enable [ai].allow_source_upload and [ai].extract_proposals to run AI extraction')
        try:
            ai.require_ready()
        except AIConfigError:
            raise ValueError('A valid Codex CLI provider configuration is required') from None
        return cfg, ai

    def _current_ai_release(self):
        from .core.transactions import read_pointer
        from .registry import CURRENT_FORMAT

        release = read_pointer(self.registry.root / 'CURRENT.json', CURRENT_FORMAT).get('revision')
        if not isinstance(release, str) or not HEX.fullmatch(release):
            raise ValueError('Invalid machine release')
        return release

    def extract_registered_ai(self, digest, *, expected_release):
        """Extract semantic proposals for one processed archive in the current release."""
        from .llm.client import LLMClient
        from .workspace_publication import publish_semantic

        state, material, identity = self._registered_ai_source(digest, expected_release)
        cfg, ai = self._registered_ai_config()

        def check_pin():
            try:
                observed = self._current_ai_release(), self.config()
            except (OSError, ValueError):
                raise ValueError('The machine release or workspace configuration could not be verified') from None
            if observed != (expected_release, cfg):
                raise ValueError('The machine release or workspace configuration changed during AI extraction')

        check_pin()
        client = LLMClient(ai, cache_dir=self.path('.qecgraph/ai-cache'))
        client.provider = _ReleasePinnedProvider(client.provider, check_pin)
        try:
            previous = self._current_ai_outcome(material)
        except (OSError, ValueError):
            raise ValueError('The registered AI proposals could not be verified') from None

        release = expected_release
        ai_results = {identity: previous}
        try:
            check_pin()
            release, warning = publish_semantic(self, cfg, release, state['materials'], (digest,), ai_results,
                                                Limits(**cfg.get('limits', {})), client, rebuild=False)
            if warning:
                warning = ('The workspace changed or another writer is active. '
                           'Reload the paper before retrying AI extraction.')
        except (OSError, ValueError, RuntimeError):
            warning = 'AI extraction results could not be published'

        result = previous if warning else ai_results[identity]
        if not warning and release != expected_release:
            counts = _material_counts(state['materials'], state.get('generated_research', {}))
            if self._update_operational_status(release, counts):
                warning = 'AI proposals were published but the operational status could not be updated'
        return self._registered_ai_report(release, result, previous, warning)

    def _registered_ai_report(self, release, result, previous, warning):
        try:
            current = self._current_ai_release()
        except (OSError, ValueError):
            current = release
            warning = 'The current machine release could not be verified after AI extraction'
        if current != release:
            warning = 'The machine release changed during AI extraction. Reload the paper to check the results.'
            result = previous
        failed = {error.get('skill') for error in result.get('errors', [])}
        completed = {item['skill'] for item in result.get('written', []) if item.get('proposal_sha256')} - failed
        errors = []
        for error in result.get('errors', []):
            skill = error.get('skill')
            reason = _ai_failure_message(error.get('error', ''))
            errors.append(f'{skill}: {reason}' if skill in AI_EXTRACTION_SKILLS else reason)
        if warning:
            errors.append(warning)
        return {'release_id': current, 'status': 'complete' if not warning and _ai_complete(result) else 'partial',
                'completed': len(completed), 'total': len(AI_EXTRACTION_SKILLS), 'errors': list(dict.fromkeys(errors))}

    def _publish_raw(self, cfg, digests, limits, *, arxiv_submissions=None, refresh=False):
        _, release, materials, proposals, _ = self._publish_archive(
            cfg, digests, limits, rebuild=False, update=lambda _, message: phase(message),
            arxiv_submissions=arxiv_submissions, refresh=refresh)
        counts = _material_counts(materials, proposals)
        return release, materials, self._update_operational_status(release, counts)

    def _sync_prepared(self, paths, *, dry_run, progress):
        cfg = self.config()
        if dry_run:
            return {'status': 'planned', 'prepared': [str(path) for path in paths], 'pending_claims': 0}
        return self._run(cfg, scan_inputs=False, rebuild=False, keep_inputs=True,
                         progress=progress, ai_client=self._ai_client(),
                         prepared_paths=paths)

    def _prepared_inbox(self):
        inputs = self.path('inputs')
        if not inputs.is_dir():
            return ()
        return tuple(path for path in sorted(inputs.iterdir()) if not path.name.startswith('.')
                     and not path.is_symlink() and path.is_dir() and (path / 'manifest.json').is_file())

    def rebuild(self, *, include_inputs=False, keep_inputs=False, progress=None):
        cfg = self.config()
        before = None
        ai_client = self._ai_client()
        if include_inputs:
            prepared = self._prepared_inbox()
            before = self._run(cfg, scan_inputs=not prepared, rebuild=False, keep_inputs=keep_inputs,
                               progress=progress, ai_client=ai_client, prepared_paths=prepared)
        result = self._run(cfg, scan_inputs=False, rebuild=True, keep_inputs=True, progress=progress,
                           ai_client=ai_client)
        if before is not None:
            result['sync'] = before
            if before['status'] == 'partial_batch':
                result['status'] = 'partial_batch'
        return result

    def _inbox(self):
        for path in sorted(self.path('inputs').iterdir()):
            if (not path.name.startswith('.') and not path.name.endswith(('.part', '.tmp', '.crdownload', '.download'))
                    and (path.is_symlink() or not path.is_dir())):
                yield path

    def _cleanup_empty_claims(self):
        directory = self.path('inputs/.processing')
        if not directory.is_dir():
            return
        for job in directory.iterdir():
            if not JOB.fullmatch(job.name) or job.is_symlink() or not job.is_dir():
                continue
            try:
                if not any(job.iterdir()):
                    job.rmdir()
            except OSError:
                pass

    def _remove_claim(self, job):
        for name in ('payload', 'job.json', 'commit.json'):
            (job / name).unlink(missing_ok=True)
        try:
            job.rmdir()
        except FileNotFoundError:
            pass

    def _pending_jobs(self):
        parent = self.path('inputs/.processing')
        for job in sorted(parent.iterdir()):
            if JOB.fullmatch(job.name):
                job = self.path('inputs/.processing/' + job.name)
                try:
                    (job / 'payload').lstat()
                except (FileNotFoundError, NotADirectoryError):
                    continue
                meta = job / 'job.json'
                if meta.exists() and not meta.is_symlink():
                    yield job, read_json(meta)

    def _claim(self, path, keep_inputs):
        job = self.path('inputs/.processing/' + uuid.uuid4().hex)
        job.mkdir()
        meta = {'name': path.name, 'claimed_at': now(), 'keep_inputs': keep_inputs}
        atomic_json(job / 'job.json', meta)
        path.rename(job / 'payload')
        return job, meta

    def _restore(self, payload, name):
        return _move_input(payload, self.root / 'inputs' / _inbox_name(name))

    def _quarantined_inputs(self):
        directory = self.path('inputs/.quarantine')
        if not directory.exists():
            return []
        rows = []
        for path in sorted(directory.iterdir()):
            error = None
            try:
                digest = _hash_regular(path, 128 << 20)
            except PackageError as exc:
                if exc.status != 'limit_exceeded':
                    raise
                digest = None
                error = str(exc)
            except OSError as exc:
                # A foreign/linked entry may be unreadable; keep it visible
                # without turning the whole status command into a failure.
                digest = None
                error = str(exc)
            row = {'name': path.name, 'archive_sha256': digest}
            if error is not None:
                row['error'] = error
            rows.append(row)
        return rows

    def list_inputs(self):
        self.config()
        return {'status': 'ok', 'inputs': [path.name for path in self._inbox()],
                'pending_claims': sum(1 for _ in self._pending_jobs()),
                'quarantined_inputs': self._quarantined_inputs()}

    def move_quarantine(self, name, *, restore=False):
        name = _inbox_name(name)
        self.config()
        with writer_lock(self.path('.qecgraph')):
            directory = self.path('inputs/.quarantine')
            inbox = self.path('inputs/' + name)
            held = self.path('inputs/.quarantine/' + name)
            source, destination = (held, inbox) if restore else (inbox, held)
            if not source.exists():
                raise FileNotFoundError(errno.ENOENT, 'Input file is missing', source)
            if not source.is_file():
                raise ValueError(f'Expected an input file at {source}')
            directory.mkdir(exist_ok=True)
            if not _move_input(source, destination):
                raise InputDestinationExists(source, destination)
        return {'status': 'restored' if restore else 'quarantined', 'name': name}

    def _archive(self, job, meta, limit):
        directory = self.path('archive/blobs/sha256')
        fd, temporary = tempfile.mkstemp(prefix='.archive-', dir=directory)
        try:
            with os.fdopen(fd, 'wb') as output:
                digest = _hash_regular(job / 'payload', limit, copy_to=output)
                size = output.tell()
                blob = self.path('archive/blobs/sha256/' + digest)
                exists = blob.exists()
                if exists:
                    if _hash_regular(blob, limit) != digest:
                        raise ValueError('Archived blob does not match claimed input')
                else:
                    output.flush()
                    os.fsync(output.fileno())
            if not exists:
                os.replace(temporary, blob)
        finally:
            Path(temporary).unlink(missing_ok=True)
        self._write_archive_receipt(job.name, meta, digest, size)
        return digest

    def _write_archive_receipt(self, receipt_id, meta, digest, size):
        receipt = {'id': receipt_id, 'archive_sha256': digest, 'size_bytes': size,
                   'original_name': meta['name'], 'claimed_at': meta['claimed_at']}
        immutable_json(self.path('archive/receipts/' + receipt_id + '.json'), receipt)

    def _archive_submissions(self, packages, limit):
        rows, digests = [], set()
        pending = None
        for name, raw in packages:
            row = {'input': name, 'input_consumed': False}
            rows.append(row)
            try:
                _inbox_name(name)
                if not isinstance(raw, bytes) or len(raw) > limit:
                    raise ValueError('Expected original source bytes within the input limit')
                digest = hashlib.sha256(raw).hexdigest()
                row['archive_sha256'] = digest
                blob = self.path('archive/blobs/sha256/' + digest)
                if not blob.exists():
                    atomic_bytes(blob, raw)
                elif _hash_regular(blob, limit) != digest:
                    raise ValueError('Archived blob does not match submitted input')
                elif digest not in digests and pending is None:
                    # A failed release may have committed the bytes and receipt already.
                    # Reuse only exact, unpublished submissions. A new filename still
                    # carries new provenance, even if its bytes are identical.
                    pending = self._unpublished_receipts()
                receipt_id = pending.pop((digest, name, len(raw)), None) if pending else None
                if receipt_id is None:
                    receipt_id = uuid.uuid4().hex
                    self._write_archive_receipt(receipt_id, {'name': name, 'claimed_at': now()}, digest, len(raw))
                digests.add(digest)
                row['receipt_id'] = receipt_id
            except (OSError, ValueError) as exc:
                row.update(status='archive_failed', reason=str(exc).replace(str(self.root), '<workspace>'))
        return rows, digests

    def _archive_bytes(self, digest):
        raw = _read_regular(self.path('archive/blobs/sha256/' + digest), 128 << 20)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Archived source hash mismatch')
        return raw

    def _recover_source(self, parsed, *, raw, entry, state, prior, source_id, client, report):
        from .llm.client import BudgetExceeded, ResponseSchemaError
        from .llm.errors import LLMError
        from .llm.structure import recover_structure
        from .source.structure import StructureError, StructureIneligible, StructureNeedsReview, body_evidence, parsed_structure

        allowed = {'latex_parse_error', 'structural_scan_incomplete'}
        errors = {d['code'] for d in parsed['diagnostics'] if d['severity'] == 'error'}
        if not errors or not errors <= allowed or parsed.get('includes') or len(parsed['files']) != 1:
            report['structure_recovery'] = {'status': 'ineligible', 'reason': 'local_structure_or_dependency_error'}
            return None
        try:
            evidence = body_evidence(entry, raw)
            previous = state['versions'].get(source_id)
            if (previous and previous.get('structure_recovery')
                    and prior.get('source_snapshot_id') == previous['snapshot_id'] and prior.get('entrypoint') == entry):
                graph, _, _ = self.registry.source_graph_from_state(state, source_id, None, verify=True)
                return parsed_structure(evidence, graph['structure_recovery'])
            if client is None or not client.config.structure_fallback:
                reason = 'fallback_provider_unavailable' if client is None else 'fallback_disabled'
                report['structure_recovery'] = {'status': 'unavailable', 'reason': reason}
                return None
            with task('AI checking source structure', retain=True):
                return recover_structure(evidence, client)
        except StructureIneligible:
            reason = 'body_outside_supported_scope'
        except StructureNeedsReview:
            reason = 'provider_requested_review'
        except BudgetExceeded:
            reason = 'fallback_budget_exceeded'
        except (StructureError, ResponseSchemaError):
            reason = 'invalid_structure_plan'
        except LLMError:
            reason = 'fallback_provider_failed'
        report['structure_recovery'] = {'status': 'pending', 'reason': reason}
        return None

    def _verify_reusable_projection(self, version, manifest_hashes):
        if version is not None:
            self.registry._load_verified_source(version, manifest_hashes=manifest_hashes)
        return version

    def _check_prepared_manifests(self, manifest_hashes):
        for snapshot_id, digest in manifest_hashes.items():
            manifest = self.path(f'machine/source_snapshots/{snapshot_id}/manifest.json')
            if _hash_regular(manifest, 64 << 20) != digest:
                raise ValueError('Snapshot manifest changed before publication')

    @task('Extracting source structure', retain=True)
    def _prepare(self, cfg, state, digest, prior, reused, limits, *, captured, manifest_hashes, tool_identity, ai_client=None, progress=None):
        result = {'archive_sha256': digest, 'status': 'archived_only', 'processing_completed': False,
                  'semantic_status': 'not_extracted', 'processor': PROCESSOR}
        from .llm.normalize import NormalizationError
        from .source.encoding import project_tex_files

        normalization = None
        try:
            raw = self._archive_bytes(digest)
            phase('Unpacking source package')
            encoding = cfg.get('encodings', {}).get(digest)
            tree = unpack(raw, limits, encoding=encoding)
            del raw
            tree_hash = tree.digest
            projected, mappings = project_tex_files(tree.files, encoding)
            extract_tree = SourceTree(tree.format, projected)
            result.update(self._encoding_binding(mappings))
            result.update(format=tree.format, source_tree_hash=tree_hash)
            metadata = cfg.get('sources', {}).get(tree_hash, {})
            work_id = metadata.get('work_id', 'work:local:' + tree_hash)
            upstream = metadata.get('upstream_version')
            result.update(work_id=work_id, upstream_version=upstream)
            entry = cfg.get('entrypoints', {}).get(tree_hash)
            if entry not in tree.files:
                candidates = extract_tree.entrypoints()
                if entry is not None:
                    result.update(status='needs_entrypoint', entrypoint_candidates=candidates,
                                  reason=f'Configured entry not found in source tree: {entry}')
                    return self._keep_prior(result, prior)
                entry, _ = select_main_document(extract_tree.files, candidates)
                if entry is None:
                    normalization_available = any((ai_client is not None, prior.get('normalization_id')))
                    if len(candidates) > 1 and not mappings and normalization_available:
                        try:
                            phase('Resolving TeX entry point')
                            if progress:
                                progress(0, 'Resolving TeX entry point')
                            extract_tree, normalization = self._resolve_normalization(ai_client, tree, prior)
                            entry = 'main.tex'
                        except NormalizationError as exc:
                            result.update(status='needs_entrypoint', entrypoint_candidates=candidates, reason=str(exc))
                            return self._keep_prior(result, prior)
                        except (OSError, ValueError, RuntimeError) as exc:
                            result.update(status='ai_failed', reason=str(exc).replace(str(self.root), '<workspace>'))
                            return self._keep_prior(result, prior)
                    else:
                        result.update(status='needs_entrypoint', entrypoint_candidates=candidates)
                        if not candidates:
                            result['reason'] = 'No readable TeX document entry was found in the source package.'
                        return self._keep_prior(result, prior)
            source_id = 'source:local:' + hash_text(canonical([tree_hash, work_id, upstream]))
            build_key = (source_id, entry, normalization and normalization['normalization_sha256'])
            version = self._verify_reusable_projection(reused.get(build_key), manifest_hashes)
            result['entrypoint'] = entry
            saved = self.path('sources/' + tree_hash)
            preserve = not saved.exists()
            if not preserve:
                self._check_preserved_tree(tree, tree_hash, limits)
            if preserve or version is None:
                with tempfile.TemporaryDirectory(prefix='ingest-', dir=self.path('.qecgraph')) as temporary_dir:
                    temporary = Path(temporary_dir)
                    if preserve:
                        expanded = temporary / 'expanded'
                        tree.materialize(expanded)
                        expanded.rename(saved)
                    if version is None:
                        project = temporary / 'project'
                        extract_tree.materialize(project)
                        def recover(parsed):
                            return self._recover_source(parsed, raw=extract_tree.files[entry], entry=entry, state=state,
                                                        prior=prior, source_id=source_id, client=ai_client, report=result)

                        extraction = ingest(project / entry, 'source-' + source_id.rsplit(':', 1)[-1],
                                            temporary / 'store', project_root=project, strict=True,
                                            _allow_non_tex_entry=(Path(entry).suffix.lower() != '.tex'
                                                                  and entry in extract_tree.entrypoints()),
                                            _tool_identity=tool_identity,
                                            _recover_source=recover if normalization is None else None)
                        if not extraction.get('published'):
                            result.update(status='parse_failed', reason='Structural extraction is partial; see diagnostics',
                                          diagnostics=extraction.get('diagnostics', []))
                            return self._keep_prior(result, prior)
                        version = self.registry.stage_source(
                            state, work_id, source_id, temporary / 'store', title=metadata.get('title'),
                            upstream_version=upstream, canonical_url=metadata.get('canonical_url'), replace_projection=True,
                            captured=captured, manifest_hashes=manifest_hashes)
            reused[build_key] = version
            if normalization is not None:
                result.update(normalization)
            if version.get('structure_recovery'):
                result['structure_recovery'] = version['structure_recovery']
            result.update(status='processing_completed', processing_completed=True, semantic_status='semantic_pending',
                          source_version_id=source_id, source_snapshot_id=version['snapshot_id'])
            return result
        except PackageError as exc:
            result.update(status=exc.status, reason=str(exc))
        except (OSError, ValueError, RuntimeError) as exc:
            result.update(status='parse_failed', reason=str(exc).replace(str(self.root), '<workspace>'))
        return self._keep_prior(result, prior)

    def _check_preserved_tree(self, tree, tree_hash, limits):
        for member, original in sorted(tree.files.items()):
            if not _matches_regular(self.path('sources/' + tree_hash + '/' + member), limits.member_bytes, original):
                raise ValueError('Preserved source tree does not match archive')

    @staticmethod
    def _encoding_binding(mappings):
        return {'encoding_mappings': mappings} if mappings else {}

    @staticmethod
    def _keep_prior(result, prior):
        outcome('partial', detail=result.get('reason', result['status']))
        if prior.get('source_version_id'):
            result.update(source_version_id=prior['source_version_id'], source_snapshot_id=prior['source_snapshot_id'],
                          retained_prior_extraction=True)
            for field in ('normalization_id', 'normalization_sha256', 'normalization_manifest_sha256'):
                if field in prior:
                    result[field] = prior[field]
        return result

    @staticmethod
    def _matching_extraction(state, material, fingerprint):
        if material.get('processing_completed') and material.get('config_fingerprint') == fingerprint:
            version = state['versions'].get(material['source_version_id'])
            if version and version['snapshot_id'] == material['source_snapshot_id']:
                return version
        return None

    def _legacy_projections(self, state, materials, fingerprint):
        return {(version['id'], row['entrypoint'], row.get('normalization_sha256')): version
                for row in materials.values() if not row.get('preparation')
                and (version := self._matching_extraction(state, row, fingerprint(row))) is not None}

    @task('Archiving inbox packages', retain=True)
    def _archive_inbox(self, limit, keep_inputs):
        claims, rows = [], []
        for path in track(list(self._inbox()), 'Claiming inbox files', unit='files', detail=lambda p: p.name):
            if path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode):
                rows.append({'input': path.name, 'status': 'unsafe_input', 'input_consumed': False})
                continue
            self._claim(path, keep_inputs)
        for job, meta in track(list(self._pending_jobs()), 'Archiving inbox packages', unit='packages',
                               detail=lambda item: item[1]['name']):
            try:
                digest = self._archive(job, meta, limit)
            except (OSError, ValueError) as exc:
                rows.append({'input': meta['name'], 'status': 'archive_failed', 'reason': str(exc),
                             'input_consumed': False, 'restored': self._restore(job / 'payload', meta['name'])})
                continue
            claims.append((job, meta, digest))
        if rows:
            outcome('partial', detail=f'{len(rows)} inputs need attention')
        return claims, rows

    def _archived_digests(self):
        digests = {p.name for p in self.path('archive/blobs/sha256').iterdir() if HEX.fullmatch(p.name)}
        for receipt_path in self.path('archive/receipts').iterdir():
            if JOB.fullmatch(receipt_path.stem) and receipt_path.suffix == '.json':
                receipt = read_json(self.path('archive/receipts/' + receipt_path.name))
                digest = receipt['archive_sha256']
                if not HEX.fullmatch(digest):
                    raise ValueError('Invalid archive receipt hash')
                digests.add(digest)
        return digests

    def _archive_receipts(self):
        for path in self.path('archive/receipts').iterdir():
            if JOB.fullmatch(path.stem) and path.suffix == '.json':
                receipt = read_json(self.path('archive/receipts/' + path.name))
                if not isinstance(receipt, dict):
                    raise ValueError('Invalid archive receipt')
                digest, name = receipt.get('archive_sha256'), receipt.get('original_name')
                if (not isinstance(digest, str) or not HEX.fullmatch(digest)
                        or not isinstance(name, str) or not name or name in {'.', '..'}
                        or '\x00' in name or Path(name).name != name):
                    raise ValueError('Invalid archive receipt filename binding')
                yield path.stem, receipt

    def _unpublished_receipts(self):
        published = {}
        if self.path('machine/CURRENT.json').is_file():
            state, _ = self.registry.read(verify=False)
            published = state.get('materials', {})
        pending = {}
        for identifier, receipt in self._archive_receipts():
            digest = receipt['archive_sha256']
            if (digest in published or receipt.get('id') != identifier
                    or type(receipt.get('size_bytes')) is not int
                    or self.path('inputs/.processing/' + identifier).exists()):
                continue
            key = digest, receipt['original_name'], receipt['size_bytes']
            if key not in pending or identifier < pending[key]:
                pending[key] = identifier
        return pending

    def _archived_names(self):
        """Snapshot receipt filenames for views without using them as source IDs."""
        names = {}
        for _, receipt in self._archive_receipts():
            names.setdefault(receipt['archive_sha256'], set()).add(receipt['original_name'])
        return {digest: sorted(values) for digest, values in names.items()}

    def _finish_claims(self, claims, materials, release, limit, keep_inputs):
        # Recovery replays the exact claim and verifies the published result.
        for job, meta, digest in claims:
            material = materials[digest]
            payload = job / 'payload'
            finished = material['processing_completed']
            decision = {'release_id': release, 'archive_sha256': digest, 'source_registered': True,
                        'outputs_committed': finished, 'keep_inputs': keep_inputs or meta['keep_inputs']}
            atomic_json(job / 'commit.json', decision)
            row = {'input': meta['name'], 'receipt_id': job.name, **material, **decision, 'input_consumed': False}
            try:
                if finished and not material['source_version_conflict'] and not decision['keep_inputs']:
                    if _hash_regular(payload, limit) != digest:
                        raise ValueError('Claim changed after archiving')
                    payload.unlink()
                    row['input_consumed'] = True
                    try:
                        self._remove_claim(job)
                    except OSError as exc:
                        row['cleanup_error'] = str(exc)
                        row['status'] = 'committed_pending_cleanup'
                else:
                    row['restored'] = self._restore(payload, meta['name'])
                    if not row['restored']:
                        row['retained_claim'] = job.name
            except (OSError, ValueError) as exc:
                row['cleanup_error'] = str(exc)
                row['status'] = 'committed_pending_cleanup' if finished else material['status']
            yield row

    def _write_operational_status(self, release, counts):
        self.path('machine/operational').mkdir(exist_ok=True)
        operational = self.path('machine/operational/status.json')
        prior_human = read_operational_status(operational).get('human')
        if not isinstance(prior_human, dict):
            prior_human = {}
        rendered = prior_human.get('rendered_release_id')
        if not isinstance(rendered, str) or not HEX.fullmatch(rendered):
            rendered = None
        human_status = 'current' if rendered == release and prior_human.get('status') == 'current' else 'human_stale'
        atomic_json(operational, {'observed_at': now(), 'release_id': release, 'counts': counts,
                    'human': {'status': human_status, 'target_release_id': release, 'rendered_release_id': rendered}})

    def _normalization_issues(self, state, limits):
        from .llm.artifacts import load_normalization

        for digest, material in state.get('materials', {}).items():
            if not material.get('normalization_id'):
                continue
            try:
                raw = self._archive_bytes(digest)
                source, _ = load_normalization(self.registry.root, material, tree=unpack(raw, limits))
                version = state['versions'][material['source_version_id']]
                if (version['snapshot_id'] == material['source_snapshot_id']
                        and not _matches_regular(self.path('machine/' + version['snapshot_path'] + '/sources/main.tex'),
                                                 limits.expanded_bytes, source.data)):
                    raise ValueError('Registered projection differs from the normalized TeX')
            except (OSError, ValueError, KeyError, TypeError) as exc:
                yield {'code': 'normalization_invalid', 'archive_sha256': digest, 'severity': 'error',
                       'message': str(exc)}

    def _publish_archive(self, cfg, digests, limits, *, rebuild, update, ai_client=None,
                         arxiv_submissions=None, refresh=False):
        from .domain.ai_records import stage_ai_records
        from .workspace_prepared import PROJECTION_VERSION, selected_preparation, stage_prepared

        package_count = len(digests)
        package_stage = 'Checking archive packages' if rebuild else 'Checking inbox packages'
        update(1, f'{package_stage} 0/{package_count}' if package_count else 'Preparing workspace')
        with writer_lock(self.registry.root):
            check_machine_tree(self.registry.root)
            state, old = self.registry._state_and_revision(cfg['workspace_id'])
            materials = state.setdefault('materials', {})
            selections = {digest: selected_preparation(self, digest, materials.get(digest)) for digest in digests}
            tool_identity = extraction_tool_identity() if digests else None
            def fingerprint(material):
                tree = material.get('source_tree_hash')
                return hash_text(canonical({
                    'processor': PROCESSOR, 'semantics': extraction_semantics(tool_identity or {}),
                    'limits': cfg.get('limits', {}),
                    'entrypoint': cfg.get('entrypoints', {}).get(tree),
                    **({'encoding': codec} if (codec := cfg.get('encodings', {}).get(material.get('archive_sha256'))) else {}),
                    'source': cfg.get('sources', {}).get(tree, {}),
                    **({'preparation': [PROJECTION_VERSION, selection['material_sha256']]} if
                       (selection := selections.get(material.get('archive_sha256'))) else {}),
                }))
            from .domain.datagraph import RULE_VERSION as datagraph_version, stage_graph
            proposal_map = state.setdefault('generated_research', {})
            manifest_hashes, verified_spans, staged_proposals = {}, {}, {}

            def needs_proposals(version):
                active = proposal_map.get(version['id'])
                return (not active or active['source_snapshot_id'] != version['snapshot_id']
                        or active['processor'] != PROCESSOR
                        or active.get('datagraph', {}).get('processor') != datagraph_version)

            def generate(graph, snapshot, version):
                verified_spans[snapshot, version['snapshot_id']] = source_span_index(graph)
                return proposals(graph, version), stage_graph(self.registry.root, graph, snapshot, version)

            reused = self._legacy_projections(state, materials, fingerprint) if digests else {}
            ai_results = {(material.get('source_version_id'), material.get('source_snapshot_id')):
                          (self._current_ai_outcome(material)
                           if ai_client is not None and ai_client.config.extract_proposals else material['ai_extraction'])
                          for material in materials.values() if material.get('ai_extraction')}
            names = self._archived_names()
            rebound = False
            if arxiv_submissions:
                from .source.arxiv_id import validate_submission
                for name, submission in arxiv_submissions.items():
                    validate_submission(name, submission)
                    if sum(name in names.get(digest, ()) for digest in digests) != 1:
                        raise ValueError('Expected exactly one registered archive for the arXiv submission')
            for index, digest in enumerate(track(sorted(digests), package_stage, unit='packages',
                    detail=lambda digest: next(iter(names.get(digest, [])), digest[:12]), detail_kind='package'), start=1):
                prior = materials.get(digest, {})
                version = self._matching_extraction(state, prior, fingerprint(prior))
                if rebuild or version is None:
                    captured = []
                    if selection := selections[digest]:
                        materials[digest] = stage_prepared(self, cfg, state, digest, selection, prior,
                            captured=captured, manifest_hashes=manifest_hashes, tool_identity=tool_identity)
                    else:
                        materials[digest] = self._prepare(cfg, state, digest, prior, reused, limits,
                            captured=captured, manifest_hashes=manifest_hashes,
                            tool_identity=tool_identity, ai_client=ai_client, progress=update)
                    materials[digest]['config_fingerprint'] = fingerprint(materials[digest])
                    if prior.get('arxiv_submissions'):
                        materials[digest]['arxiv_submissions'] = list(prior['arxiv_submissions'])
                    if refresh and prior.get('processing_completed'):
                        current = materials[digest]
                        if (not current.get('processing_completed')
                                or current['source_version_id'] != prior['source_version_id']):
                            raise ValueError(f'Offline refresh could not preserve source identity for {digest}')
                        identity = current['source_version_id'], current['source_snapshot_id']
                        if prior.get('ai_extraction') and identity not in ai_results:
                            ai_results[identity] = self._refresh_proposals(
                                prior, current, limits, state['versions'][identity[0]])
                            rebound = True
                    if captured:
                        graph, snapshot, registered = captured.pop()
                        if needs_proposals(registered):
                            identity = (registered['id'], registered['snapshot_id'])
                            staged_proposals[identity] = generate(graph, snapshot, registered)
                for name in names.get(digest, ()):
                    if name in (arxiv_submissions or {}):
                        submissions = materials[digest].setdefault('arxiv_submissions', [])
                        if arxiv_submissions[name] not in submissions:
                            submissions.append(arxiv_submissions[name])
                update(index + 1, f'{package_stage} {index}/{package_count}')
            for digest, original_names in names.items():
                if digest in materials:
                    materials[digest]['original_names'] = sorted(set(original_names + materials[digest].get('original_names', [])))
            for material in materials.values():
                identity = material.get('source_version_id'), material.get('source_snapshot_id')
                if identity in ai_results and material.get('processing_completed'):
                    material['ai_extraction'] = ai_results[identity]
            # Also backfill pre-existing materials on an empty sync. Human
            # rendering reads this fixed release, never live archive receipts.
            update(package_count + 1, 'Publishing workspace')
            with task('Publishing workspace', retain=True):
                # Explicit version metadata, never inferred from filenames.
                parsed_versions = {m['source_version_id'] for m in materials.values() if m.get('source_version_id')}
                generated = []
                for identifier in sorted(parsed_versions):
                    version = state['versions'][identifier]
                    if not needs_proposals(version):
                        continue
                    staged = staged_proposals.pop((identifier, version['snapshot_id']), None)
                    if staged is None:
                        graph, snapshot, _ = self.registry.source_graph_from_state(
                            state, identifier, old, verify=True, manifest_hashes=manifest_hashes)
                        staged = generate(graph, snapshot, version)
                    records, datagraph = staged
                    generated.extend(records)
                    proposal_map[identifier] = {'source_snapshot_id': version['snapshot_id'], 'processor': PROCESSOR,
                                                'bindings': [{'id': r['id'], 'revision': r['revision']} for r in records],
                                                'code_parameters_mentions': len(records) - 1, 'datagraph': datagraph}
                if generated:
                    stage_records(self.registry, state, generated, verified_spans=verified_spans)
                if rebound or 'ai_research_records' not in state:
                    stage_ai_records(self.registry, state)
                collisions = {}
                for material in materials.values():
                    if material.get('upstream_version') and material.get('source_tree_hash'):
                        pair = (material['work_id'], material['upstream_version'])
                        collisions.setdefault(pair, set()).add(material['source_tree_hash'])
                for material in materials.values():
                    pair = (material.get('work_id'), material.get('upstream_version'))
                    material['source_version_conflict'] = len(collisions.get(pair, ())) > 1
                from .workspace_publication import stage_local_retrieval
                phase('Building retrieval index')
                stage_local_retrieval(self.registry, state, cfg, repair=rebuild)
                phase('Preparing candidate release')
                self._check_prepared_manifests(manifest_hashes)
                candidate = self.registry.prepare_publication(state)
                if cfg != self.config():
                    raise ValueError('Workspace configuration changed while preparing; retry')
                if tool_identity is not None and tool_identity != extraction_tool_identity():
                    raise ValueError('Extraction tools changed while preparing; retry')
                phase('Publishing workspace')
                release = old if candidate == old else self.registry.publish_prepared(candidate)
        return old, release, materials, proposal_map, ai_results

    def _run(self, cfg, *, scan_inputs, rebuild, keep_inputs, progress=None, ai_client=None, workspace_locked=False,
             prepared_paths=()):
        from .core.errors import failure_details
        from .core.transactions import atomic_bytes
        events = []
        log_id = uuid.uuid4().hex

        def record(status, **fields):
            events.append({'time': datetime.now(timezone.utc).isoformat(), 'stage': 'rebuild' if rebuild else 'sync',
                           'status': status, **fields})
            try:
                path = self.path('.qecgraph/logs/' + log_id + '.jsonl')
                atomic_bytes(path, ''.join(canonical(row) + '\n' for row in events).encode())
            except (OSError, ValueError):
                # Diagnostics cannot invalidate a successfully committed release.
                pass

        record('started')
        try:
            result = self._run_impl(cfg, scan_inputs=scan_inputs, rebuild=rebuild, keep_inputs=keep_inputs,
                                    progress=progress, ai_client=ai_client,
                                    workspace_locked=workspace_locked, prepared_paths=prepared_paths)
        except Exception as exc:
            record('failed', error=failure_details(exc))
            raise
        record(result['status'], run_id=result['run_id'], release_id=result['release_id'])
        return result

    def _publish_structure(self, cfg, *, scan_inputs, rebuild, keep_inputs, progress, ai_client, prepared=()):
        if not self.path('machine/CURRENT.json').is_file() and self.path('machine/operational/status.json').exists():
            raise ValueError('Published workspace is missing its release pointer')
        limits = Limits(**cfg.get('limits', {}))
        for path in ('inputs/.processing', 'archive/blobs/sha256', 'archive/receipts', 'sources', 'machine'):
            self.path(path).mkdir(parents=True, exist_ok=True)
        self._cleanup_empty_claims()
        claims, rows = [], []
        if scan_inputs:
            phase('Archiving inbox packages')
            if progress:
                progress(0, 1, 'Archiving inbox packages')
            claims, rows = self._archive_inbox(limits.input_bytes, keep_inputs)
        claimed_digests = {digest for _, _, digest in claims}
        digests = {*claimed_digests, *prepared}
        if rebuild:
            phase('Scanning the archive')
            if progress:
                progress(0, 1, 'Scanning the archive')
            digests.update(self._archived_digests())
        elif scan_inputs and ai_client is not None and ai_client.config.extract_proposals and self.path('machine/CURRENT.json').is_file():
            state, _ = self.registry.read()
            digests.update(digest for digest, material in state.get('materials', {}).items()
                           if material.get('processing_completed') and not _ai_complete(self._current_ai_outcome(material)))

        # Archiving, one check per distinct package, publication and final CLI work.
        steps = len(digests) + 3

        def update(done, message):
            phase(message)
            if progress:
                progress(done, steps, message)

        old, release, materials, proposal_map, ai_results = self._publish_archive(
            cfg, digests, limits, rebuild=rebuild, update=update, ai_client=ai_client)
        update(steps - 1, 'Finalizing workspace')
        rows.extend(self._finish_claims(claims, materials, release, limits.input_bytes, keep_inputs))
        rows.extend(materials[digest] for digest in sorted(digests - claimed_digests))
        return old, release, materials, proposal_map, rows, digests, ai_results, limits

    def _run_impl(self, cfg, *, scan_inputs, rebuild, keep_inputs, progress=None, ai_client=None, workspace_locked=False,
                  prepared_paths=()):
        from .workspace_prepared import archive_prepared
        from .workspace_publication import external_retrieval, publish_external_retrieval, publish_semantic

        run_id = uuid.uuid4().hex
        with nullcontext() if workspace_locked else writer_lock(self.path('.qecgraph')):
            prepared = archive_prepared(self, prepared_paths) if prepared_paths else ()
            old, release, materials, proposal_map, rows, digests, ai_results, limits = self._publish_structure(
                cfg, scan_inputs=scan_inputs, rebuild=rebuild, keep_inputs=keep_inputs,
                progress=progress, ai_client=ai_client, prepared=prepared)
        ai_warning = None
        if ai_client is not None and ai_client.config.extract_proposals and digests:
            release, ai_warning = publish_semantic(
                self, cfg, release, materials, digests, ai_results, limits, ai_client, rebuild=rebuild)
            if ai_warning is None:
                for row in rows:
                    identity = row.get('source_version_id'), row.get('source_snapshot_id')
                    if row.get('processing_completed') and identity in ai_results:
                        row['ai_extraction'] = ai_results[identity]
        retrieval_warning = None
        if external_retrieval(cfg) and ai_warning is None:
            release, retrieval_warning = publish_external_retrieval(
                self, cfg, release, rebuild=rebuild, workspace_locked=workspace_locked)
        counts = _material_counts(materials, proposal_map)
        warning = ai_warning or retrieval_warning or self._update_operational_status(release, counts)
        partial = bool(ai_warning or retrieval_warning) or any(not r.get('processing_completed') or r.get('cleanup_error') or r.get('retained_claim')
                      or r.get('source_version_conflict') or r.get('ai_extraction', {}).get('errors') for r in rows)
        retrieval = self.registry.read(release)[0].get('retrieval_index', {})
        partial = partial or retrieval.get('status') == 'stale'
        result = {'status': 'partial_batch' if partial else 'unchanged' if old == release else 'published',
                  'run_id': run_id, 'workspace_id': cfg['workspace_id'], 'previous_release_id': old,
                  'release_id': release, 'counts': counts, 'inputs': rows, 'retrieval': retrieval}
        result['ai'] = ({'status': 'enabled', 'batch_usage': ai_client.batch_usage()} if ai_client is not None else
                        {'status': 'skipped', 'reason': getattr(self, '_ai_skip_reason', None) or 'No AI client requested'})
        if warning is not None:
            result['warning'] = warning
        return result

    def _update_operational_status(self, release, counts):
        from .core.transactions import WriterBusy

        try:
            with writer_lock(self.registry.root):
                if self.registry.read()[1] == release:
                    self._write_operational_status(release, counts)
        except WriterBusy:
            return None
        except (OSError, ValueError):
            return 'The operational status could not be written'
        return None

    def status(self):
        cfg = self.config()
        state, release = self.registry.read()
        quarantined = self._quarantined_inputs()
        digests = {row['archive_sha256'] for row in quarantined}
        materials = [{**material, 'quarantined': digest in digests}
                     for digest, material in state.get('materials', {}).items()]
        partial = any((not material.get('processing_completed') or material.get('source_version_conflict')
                       or material.get('ai_extraction', {}).get('errors'))
                      and not material['quarantined']
                      for material in materials)
        partial = partial or state.get('retrieval_index', {}).get('status') == 'stale'
        pending_inputs = sum(1 for _ in self._inbox())
        pending_claims = sum(1 for _ in self._pending_jobs())
        counts = {'registered': len(materials), 'processed': sum(bool(m.get('processing_completed')) for m in materials),
                  'conflicting': sum(bool(m.get('source_version_conflict')) for m in materials),
                  'pending_inputs': pending_inputs, 'pending_claims': pending_claims, 'quarantined': len(quarantined)}
        try:
            observed = read_operational_status(self.path('machine/operational/status.json'))
        except (OSError, ValueError):
            observed = {}
        human = {'status': 'unknown', 'target_release_id': release, 'rendered_release_id': None}
        view = observed.get('human')
        if (observed.get('release_id') == release and isinstance(view, dict) and view.get('target_release_id') == release
                and view.get('status') in ('current', 'human_stale')):
            rendered = view.get('rendered_release_id')
            if rendered is None or isinstance(rendered, str) and HEX.fullmatch(rendered):
                human['rendered_release_id'] = rendered
                human['status'] = 'current' if rendered == release and view.get('status') == 'current' else 'human_stale'
        return {'status': 'partial_batch' if partial else 'ok',
                'workspace_id': cfg['workspace_id'], 'release_id': release, 'materials': materials,
                'counts': counts, 'human': human,
                'quarantined_inputs': quarantined,
                'pending_inputs': pending_inputs, 'pending_claims': pending_claims}

    def validate(self, *, progress=None):
        from .llm.review import proposal_issues
        from .workspace_prepared import prepared_issues

        cfg = self.config()
        check_machine_tree(self.registry.root)
        phase('Checking the current release')
        if progress:
            progress(1, 3, 'Checking the current release')
        state, fixed = self.registry.read()
        verified_spans = {}
        result = self.registry._validate_state(state, fixed, verified_spans=verified_spans)
        issues = result.setdefault('issues', [])
        if progress:
            progress(2, 3, 'Verifying archived packages')
        for digest in track(state.get('materials', {}), 'Verifying archived packages', unit='packages',
                            detail=lambda value: value[:12]):
            try:
                if not HEX.fullmatch(digest):
                    raise ValueError('Invalid archive hash')
                if _hash_regular(self.path('archive/blobs/sha256/' + digest), 128 << 20) != digest:
                    raise ValueError('Archive hash mismatch')
            except (OSError, ValueError) as exc:
                issues.append({'code': 'archive_invalid', 'archive_sha256': digest, 'message': str(exc)})
        phase('Verifying source mappings and AI proposal bindings')
        issues.extend(self._normalization_issues(state, Limits(**cfg.get('limits', {}))))
        issues.extend(prepared_issues(self, state))
        issues.extend(proposal_issues(self.registry, state))
        passed = result.get('passed', False) and not any(i.get('severity') != 'warning' for i in issues)
        return {**result, 'valid': passed, 'passed': passed, 'suggested_exit_code': 0 if passed else 2, 'status': 'ok' if passed else 'invalid',
                'workspace_id': cfg['workspace_id'], 'release_id': fixed}
