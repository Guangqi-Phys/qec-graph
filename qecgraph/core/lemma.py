"""LemmaGraph projects declarations from the source, never inferred claims."""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
import re

from ..source.assembly import _mask_comments
from ..source.prose import active_text
from ..source.reading import _group, reading_projection
from .coordinates import SourceLines
from .graph import canonical, hash_text


RULE_VERSION = 'lemma-view-v2'
DECLARATION_KINDS = ('theorem', 'lemma', 'corollary', 'conjecture')
_ALIASES = {**{kind: kind for kind in DECLARATION_KINDS}, 'thm': 'theorem', 'lem': 'lemma',
            'cor': 'corollary', 'conj': 'conjecture'}
_KINDS = '|'.join(DECLARATION_KINDS)
_KEYWORD = re.compile(rf'\b(?:{_KINDS})\b', re.I)
NUMBERED_DECLARATION = re.compile(rf'(?:{_KINDS}) (?:\d+(?:\.\d+)*|[a-z])')
_BLOCKS = frozenset(DECLARATION_KINDS) | {'statement_other', 'section', 'paragraph', 'proof'}
_BEGIN = re.compile(r'\s*\\begin\s*\{([^{}]+)\}')
_REDEFINED = re.compile(r'\\(?:new|renew)environment\*?\s*\{([^{}]+)\}')
_STYLE = r'(?:\{\\(?:bf|it|em|sl|sc|bfseries|itshape)\s+|\\(?:textbf|textit|emph|textsc|loud|paragraph\*?)\s*\{)'
# Require a block boundary and a heading, not just a keyword or a label.
_PREFIX = re.compile(r'[ \t]*(?:(?:\\(?:noindent|bigskip|medskip|smallskip|par)\b|'
                     r'\\begin\s*\{(?:quote|quotation)\}|\\\\)[ \t]*)*')
_HEADING = re.compile(
    rf'(?:(?P<wrapper>\\proclaim\s*\{{|{_STYLE})[ \t]*)?'
    rf'(?P<title>(?P<kind>{_KINDS})\b(?:[~ \t]+(?:\d+(?:\.\d+)*|(?-i:[A-Z])))?)'
    r'(?P<mark>[.:]?)(?:[ \t]*\([^{}\n]*\)(?P<after>[.:]?))?'
    r'(?(wrapper)[ \t]*\})(?P<outer>[.:]?)(?!\d)', re.I)
_BOUNDARY = re.compile(
    r'\r?\n[ \t]*\r?\n|\\(?:par|demo|proclaim|(?:sub)*section|paragraph)\b|'
    rf'\\(?:begin|end)\s*\{{(?:quote|quotation|proof|{"|".join(_ALIASES)}|document)\*?\}}|'
    rf'{_STYLE}(?:Proof|Definition|Remark|Proposition|Example)\b|^[ \t]*Proof[.:]', re.I | re.M)
_PROCLAIM_END = re.compile(r'\\(endproclaim|proclaim)\b')
_REFERENCE = re.compile(r'[\s(~]*(?:see|of|cf|\\(?:\w*ref|\w*cite)|(?:in|from|by)[~\s]+\\\w*cite)\b', re.I)
_TITLE_BODY = re.compile(r'\s*(?:\(|\{\\(?:em|it|sl)\b|\$|(?:Let|If|For|Suppose|Assume|There|Every|Any|Given)\b)')
_ITALIC = re.compile(r'\s*\{\\(?:em|it|sl|itshape)\b')
_MATH = re.compile(r'\\.|\$\$?')
_MATH_END = {'$': '$', '$$': '$$', r'\(': r'\)', r'\[': r'\]'}


def _environment(node, redefined):
    """Respect the source's newtheorem heading, including custom aliases."""
    marker = _BEGIN.match(node['latex'])
    if not marker:
        return None
    name = marker[1].rstrip('*')
    heading = node['data'].get('heading')
    if heading is not None:
        name = reading_projection(heading)[0].rstrip('.:')
    elif name in redefined:
        return None
    kind = _ALIASES.get(name.lower())
    if kind == node['kind']:
        return node
    if kind and node['kind'] == 'statement_other':
        return {**node, 'kind': kind, 'title': kind, 'review_status': 'proposed'}
    return None


