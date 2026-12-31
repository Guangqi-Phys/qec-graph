"""Archive-pinned legacy TeX encodings and source byte coordinates."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from qecgraph.core.errors import PackageError
from qecgraph.source.encoding import original_range, project_encoding
from qecgraph.validators import packaged_validator
from qecgraph.workspace import Workspace
from qecgraph.workspace_query import WorkspaceSession


class LegacyEncodingTests(unittest.TestCase):
    def test_gbk_ranges_cover_each_half_open_boundary(self):
        text = 'A¨中文\r\nend'
        raw = text.encode('gbk')
        projected, mapping = project_encoding(raw, 'gbk')
        self.assertEqual(projected.decode('utf-8'), text)
        self.assertEqual(mapping['multibyte_char_offsets'], [1, 2, 3])
        for start in range(len(text) + 1):
            for end in range(start, len(text) + 1):
                with self.subTest(start=start, end=end):
                    span = {'path': 'main.tex', 'char_start': start, 'char_end': end,
                            'line_start': 1, 'line_end': 2}
                    origin = original_range(mapping, span)
                    self.assertEqual(origin['byte_start'], len(text[:start].encode('gbk')))
                    self.assertEqual(origin['byte_end'], len(text[:end].encode('gbk')))
                    self.assertEqual(raw[origin['byte_start']:origin['byte_end']].decode('gbk'), text[start:end])
                    self.assertEqual(origin['file_sha256'], sha256(raw).hexdigest())

    def test_big5_byte_span_survives_an_ascii_range_after_a_double_byte_character(self):
        text = 'A\u5148BC'
        raw = text.encode('big5')
        projected, mapping = project_encoding(raw, 'big5')
        self.assertEqual(projected.decode(), text)
        span = original_range(mapping, dict(path='x.tex', char_start=2, char_end=4, line_start=1, line_end=1))
        self.assertEqual(raw[span['byte_start']:span['byte_end']], b'BC')

    def test_invalid_gbk_is_rejected(self):
        for raw in (b'\xA1', b'\xA1\x7F', b'\x80'):
            with self.subTest(raw=raw), self.assertRaises(PackageError) as error:
                project_encoding(raw, 'gbk')
            self.assertEqual(error.exception.status, 'unsupported_encoding')

    def test_mac_roman_nbsp_uses_single_byte_coordinates(self):
        projected, mapping = project_encoding(b'A\xCAB', 'mac_roman')
        self.assertEqual(projected.decode('utf-8'), 'A\xa0B')
        span = {'path': 'main.tex', 'char_start': 1, 'char_end': 2, 'line_start': 1, 'line_end': 1}
        origin = original_range(mapping, span)
        self.assertEqual((origin['byte_start'], origin['byte_end']), (1, 2))
        self.assertNotIn('multibyte_char_offsets', mapping)

    def test_shift_jis_distinguishes_halfwidth_and_fullwidth_characters(self):
        text = 'A｡　ｶ漢Z'
        raw = b'A\xa1\x81\x40\xb6\x8a\xbfZ'
        projected, mapping = project_encoding(raw, 'shift-jis')
        self.assertEqual(projected.decode('utf-8'), text)
        self.assertEqual(mapping['multibyte_char_offsets'], [2, 4])
        for index, char in enumerate(text):
            span = {'path': 'main.tex', 'char_start': index, 'char_end': index + 1,
                    'line_start': 1, 'line_end': 1}
            origin = original_range(mapping, span)
            self.assertEqual(raw[origin['byte_start']:origin['byte_end']], char.encode('shift_jis'))
        with self.assertRaises(PackageError):
            project_encoding(b'\x81', 'shift_jis')

    def test_registry_requires_offsets_only_for_multibyte_codecs(self):
        registry = packaged_validator('registry', check_formats=False)
        mapping_schema = registry.schema['properties']['materials']['additionalProperties']['properties']
        validator = registry.evolve(schema=mapping_schema['encoding_mappings']['additionalProperties'])
        digest = 'a' * 64
        self.assertTrue(validator.is_valid({'encoding': 'iso-8859-2', 'original_sha256': digest}))
        for codec in ('gbk', 'shift_jis'):
            self.assertFalse(validator.is_valid({'encoding': codec, 'original_sha256': digest}))
            self.assertTrue(validator.is_valid({'encoding': codec, 'original_sha256': digest,
                                               'multibyte_char_offsets': []}))

    def test_archive_pinned_encoding_survives_workspace_read(self):
        for codec, paragraphs in [('gbk', ('Before ¨.', 'After ¨.')),
                                  ('shift_jis', ('Beforeｶ　.', 'After　ｶ.')),
                                  ('mac_roman', ('Before\xa0NBSP.', 'After\xa0NBSP.'))]:
            with self.subTest(codec=codec), tempfile.TemporaryDirectory() as directory:
                workspace = Workspace(Path(directory))
                workspace.prepare()
                text = ('\\documentclass{article}\r\n\\begin{document}\r\n'
                        f'{paragraphs[0]}\r\n\r\n{paragraphs[1]}\r\n\\end{{document}}\r\n')
                raw = text.encode(codec)
                digest = sha256(raw).hexdigest()
                with workspace.path('qecgraph.toml').open('a', encoding='utf-8') as config:
                    config.write(f'\n[encodings]\n"{digest}" = "{codec}"\n')
                report = workspace.ingest_raw([('paper.tex', raw)])
                self.assertEqual(report['inputs'][0]['status'], 'processing_completed', report)
                self.assertEqual(workspace.path(f'archive/blobs/sha256/{digest}').read_bytes(), raw)
                source_tree_hash = report['inputs'][0]['source_tree_hash']
                self.assertEqual(workspace.path(f'sources/{source_tree_hash}/main.tex').read_bytes(), raw)
                self.assertTrue(workspace.validate()['passed'])

                session = WorkspaceSession(workspace.path('machine'), report['release_id'], profile='research')
                node = next(node for node in session._source_nodes.values()
                            if paragraphs[1] in node['latex'] and paragraphs[0] not in node['latex'])
                response = session.invoke('qec_fetch', {'identifier': node['id']})
                self.assertTrue(response['ok'], response)
                result = response['data']
                origin = result['original_ranges'][0]['source']
                self.assertEqual(origin['file_sha256'], digest)
                self.assertEqual(raw[origin['byte_start']:origin['byte_end']].decode(codec), result['text'])
