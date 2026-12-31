"""Read-only access to arXiv's Atom search and versioned source packages."""

import gzip
import http.client
import io
import re
import tarfile
import time
import zlib
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree

from ..source.arxiv_id import _VERSION, _without_version, valid_id
from ..source.package import Limits


SCOPES: dict[str, str] = {
    'qec': 'Quantum error correction and fault tolerance in titles and abstracts across arXiv categories',
    'quant-ph': 'All submissions in the Quantum Physics category, including cross-listed papers',
    'all': 'All submissions in the selected date range across arXiv categories',
}
MAX_PAGE_SIZE = 2_000
MAX_QUERY_RESULTS = 30_000
_API = 'https://export.arxiv.org/api/query'
_SOURCE = 'https://export.arxiv.org/src/'
_HOSTS = {'arxiv.org', 'www.arxiv.org', 'export.arxiv.org'}
_NAMESPACE = {'atom': 'http://www.w3.org/2005/Atom', 'opensearch': 'http://a9.com/-/spec/opensearch/1.1/'}
_ATOM_FEED = '{' + _NAMESPACE['atom'] + '}feed'
_QEC_TERMS = (
    'quantum error correction', 'quantum error correcting', 'quantum error-correcting',
    'fault tolerant quantum', 'fault-tolerant quantum', 'quantum fault tolerance',
    'quantum LDPC', 'QLDPC', 'quantum stabilizer code', 'quantum surface code',
    'quantum CSS code', 'quantum color code', 'quantum colour code',
)
_TEX = re.compile(rb'\\(?:documentclass|documentstyle|begin|input|def|newcommand|section)\b'
                  rb'|(?m:^[ \t]*\\magnification[ \t]*=[ \t]*(?:\\magstep\d+\b|\d+\b))')
_HTML = re.compile(rb'\s*(?:<!doctype\s+html\b|<html\b|<head\b|<body\b)', re.I)
_SOURCE_LIMIT = Limits().input_bytes
_ATOM_LIMIT = 32 << 20
_PREFIX_BYTES = 64 << 10
_RATE_LOCK = Lock()
_MIN_INTERVAL = 3.0
_next_request_at = 0.0
_MAX_ATTEMPTS = 3
_TRANSIENT = {408, 429, 500, 502, 503, 504}
_MAX_RETRY_WAIT = 15.0


class ArxivError(RuntimeError):
    """An upstream request or response failed without yielding a usable result."""

    def __init__(self, message, *, status=None, retryable=False, retry_after=0.0):
        super().__init__(message)
        self.status = status
        self.retryable = retryable
        self.retry_after = retry_after


def _is_tar_header(prefix):
    if len(prefix) < tarfile.BLOCKSIZE:
        return False
    try:
        tarfile.TarInfo.frombuf(prefix[:tarfile.BLOCKSIZE], encoding='utf-8', errors='surrogateescape')
    except tarfile.HeaderError:
        return False
    return True


def _source_prefix(raw):
    if not raw.startswith(b'\x1f\x8b'):
        return raw[:_PREFIX_BYTES], False
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
            return compressed.read(_PREFIX_BYTES), True
    except (OSError, EOFError, zlib.error) as exc:
        raise ArxivError('arXiv returned a damaged gzip source package') from exc


def _source_extension(raw):
    if not raw or len(raw) > _SOURCE_LIMIT:
        raise ArxivError('arXiv source package is empty or exceeds the workspace byte limit')
    prefix, compressed = _source_prefix(raw)
    if _HTML.match(prefix.removeprefix(b'\xef\xbb\xbf')):
        raise ArxivError('arXiv returned HTML instead of a TeX source package')
    if _is_tar_header(prefix):
        return '.tar.gz' if compressed else '.tar'
    if prefix.startswith(b'PK\x03\x04'):
        return '.gz' if compressed else '.zip'
    # Some older papers have only a typeset original. Keep the original bytes.
    # Workspace registration reports them as unparsed, never as TeX evidence.
    if prefix.startswith((b'%PDF-', b'%!PS-Adobe-')):
        if compressed:
            return '.gz'
        if b'%%EOF' in raw[-1024:]:
            return '.pdf' if prefix.startswith(b'%PDF-') else '.ps'
        raise ArxivError('Typeset document is missing its end marker')
    if b'\x00' not in prefix and not prefix.lstrip().startswith((b'%PDF-', b'%!PS')) and _TEX.search(prefix):
        return '.gz' if compressed else '.tex'
    raise ArxivError('arXiv did not return a recognized source package')


