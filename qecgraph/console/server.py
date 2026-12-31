"""Loopback-only HTML application with registered-source actions."""
from __future__ import annotations

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
from pathlib import Path
import secrets
from threading import Lock, Thread
from urllib.parse import parse_qsl, urlsplit

from ..core.graph import strict_json_loads
from ..core.transactions import read_pointer, writer_lock
from ..registry import CURRENT_FORMAT
from ..workspace import Workspace
from . import ai
from .arxiv import ArxivClient
from .ingest import Ingest
from .jobs import Ledger, stamp
from .library import GRAPH_NAMES, Library

ASSETS = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
          '/style.css': ('style.css', 'text/css')}
CSP = ("default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
       "form-action 'none'; connect-src 'self'; img-src 'self' data:;")


def current(machine):
    path = machine / 'CURRENT.json'
    if not path.exists():
        return None
    return read_pointer(path, CURRENT_FORMAT)['revision']


def number(value, minimum=0, maximum=1_000_000_000):
    if not str(value).isascii() or not str(value).isdecimal() or not minimum <= int(value) <= maximum:
        raise ValueError('Invalid integer')
    return int(value)


class Application:
    def __init__(self, ledger, machine, reference=None, reference_release=None):
        self.ledger = ledger
        self.machine = machine
        self.reference = reference
        self.reference_release = reference_release
        self.libraries = {}
        self.lock = Lock()
        self.token = secrets.token_urlsafe()
        self.assets = {}
        for path, (filename, mime) in ASSETS.items():
            content = files('qecgraph.console').joinpath('assets', filename).read_bytes()
            self.assets[path] = (content.replace(b'__QEC_TOKEN__', self.token.encode()), mime)

    def releases(self):
        return {'main': current(self.machine),
                'reference': (self.reference_release or current(self.reference)) if self.reference else None}

    def _library(self, args):
        dataset = args.get('dataset', 'main')
        if dataset not in ('main', 'reference'):
            raise ValueError('Unknown dataset')
        release = self.releases()[dataset]
        if args.get('release') and args['release'] != release:
            raise ValueError('This release has changed. Reload the library to continue.')
        if not release:
            return None
        if dataset not in self.libraries or self.libraries[dataset].release != release:
            machine = self.machine if dataset == 'main' else self.reference
            self.libraries[dataset] = Library(machine, release)
        return self.libraries[dataset]

    def _browse(self, path, args):
        library = self._library(args)
        if path == '/api/summary':
            return library.summary() if library else dict(release=None, papers=0, counts=dict.fromkeys(GRAPH_NAMES, 0))
        graph = args.get('graph', 'papers')
        if graph not in GRAPH_NAMES:
            raise ValueError('Unknown graph')
        if path == '/api/detail':
            if library is None:
                raise KeyError('Empty library')
            detail = library.detail(graph, args['id'], mention_offset=number(args.get('mention_offset', 0)))
            if graph == 'papers' and args.get('dataset', 'main') == 'main':
                detail['ai'] = ai.paper_progress(self.machine.parent, library.session.state, detail['source_version_id'])
            return detail
        if not library:
            return {'results': [], 'total': 0, 'release': None}
        return library.search(graph, args.get('q', ''), number(args.get('offset',0)),
                              number(args.get('limit',20), 1, 100), args.get('kind',''), args.get('view','evidence'))

    def get(self, path, args):
        if path == '/api/status':
            return {**self.ledger.status(args.get('scope', 'qec')), 'releases': self.releases(),
                    'workspace': self.machine.parent.name, 'workspace_path': str(self.machine.parent),
                    'ai': ai.settings(self.machine.parent)}
        if path == '/api/preview':
            from .preview import preview
            return preview(self.machine.parent, args['sha256'])
        if path == '/api/samples':
            return self.ledger.samples()
        if path == '/api/items':
            job = None if args['job'] == 'all' else number(args['job'], 1)
            return self.ledger.items(job, args.get('q',''),
                                     number(args.get('offset',0)), args.get('state',''))
        if path not in ('/api/search', '/api/detail', '/api/summary'):
            raise KeyError(path)
        if len(args.get('q','')) > 300:
            raise ValueError('Use at most 300 characters for search')
        with self.lock:
            return self._browse(path, args)

    def post(self, path, body):
        if not isinstance(body, dict):
            raise ValueError('Expected an object')
        if path == '/api/jobs':
            if body.get('kind') == 'ai':
                with self.lock:
                    library = self._library({'dataset': 'main', 'release': body.get('release')})
                    return {'job': ai.enqueue(self.ledger, library, body, stamp(self.ledger.clock()))}
            return {'job': self.ledger.create(body)}
        if path == '/api/action':
            self.ledger.action(number(body['job'], 1), body['action'], body.get('cap'))
            return {'ok': True}
        raise KeyError(path)


