import gzip
import io
import tarfile
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from qecgraph.console import arxiv


START = datetime(2025, 1, 2, tzinfo=UTC)
END = START + timedelta(days=1)
TEX = b'\\documentclass{article}\n\\begin{document}Hello\\end{document}'


def entry(identifier='2501.00001v2', *, published='2025-01-02T00:00:59Z', link=''):
    return (
        f'<entry><id>http://arxiv.org/abs/{identifier}</id>{link}'
        '<title>Quantum\nerror correction &amp; recovery</title>'
        f'<published>{published}</published><updated>2025-01-03T00:00:00Z</updated>'
        '<author><name>Alice Example</name></author><author><name>Bob Example</name></author></entry>'
    )


def feed(*entries, total=None, offset=0):
    count = len(entries) if total is None else total
    return (
        '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:o="http://a9.com/-/spec/opensearch/1.1/">'
        f'<o:totalResults>{count}</o:totalResults><o:startIndex>{offset}</o:startIndex>'
        + ''.join(entries) + '</feed>'
    ).encode()


def response(body, **headers):
    stream = io.BytesIO(body)
    stream.status = 200
    stream.headers = headers
    return stream


class ArxivDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.client = arxiv.ArxivClient()
        self.client._get = Mock()

    def test_query_is_cross_category_and_half_open(self):
        self.client._get.return_value = feed(entry())
        rows, total = self.client.search('qec', START, END, 0, 1)
        params = parse_qs(urlsplit(self.client._get.call_args.args[0]).query)
        query, = params['search_query']
        self.assertIn('ti:"quantum error correction"', query)
        self.assertIn('abs:"quantum error correction"', query)
        self.assertNotIn('cat:', query)
        self.assertIn('submittedDate:[202501020000 TO 202501022359]', query)
        self.assertEqual(params['sortBy'], ['submittedDate'])
        self.assertEqual(params['sortOrder'], ['ascending'])
        self.assertEqual(total, 1)
        self.assertEqual(rows, [{
            'id': '2501.00001v2', 'title': 'Quantum error correction & recovery',
            'published': '2025-01-02T00:00:59+00:00', 'updated': '2025-01-03T00:00:00+00:00',
            'authors': ['Alice Example', 'Bob Example'],
        }])

    def test_legacy_feed_binds_version_from_official_link(self):
        self.client._get.return_value = feed(entry('quant-ph/0501001', link=(
            '<link rel="alternate" href="http://arxiv.org/abs/quant-ph/0501001v1"/>'
            '<link title="pdf" rel="related" href="https://arxiv.org/pdf/quant-ph/0501001v1.pdf"/>'
        )), offset=3, total=4)
        rows, total = self.client.search('quant-ph', START, END, 3, 2)
        self.assertEqual((rows[0]['id'], total), ('quant-ph/0501001v1', 4))
        params = parse_qs(urlsplit(self.client._get.call_args.args[0]).query)
        self.assertEqual(params['search_query'], ['cat:quant-ph AND submittedDate:[202501020000 TO 202501022359]'])
        self.assertEqual(params['start'], ['3'])

    def test_all_scope_preserves_count_for_client_to_split(self):
        self.client._get.return_value = feed(entry(), total=35_000)
        self.assertEqual(self.client.search('all', START, END, 0, 1)[1], 35_000)
        params = parse_qs(urlsplit(self.client._get.call_args.args[0]).query)
        self.assertEqual(params['search_query'], ['submittedDate:[202501020000 TO 202501022359]'])

    def test_invalid_boundaries_and_pages_make_no_request(self):
        for args in (
            ('bad', START, END, 0, 1), ('qec', START.replace(tzinfo=None), END, 0, 1),
            ('qec', START, END + timedelta(seconds=1), 0, 1), ('qec', END, START, 0, 1),
            ('qec', START, END, 0, 2_001), ('qec', START, END, 29_999, 2),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.client.search(*args)
        self.client._get.assert_not_called()

    def test_incomplete_or_inconsistent_feed_fails_closed(self):
        examples = (
            feed(total=1), feed(entry(), offset=2), feed(entry(), entry(), total=2),
            feed(entry('2501.00001')), feed(entry(published='2025-01-03T00:00:00Z')),
            feed(entry(link='<link rel="alternate" href="https://arxiv.org/abs/2501.00001v3"/>')),
            b'<not-atom/>', b'<!DOCTYPE feed><feed/>',
        )
        for body in examples:
            with self.subTest(body=body[:100]), self.assertRaises(arxiv.ArxivError):
                self.client._get.return_value = body
                self.client.search('qec', START, END, 0, 2)

    def test_empty_complete_page_is_valid(self):
        self.client._get.return_value = feed()
        self.assertEqual(self.client.search('all', START, END, 0, 1), ([], 0))


class ArxivDownloadTests(unittest.TestCase):
    def test_package_names_preserve_format_and_make_legacy_id_safe(self):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w') as archive:
            item = tarfile.TarInfo('main.tex')
            item.size = len(TEX)
            archive.addfile(item, io.BytesIO(TEX))
        self.assertEqual(arxiv.package_name('2501.00001v2', TEX), '2501.00001v2.tex')
        self.assertEqual(arxiv.package_name('hep-th/9901001v2', gzip.compress(TEX)), 'hep-th_9901001v2.gz')
        self.assertEqual(arxiv.package_name('math.GT/0703001v1', gzip.compress(buffer.getvalue())),
                         'math.GT_0703001v1.tar.gz')
        for invalid in ('../9901001v1', 'x/../0501001', 'quant-ph%2F0501001v2', '2501.00001v0',
                        '2500.00001v2', '2513.00001v2', '1501.0001v1', '0706.00001v1', '2401.00000v1'):
            with self.subTest(identifier=invalid):
                self.assertFalse(arxiv.valid_id(invalid))

    def test_only_exact_version_notice_can_classify_a_missing_source_as_withdrawn(self):
        from qecgraph.console.jobs import _paper_issue
        comment = ('<comment xmlns="http://arxiv.org/schemas/atom">'
                   'This paper has been withdrawn by the authors.</comment>')
        for identifier, notice, expected in (
                ('quant-ph/0610028v4', comment, 'withdrawn'),
                ('quant-ph/0610028v3', comment, 'source_unavailable'),
                ('quant-ph/0610028v4', comment.replace('has been withdrawn', 'discusses withdrawn papers'),
                 'source_unavailable'),
                ('quant-ph/0610028v4', '', 'source_unavailable')):
            with self.subTest(identifier=identifier, expected=expected):
                client = arxiv.ArxivClient()
                body = feed(entry(identifier, link=notice))
                client._get = Mock(side_effect=[arxiv.ArxivError('arXiv returned HTTP 404', status=404), body])
                with self.assertRaises(arxiv.ArxivError) as raised:
                    client.download('quant-ph/0610028v4')
                self.assertEqual(_paper_issue('failed', str(raised.exception), '', 'download'), expected)
                self.assertEqual(parse_qs(urlsplit(client._get.call_args.args[0]).query),
                                 {'id_list': ['quant-ph/0610028v4']})

    def test_typeset_original_is_archived_separately_from_tex(self):
        for header, extension in [(b'%PDF-1.7', '.pdf'), (b'%!PS-Adobe-3.0', '.ps')]:
            raw = header + b'\n% typeset source\n%%EOF\n'
            self.assertEqual(arxiv.package_name('2501.00001v1', raw), '2501.00001v1' + extension)
            packed = gzip.compress(raw)
            self.assertEqual(arxiv.package_name('2501.00001v1', packed), '2501.00001v1.gz')

    def test_returns_raw_versioned_source_and_rejects_invalid_bodies(self):
        client = arxiv.ArxivClient()
        raw = gzip.compress(TEX)
        client._get = Mock(return_value=raw)
        self.assertIs(client.download('hep-th/9901001v2'), raw)
        self.assertEqual(client._get.call_args.args[0], 'https://export.arxiv.org/src/hep-th/9901001v2')
        for unsupported in (b'<html>Unavailable</html>', gzip.compress(b'<!doctype html>Unavailable'),
                            b'%PDF-1.7\n\\begin{document}', b'\x1f\x8b', b''):
            with self.subTest(body=unsupported), self.assertRaises(arxiv.ArxivError):
                client._get.return_value = unsupported
                client.download('2501.00001v1')

    def test_legacy_plain_tex_magnification_is_recognized_without_reencoding_source(self):
        plain = b'\n\\magnification=\\magstep1\n\\centerline{Example}\nA paragraph.\n\\bye\n'
        raw = gzip.compress(plain)
        client = arxiv.ArxivClient()
        client._get = Mock(return_value=raw)
        identifier = 'quant-ph/9604015v2'
        self.assertIs(client.download(identifier), raw)
        self.assertEqual(arxiv.package_name(identifier, raw), 'quant-ph_9604015v2.gz')
        with self.assertRaises(arxiv.ArxivError):
            arxiv.package_name(identifier, b'A sentence about \\magnification=1234 rather than TeX source')

    def test_rate_limit_is_shared_by_clients_and_honors_retry_after(self):
        first, second = arxiv.ArxivClient(), arxiv.ArxivClient()
        rate_limited = HTTPError('https://export.arxiv.org/src/2501.00001v1', 429, 'Slow down',
                                 {'Retry-After': '7'}, io.BytesIO())
        first._opener.open = Mock(side_effect=[rate_limited, response(TEX)])
        second._opener.open = Mock(return_value=response(TEX))
        clock, delays = [1.0], []

        def advance(seconds):
            delays.append(seconds)
            clock[0] += seconds

        with (patch.object(arxiv, '_next_request_at', 0.0), patch.object(arxiv.time, 'monotonic', lambda: clock[0]),
              patch.object(arxiv.time, 'sleep', advance)):
            self.assertEqual(first.download('2501.00001v1'), TEX)
            self.assertEqual(second.download('2501.00002v1'), TEX)
        self.assertEqual(delays, [7.0, 3.0])

    def test_timeout_and_short_download_retry_without_returning_partial_data(self):
        client = arxiv.ArxivClient()
        client._opener.open = Mock(side_effect=[
            TimeoutError(), response(TEX[:-1], **{'Content-Length': str(len(TEX))}), response(TEX),
        ])
        with patch.object(arxiv, '_MIN_INTERVAL', 0.0), patch.object(arxiv, '_next_request_at', 0.0):
            self.assertEqual(client.download('2501.00001v1'), TEX)
        self.assertEqual(client._opener.open.call_count, 3)

    def test_denied_response_is_not_retried(self):
        client = arxiv.ArxivClient()
        client._opener.open = Mock(side_effect=HTTPError('https://export.arxiv.org', 403, 'Denied', {}, io.BytesIO()))
        with patch.object(arxiv, '_next_request_at', 0.0), self.assertRaises(arxiv.ArxivError) as failure:
            client.download('2501.00001v1')
        self.assertEqual(failure.exception.status, 403)
        self.assertFalse(failure.exception.retryable)
        client._opener.open.assert_called_once()


if __name__ == '__main__':
    unittest.main()
