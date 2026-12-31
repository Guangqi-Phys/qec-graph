"""Exercise the loopback console and its publication flow over HTTP."""
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import tempfile
from threading import Thread
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from qecgraph.console.server import console
from qecgraph.llm.config import DEFAULT_MODEL
from qecgraph.llm.providers.base import Completion
from qecgraph.workspace import Workspace


SOURCE = b"""\\documentclass{article}
\\title{Controlled Quantum Decoding Fixture}
\\author{A. Researcher}
\\begin{document}
\\maketitle
We use the MWPM decoder for surface codes.
\\end{document}
"""
ARXIV_ID = '2502.01234v1'
SAMPLE_ID = '2502.01235v1'


class FakeArxiv:
    def __init__(self):
        self.searches = []
        self.downloads = []

    def search(self, scope, start, end, position, limit):
        self.searches.append((scope, start, end, position, limit))
        return [{
            'id': ARXIV_ID, 'title': 'Controlled Quantum Decoding Fixture', 'authors': ['A. Researcher'],
            'published': '2025-02-01T00:00:00+00:00', 'updated': '2025-02-01T00:00:00+00:00',
        }], 1

    def download(self, identifier):
        self.downloads.append(identifier)
        if identifier != ARXIV_ID:
            raise AssertionError('Unexpected source request')
        return SOURCE


class ConsoleServerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.workspace = self.root / 'workspace'
        self.client = FakeArxiv()
        self.fixture_resource = self.root / 'resource'
        assets = self.fixture_resource / 'assets'
        assets.mkdir(parents=True)
        (assets / 'index.html').write_text('<meta name="qec-session" content="__QEC_TOKEN__">', encoding='utf-8')
        (assets / 'app.js').write_text("'use strict';", encoding='utf-8')
        (assets / 'style.css').write_text('body { color: black; }', encoding='utf-8')

    @contextmanager
    def running(self, **options):
        with patch('qecgraph.console.server.files', return_value=self.fixture_resource):
            with console(self.workspace, port=0, client=self.client, **options) as server:
                thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
                thread.start()
                try:
                    self.port = server.server_port
                    self.token = None
                    status, headers, html = self.request('GET', '/')
                    self.assertEqual(status, 200)
                    self.assertEqual(headers['x-frame-options'], 'DENY')
                    self.assertIn("frame-ancestors 'none'", headers['content-security-policy'])
                    self.token = re.search(rb'content="([^"]+)"', html)[1].decode()
                    self.assertNotEqual(self.token, '__QEC_TOKEN__')
                    yield
                finally:
                    server.shutdown()
                    thread.join(timeout=2)
                    self.assertFalse(thread.is_alive())

    def request(self, method, path, payload=None, *, authenticate=True, headers=None, query=None):
        connection = HTTPConnection('127.0.0.1', self.port, timeout=3)
        request_headers = {}
        if authenticate and self.token:
            request_headers['X-QEC-Token'] = self.token
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            request_headers['Content-Type'] = 'application/json'
        request_headers.update(headers or {})
        if query:
            path += '?' + urlencode(query)
        try:
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            raw = response.read()
            response_headers = {key.lower(): value for key, value in response.getheaders()}
            data = json.loads(raw) if response_headers.get('content-type', '').startswith('application/json') else raw
            return response.status, response_headers, data
        finally:
            connection.close()

    def success(self, method, path, payload=None, *, query=None):
        status, _, answer = self.request(method, path, payload, query=query)
        self.assertEqual(status, 200, answer)
        return answer

    def complete(self, job):
        deadline = monotonic() + 5
        while monotonic() < deadline:
            jobs = self.success('GET', '/api/status')['jobs']
            current = next(item for item in jobs if item['id'] == job)
            if current['state'] in ('complete', 'partial', 'failed', 'paused'):
                self.assertEqual(current['state'], 'complete', current)
                return current
            sleep(0.02)
        self.fail(f'Console job {job} did not complete')

    def test_external_link_can_open_only_the_top_level_document(self):
        with self.running():
            headers = {'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document'}
            self.assertEqual(self.request('GET', '/', headers=headers)[0], 200)
            self.assertEqual(self.request('GET', '/api/status', headers=headers)[0], 403)
            self.assertEqual(self.request('POST', '/api/jobs', {}, headers=headers)[0], 403)

    def test_trust_checks_reject_untrusted_posts_and_reads(self):
        with self.running():
            submission = {'kind': 'year', 'year': 2025}
            cases = (
                ('POST', '/api/jobs', False, {}),
                ('POST', '/api/jobs', True, {'X-QEC-Token': 'wrong'}),
                ('POST', '/api/jobs', True, {'Origin': 'http://elsewhere.invalid'}),
                ('POST', '/api/jobs', True, {'Sec-Fetch-Site': 'cross-site'}),
                ('GET', '/api/status', True, {'Host': 'elsewhere.invalid'}),
                ('GET', '/api/status', False, {}),
            )
            for method, path, authenticate, headers in cases:
                with self.subTest(method=method, path=path, headers=headers):
                    code, response_headers, _ = self.request(
                        method, path, submission if method == 'POST' else None,
                        authenticate=authenticate, headers=headers)
                    self.assertEqual(code, 403)
                    self.assertNotIn('access-control-allow-origin', response_headers)
            malformed, _, _ = self.request('POST', '/api/jobs', submission, headers={'Content-Type': 'text/plain'})
            self.assertEqual(malformed, 415)
            status = self.success('GET', '/api/status')
            self.assertEqual(status['jobs'], [])
            self.assertEqual(self.client.searches, [])

    def test_selected_sample_and_separate_read_only_reference(self):
        sample_dir = self.root / 'samples'
        packages = sample_dir / 'packages'
        packages.mkdir(parents=True)
        package = packages / 'sample.tex'
        package.write_bytes(SOURCE)
        manifest = sample_dir / 'manifest.json'
        manifest.write_text(json.dumps({'samples': [{
            'arxiv_id': SAMPLE_ID, 'title': 'Catalogued sample', 'package': 'packages/sample.tex',
            'size_bytes': len(SOURCE), 'sha256': sha256(SOURCE).hexdigest(), 'format': 'tex',
        }]}), encoding='utf-8')
        reference = Workspace(self.root / 'reference')
        reference.prepare()
        reference.ingest_raw([('reference.tex', SOURCE.replace(b'Controlled Quantum', b'Reference Quantum'))])
        marker = reference.registry.root / 'CURRENT.json'
        before = marker.read_bytes()
        with self.running(manifest=manifest, reference=reference.registry.root):
            available, = self.success('GET', '/api/samples')
            self.assertEqual(available['id'], SAMPLE_ID)
            self.assertNotIn('package', available)
            self.assertFalse(available['imported'])
            code, _, _ = self.request('POST', '/api/jobs', {'kind': 'samples', 'ids': ['2502.09999v1']})
            self.assertEqual(code, 400)
            code, _, _ = self.request('POST', '/api/detail', {'dataset': 'reference'})
            self.assertEqual(code, 404)
            job = self.success('POST', '/api/jobs', {'kind': 'samples', 'ids': [SAMPLE_ID]})['job']
            self.complete(job)
            row, = self.success('GET', '/api/samples')
            self.assertTrue(row['imported'])
            reference_papers = self.success('GET', '/api/search',
                                            query={'dataset': 'reference', 'graph': 'papers'})
            main_papers = self.success('GET', '/api/search', query={'dataset': 'main', 'graph': 'papers'})
            self.assertEqual(reference_papers['results'][0]['title'], 'Reference Quantum Decoding Fixture')
            reference_detail = self.success('GET', '/api/detail', query={
                'dataset': 'reference', 'graph': 'papers', 'id': reference_papers['results'][0]['id']})
            self.assertNotIn('ai', reference_detail)
            self.assertEqual(main_papers['results'][0]['title'], 'Controlled Quantum Decoding Fixture')
            self.assertEqual(self.client.downloads, [])
        self.assertEqual(marker.read_bytes(), before)

    def test_single_paper_codex_job_is_explicit_pinned_and_separate_from_collection(self):
        workspace = Workspace(self.workspace)
        workspace.prepare()
        cfg = self.workspace / 'qecgraph.toml'
        cfg.write_text(cfg.read_text().replace('provider = "openrouter"', 'provider = "codex"')
                       .replace(f'model = "{DEFAULT_MODEL}"', 'model = "gpt-6.2-sol"'))
        reply = Completion('{"items":[],"unresolved":[]}', 'gpt-6.2-sol')
        with (patch('qecgraph.console.ai.which', return_value='/usr/local/bin/codex'),
              patch('qecgraph.llm.providers.codex.CodexProvider.complete', return_value=reply) as provider,
              self.running()):
            self.assertFalse(self.success('GET', '/api/status')['ai']['ready'])
            cfg.write_text(cfg.read_text().replace('allow_source_upload = false', 'allow_source_upload = true'))
            status = self.success('GET', '/api/status')['ai']
            self.assertEqual(status, {'provider': 'codex', 'model': 'gpt-6.2-sol', 'ready': True, 'reason': ''})
            self.complete(self.success('POST', '/api/jobs', {'kind': 'year', 'year': 2025})['job'])
            paper, = self.success('GET', '/api/search', query={'graph': 'papers'})['results']
            query = {'graph': 'papers', 'id': paper['id']}
            detail = self.success('GET', '/api/detail', query=query)
            self.assertEqual(detail['ai']['completed'], 0)
            self.assertFalse(detail['ai']['complete'])
            request = {'kind': 'ai', 'dataset': 'main', 'release': detail['release'], 'sha256': sha256(SOURCE).hexdigest()}
            for override in ({'dataset': 'reference'}, {'release': '0' * 64}, {'sha256': '0' * 64},
                             {'model': 'other'}, {'prompt': 'untrusted'}, {'release': ''}):
                self.assertEqual(self.request('POST', '/api/jobs', {**request, **override})[0], 400)
            provider.assert_not_called()
            job = self.success('POST', '/api/jobs', request)['job']
            finished = self.complete(job)
            self.assertEqual(provider.call_count, 4)
            self.assertEqual(finished['kind'], 'ai')
            self.assertIn('4/4', finished['message'])
            self.assertIsNone(finished['start'])
            self.assertIsNone(self.success('GET', '/api/status')['checkpoint'])
            self.assertEqual(self.success('GET', '/api/items', query={'job': 'all'})['total'], 1)
            row, = self.success('GET', '/api/items', query={'job': job})['results']
            self.assertEqual((row['phase'], row['state']), ('ai', 'complete'))
            updated = self.success('GET', '/api/detail', query=query)
            self.assertTrue(updated['ai']['complete'])
            self.assertEqual(updated['ai']['completed'], 4)
            self.assertEqual(updated['release'], finished['release'])
            self.assertEqual(self.request('POST', '/api/jobs', {**request, 'release': updated['release']})[0], 400)
            self.assertEqual(provider.call_count, 4)

    def test_fake_arxiv_submission_is_searchable_with_source_evidence(self):
        with self.running():
            baseline = self.success('GET', '/api/summary')
            self.assertEqual(baseline['papers'], 0)
            job = self.success('POST', '/api/jobs', {'kind': 'year', 'year': 2025, 'cap': 1})['job']
            completed = self.complete(job)
            release = completed['release']
            items = self.success('GET', '/api/items', query={'job': job})
            archive = self.success('GET', '/api/items', query={'job': 'all', 'q': ARXIV_ID, 'state': 'imported'})
            self.assertEqual(archive['results'][0]['job'], job)
            self.assertEqual(self.success('GET', '/api/items', query={'job': 'all', 'state': 'failed'})['total'], 0)
            row, = items['results']
            self.assertEqual(row['paper'], ARXIV_ID)
            self.assertEqual(row['state'], 'imported')
            self.assertEqual(row['sha256'], sha256(SOURCE).hexdigest())
            self.assertEqual(self.client.downloads, [ARXIV_ID])
            summary = self.success('GET', '/api/summary', query={'release': release})
            self.assertEqual(summary['papers'], 1)
            self.assertEqual(summary['release'], release)
            self.assertGreater(summary['counts']['algebra'], 0)
            results = self.success('GET', '/api/search', query={
                'release': release, 'graph': 'algebra', 'kind': 'decoder', 'q': 'MWPM',
            })
            method, = results['results']
            detail = self.success('GET', '/api/detail', query={'graph': 'algebra', 'id': method['id']})
            self.assertEqual(detail['details']['status'], 'proposed')
            self.assertEqual(detail['details']['relation'], 'used_with')
            quote = self.success('GET', '/api/detail', query={'graph': 'source', 'id': method['source_id']})
            location = quote['details']['source']
            self.assertEqual(quote['text'], SOURCE.decode()[location['char_start']:location['char_end']])
            self.assertIn('We use the MWPM decoder for surface codes.', quote['text'])
            self.assertEqual(detail['details']['evidence']['line_end'], 6)
