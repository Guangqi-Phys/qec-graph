"""Strict UTF-8 projections for explicitly identified TeX encodings."""
from __future__ import annotations

from bisect import bisect_left
from hashlib import sha256
import re
from typing import NotRequired, TypedDict

from ..core.errors import PackageError

_CODECS = {
    'utf8': 'utf-8', 'utf-8': 'utf-8',
    'latin1': 'iso-8859-1', 'iso-8859-1': 'iso-8859-1',
    'latin2': 'iso-8859-2', 'iso-8859-2': 'iso-8859-2',
    'latin9': 'iso-8859-15', 'iso-8859-15': 'iso-8859-15',
    'ansinew': 'cp1252', 'cp1252': 'cp1252', 'windows-1252': 'cp1252',
    'macroman': 'mac_roman', 'mac-roman': 'mac_roman', 'mac_roman': 'mac_roman',
    'gbk': 'gbk', 'big5': 'big5', 'big-5': 'big5',
    'shift_jis': 'shift_jis', 'shift-jis': 'shift_jis', 'shiftjis': 'shift_jis', 'sjis': 'shift_jis',
}
# Strict GBK and Big5 single-byte characters are ASCII. Shift-JIS also encodes
# halfwidth kana and punctuation in one byte.
_MULTIBYTE_CHARACTERS = {
    'big5': re.compile(r'[^\x00-\x7f]'),
    'gbk': re.compile(r'[^\x00-\x7f]'),
    'shift_jis': re.compile(r'[^\x00-\x7f\uff61-\uff9f]'),
}
_DECLARATION = re.compile(
    rb'^[ \t]*%[ \t]*![ \t]*TeX[ \t]+encoding[ \t]*=[ \t]*([\w-]+)|'
    rb'^[ \t]*\\usepackage\[([\w-]+)\]\{inputenc\}', re.I | re.M,
)


def declared_encoding(raw: bytes) -> str | None:
    matches = {next(group for group in match.groups() if group).decode('ascii').lower()
               for match in _DECLARATION.finditer(raw[:8192])}
    codecs = {_CODECS.get(name, name) for name in matches}
    if len(codecs) > 1:
        raise PackageError('unsupported_encoding', 'Conflicting TeX encoding declarations')
    return next(iter(codecs), None)


def supported_encoding(name: str) -> bool:
    return name.lower() in _CODECS


class EncodingMapping(TypedDict):
    encoding: str
    original_sha256: str
    multibyte_char_offsets: NotRequired[list[int]]


def project_encoding(raw: bytes, explicit: str | None = None) -> tuple[bytes, EncodingMapping | None]:
    encoding = explicit or declared_encoding(raw)
    codec = _CODECS.get(encoding.lower()) if encoding else 'utf-8'
    if codec is None:
        raise PackageError('unsupported_encoding', 'Unsupported declared TeX encoding')
    try:
        text = raw.decode(codec)
    except UnicodeDecodeError as exc:
        raise PackageError('unsupported_encoding', 'TeX bytes are not UTF-8 or do not match the declared encoding') from exc
    if codec == 'utf-8':
        return raw, None
    try:
        reversible = text.encode(codec) == raw
    except UnicodeEncodeError:
        reversible = False
    if not reversible:
        raise PackageError('unsupported_encoding', 'TeX bytes do not round-trip in the declared encoding')
    mapping: EncodingMapping = {'encoding': codec, 'original_sha256': sha256(raw).hexdigest()}
    if multibyte := _MULTIBYTE_CHARACTERS.get(codec):
        mapping['multibyte_char_offsets'] = [match.start() for match in multibyte.finditer(text)]
    return text.encode('utf-8'), mapping


def project_tex_files(
    files: dict[str, bytes], explicit: str | None = None,
) -> tuple[dict[str, bytes], dict[str, EncodingMapping]]:
    projected = dict(files)
    mappings: dict[str, EncodingMapping] = {}
    for path, raw in files.items():
        if path.lower().endswith('.tex'):
            projected[path], mapping = project_encoding(raw, explicit)
            if mapping:
                mappings[path] = mapping
    return projected, mappings


def original_range(mapping: EncodingMapping, span):
    """Translate half-open Unicode codepoint ranges into original byte ranges."""
    positions = mapping['multibyte_char_offsets'] if mapping['encoding'] in _MULTIBYTE_CHARACTERS else ()
    start, end = span['char_start'], span['char_end']
    return {'path': span['path'], 'encoding': mapping['encoding'],
            'file_sha256': mapping['original_sha256'],
            'byte_start': start + bisect_left(positions, start),
            'byte_end': end + bisect_left(positions, end),
            'line_start': span['line_start'], 'line_end': span['line_end']}
