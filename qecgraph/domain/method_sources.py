"""Locate implementation evidence in registered TeX. Never dereference URLs or execute listings."""
from __future__ import annotations

import re

from ..source.prose import active_text

METHODS = frozenset({'distance', 'decoder', 'circuit_optimization'})
LINK = re.compile(r'https?://[^\s{}<>"\\]+')
IMPLEMENTATION = re.compile(
    r'\b(?:source\s+code|implementation(?:s)?|software|repository|code\s+(?:is\s+)?(?:available|released|published)|'
    r'(?:simulation|python)\s+code|implemented|scripts?|package|code\s+availability)\b', re.I)
LISTING = re.compile(
    r'\\begin\{(lstlisting|minted|verbatim)\}(?:\[[^\]\n]*\])?(?:\{[^{}\n]*\})?\s*'
    r'(?P<code>.*?)\\end\{\1\}', re.S)
SENTENCE = re.compile(r'(?<!Ref\.)(?<=[.!?])\s+|\n[ \t]*\n')
CITATION = re.compile(r'\\cite(?:num|p|t)?\s*\{([^,{}]+)\}')
AVAILABILITY = re.compile(r'\b(?:available|released|published|provided|can be found|github|gitlab|repository|'
                          r'source code|implementation (?:is )?(?:at|in|from))\b', re.I)


def _implementation_statement(statement, item):
    if not IMPLEMENTATION.search(statement) or re.search(
            r'\b(?:not available|no (?:source )?code|unavailable|without (?:an? )?implementation)\b', statement, re.I):
        return False
    if item['url'] and re.match(r'https?://(?:www\.)?(?:arxiv\.org/|doi\.org/(?!10\.5281/zenodo\.))', item['url'], re.I):
        return False
    return 'citation_key' not in item or AVAILABILITY.search(statement) is not None


def bibliography_links(graph, version):
    """Retain a URL only when the key and URL both resolve uniquely."""
    entries = {}
    for node in graph['nodes']:
        if node['kind'] != 'bib_entry' or not node.get('source'):
            continue
        key = node['data'].get('bibliography_key') or node['title']
        urls = list(LINK.finditer(node['latex']))
        if key in entries or len(urls) != 1:
            entries[key] = None
            continue
        span = node['source']
        url = urls[0][0].rstrip('.,;:)')
        start = span['char_start'] + urls[0].start()
        line = span['line_start'] + node['latex'].count('\n', 0, urls[0].start())
        entries[key] = {'url': url, 'source': {**span, 'source_version_id': version['id'],
                        'snapshot_id': version['snapshot_id'], 'char_start': start,
                        'char_end': start + len(url), 'line_start': line, 'line_end': line}}
    return entries


def _available(masked, listings, bibliography):
    """Bound the search to a local statement. Bare citations are insufficient."""
    for match in LINK.finditer(masked):
        url = match[0].rstrip('.,;:)')
        if len(url) > 2048 or len(url) <= 8:
            continue
        yield match.start(), match.start() + len(url), {'status': 'author_reference', 'url': url}
    for match in CITATION.finditer(masked):
        if link := bibliography.get(match[1]):
            yield *match.span(), {'status': 'author_reference', 'url': link['url'],
                                  'citation_key': match[1], 'url_source': link['source']}
    for match in listings:
        if masked[match.start()] == '@' and match['code'].strip():
            yield *match.span('code'), {'status': 'author_listing', 'url': None}


def implementation_sources(text, methods, bibliography):
    """Return evidence by (kind, name), and unbound links for manual disambiguation."""
    bound, unresolved = {}, []
    listings = list(LISTING.finditer(text))
    if not listings and not LINK.search(text) and (not bibliography or not CITATION.search(text)):
        return bound, unresolved
    # Replace literal payloads before masking. A sentinel survives only in active text.
    text = active_text(LISTING.sub(lambda m: '@' + ' ' * (len(m[0]) - 1), text))
    for start, end, item in _available(text, listings, bibliography):
        left = max(0, start - 360)
        context = text[left:start]
        left += max((m.end() for m in SENTENCE.finditer(context)), default=0)
        right = end
        if item['url']:
            following = SENTENCE.search(text, end, end + 160)
            right = following.start() if following else min(len(text), end + 160)
        statement = text[left:start] + ' ' + text[end:right]
        if not _implementation_statement(statement, item):
            continue
        item.update(char_start=start, char_end=end)
        names = {(m['kind'], m['name']) for m in methods
                 if left <= m['start'] < start or end <= m['start'] < right}
        if not names:
            names = {(m['kind'], m['name']) for m in methods if m['name'].casefold() in statement.casefold()}
        if len(names) == 1 or (len(names) == 2 and re.search(
                r'\bimplementation of [^.,;]{1,80} in [\w-]+', statement, re.I)):
            for key in sorted(names):
                bound.setdefault(key, []).append(dict(item))
        else:
            unresolved.append(item)
    return bound, unresolved
