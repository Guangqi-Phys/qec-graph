"""Read untrusted source packages without using extraction APIs or executing TeX."""
from __future__ import annotations

from dataclasses import dataclass
import gzip
import hashlib
import io
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import tarfile
import tempfile
import unicodedata
import zipfile
import zlib

from ..core.errors import PackageError as PackageError
from ..core.graph import canonical, hash_text
from .encoding import project_encoding


@dataclass(frozen=True)
class Limits:
    input_bytes: int = 32 * 1024 * 1024
    expanded_bytes: int = 64 * 1024 * 1024
    member_bytes: int = 16 * 1024 * 1024
    members: int = 2048
    depth: int = 16

    def __post_init__(self):
        for name, maximum in {'input_bytes': 128 << 20, 'expanded_bytes': 256 << 20,
                              'member_bytes': 128 << 20, 'members': 16384, 'depth': 64}.items():
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError(f'Invalid {name} limit (must be within 1..{maximum})')


@dataclass
class SourceTree:
    format: str
    files: dict[str, bytes]

    @property
    def manifest(self):
        return [{'path': path, 'size_bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
                for path, raw in sorted(self.files.items())]

    @property
    def digest(self):
        return hash_text(canonical(self.manifest))

    def materialize(self, destination):
        destination = Path(destination)
        destination.mkdir()
        for name, raw in sorted(self.files.items()):
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as output:
                output.write(raw)

    def entrypoints(self):
        candidates = []
        encoding_errors = []
        for name, raw in self.files.items():
            path = PurePosixPath(name)
            suffix = path.suffix.lower()
            if suffix not in ('', '.doc', '.tex') or (not suffix and path.name.startswith('.')):
                continue
            if suffix == '.doc' and (_NON_TEX_PREFIX.match(raw) or _BINARY_CONTROL.search(raw)):
                continue
            try:
                body = _tex_body(raw)
            except UnicodeDecodeError:
                if suffix == '.tex':
                    encoding_errors.append(name)
                continue
            if _document_entry(body, complete=suffix != '.tex'):
                candidates.append(name)
        if not candidates and encoding_errors:
            raise PackageError('unsupported_encoding',
                               'Non-UTF-8 TeX source requires an explicit encoding migration: '
                               + ', '.join(sorted(encoding_errors)))
        return sorted(candidates)


_DOCUMENT_CLASS = re.compile(r'\\(?:documentclass|documentstyle)\s*(?:\[[^\]]*\]\s*)?\{')
_BEGIN_DOCUMENT = re.compile(r'\\begin\s*\{document\}')
_TEX = re.compile(r'\\(?:documentclass|documentstyle|begin|input|def|newcommand|section)\b')
_NON_TEX_PREFIX = re.compile(br'\s*(?:<html|<!doctype|%pdf-)', re.I)
_BINARY_CONTROL = re.compile(br'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_WINDOWS_RESERVED = re.compile(r'(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?$', re.I)


def _tex_body(raw):
    return re.sub(r'\\[^\r\n]|%[^\r\n]*', lambda m: '' if m[0].startswith('%') else m[0],
                  raw.decode('utf-8'))


def _document_entry(text, *, complete=False):
    from .assembly import document_bounds
    from .entry import legacy_document, literal_entry_view

    if _DOCUMENT_CLASS.search(text) and _BEGIN_DOCUMENT.search(text):
        if not complete:
            return True
        begin, _, end = document_bounds(text)
        if begin is not None and end is not None and _DOCUMENT_CLASS.search(literal_entry_view(text)[:begin]):
            return True
    return legacy_document(text) is not None


def _path(name, limits):
    if name.startswith('/') or '\\' in name or any(ord(ch) < 32 for ch in name):
        raise PackageError('unsafe_archive', f'Unsafe archive path: {name!r}')
    while name.startswith('./'):
        name = name[2:]
    parts = name.rstrip('/').split('/')
    if len(parts) > limits.depth:
        raise PackageError('limit_exceeded', 'Archive directory depth exceeds limit')
    if any(not p or p in ('.', '..') or any(c in p for c in ':*?"<>|') or p.endswith((' ', '.'))
           or _WINDOWS_RESERVED.fullmatch(p) or len(p.encode('utf-8')) > 255 for p in parts):
        raise PackageError('unsafe_archive', f'Unsafe archive path: {name!r}')
    return '/'.join(parts)


def read_bounded(stream, maximum):
    raw = stream.read(maximum + 1)
    if len(raw) > maximum:
        raise PackageError('limit_exceeded', 'Source byte limit exceeded')
    return raw


class _TreeBuilder:
    def __init__(self, limits):
        self.limits = limits
        self.files = {}
        self.entries = set()
        self.paths = {}
        self.members = self.size = 0

    def add(self, name, directory, size, open_file):
        self.members += 1
        if self.members > self.limits.members:
            raise PackageError('limit_exceeded', 'Too many archive members')
        if directory and name in ('.', './'):
            return
        path = _path(name, self.limits)
        if path in self.entries:
            raise PackageError('unsafe_archive', f'Duplicate archive member: {path}')
        self.entries.add(path)
        parents = list(PurePosixPath(path).parents)[:-1]
        for item, is_dir in [(str(parent), True) for parent in reversed(parents)] + [(path, directory)]:
            normalized = unicodedata.normalize('NFC', item).casefold()
            previous = self.paths.setdefault(normalized, (item, is_dir))
            if previous != (item, is_dir):
                raise PackageError('unsafe_archive', f'Archive path collision: {item}')
        if directory:
            return
        maximum = min(self.limits.member_bytes, self.limits.expanded_bytes - self.size)
        if size < 0 or size > maximum:
            raise PackageError('limit_exceeded', 'Archive expanded or member size exceeds limit')
        with open_file() as stream:
            raw = stream.read(size + 1)
        if len(raw) != size:
            raise PackageError('damaged_archive', 'Archive member size differs from header')
        self.files[path] = raw
        self.size += len(raw)


_CHUNK_BYTES = 256 << 10
_ZIP_DIRECTORY_ENTRY = struct.Struct('<4s24x3H12x')
_TAR_EXTENSION_BYTES = 256 << 10
_TAR_EXTENSIONS = (tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.SOLARIS_XHDTYPE,
                   tarfile.GNUTYPE_LONGNAME, tarfile.GNUTYPE_LONGLINK)


class _BoundedTarInfo(tarfile.TarInfo):
    def _proc_member(self, archive):
        if self.type not in _TAR_EXTENSIONS:
            return super()._proc_member(archive)
        # tarfile handles these records before yielding a logical member.
        if self.size < 0:
            raise PackageError('damaged_archive', 'Invalid tar extension size')
        total = getattr(archive, '_qec_extension_bytes', 0) + self.size
        depth = getattr(archive, '_qec_extension_depth', 0)
        if self.size > _TAR_EXTENSION_BYTES or total > 4 << 20 or depth >= 32:
            raise PackageError('limit_exceeded', 'Tar extension metadata exceeds limit')
        archive._qec_extension_bytes = total
        archive._qec_extension_depth = depth + 1
        try:
            return super()._proc_member(archive)
        finally:
            archive._qec_extension_depth = depth


def _check_zip_members(stream, maximum):
    # Inspect bounded public-format bytes before ZipFile allocates its directory.
    stream.seek(0, 2)
    size = stream.tell()
    start = max(0, size - 65535 - 22)
    stream.seek(start)
    tail = stream.read(size - start)
    offset = tail.rfind(b'PK\x05\x06')
    if offset < 0 or len(tail) - offset < 22:
        raise zipfile.BadZipFile('Missing ZIP end of central directory')
    _, disk, directory_disk, disk_count, count, directory_size, _, comment = struct.unpack_from('<4s4H2LH', tail, offset)
    if len(tail) - offset != 22 + comment or disk or directory_disk or disk_count != count:
        raise zipfile.BadZipFile('Unsupported or inconsistent ZIP footer')
    end = start + offset
    if end >= 20:
        stream.seek(end - 20)
        locator = stream.read(20)
        if locator[:4] == b'PK\x06\x07':
            _, zip_disk, _, total_disks = struct.unpack('<4sLQL', locator)
            if zip_disk or total_disks != 1 or end < 76:
                raise zipfile.BadZipFile('Unsupported ZIP64 disk layout')
            stream.seek(end - 76)
            record = stream.read(56)
            fields = struct.unpack('<4sQHHIIQQQQ', record)
            if fields[0] != b'PK\x06\x06' or fields[1] != 44 or fields[4] or fields[5] or fields[6] != fields[7]:
                raise zipfile.BadZipFile('Unsupported or inconsistent ZIP64 footer')
            directory_size = fields[8]
            end -= 76
        elif count == 65535 or directory_size == 0xffffffff:
            raise zipfile.BadZipFile('Missing ZIP64 footer')
    position = end - directory_size
    if position < 0:
        raise zipfile.BadZipFile('Bad offset for ZIP central directory')
    if directory_size < (maximum + 1) * _ZIP_DIRECTORY_ENTRY.size:
        return
    for _ in range(maximum):
        stream.seek(position)
        header = stream.read(_ZIP_DIRECTORY_ENTRY.size)
        if len(header) != _ZIP_DIRECTORY_ENTRY.size:
            raise zipfile.BadZipFile('Truncated ZIP central directory')
        signature, name, extra, comment = _ZIP_DIRECTORY_ENTRY.unpack(header)
        if signature != b'PK\x01\x02':
            raise zipfile.BadZipFile('Invalid ZIP central directory header')
        position += _ZIP_DIRECTORY_ENTRY.size + name + extra + comment
        if position > end:
            raise zipfile.BadZipFile('Truncated ZIP central directory entry')
        if position == end:
            return
    raise PackageError('limit_exceeded', 'Too many archive members')


def _valid_tar_trailer(stream, offset, size):
    marker_bytes = 2 * tarfile.BLOCKSIZE
    stream.seek(offset)
    if stream.read(marker_bytes) != bytes(marker_bytes):
        return False
    padding_start = offset + marker_bytes
    padding_size = size - padding_start
    record_size = tarfile.RECORDSIZE
    if 0 < padding_size < record_size <= padding_start and size % record_size == 0:
        padding = stream.read(padding_size)
        if padding == bytes(padding_size):
            return True
        # Some old tar writers reused the previous physical record's buffer
        # when writing the final two zero blocks. Accept only that exact suffix.
        stream.seek(padding_start - record_size)
        return stream.read(padding_size) == padding
    return all(chunk.count(0) == len(chunk) for chunk in iter(lambda: stream.read(_CHUNK_BYTES), b''))


def _unpack(stream, size, compressed, limits, encoding=None):
    prefix = stream.read(262)
    stream.seek(0)
    tree = _TreeBuilder(limits)
    if prefix.startswith((b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08')):
        _check_zip_members(stream, limits.members)
        with zipfile.ZipFile(stream) as archive:
            for item in archive.infolist():
                mode = stat.S_IFMT(item.external_attr >> 16)
                if item.flag_bits & 1 or mode not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise PackageError('unsafe_archive', 'Encrypted or special ZIP member')
                if item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise PackageError('unsupported_format', 'ZIP member must be stored or DEFLATE')
                tree.add(item.orig_filename, item.is_dir(), item.file_size, lambda: archive.open(item))
        return SourceTree('gzip_zip' if compressed else 'zip', tree.files)
    try:
        archive = tarfile.open(fileobj=stream, mode='r:', tarinfo=_BoundedTarInfo)
    except tarfile.ReadError as exc:
        if prefix[257:262] == b'ustar':
            raise PackageError('damaged_archive', 'Invalid tar header') from exc
    else:
        with archive:
            for item in archive:
                if item.type not in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE) or item.issparse():
                    raise PackageError('unsafe_archive', 'Linked or special tar member')
                tree.add(item.name, item.isdir(), item.size, lambda: archive.extractfile(item))
            if not _valid_tar_trailer(stream, archive.offset, size):
                raise PackageError('damaged_archive', 'Tar missing a valid zero-block trailer')
        return SourceTree('tar.gz' if compressed else 'tar', tree.files)
    if size > min(limits.member_bytes, limits.expanded_bytes):
        raise PackageError('limit_exceeded', 'Standalone source exceeds expanded byte limit')
    stream.seek(0)
    raw = stream.read()
    header = raw.lstrip()
    if header.startswith(b'%!PS-Adobe-'):
        raise PackageError('unsupported_format',
                           'PostScript document supplied without TeX source; no structural graph was built')
    if header.startswith(b'%PDF-'):
        raise PackageError('unsupported_format',
                           'PDF document supplied without TeX source; no structural graph was built')
    if _NON_TEX_PREFIX.match(raw) or b'\x00' in raw:
        raise PackageError('unsupported_format', 'Expected TeX source, not PDF, HTML or binary data')
    projected, _ = project_encoding(raw, encoding)
    text = _tex_body(projected)
    if not _TEX.search(text) and not _document_entry(text):
        raise PackageError('unsupported_format', 'No recognizable standalone TeX syntax')
    return SourceTree('gzip_tex' if compressed else 'tex', {'main.tex': raw})


def unpack(raw, limits=Limits(), *, encoding=None):
    if len(raw) > limits.input_bytes:
        raise PackageError('limit_exceeded', 'Input package exceeds byte limit')
    try:
        with io.BytesIO(raw) as source:
            if not raw.startswith(b'\x1f\x8b'):
                return _unpack(source, len(raw), False, limits, encoding)
            # Bound headers and padding too. Spill large expanded streams to a
            # temporary file, then reuse that stream for format detection.
            maximum = limits.expanded_bytes + (4 << 20)
            with gzip.GzipFile(fileobj=source) as compressed, tempfile.SpooledTemporaryFile(max_size=4 << 20) as expanded:
                size = 0
                while chunk := compressed.read(min(_CHUNK_BYTES, maximum - size + 1)):
                    size += len(chunk)
                    if size > maximum:
                        raise PackageError('limit_exceeded', 'Source byte limit exceeded')
                    expanded.write(chunk)
                expanded.seek(0)
                return _unpack(expanded, size, True, limits, encoding)
    except (tarfile.TarError, zipfile.BadZipFile, EOFError, OSError, zlib.error, NotImplementedError) as exc:
        raise PackageError('damaged_archive', f'Could not read archive: {exc}') from exc
