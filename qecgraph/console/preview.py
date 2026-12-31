"""Bounded text previews of registered original packages."""
from __future__ import annotations

import gzip
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import zlib

from ..core.fs import SHA256_HEX, read_regular
from ..source.encoding import project_encoding
from ..source.package import Limits, unpack
from ..workspace import Workspace


_LIMITS = Limits(expanded_bytes=32 << 20)
_PS_SCAN_BYTES = 8 << 20
_TEXT_CHARS = 96_000
_PAGE_LIMIT = 16
_PS_HEADER = b'%!PS-Adobe-'
_DVIPS = re.compile(rb'^%%Creator:[ \t]*dvips', re.I | re.M)
_EMBEDDED = {b'%%Begin' + name + b':': b'%%End' + name
             for name in (b'Document', b'Resource', b'Binary', b'Data')}
_OPAQUE = {b'%%EndBinary', b'%%EndData'}
_TOKEN = re.compile(rb'[\x00\t\n\f\r ]+|%[^\r\n]*|[^()<>\[\]{}/%\x00\t\n\f\r ]+|.')
_INTEGER = re.compile(rb'[+-]?[0-9]{1,8}')
_SPACE_ADJUST = {bytes([letter]): value for letter, value in zip(range(ord('c'), ord('k') + 1), range(-4, 5))}
_KERN = {bytes([letter]) for letter in b'lmnoqrst'}
_ESCAPES = dict(zip(b'nrtbf', b'\n\r\t\b\f'))
_LIGATURES = dict(zip(range(11, 16), ('ff', 'fi', 'fl', 'ffi', 'ffl')))


def _postscript_bytes(raw):
    if raw.startswith(_PS_HEADER):
        return raw[:_PS_SCAN_BYTES + 1]
    if raw.startswith(b'\x1f\x8b'):
        try:
            with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
                header = stream.read(len(_PS_HEADER))
                if header == _PS_HEADER:
                    return header + stream.read(_PS_SCAN_BYTES + 1 - len(header))
        except (OSError, EOFError, zlib.error) as exc:
            raise ValueError('Could not read the archived gzip for preview') from exc
    return None


def _document_lines(document, input_truncated):
    embedded = []
    for line in BytesIO(document):
        if embedded:
            if line.rstrip() == embedded[-1]:
                embedded.pop()
                continue
            if embedded[-1] in _OPAQUE:
                continue
        for marker, end in _EMBEDDED.items():
            if line.startswith(marker):
                embedded.append(end)
                break
        if not embedded:
            yield line
    if embedded and not input_truncated:
        raise ValueError('Unterminated embedded PostScript section')


def _pages(document, input_truncated):
    page = None
    body = bytearray()
    for line in _document_lines(document, input_truncated):
        if line.startswith(b'%%Page:'):
            fields = line[len(b'%%Page:'):].strip().rsplit(None, 1)
            if len(fields) != 2 or len(fields[1]) > 8 or not fields[1].isdigit():
                raise ValueError('Invalid dvips PostScript page marker')
            if page is not None:
                yield page, bytes(body)
            page = int(fields[1])
            body.clear()
        elif line.rstrip() == b'%%Trailer':
            break
        elif page is not None:
            body.extend(line)
    if page is not None:
        yield page, bytes(body)


def _escape(data, cursor):
    char = data[cursor]
    cursor += 1
    if char in b'01234567':
        end = cursor
        while end < min(len(data), cursor + 2) and data[end] in b'01234567':
            end += 1
        return int(data[cursor - 1:end], 8) & 255, end
    if char in b'\r\n':
        return None, cursor + int(char == ord('\r') and data[cursor:cursor + 1] == b'\n')
    return _ESCAPES.get(char, char), cursor


def _literal(data, start):
    """Read literal string escapes and parentheses without interpreting PostScript."""
    value = bytearray()
    depth = 1
    cursor = start
    while cursor < len(data):
        char = data[cursor]
        cursor += 1
        if char == ord('\\') and cursor < len(data):
            char, cursor = _escape(data, cursor)
        elif char == ord('('):
            depth += 1
        elif char == ord(')'):
            depth -= 1
            if not depth:
                return value, cursor
        if char is not None and len(value) <= _TEXT_CHARS:
            value.append(char)
    return None, cursor


def _text(value):
    return ''.join(_LIGATURES.get(char, chr(char)) if char in _LIGATURES or 32 <= char < 127 or char >= 160
                   else ' ' if char in b'\n\r\t' else '\ufffd' for char in value)


def _page_tokens(body):
    cursor = 0
    while cursor < len(body):
        token = _TOKEN.match(body, cursor)
        assert token is not None
        cursor = token.end()
        op = token[0]
        if not op.strip(b'\x00\t\n\f\r ') or op.startswith(b'%'):
            continue
        if op == b'(':
            value, cursor = _literal(body, cursor)
            yield value
        else:
            yield op


