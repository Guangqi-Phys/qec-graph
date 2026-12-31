"""Literal source metadata; no TeX execution, identity inference or remote lookup."""
from collections.abc import Iterator
from datetime import datetime
import re
from pylatexenc.latex2text import LatexNodes2Text
from .arxiv_id import valid_id
from .reading import _group
from .contracts import PaperMetadata


_ARXIV_ID = r'[0-9]{2}(?:0[1-9]|1[0-2])\.[0-9]{4,5}(?:v[1-9][0-9]*)?'
_ARXIV_ABS = re.compile(r'https?://(?:www\.)?arxiv\.org/abs/(' + _ARXIV_ID
                        + r'|[a-z][a-z.-]*/[0-9]{7}(?:v[1-9][0-9]*)?)/?', re.I)
_ARXIV_FILENAME = re.compile(r'(?<![0-9])' + _ARXIV_ID + r'(?![0-9]|v[0-9])')
_LEGACY_PACKAGE = re.compile(
    r'(?:arXiv-)?([a-z][a-z-]*(?:\.[A-Z]{2})?)_([0-9]{7}v[1-9][0-9]*)'
    r'(?:\.(?:tar(?:\.gz)?|tex(?:\.gz)?|gz|zip|pdf|ps))?')


def arxiv_identity(url: str | None, archive_names: list[str]) -> tuple[str | None, str | None, list[str]]:
    """Resolve local evidence for display without fetching or changing paper identity."""
    registered = _ARXIV_ABS.fullmatch(url) if url else None
    identifiers = {m[0] for name in archive_names for m in _ARXIV_FILENAME.finditer(name)}
    # The console replaces the slash in a versioned legacy ID with an underscore.
    # Only reverse that transform for an entire package name, never a title fragment.
    for name in archive_names:
        if package := _LEGACY_PACKAGE.fullmatch(name):
            identifier = package[1] + '/' + package[2]
            if valid_id(identifier):
                identifiers.add(identifier)
    candidates = sorted(identifiers)
    if registered:
        return registered[1], 'registered_url', candidates
    if len(candidates) == 1:
        return candidates[0], 'archive_filename', candidates
    return None, None, candidates


def _plain(value: str) -> str:
    return ' '.join(LatexNodes2Text().latex_to_text(value).split())


def _date(value: str | None) -> str | None:
    if not value or '\\' in value:
        return None
    for pattern, output in (('%Y-%m-%d', '%Y-%m-%d'), ('%Y/%m/%d', '%Y-%m-%d'),
                            ('%B %d, %Y', '%Y-%m-%d'), ('%d %B %Y', '%Y-%m-%d'),
                            ('%B %Y', '%Y-%m'), ('%Y-%m', '%Y-%m'), ('%Y', '%Y')):
        try:
            return datetime.strptime(value.strip(), pattern).strftime(output)
        except ValueError:
            continue
    return None


_FRONT_COMMAND = (
    r'\\(title|author|date|keywords|affiliation|altaffiliation|email|thanks)'
    r'(?:\[[^\]\n]*\])?\s*(?=\{)')
_FRONT_ADJACENT = re.compile(r'[ \t]*' + _FRONT_COMMAND)
_FRONT_LINE = re.compile(r'(?m)^' + _FRONT_ADJACENT.pattern)
_FRONT_END = re.compile(r'\\(?:maketitle\b|section\b|begin\s*\{abstract\}|end\s*\{document\})')


def literal_metadata(text: str) -> PaperMetadata:
    """Read literal title-block commands; do not evaluate arbitrary TeX macros."""
    result: PaperMetadata = {'title': None, 'authors': [], 'published_date': None, 'topics': [], 'link': None}
    if _ams_front_matter(text, result):
        return result
    # RevTeX places title/author/date after begin{document}. Read the front
    # matter up to the first abstract, section or maketitle, not the whole paper.
    from .entry import literal_entry_view

    visible = literal_entry_view(text)
    stop = _FRONT_END.search(visible)
    end = len(visible) if stop is None else stop.start()
    match = _FRONT_LINE.search(visible, 0, end)
    while match is not None:
        span = _group(text, match.end(), end)
        if span is None:
            match = _FRONT_LINE.search(visible, match.end(), end)
            continue
        raw = text[span[0]:span[1]]
        name = match[1]
        if name == 'title':
            result['title'] = _plain(raw) or None
        elif name == 'date':
            result['published_date'] = _date(raw)
        elif name == 'keywords':
            result['topics'] = [v.strip() for v in re.split(r'[,;]', _plain(raw)) if v.strip()]
        elif name == 'author':
            result['authors'].extend(_literal_authors(raw))
        pos = span[2]
        # A command may follow the preceding title-block group on the same line.
        adjacent = _FRONT_ADJACENT.match(visible, pos, end)
        match = adjacent or _FRONT_LINE.search(visible, pos, end)
    return result


def _literal_authors(raw: str) -> Iterator[str]:
    # Affiliation and correspondence commands are separate from the names.
    # Ambiguous comma or line-break author lists require explicit metadata.
    for drop in reversed(list(re.finditer(
            r'\\(?:thanks|email|affiliation|altaffiliation|institute|orcidlink|footnote|textsuperscript)\s*(?=\{)', raw))):
        arg = _group(raw, drop.end(), len(raw))
        if arg is not None:
            raw = raw[:drop.start()] + raw[arg[2]:]
    for part in re.split(r'\\and\b', raw):
        value = _plain(part)
        words = re.findall(r'[^\W\d_]+', value.casefold())
        if any(word != 'and' for word in words) and ',' not in value and r'\\' not in part:
            yield value


def _ams_front_matter(text: str, result: PaperMetadata) -> bool:
    from .entry import legacy_document, literal_entry_view

    document = legacy_document(text)
    if not document or document[0] != 'ams_tex':
        return False
    visible = literal_entry_view(text)
    stop = re.search(r'(?m)^[ \t]*\\(?:endtopmatter|abstract|enddocument)\b', visible)
    head = visible if stop is None else visible[:stop.start()]
    for name in ('title', 'author'):
        pattern = r'(?ms)^[ \t]*\\' + name + r'\b(.*?)\\end' + name + r'\b'
        for match in re.finditer(pattern, head):
            if value := _plain(match[1]):
                if name == 'title':
                    result['title'] = value
                else:
                    result['authors'].append(value)
    return True


