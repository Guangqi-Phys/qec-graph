import gzip
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from qecgraph.console.ingest import Ingest
from qecgraph.console.preview import preview


POSTSCRIPT = br'''%!PS-Adobe-2.0
%%Creator: dvipsk example
%%EndProlog
%%Page: i 1
1 0 bop (Hel)m(lo)25 b(world\041)0 12 y
(Read)24 b(\(this\))g(\014le)0 14 y
%%BeginDocument: example.eps
%%Page: fake 99
(Hidden figure label) show
%%EndDocument
(Visible figure caption) show
eop
%%Page: ii 2
2 0 bop (/Ignored argument) pop
(Second page) show
eop
%%Trailer
%%EOF
'''
TEX = ('\\documentclass{article}\r\n\\begin{document}\r\n'
       'Original café.\r\n\\end{document}\r\n')


class ConsolePreviewTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / 'workspace'

    def import_original(self, name, raw, identifier='2401.00001v1'):
        result = Ingest(self.root).import_papers([(identifier, name, raw)])[identifier]
        self.assertTrue(result['registered'], result)
        self.assertEqual(result['sha256'], sha256(raw).hexdigest())
        return result

    def test_registered_compressed_dvips_preview_reads_only_displayed_page_text(self):
        raw = gzip.compress(POSTSCRIPT, mtime=0)
        material = self.import_original('paper.ps.gz', raw)
        self.assertEqual(material['status'], 'partial')
        with patch('qecgraph.console.preview.unpack', side_effect=AssertionError('TeX unpack should not run')):
            result = preview(self.root, material['sha256'])
        self.assertEqual(result['format'], 'postscript')
        self.assertTrue(result['approximate'])
        self.assertFalse(result['truncated'])
        self.assertEqual(result['pages_previewed'], 2)
        self.assertEqual(result['release_id'], material['release'])
        self.assertEqual(result['text'], 'Page 1\nHello world!\nRead (this) file\nVisible figure caption\n\nPage 2\nSecond page')
        blob = self.root / 'archive' / 'blobs' / 'sha256' / material['sha256']
        self.assertEqual(blob.read_bytes(), raw)
        self.assertFalse((self.root / 'human').exists())

    def test_postscript_preview_reports_text_and_page_limits(self):
        material = self.import_original('paper.ps', POSTSCRIPT)
        with patch('qecgraph.console.preview._PAGE_LIMIT', 1):
            result = preview(self.root, material['sha256'])
        self.assertTrue(result['truncated'])
        self.assertEqual(result['pages_previewed'], 1)
        self.assertNotIn('Second page', result['text'])
        with patch('qecgraph.console.preview._TEXT_CHARS', 18):
            capped = preview(self.root, material['sha256'])
        self.assertTrue(capped['truncated'])
        self.assertLessEqual(len(capped['text']), 18)

    def test_tex_preview_preserves_original_unicode_and_line_breaks(self):
        raw = gzip.compress(TEX.encode('utf-8'), mtime=0)
        material = self.import_original('paper.tex.gz', raw)
        result = preview(self.root, material['sha256'])
        self.assertEqual((result['format'], result['path'], result['text']), ('tex', 'main.tex', TEX))
        self.assertFalse(result['truncated'])
        self.assertFalse(result['approximate'])
        with patch('qecgraph.console.preview._TEXT_CHARS', 20):
            capped = preview(self.root, material['sha256'])
        self.assertTrue(capped['truncated'])
        self.assertEqual(capped['text'], TEX[:20])

    def test_malformed_tex_preview_keeps_the_reported_line_even_after_truncation(self):
        raw = TEX.replace('Original café.', 'Original café. {missing close').encode()
        material = self.import_original('broken.tex', raw)
        self.assertEqual(material['status'], 'partial')
        with patch('qecgraph.console.preview._TEXT_CHARS', 12):
            result = preview(self.root, material['sha256'])
        self.assertEqual(result['error_context']['line'], 3)
        self.assertIn('café. {missing close', result['error_context']['text'])

    def test_unregistered_or_modified_archive_is_never_displayed(self):
        material = self.import_original('paper.ps', POSTSCRIPT)
        archive = self.root / 'archive' / 'blobs' / 'sha256'
        unknown = b'Orphan file bytes'
        digest = sha256(unknown).hexdigest()
        (archive / digest).write_bytes(unknown)
        with patch('qecgraph.console.preview.read_regular') as read:
            with self.assertRaisesRegex(ValueError, 'not registered'):
                preview(self.root, digest)
            read.assert_not_called()
        (archive / material['sha256']).write_bytes(POSTSCRIPT.replace(b'world', b'wrong'))
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            preview(self.root, material['sha256'])
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            preview(self.root, '../outside')

    def test_unrecognized_postscript_creator_returns_an_error(self):
        material = self.import_original('paper.ps', POSTSCRIPT.replace(b'dvipsk', b'other'))
        with self.assertRaisesRegex(ValueError, 'Only dvips PostScript'):
            preview(self.root, material['sha256'])