def _show_separator(op, operands, delta):
    # The dvips b–k macros show text, then move by a reused or explicit space.
    if not operands:
        if op in _SPACE_ADJUST:
            delta += _SPACE_ADJUST[op]
            return delta, ' ' if delta >= 10 else ''
        if op == b'p' or op in _KERN:
            return delta, ''
        if op == b'show':
            return delta, '\n'
    elif op == b'b' and len(operands) == 1:
        delta = operands[0]
        return delta, ' ' if delta >= 10 else ''
    elif op == b'y' and len(operands) == 2:
        return delta, '\n'
    return delta, None


def _page_text(body, maximum):
    parts = []
    delta = size = 0
    literal = None
    operands = []
    truncated = False
    for token in _page_tokens(body):
        if token is None:
            truncated = True
            break
        if isinstance(token, bytearray):
            literal = token
            operands.clear()
            continue
        if literal is None:
            continue
        if _INTEGER.fullmatch(token) and len(operands) < 2:
            operands.append(int(token))
            continue
        delta, separator = _show_separator(token, operands, delta)
        if separator is not None:
            part = _text(literal) + separator
            remaining = maximum - size
            if len(part) > remaining:
                parts.append(part[:remaining])
                truncated = True
                break
            if part:
                parts.append(part)
                size += len(part)
        literal = None
        operands.clear()
    lines = (' '.join(line.split()) for line in ''.join(parts).splitlines())
    return '\n'.join(line for line in lines if line), truncated


def _postscript_preview(data):
    if not _DVIPS.search(data[:65536]):
        raise ValueError('Only dvips PostScript is supported for text preview')
    input_truncated = len(data) > _PS_SCAN_BYTES
    truncated = input_truncated or not data.rstrip().endswith(b'%%EOF')
    sections = []
    remaining = _TEXT_CHARS
    found_text = False
    for number, body in _pages(data[:_PS_SCAN_BYTES], input_truncated):
        heading = f'Page {number}\n'
        if len(sections) >= _PAGE_LIMIT or remaining <= len(heading):
            truncated = True
            break
        text, cutoff = _page_text(body, remaining - len(heading))
        sections.append(heading + text)
        found_text |= bool(text)
        remaining -= len(heading) + len(text) + 2
        truncated |= cutoff
        if cutoff:
            break
    if not found_text:
        raise ValueError('No readable dvips page text was found within the preview limits')
    return {'format': 'postscript', 'text': '\n\n'.join(sections), 'truncated': truncated,
            'pages_previewed': len(sections), 'approximate': True,
            'notice': 'Approximate dvips text preview. Figures, layout and mathematical glyphs can be incomplete.'}


def _error_context(text, path, material):
    for diagnostic in material.get('diagnostics', []):
        span = diagnostic.get('source') or {}
        if diagnostic.get('severity') != 'error' or span.get('path') != path:
            continue
        offset = span.get('char_start')
        if isinstance(offset, int) and 0 <= offset < len(text):
            first = text.rfind('\n', 0, offset) + 1
            last = text.find('\n', offset)
            return {'line': text.count('\n', 0, first) + 1,
                    'text': text[max(first, offset-160):min(len(text) if last < 0 else last, offset+160)]}
    return None


def _tex_preview(raw, material):
    tree = unpack(raw, _LIMITS)
    path = material.get('entrypoint')
    if path not in tree.files or Path(path).suffix.lower() != '.tex':
        paths = sorted(name for name in tree.files if Path(name).suffix.lower() == '.tex')
        if len(paths) != 1:
            raise ValueError('No unique TeX file is available to preview')
        path, = paths
    decoded, _ = project_encoding(tree.files[path])
    text = decoded.decode('utf-8')
    return {'format': 'tex', 'path': path, 'text': text[:_TEXT_CHARS], 'truncated': len(text) > _TEXT_CHARS,
            'error_context': _error_context(text, path, material),
            'approximate': False, 'notice': 'Original TeX text excerpt from the archived package.'}


def preview(workspace: Path, digest: str) -> dict:
    """Return a capped preview of a package in the current machine release."""
    if not isinstance(digest, str) or not SHA256_HEX.fullmatch(digest):
        raise ValueError('Expected a registered archive SHA-256')
    target = Workspace(workspace)
    state, release = target.registry.read()
    material = state.get('materials', {}).get(digest)
    if material is None or material.get('archive_sha256') != digest:
        raise ValueError('Archive package is not registered in the current release')
    raw = read_regular(target.path('archive/blobs/sha256/' + digest), _LIMITS.input_bytes)
    if sha256(raw).hexdigest() != digest:
        raise ValueError('Archived source hash mismatch')
    data = _postscript_bytes(raw)
    result = _postscript_preview(data) if data is not None else _tex_preview(raw, material)
    return {**result, 'sha256': digest, 'release_id': release}
