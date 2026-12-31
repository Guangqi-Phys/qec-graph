"""Read-only, source-bound views for a console pinned to one machine release."""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass, field
from functools import cached_property
from itertools import chain
from pathlib import Path
import re

from ..core.graph import hash_text
from ..core.lemma import NUMBERED_DECLARATION, lemma_nodes
from ..domain.algorithm_extract import normalize_algorithm_name
from ..domain.data_query import group_evidence, query as query_datagraph
from ..domain.research import RELATIONS
from ..workspace_query import WorkspaceSession


GRAPH_NAMES = ('papers', 'source', 'lemma', 'data', 'algebra', 'thoughts')
_TEXT_LIMIT = 16_000
_RELATION_LIMIT = 60
_MENTION_LIMIT = 20
_ENTITY_FIELDS = ('n', 'k', 'd', 'metric', 'value', 'value_unit', 'conditions')
_LINE_REFERENCE = re.compile(r'(.+):([1-9][0-9]{0,8})(?:-([1-9][0-9]{0,8}))?')


def _label(value):
    return value.replace('_', ' ').capitalize()


def _compact(text):
    return ' '.join(text.split())


def _snippet(text, terms=(), limit=220):
    preview = _compact(text)
    folded = preview.casefold()
    hit = next((folded.find(term) for term in terms if term in folded), 0)
    start = max(0, min(hit - 65, len(preview) - limit))
    return ('…' if start else '') + preview[start:start + limit] + (
        '…' if len(preview) > start + limit else '')


def _locators(record):
    return [item['source_locator'] for item in record.get('field_evidence', {}).values()
            if item.get('source_locator')]


def _version(row):
    source = row.get('source') or row.get('evidence') or {}
    data = row.get('data') or {}
    return (source.get('source_version_id') or row.get('source_version_id')
            or (data.get('source_ref') or {}).get('id') or next(iter(row.get('source_versions', ())), None))


@dataclass(slots=True)
class _Item:
    id: str
    title: str
    kind: str
    text: str
    raw: dict
    version: str | None
    source: dict | None = None
    context: str = ''
    title_key: str = field(init=False)
    search_key: str = field(init=False)

    def __post_init__(self):
        self.title_key = _compact(self.title).casefold()
        location = (self.source or {}).get('path', '')
        self.search_key = _compact(' '.join((self.title, self.kind, self.text, self.context,
                                             self.id, self.version or '', location))).casefold()