def _headings(view, blocks, loud):
    """Check heading positions against registered prose and inline math."""
    blocks.sort(key=lambda n: n['source']['char_start'])
    starts = [n['source']['char_start'] for n in blocks]
    tokens = _MATH.finditer(view)
    token, closing = next(tokens, None), None
    for match in _HEADING.finditer(view):
        start = match.start()
        index = bisect_right(starts, start) - 1
        if index < 0 or start >= blocks[index]['source']['char_end']:
            continue
        wrapper = match['wrapper'] or ''
        punctuated = match['mark'] or match['after'] or match['outer']
        if not (wrapper or punctuated):
            continue
        line = view.rfind('\n', starts[index], start) + 1 if wrapper else 0
        if not _PREFIX.fullmatch(view, max(line, starts[index]), start):
            continue
        if wrapper.startswith(r'\loud') and not loud:
            continue
        if not (punctuated or wrapper.startswith((r'\proclaim', r'\paragraph'))):
            if not _TITLE_BODY.match(view, match.end()):
                continue
        while token and token.start() < start:
            if not closing:
                closing = _MATH_END.get(token[0])
            elif token[0] == closing:
                closing = None
            token = next(tokens, None)
        if not closing:
            yield match, blocks[index]


def _statement_end(view, match, limit):
    if match['wrapper'] and match['wrapper'].startswith(r'\proclaim'):
        stop = _PROCLAIM_END.search(view, match.end(), limit)
        if stop and stop[1] == 'endproclaim' and view[match.end():stop.start()].strip():
            return stop.end()
        return None
    if _REFERENCE.match(view, match.end(), limit):
        return None
    # A typeset body may contain a blank line or a displayed equation.
    if _ITALIC.match(view, match.end(), limit):
        group = _group(view, match.end(), limit)
        if group:
            return group[2]
    stop = _BOUNDARY.search(view, match.end(), limit)
    body = view[match.end():stop.start() if stop else limit].rstrip(' \t\r\n\0')
    return match.end() + len(body) if body else None


def _hand_set(text, blocks):
    # One statement may span multiple parser blocks and one paragraph may
    # contain multiple statements. Locate both boundaries in the original file.
    view = active_text(text, registered_body=True)
    loud = r'\loud' in text and re.search(
        r'\\def\\loud#1\s*\{\s*\\noindent\s*\{\\bf\s+#1\s*\}\s*\}', _mask_comments(text))
    headings = list(_headings(view, blocks, loud))
    lines = SourceLines(text)
    for i, (match, parent) in enumerate(headings):
        start = match.start()
        limit = headings[i + 1][0].start() if i + 1 < len(headings) else len(view)
        end = _statement_end(view, match, limit)
        if end is None:
            continue
        kind = match['kind'].lower()
        source = dict(parent['source'], char_start=start, char_end=end,
                      line_start=lines.line_at(start), line_end=lines.line_at(end - 1))
        latex = text[start:end]
        reading, _ = reading_projection(latex, kind=kind)
        content = hash_text(latex)
        yield {'id': 'declaration:' + hash_text(canonical([parent['id'], start, kind])),
               'title': ' '.join(match['title'].replace('~', ' ').split()), 'kind': kind, 'origin': 'parser',
               'source_role': 'body', 'source': source, 'latex': latex, 'reading_text': reading,
               'labels': [], 'review_status': 'proposed', 'verification_status': 'not_verified',
               'content_sha256': content, 'revision': hash_text(canonical([RULE_VERSION, source, content])),
               'data': {'source_node_id': parent['id'], 'rule_version': RULE_VERSION}}


def _before_proof(node, proofs):
    """A proof may be nested inside the statement environment in the source."""
    source = node['source']
    start = source['char_start']
    index = bisect_right(proofs, start)
    if index == len(proofs) or proofs[index] >= source['char_end']:
        return node
    latex = node['latex'][:proofs[index] - start].rstrip()
    span = dict(source, char_end=start + len(latex), line_end=source['line_start'] + latex.count('\n'))
    content = hash_text(latex)
    # The original record and fragment files contain the entire environment.
    result = {k: v for k, v in node.items() if k not in ('record_path', 'fragment_path')}
    result.update(source=span, latex=latex, reading_text=reading_projection(latex, kind=node['kind'])[0],
                  content_sha256=content, revision=hash_text(canonical([RULE_VERSION, span, content])))
    return result


def lemma_nodes(nodes, file_text):
    """Retain typed source occurrences and locate explicit hand-set headings."""
    groups = defaultdict(list)
    for node in nodes:
        source = node.get('source')
        if node.get('origin') != 'parser' or not source or node.get('source_role') != 'body':
            continue
        if node['kind'] in _BLOCKS:
            groups[source.get('source_version_id'), source['path']].append(node)
    for (version, path), group in groups.items():
        if path.lower().endswith(('.bib', '.bbl')):
            continue
        text = file_text(version, path)
        redefined = set(_REDEFINED.findall(_mask_comments(text))) if 'environment' in text else set()
        proofs = sorted(n['source']['char_start'] for n in group if n['kind'] == 'proof')
        blocks = []
        for node in group:
            if node['kind'] in ('paragraph', 'section'):
                blocks.append(node)
            elif node['kind'] != 'proof' and (result := _environment(node, redefined)):
                yield _before_proof(result, proofs)
        if blocks and _KEYWORD.search(text):
            for result in _hand_set(text, blocks):
                yield _before_proof(result, proofs)