class LocalServer(ThreadingHTTPServer):
    app: Application


class Handler(BaseHTTPRequestHandler):
    server_version = 'QECGraph'
    sys_version = ''

    def log_message(self, *args):
        # Paper queries and IDs must not be written to access logs.
        pass

    def _send(self, code, data, mime='application/json'):
        if mime == 'application/json':
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        for name, value in {'Content-Type': mime + '; charset=utf-8', 'Content-Length': str(len(data)),
                            'Cache-Control': 'no-store', 'Content-Security-Policy': CSP,
                            'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
                            'X-Frame-Options': 'DENY'}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def _trusted(self):
        port = self.server.server_port
        host = self.headers.get('Host', '')
        document = (self.command == 'GET' and self.path == '/'
                    and self.headers.get('Sec-Fetch-Mode') == 'navigate'
                    and self.headers.get('Sec-Fetch-Dest') == 'document')
        return (host in {f'127.0.0.1:{port}', f'localhost:{port}'}
                and self.headers.get('Origin', 'http://' + host) == 'http://' + host
                and (document or self.headers.get('Sec-Fetch-Site') in (None, 'same-origin', 'none')))

    def _dispatch(self):
        app = self.server.app
        if not self._trusted():
            return self._send(403, {'error':'Local requests only'})
        parts = urlsplit(self.path)
        if self.command == 'GET' and parts.path in app.assets:
            return self._send(200, *app.assets[parts.path])
        if self.headers.get('X-QEC-Token') != app.token:
            return self._send(403, {'error':'Reload the console to renew the local session'})
        if self.command == 'POST':
            if self.headers.get_content_type() != 'application/json' or self.headers.get('Transfer-Encoding'):
                return self._send(415, {'error':'Expected JSON'})
            length = number(self.headers.get('Content-Length'), 1, 32768)
            data = app.post(parts.path, strict_json_loads(self.rfile.read(length).decode()))
        else:
            data = app.get(parts.path, dict(parse_qsl(parts.query, max_num_fields=12)))
        return self._send(200, data)

    def do_GET(self):
        try:
            self._dispatch()
        except (ConnectionError, TimeoutError):
            pass
        except KeyError:
            self._send(404, {'error':'No matching resource in this release'})
        except (ValueError, TypeError, RecursionError) as exc:
            self._send(400, {'error':str(exc)[:400]})
        except Exception:
            self._send(500, {'error':'Could not read local data. Check the workspace and release.'})

    do_POST = do_GET

    def setup(self):
        super().setup()
        self.connection.settimeout(15)


@contextmanager
def console(workspace: Path, port=8765, manifest=None, reference=None, reference_release=None, client=None):
    w = Workspace(workspace)
    if reference_release and not reference:
        raise ValueError('--reference-release requires --reference')
    if reference and (w.root.is_relative_to(reference.resolve())
                      or reference.resolve().is_relative_to(w.path('machine').resolve())):
        raise ValueError('The read-only reference must be separate from the writable workspace')
    if not w.path('qecgraph.toml').is_file():
        w.prepare()
    if w.path('machine/CURRENT.json').is_file():
        state, _ = w.registry.read()
        if state['workspace_id'] != w.config()['workspace_id']:
            raise ValueError('Machine release belongs to another workspace')
    directory = w.path('.qecgraph/console')
    with writer_lock(directory):
        ledger = Ledger(directory, Ingest(w.root, manifest), client or ArxivClient())
        app = Application(ledger, w.path('machine'), reference, reference_release)
        with LocalServer(('127.0.0.1', port), Handler) as server:
            server.app = app
            worker = Thread(target=ledger.serve, name='qec-import')
            worker.start()
            try:
                yield server
            finally:
                ledger.stop.set()
                ledger.wake.set()
                worker.join()