class Library:
    """Browse only registered query data, with no workspace or provider access."""

    def __init__(self, machine: Path, release: str | None = None):
        self.session = WorkspaceSession(machine, release_id=release, profile='research')
        self.release = self.session.release
        self._built: dict[str, dict[str, _Item]] = {}
        self._coverage: dict[str, dict[str, int]] = {}
        self._verified_files: set[str] = set()

    @property
    def _knowledge(self):
        return self.session.knowledge

    @property
    def _papers(self):
        return self._knowledge.papers

    @cached_property
    def _source_names(self):
        names = defaultdict(set)
        for material in self.session.state.get('materials', {}).values():
            version = material.get('source_version_id')
            if version in self._papers:
                names[version].update(material.get('original_names', ()))
        return {version: ' '.join(sorted(values)) for version, values in names.items()}

    def _paper_context(self, version):
        paper = self._papers.get(version, {})
        return ' '.join((paper.get('title') or '', paper.get('arxiv_id') or '',
                         paper.get('arxiv_title') or '', *paper.get('arxiv_authors', ()),
                         self._source_names.get(version, '')))

    def _paper_items(self):
        for version, paper in self._papers.items():
            context = ' '.join((self._paper_context(version), *paper['authors'], *paper['topics']))
            yield _Item(paper['id'], paper['title'], 'paper', paper['abstract'] or '',
                        paper, version, context=context)

    def _source_items(self, nodes):
        names = {version: self._paper_context(version) for version in self._papers}
        for node in nodes:
            kind = node['kind']
            version = (node.get('provenance') or node['source'])['source_version_id']
            raw_text = (self._knowledge.file_text(node) if kind == 'source_file' else node.get('latex', ''))
            text = node.get('reading_text') or raw_text
            title = node.get('title') or _label(kind)
            if title == kind:
                title = _label(kind)
            if kind == 'document' and version in self._papers:
                title = self._papers[version]['title']
            source = node.get('source')
            labels = ' '.join(node.get('labels', ()))
            context = ' '.join((names.get(version, ''), labels, raw_text if raw_text != text else ''))
            yield _Item(node['id'], title, kind, text, node, version, source, context)

    def _domain_items(self, graph):
        # Read the release-pinned evidence before ranking and paging browser cards.
        args = {'graph': graph, 'view': 'evidence', 'limit': 1_000_000_000}
        if graph == 'data':
            args['mention_limit'] = 1_000_000_000
        result = query_datagraph(self.session, args)
        self._coverage[graph] = {key: result[key] for key in ('unindexed_versions', 'outdated_versions')}
        data = result['results']
        if graph == 'data':
            for row in data:
                versions = row['source_versions']
                fields = (str(row[key]) for key in _ENTITY_FIELDS if row.get(key) is not None)
                mentions = (' '.join((m['id'], m['name'], m.get('literal') or '', m.get('quote') or '',
                                      (m.get('evidence') or m.get('source') or {}).get('path', '')))
                            for m in row['mentions'])
                context = ' '.join((*versions, *(self._paper_context(v) for v in versions),
                                    *mentions, *fields, *row['codes']))
                yield _Item(row['id'], row['name'], row['kind'], '', row, None, context=context)
            return
        ids = Counter(row['id'] for row in data)
        for row in data:
            record = row.get('record') or {}
            identifier = row['id']
            if ids[identifier] > 1:
                identifier = f'{row["kind"]}:{identifier}:{record.get("revision", "")}'
            yield self._evidence_item(row, identifier)

    def _evidence_item(self, row, identifier):
        source = next(iter(self._evidence_sources(row)), None)
        version = (source or {}).get('source_version_id') or _version(row)
        text = row.get('quote') or str(row.get('reported_value', ''))
        context = ' '.join((self._paper_context(version), row.get('literal') or '', *row.get('codes', ())))
        return _Item(identifier, row['name'], row['kind'], text, row, version, source, context)

    def _evidence_sources(self, row):
        source = row.get('evidence') or row.get('source')
        record = row.get('record')
        locators = _locators(self.session.visible.get((record['id'], record['revision']), {})) if record else []
        if not source and not locators and row.get('origin') == 'ai_extracted':
            data = row.get('data') or {}
            locators = self._proposal_sources(_version(row), data.get('extracted') or data)
        sources = []
        for locator in chain((source,) if source else (), locators):
            if locator not in sources:
                sources.append(locator)
        return sources

    def _entity_evidence(self, entity, start, end):
        for index, row in enumerate(entity.raw['mentions'][start:end], start):
            sources = self._evidence_sources(row)
            represented = {source.get('source_version_id') for source in sources}
            versions = [version for version in row.get('source_versions', ()) if version not in represented]
            contexts = [(source, source.get('source_version_id')) for source in sources]
            contexts.extend((None, version) for version in versions)
            for position, (source, version) in enumerate(contexts or [(None, None)]):
                primary = row.get('evidence') or row.get('source')
                quote = row.get('quote') if source and source == primary else None
                yield _Item(f'{index}:{position}:{entity.id}', row['name'], row['kind'], quote or '',
                            row, version, source)

    def _lemma_items(self):
        def file_text(version, path):
            return self._knowledge.file_text(self._knowledge.files[version, path])

        yield from self._source_items(lemma_nodes(self._knowledge.nodes.values(), file_text))

    def _thought_items(self):
        ids = Counter(row['id'] for row in self.session.visible.values())
        for row in self.session.visible.values():
            data = row['data']
            kind = row['kind']
            identifier = row['id'] if ids[row['id']] == 1 else f'{row["id"]}:{row["revision"]}'
            if kind == 'ai_extraction' and data.get('extraction_kind') == 'thought':
                yield self._semantic_item(identifier, row, 'research_thought_proposal', data['extracted'])
            elif kind == 'research_thought':
                yield self._semantic_item(identifier, row, kind, data)
        # Match the research search policy for legacy proposals; promoted
        # revisions already carry the same content in a newer registry.
        if 'ai_research_records' not in self.session.state:
            for row in self._knowledge.proposal_items.values():
                if row['kind'] == 'research_thought_proposal':
                    yield self._semantic_item(row['id'], row, row['kind'], row['data'])

    def _semantic_item(self, identifier, row, kind, data):
        version = _version(row)
        source = next(iter(_locators(row)), None)
        if source is None and (row.get('origin') == 'ai_proposal' or row['kind'] == 'ai_extraction'):
            source = next(self._proposal_sources(version, data), None)
        text = data.get('statement') or data.get('text') or data.get('claim') or ''
        title = data.get('name') or data.get('label') or _label(data.get('category') or kind)
        context = ' '.join((self._paper_context(version), data.get('source_quote') or ''))
        return _Item(identifier, title, kind, text, row, version, source, context)

    def _proposal_sources(self, version, data):
        for reference in data.get('source_refs', ()):
            match = _LINE_REFERENCE.fullmatch(reference)
            if not match or (version, match[1]) not in self._knowledge.files:
                continue
            file = self._knowledge.files[version, match[1]]
            text = self._knowledge.file_text(file)
            offsets = [0, *(line.end() for line in re.finditer('\n', text)), len(text)]
            first, last = int(match[2]), int(match[3] or match[2])
            if first <= last < len(offsets):
                start, end = offsets[first - 1], offsets[last]
                quote = data.get('source_quote')
                if start < end and (not quote or quote in text[start:end]):
                    yield self._knowledge.span(file, text, start, end)['source']

    def _items(self, graph):
        if graph not in GRAPH_NAMES:
            raise ValueError('Unknown graph')
        if graph not in self._built:
            if graph == 'papers':
                rows = self._paper_items()
            elif graph == 'source':
                rows = self._source_items(self._knowledge.nodes.values())
            elif graph in ('data', 'algebra'):
                rows = self._domain_items(graph)
            elif graph == 'thoughts':
                rows = self._thought_items()
            else:
                rows = self._lemma_items()
            self._built[graph] = {item.id: item for item in rows}
        return self._built[graph]

    def summary(self) -> dict:
        counts = {graph: len(self._items(graph)) for graph in GRAPH_NAMES}
        return {'release': self.release, 'papers': counts['papers'], 'counts': counts}

    def search(self, graph: str, query: str, offset: int = 0, limit: int = 20, kind: str = '',
               view: str = 'evidence') -> dict:
        if type(offset) is not int or type(limit) is not int or offset < 0 or not 1 <= limit <= 100:
            raise ValueError('Offset must be nonnegative and limit must be between 1 and 100')
        if view not in ('evidence', 'compare') or (view == 'compare' and graph not in ('data', 'algebra')):
            raise ValueError('Comparison requires DataGraph or AlgebraGraph evidence')
        phrase = _compact(query).casefold()
        numbered = graph == 'lemma' and NUMBERED_DECLARATION.fullmatch(phrase.replace('~', ' '))
        words = phrase.split()
        aliases = {name: normalize_algorithm_name(query.strip(), name).casefold()
                   for name in ('distance', 'decoder', 'circuit_optimization')} if words and graph == 'algebra' else {}
        results = []
        for item in self._items(graph).values():
            if kind and kind != item.kind:
                continue
            # Digits in version hashes and body text are not declaration numbers.
            if numbered and item.title_key != numbered[0]:
                continue
            score = 0 if numbered else _score(item, phrase, words, aliases.get(item.kind))
            if score is not None:
                results.append((score, item))
        if phrase:
            results.sort(key=lambda match: (match[0], match[1].title_key, match[1].id))
        coverage = self._coverage.get(graph, {})
        if view == 'compare':
            return {**self._compare(graph, results, offset, limit), **coverage}
        return {**coverage, 'release': self.release, 'total': len(results), 'offset': offset, 'limit': limit,
                'results': [self._card(graph, item, words) for _, item in results[offset:offset + limit]],
                'continuation': offset + limit if offset + limit < len(results) else None}

    def _compare(self, graph, matches, offset, limit):
        groups = sorted(group_evidence((item.raw for _, item in matches), compare=True),
                        key=lambda row: -row['occurrences'])
        page = groups[offset:offset + limit]
        if graph == 'algebra':
            examples = {(item.kind, item.title): item.id for _, item in reversed(matches)}
            page = [{**group, 'example_id': examples[group['kind'], group['name']]} for group in page]
        else:
            page = [{**group, **self._entity_fields(self._items('data')[group['example_id']].raw)} for group in page]
        return {'release': self.release, 'total': len(groups), 'offset': offset, 'limit': limit,
                'results': page, 'occurrences': sum(group['occurrences'] for group in groups),
                'continuation': offset + limit if offset + limit < len(groups) else None}

    def _card(self, graph, item, words=()):
        paper = self._papers.get(item.version, {})
        location = _location(item.source)
        subtitle = ' · '.join(part for part in (paper.get('title') if graph != 'papers' else
                                               ', '.join(paper.get('authors', [])), location) if part)
        source_id = self._source_id(graph, item)
        card = {'id': item.id, 'title': item.title, 'kind': item.kind, 'graph': graph,
                'subtitle': subtitle, 'snippet': _snippet(item.text, words), 'paper_id': paper.get('id'),
                'source_id': source_id, 'source': deepcopy(item.source),
                'source_version_id': item.version}
        if graph == 'data':
            card.update(self._entity_counts(item.raw))
            card.update(self._entity_fields(item.raw))
        return card

    @staticmethod
    def _entity_counts(row):
        return {'occurrences': row['occurrences'], 'source_versions': len(row['source_versions'])}

    @staticmethod
    def _entity_fields(row):
        return {key: deepcopy(row[key]) for key in _ENTITY_FIELDS if key in row}

    def _source_id(self, graph, item):
        if item.id in self._knowledge.nodes and (item.source or item.kind == 'source_file'):
            if graph == 'lemma' and item.source != self._knowledge.nodes[item.id]['source']:
                return f'excerpt:{graph}:{item.id}'
            return item.id
        if item.kind in ('paper', 'document'):
            document = self._knowledge.documents.get(item.version)
            if document and (file := self._knowledge.files.get((item.version, document['data']['entry']))):
                return file['id']
        if item.source and 'char_start' in item.source:
            return f'excerpt:{graph}:{item.id}'
        return None

    @cached_property
    def _edges(self):
        by_node = defaultdict(list)
        for edge in self.session.graph.source.graph['edges']:
            by_node[edge['source']].append(edge)
            if edge['target'] != edge['source']:
                by_node[edge['target']].append(edge)
        return by_node

    def detail(self, graph: str, identifier: str, mention_offset: int = 0) -> dict:
        if graph == 'source' and identifier.startswith('excerpt:'):
            _, owner, target = identifier.split(':', 2)
            if owner == 'data_mention':
                parts = target.split(':', 2)
                if len(parts) != 3 or not re.fullmatch(r'[0-9]{1,9}', parts[0]):
                    raise KeyError('Invalid DataGraph excerpt selector')
                entity = self._find('data', parts[2])
                index = int(parts[0])
                item = next((m for m in self._entity_evidence(entity, index, index + 1) if m.id == target), None)
                if item is None:
                    raise KeyError('No registered source excerpt for this entity')
            else:
                item = self._find(owner, target)
            if self._source_id(owner, item) != identifier:
                raise KeyError('No registered source excerpt for this item')
            span = item.source
            source_file = self._knowledge.files.get((span['source_version_id'], span['path']))
            return {**self._card(graph, item), 'id': identifier, 'release': self.release,
                    **self._file_detail(source_file, span)}
        item = self._find(graph, identifier)
        card = self._card(graph, item)
        if graph == 'papers':
            details = {key: value for key, value in item.raw.items() if key != 'abstract'}
            if card['source_id']:
                details['entry_file_id'] = card['source_id']
            text = item.text
        elif graph == 'data':
            details = self._record_detail(item)
            if type(mention_offset) is not int or mention_offset < 0:
                raise ValueError('Mention offset must be nonnegative')
            end = mention_offset + _MENTION_LIMIT
            papers = {paper['id']: {'paper_id': paper['id'], 'title': paper['title']}
                      for version in item.raw['source_versions']
                      if (paper := self._papers.get(version))}
            details['papers'] = sorted(papers.values(), key=lambda paper: (paper['title'].casefold(), paper['paper_id']))
            details['mentions'] = [
                self._mention_card(mention) for mention in self._entity_evidence(item, mention_offset, end)
            ]
            details['mention_continuation'] = end if end < card['occurrences'] else None
            text = item.text
        elif item.kind == 'source_file':
            return {**card, 'release': self.release, **self._file_detail(item.raw)}
        elif graph == 'lemma' or item.id in self._knowledge.nodes:
            text, details = self._node_detail(item, graph)
        else:
            text, details = item.text, self._record_detail(item)
        details['text_truncated'] = len(text) > _TEXT_LIMIT
        return {**card, 'release': self.release, 'text': text[:_TEXT_LIMIT], 'details': deepcopy(details)}

    def _mention_card(self, item):
        card = self._card('data_mention', item)
        card.update(paper_title=self._papers.get(item.version, {}).get('title'), location=_location(item.source),
                    text=item.text[:_TEXT_LIMIT], text_truncated=len(item.text) > _TEXT_LIMIT,
                    origin=item.raw.get('origin'), status=item.raw.get('status'), record=item.raw.get('record'),
                    data=item.raw.get('data'))
        if item.kind == 'hardware':
            card.update(self._entity_fields(item.raw))
        return card

    def _find(self, graph, identifier):
        try:
            return self._items(graph)[identifier]
        except KeyError:
            raise KeyError('No matching entry in the pinned release') from None

    def _node_detail(self, item, graph):
        node = item.raw
        edges = self._edges.get(item.id, [])
        details = {key: node[key] for key in (
            'labels', 'origin', 'review_status', 'verification_status', 'content_sha256', 'revision'
        ) if key in node}
        details.update(source=item.source, parent_id=self._knowledge.parents.get(item.id),
                       relations=edges[:_RELATION_LIMIT], relations_total=len(edges),
                       relations_truncated=len(edges) > _RELATION_LIMIT)
        if graph != 'source' or not item.source:
            return item.text, details
        span = item.source
        end = min(span['char_end'], span['char_start'] + _TEXT_LIMIT + 1)
        original = self.session.source_excerpt(item.id, span['char_start'], end)
        details.update({key: original[key] for key in ('source', 'original_ranges', 'resource_uri') if key in original})
        return original['latex'], details

    def _record_detail(self, item):
        details = {key: value for key, value in item.raw.items() if key != 'quote'}
        details['source'] = item.source
        data = details.get('data') or {}
        record = details.get('record') or {}
        raw = self.session.visible.get((record.get('id'), record.get('revision')), item.raw)
        relations = {key: data[key] for key in RELATIONS.get(raw['kind'], {}) if data.get(key)}
        details['relations'] = details.get('edges') or relations
        return details

    def _file_detail(self, node, span=None):
        if node is None:
            raise KeyError('Source file is not registered in this release')
        text = self._knowledge.file_text(node)
        digest = node['data']['sha256']
        if node['id'] not in self._verified_files:
            if hash_text(text) != digest:
                raise ValueError('Registered source file hash mismatch')
            self._verified_files.add(node['id'])
        start, stop = _file_range(node, text, span)
        end = min(start + _TEXT_LIMIT, stop)
        details = self._knowledge.span(node, text, start, end)
        details.update(text_truncated=end < stop, text_chars=stop - start)
        return {'text': text[start:end], 'details': details}


def _score(item, phrase, terms, alias):
    if not phrase:
        return 0
    if phrase == item.title_key or alias == item.title_key:
        return 0
    if phrase in item.title_key:
        return 1
    if phrase in item.search_key:
        return 2
    if all(term in item.search_key for term in terms):
        return 3
    return None


def _location(span):
    if not span or not span.get('path'):
        return ''
    start, end = span.get('line_start'), span.get('line_end')
    if start is None:
        return span['path']
    label = f'line {start}' if end in (None, start) else f'lines {start}–{end}'
    return f'{span["path"]}, {label}'


def _file_range(node, text, span):
    if span is None:
        return 0, len(text)
    path, digest = node['data']['path'], node['data']['sha256']
    snapshot = node['provenance']['snapshot_id']
    first, last = span['char_start'], span['char_end']
    if (span['path'] != path or span.get('file_sha256', digest) != digest
            or span.get('snapshot_id', snapshot) != snapshot or not 0 <= first < last <= len(text)):
        raise ValueError('Source excerpt does not match its registered file')
    return first, last