def package_name(identifier: str, raw: bytes) -> str:
    """Return a safe inbox filename without changing the source package bytes."""
    if not valid_id(identifier):
        raise ValueError('Invalid arXiv identifier')
    return identifier.replace('/', '_') + _source_extension(raw)


def _utc_minute(value):
    return (isinstance(value, datetime) and value.utcoffset() == timedelta(0)
            and value.second == value.microsecond == 0)


def _search_params(scope, start, end, offset, limit):
    if scope not in SCOPES:
        raise ValueError('Unknown arXiv search scope')
    if not (_utc_minute(start) and _utc_minute(end) and start < end):
        raise ValueError('arXiv search dates must be increasing UTC minute boundaries')
    if type(offset) is not int or offset < 0:
        raise ValueError('arXiv page offset must be a nonnegative integer')
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE_SIZE or offset + limit > MAX_QUERY_RESULTS:
        raise ValueError('arXiv page exceeds the query window limit')
    last_minute = end - timedelta(minutes=1)
    dates = f'submittedDate:[{start:%Y%m%d%H%M} TO {last_minute:%Y%m%d%H%M}]'
    if scope == 'qec':
        terms = ' OR '.join(f'{field}:"{term}"' for field in ('ti', 'abs') for term in _QEC_TERMS)
        dates = f'({terms}) AND {dates}'
    elif scope == 'quant-ph':
        dates = f'cat:quant-ph AND {dates}'
    return {'search_query': dates, 'start': offset, 'max_results': limit,
            'sortBy': 'submittedDate', 'sortOrder': 'ascending'}


def _text(node, path):
    return ' '.join(node.findtext(path, default='', namespaces=_NAMESPACE).split())


def _link_id(value):
    parsed = urlsplit(value)
    if parsed.scheme not in {'http', 'https'} or parsed.netloc not in _HOSTS:
        return None
    path = unquote(parsed.path)
    if not path.startswith(('/abs/', '/pdf/')):
        return None
    identifier = path[5:].removesuffix('.pdf')
    return identifier if valid_id(identifier) else None


def _entry_id(node):
    identifier = _link_id(_text(node, 'atom:id'))
    if identifier is None:
        raise ValueError('Invalid or error entry identifier')
    versions = {identifier} if _VERSION.search(identifier) else set()
    for link in node.findall('atom:link', _NAMESPACE):
        if link.get('rel') != 'alternate' and link.get('title') != 'pdf':
            continue
        target = _link_id(link.get('href', ''))
        if target and _without_version(target) == _without_version(identifier) and _VERSION.search(target):
            versions.add(target)
    if len(versions) != 1:
        raise ValueError('Missing or conflicting arXiv source version')
    return versions.pop()


def _atom_date(node, field):
    value = datetime.fromisoformat(_text(node, f'atom:{field}'))
    if value.utcoffset() is None:
        raise ValueError('Missing arXiv time zone')
    return value.astimezone(UTC)


def _entry(node, start, end):
    identifier = _entry_id(node)
    title = _text(node, 'atom:title')
    published, updated = _atom_date(node, 'published'), _atom_date(node, 'updated')
    authors = [_text(author, 'atom:name') for author in node.findall('atom:author', _NAMESPACE)]
    if not title or any(not name for name in authors) or not start <= published < end or updated < published:
        raise ValueError('Incomplete or out-of-window arXiv entry')
    return {'id': identifier, 'title': title, 'published': published.isoformat(),
            'updated': updated.isoformat(), 'authors': authors}


def _atom_feed(raw):
    xml = raw.decode('utf-8-sig')
    if '<!DOCTYPE' in xml or '<!ENTITY' in xml:
        raise ValueError('DTD declarations are not supported in arXiv feeds')
    feed = ElementTree.fromstring(xml)
    if feed.tag != _ATOM_FEED:
        raise ValueError('Missing arXiv Atom feed')
    return feed


def _parse_page(raw, start, end, offset, limit):
    try:
        feed = _atom_feed(raw)
        total = int(_text(feed, 'opensearch:totalResults'))
        first = int(_text(feed, 'opensearch:startIndex'))
        rows = [_entry(node, start, end) for node in feed.findall('atom:entry', _NAMESPACE)]
    except (ElementTree.ParseError, ValueError) as exc:
        raise ArxivError(f'Could not read arXiv search response: {exc}') from exc
    expected = min(limit, max(0, total - offset))
    if total < 0 or first != offset or len(rows) != expected:
        raise ArxivError('arXiv returned an incomplete or inconsistent search page', retryable=True)
    dates = [row['published'] for row in rows]
    if len({row['id'] for row in rows}) != len(rows) or dates != sorted(dates):
        raise ArxivError('arXiv returned duplicate or out-of-order results', retryable=True)
    return rows, total


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # The fixed export endpoints serve requests directly. An automatic
        # redirect would make a second request outside the rate limiter.
        return None


