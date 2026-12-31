"""Map a pinned prepared source occurrence back to its retained original files."""
from bisect import bisect_right
from functools import cached_property
import json

from .core.fs import regular_managed_path
from .preparation.artifacts import SourceIndex, digest
from .preparation.projection import original_locator


class PreparedRanges:
    def __init__(self, snapshot, document):
        self.snapshot = snapshot
        self.entry = document['entry']
        self.binding = document['prepared']
        self.indices = {}

    def _map(self, name):
        binding = self.binding['maps'].get(name)
        if binding is None:
            return {}
        raw = regular_managed_path(self.snapshot, 'assets/' + binding['path']).read_bytes()
        if digest(raw) != binding['sha256']:
            raise ValueError('Prepared source map changed in the pinned snapshot')
        return json.loads(raw)

    @cached_property
    def segments(self):
        return self._map('source-map.json')['segments']

    @cached_property
    def starts(self):
        return [item['out_char_start'] for item in self.segments]

    @cached_property
    def projections(self):
        return {row['path']: row for row in self._map('source-projection.json').get('files', ())}

    def annotate(self, span, result):
        path = span['path']
        start, end = span['char_start'], span['char_end']
        if start == end:
            return
        if path == self.entry:
            span['source_kind'] = 'prepared_entry'
            span.pop('archive_uri', None)
            result['original_ranges'] = list(self._pieces(start, end))
        elif path in self.projections:
            span['source_kind'] = 'prepared_byte_projection'
            span.pop('archive_uri', None)
            result['original_ranges'] = [self._source(path, start, end)]

    def _pieces(self, start, end):
        offset = start
        for index in range(max(0, bisect_right(self.starts, start) - 1), len(self.segments)):
            segment = self.segments[index]
            first = segment['out_char_start']
            if first >= end:
                break
            low, high = max(start, first), min(end, segment['out_char_end'])
            if low >= high:
                continue
            if low != offset:
                raise ValueError('The prepared range has incomplete original source coverage')
            source_start = segment['char_start'] + low - first
            yield self._source(segment['path'], source_start, source_start + high - low)
            offset = high
        if offset != end:
            raise ValueError('The prepared range has incomplete original source coverage')

    def _source(self, path, start, end):
        if path not in self.indices:
            raw = regular_managed_path(self.snapshot, 'sources/' + path).read_bytes()
            self.indices[path] = SourceIndex(raw)
        index = self.indices[path]
        projection = self.projections.get(path)
        source = index.span(path, start, end, layer='projected' if projection else 'original')
        if projection:
            source['original_source'] = original_locator(source, projection, {}, text=index.text)
        return {'source': source}
