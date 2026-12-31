"""Import explicitly selected original source packages without running models."""
from collections import Counter
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re

from ..core.fs import SHA256_HEX, read_regular, regular_managed_path
from ..core.graph import strict_json_loads
from ..workspace import Workspace


_ARXIV_ID = re.compile(r'(?:[0-9]{2}(?:0[1-9]|1[0-2])\.[0-9]{4,5}|'
                       r'[a-z][a-z.-]*/[0-9]{7})(?P<version>v[1-9][0-9]*)?', re.ASCII | re.IGNORECASE)
_FILE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,254}')
_MAX_MANIFEST_BYTES = 8 << 20
_MAX_PACKAGE_BYTES = 128 << 20


def _safe_name(name):
    return isinstance(name, str) and _FILE_NAME.fullmatch(name) and not name.endswith('.')


def _failed(message, digest=None):
    return {'status': 'failed', 'release': None, 'sha256': digest, 'message': message,
            'registered': False, 'readable': False}


def _import_result(row, release):
    if not row.get('source_registered'):
        return {**_failed(row.get('reason') or 'Could not archive the original package', row.get('archive_sha256')),
                'release': release}
    readable = row.get('source_version_id') is not None
    complete = row['processing_completed'] and not row['source_version_conflict']
    if complete:
        message = 'Original package archived and source published'
    elif row['source_version_conflict']:
        message = 'Original package archived with a conflicting source version'
    else:
        detail = row.get('reason') or row['status'].replace('_', ' ')
        message = f'Original package archived. {detail}'
    return {'status': 'imported' if complete else 'partial', 'release': release,
            'sha256': row['archive_sha256'], 'message': message, 'registered': True, 'readable': readable,
            'processing_status': row['status'], 'receipt_id': row['receipt_id'],
            'source_version_id': row.get('source_version_id'), 'snapshot_id': row.get('source_snapshot_id')}


class Ingest:
    def __init__(self, workspace: Path, manifest: Path | None = None):
        self.workspace = Path(workspace)
        self.manifest = None if manifest is None else Path(manifest)

    def _catalog(self):
        if self.manifest is None:
            return {}
        data = strict_json_loads(read_regular(self.manifest, _MAX_MANIFEST_BYTES).decode('utf-8'))
        if not isinstance(data, dict) or not isinstance(data.get('samples'), list):
            raise ValueError('Sample manifest must contain a samples array')
        records = {}
        for row in data['samples']:
            if not isinstance(row, dict):
                raise ValueError('Sample manifest entries must be objects')
            identifier = row.get('arxiv_id')
            match = _ARXIV_ID.fullmatch(identifier) if isinstance(identifier, str) else None
            if not match or not match['version'] or identifier in records:
                raise ValueError('Sample manifest needs unique versioned arXiv IDs')
            package = row.get('package')
            if not isinstance(package, str):
                raise ValueError(f'Missing sample package path for {identifier}')
            path = PurePosixPath(package)
            if (len(path.parts) != 2 or path.parts[0] != 'packages' or not _safe_name(path.name)
                    or path.as_posix() != package):
                raise ValueError(f'Unsafe sample package path for {identifier}')
            title, size, digest, kind = (row.get(field) for field in ('title', 'size_bytes', 'sha256', 'format'))
            if (not isinstance(title, str) or not title.strip() or type(size) is not int
                    or not 0 < size <= _MAX_PACKAGE_BYTES or not isinstance(digest, str)
                    or not SHA256_HEX.fullmatch(digest) or not isinstance(kind, str) or not kind.strip()):
                raise ValueError(f'Invalid sample metadata for {identifier}')
            records[identifier] = {'id': identifier, 'title': title, 'size_bytes': size, 'sha256': digest,
                                   'format': kind, 'package': package}
        return records

    def samples(self) -> list[dict]:
        """List manifest entries, without opening any of their source packages."""
        return [{field: value for field, value in row.items() if field != 'package'}
                for row in self._catalog().values()]

    def import_samples(self, ids: list[str]) -> dict[str, dict]:
        """Import byte-for-byte copies of the selected manifest packages."""
        if not ids:
            return {}
        manifest = self.manifest
        if manifest is None:
            return {identifier: _failed('No sample manifest is configured') for identifier in ids}
        try:
            catalog = self._catalog()
        except (OSError, ValueError) as exc:
            return {identifier: _failed(f'Cannot read sample manifest. {exc}') for identifier in ids}
        results, items = {}, []
        for identifier in dict.fromkeys(ids):
            row = catalog.get(identifier)
            if row is None:
                results[identifier] = _failed('Sample ID is not in the configured manifest')
                continue
            try:
                package = regular_managed_path(manifest.parent, row['package'])
                raw = read_regular(package, row['size_bytes'])
                digest = sha256(raw).hexdigest()
                if digest != row['sha256'] or len(raw) != row['size_bytes']:
                    results[identifier] = _failed('Sample bytes do not match the manifest', digest)
                    continue
            except (OSError, ValueError) as exc:
                results[identifier] = _failed(f'Cannot read registered sample package. {exc}')
                continue
            items.append((identifier, package.name, raw))
        return results | self.import_papers(items)

    def reprocess(self, papers: dict[str, str]) -> dict[str, dict]:
        release, materials = Workspace(self.workspace).reprocess_raw(papers.values())
        return {paper: _import_result({**materials[digest], 'source_registered': True, 'receipt_id': None}, release)
                for paper, digest in papers.items()}

    def import_arxiv_papers(self, items: list[tuple[str, str, bytes]], submissions: dict[str, dict]) -> dict[str, dict]:
        """Import downloaded papers with their original arXiv Atom metadata."""
        return self.import_papers(items, arxiv_submissions=submissions)

    def import_papers(self, items: list[tuple[str, str, bytes]], *,
                      arxiv_submissions: dict[str, dict] | None = None) -> dict[str, dict]:
        """Return a per-ID result for a batch of already downloaded packages."""
        results, submitted = {}, []
        counts = Counter(identifier for identifier, _, _ in items)
        for identifier, name, raw in items:
            if not isinstance(identifier, str) or not _ARXIV_ID.fullmatch(identifier):
                results[identifier] = _failed('Invalid arXiv ID')
            elif counts[identifier] > 1:
                results[identifier] = _failed('Duplicate arXiv ID in the import batch')
            elif not _safe_name(name):
                results[identifier] = _failed('Expected a safe source package filename')
            elif not isinstance(raw, bytes) or not 0 < len(raw) <= _MAX_PACKAGE_BYTES:
                results[identifier] = _failed('Expected nonempty source bytes within the package limit')
            else:
                submitted.append((identifier, name, raw))
        if not submitted:
            return results
        metadata = {}
        for identifier, name, _ in submitted:
            entry = (arxiv_submissions or {}).get(name)
            if entry and entry.get('id') == identifier and isinstance(entry.get('authors'), list):
                metadata[name] = entry
        try:
            options = {'arxiv_submissions': metadata} if metadata else {}
            report = Workspace(self.workspace).ingest_raw(((name, raw) for _, name, raw in submitted), **options)
        except (OSError, ValueError, RuntimeError) as exc:
            message = f'Could not publish submitted packages. {exc}'
            return results | {identifier: _failed(message, sha256(raw).hexdigest()) for identifier, _, raw in submitted}
        for (identifier, _, _), row in zip(submitted, report['inputs'], strict=True):
            results[identifier] = _import_result(row, report['release_id'])
        return results