def _retry_after(headers):
    value = headers.get('Retry-After', '').strip()
    if value.isdecimal():
        return float(value)
    if value:
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError):
            pass
    return 0.0


def _read_response(response, limit):
    if response.status != 200:
        raise ArxivError(f'arXiv returned unexpected HTTP status {response.status}', status=response.status)
    if response.headers.get('Content-Type', '').lower().startswith('text/html'):
        raise ArxivError('arXiv returned an HTML document instead of the requested data')
    length = response.headers.get('Content-Length')
    if length is not None and (not length.isdecimal() or int(length) > limit):
        raise ArxivError('arXiv response exceeds the byte limit or has an invalid Content-Length')
    raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ArxivError('arXiv response exceeds the byte limit')
    if length is not None and len(raw) != int(length):
        raise ArxivError('arXiv returned an incomplete response body', retryable=True)
    return raw


class ArxivClient:
    """One in-process rate limit for all metadata and package requests."""

    def __init__(self):
        self._opener = build_opener(_NoRedirect())

    def _request(self, request, limit):
        global _next_request_at
        with _RATE_LOCK:
            delay = _next_request_at - time.monotonic()
            if delay > _MAX_RETRY_WAIT:
                raise ArxivError('arXiv requested a pause before further requests', retryable=True, retry_after=delay)
            if delay > 0:
                time.sleep(delay)
            _next_request_at = time.monotonic() + _MIN_INTERVAL
            try:
                with self._opener.open(request, timeout=30) as response:
                    return _read_response(response, limit)
            except HTTPError as exc:
                retry_after = _retry_after(exc.headers or {})
                _next_request_at = max(_next_request_at, time.monotonic() + retry_after)
                exc.close()
                raise ArxivError(f'arXiv returned HTTP {exc.code}', status=exc.code,
                                 retryable=exc.code in _TRANSIENT, retry_after=retry_after) from exc
            except (URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
                raise ArxivError('Could not complete the connection to arXiv', retryable=True) from exc

    def _get(self, url, limit):
        request = Request(url, headers={'User-Agent': 'qec-graph (arXiv research console)',
                                        'Accept-Encoding': 'identity'})
        for attempt in range(_MAX_ATTEMPTS):
            try:
                return self._request(request, limit)
            except ArxivError as exc:
                if not exc.retryable or exc.retry_after > _MAX_RETRY_WAIT or attempt + 1 == _MAX_ATTEMPTS:
                    raise

    def search(self, scope: str, start: datetime, end: datetime, offset: int, limit: int) -> tuple[list[dict], int]:
        """Search a half-open UTC interval by the original submission date."""
        params = _search_params(scope, start, end, offset, limit)
        raw = self._get(f'{_API}?{urlencode(params)}', _ATOM_LIMIT)
        return _parse_page(raw, start, end, offset, limit)

    def _withdrawn(self, identifier: str) -> bool:
        """Check an exact-version withdrawal notice only after a missing source."""
        if not _VERSION.search(identifier):
            return False
        try:
            raw = self._get(f"{_API}?{urlencode({'id_list': identifier})}", _ATOM_LIMIT)
            node, = _atom_feed(raw).findall('atom:entry', _NAMESPACE)
            if _entry_id(node) != identifier:
                return False
            comment = node.findtext('{http://arxiv.org/schemas/atom}comment') or ''
            return bool(re.match(r"(?i)\s*(?:(?:this|the) (?:paper|article|submission|preprint) "
                                 r"(?:has been|was|is) )?withdrawn\b", ' '.join(comment.split())))
        except (ArxivError, ElementTree.ParseError, ValueError):
            # Never infer withdrawal from a 404 or an unrelated response.
            return False

    def download(self, identifier: str) -> bytes:
        """Download the unchanged source bytes for the given arXiv identifier."""
        if not valid_id(identifier):
            raise ValueError('Invalid arXiv identifier')
        try:
            raw = self._get(_SOURCE + quote(identifier, safe='/'), _SOURCE_LIMIT)
        except ArxivError as exc:
            if exc.status == 404 and self._withdrawn(identifier):
                raise ArxivError('arXiv reports this version as withdrawn. No source available (HTTP 404).',
                                 status=404) from exc
            raise
        _source_extension(raw)
        return raw
