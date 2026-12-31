"""DataGraph discovery must preserve evidence and leave exact scientific queries unchanged."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qecgraph.cli import main
from qecgraph.core.graph import hash_text
from qecgraph.domain.method_sources import bibliography_links, implementation_sources
from qecgraph.domain.algorithm_extract import extract_algorithms
from qecgraph.workspace import Workspace
from qecgraph.workspace_query import WorkspaceSession


PAPER = r"""\documentclass{article}
\begin{document}
\section{Results}
Résumé with Unicode λ.
We use the MWPM decoder for surface codes.
The Union-Find decoder applies to toric codes.
The surface code has a logical error rate of 0.012 using the MWPM decoder.
The threshold for the $\llbracket 7,\,1,\,3\rrbracket$ Steane code is $p_c \approx 0.7\%$ at physical error rate $p=10^{-2}$ under circuit-level noise using a MWPM decoder.
We compute the distance of CSS codes using integer linear programming (ILP).
The GateWeaver circuit optimization method applies to toric codes.
Our reference is the Shor code. The Shor code appears in the comparison.
On this FPGA device, gate duration is 10 ns.
\end{document}
"""


class DataGraphTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.ws = Workspace(self.root)
        self.ws.prepare()
        (self.root / 'inputs/paper.tex').write_bytes(PAPER.replace('\n', '\r\n').encode())
        self.ws.sync()
        self.session = WorkspaceSession(self.root / 'machine', profile='research')

    def query(self, tool='qec_query_datagraph', **args):
        result = self.session.invoke(tool, args)
        self.assertTrue(result['ok'], result)
        return result['data']

    def test_exact_source_ranges_and_no_evidence_promotion(self):
        entity, = self.query(kind='code', n=7, k=1, d=3, view='evidence')['results']
        code, = entity['mentions']
        self.assertEqual(code['status'], 'proposed')
        span = code['source']
        raw = PAPER.replace('\n', '\r\n')
        self.assertEqual(span['file_sha256'], hash_text(raw))
        self.assertEqual(raw[span['char_start']:span['char_end']], code['reported_notation'])
        self.assertEqual(span['line_start'], 8)
        legacy = self.query(graph='legacy', query='threshold', view='evidence')
        self.assertEqual(legacy['graph'], 'legacy')
        performance, = legacy['results']
        self.assertEqual(performance['value'], .007)
        self.assertEqual(performance['conditions']['physical_error_rate'], .01)
        edges = {e['relation']: e['target'] for e in performance['edges']}
        self.assertEqual(edges['reported_for'], code['id'])
        method, = self.query('qec_query_algebragraph', identifier=edges['uses_decoder'], view='evidence')['results']
        self.assertEqual(method['codes'], [code['name']])
        self.assertEqual(method['observations'][0]['id'], performance['id'])
        for name in ('qec_query_codes', 'qec_query_performance'):
            self.assertEqual(self.session.invoke(name, {})['data']['total_matches'], 0)

    def test_statistics_comparison_pagination_and_filters(self):
        distance, = self.query('qec_query_algebragraph', kind='distance', code='CSS codes', view='stats')['results']
        self.assertEqual(distance['name'], 'Integer linear programming')
        self.assertEqual(distance['used_with'], ['CSS codes'])
        data = self.query(kind='decoder', names=['MWPM', 'Union-find'], view='compare', limit=1)
        self.assertEqual(data['summary']['source_versions'], 1)
        self.assertEqual(data['total_matches'], 2)
        first, = data['results']
        self.assertEqual(first['occurrences'], 3)
        self.assertEqual(first['applicable_to'], [])
        self.assertIn('Surface code', first['used_with'])
        self.assertEqual([p['value'] for p in first['observations']], [.012, .007])
        second, = self.query(kind='decoder', view='compare', offset=data['continuation'])['results']
        self.assertEqual(second['applicable_to'], ['Toric code'])
        self.assertEqual(self.query('qec_query_algebragraph', query='MWPM', code='toric code')['total_matches'], 0)
        self.assertEqual(self.query(kind='decoder', relation='applies_to')['total_matches'], 1)
        self.assertEqual(self.query(kind='decoder', code='surface codes')['total_matches'], 2)
        self.assertEqual(self.session.invoke('qec_query_algebragraph', {'view': 'compare',
            'names': ['MWPM', 'Missing']})['error']['code'], 'NOT_FOUND')
        self.assertEqual(self.session.invoke('qec_query_datagraph', {'source_version_id': 'absent'})
                         ['error']['code'], 'SOURCE_VERSION_UNAVAILABLE')

    def test_pinned_read_only_projection_and_integrity(self):
        first = self.session.release
        self.ws.sync()
        self.assertEqual(self.ws.registry.read()[1], first)
        (self.root / 'inputs/other.tex').write_text(PAPER.replace('Results', 'Repeat'))
        self.ws.sync()
        with patch('qecgraph.domain.algorithm_extract.extract_algorithms', side_effect=AssertionError):
            self.assertEqual(self.query(kind='decoder')['summary']['source_versions'], 1)
            self.session = WorkspaceSession(self.root / 'machine', profile='research')
            self.assertEqual(self.query(kind='decoder')['summary']['source_versions'], 2)
        path = next((self.root / 'machine/datagraph').glob('*.json'))
        path.write_text('{}')
        self.assertFalse(self.ws.validate()['valid'])
        self.assertFalse(self.session.invoke('qec_query_datagraph', {})['ok'])
        old = self.ws.registry.read()[1]
        with self.assertRaises(ValueError):
            self.ws.sync()
        self.assertEqual(self.ws.registry.read()[1], old)

    def test_sync_backfills_a_v2_release_without_replacing_source_snapshots(self):
        state, current = self.ws.registry.read()
        for active in state['generated_research'].values():
            del active['datagraph']
        previous = self.ws.registry._publish(state)
        self.session = WorkspaceSession(self.root / 'machine', previous, profile='research')
        self.assertEqual(self.query(kind='decoder')['unindexed_versions'], 1)
        self.ws.sync()
        rebuilt, release = self.ws.registry.read()
        self.assertEqual(release, current)
        self.assertEqual(rebuilt['versions'], state['versions'])
        self.assertEqual(self.query(kind='decoder')['unindexed_versions'], 1)
        self.session = WorkspaceSession(self.root / 'machine', release, profile='research')
        self.assertEqual(self.query(kind='decoder')['unindexed_versions'], 0)

    def test_cli_stats_and_json_agree(self):
        for command in ('datagraph', 'algebragraph'):
            args = ['query', command, '--machine', str(self.root / 'machine'), '--kind', 'decoder', '--view', 'stats']
            with self.subTest(command=command), redirect_stdout(StringIO()) as output:
                self.assertEqual(main(args), 0)
                self.assertIn('AlgebraGraph', output.getvalue())
                self.assertIn('Union-find', output.getvalue())
                self.assertIn('Toric code', output.getvalue())
            with self.subTest(command=command), redirect_stdout(StringIO()) as output:
                self.assertEqual(main([*args, '--json']), 0)
                self.assertEqual(json.loads(output.getvalue())['data'],
                                 self.query('qec_query_algebragraph', kind='decoder', view='stats'))

        args = ['query', 'datagraph', '--machine', str(self.root / 'machine'), '--kind', 'code', '--view', 'compare']
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(args), 0)
            self.assertIn('DataGraph', output.getvalue())
            self.assertIn('Steane code', output.getvalue())

    def test_cli_hardware_comparison_shows_reported_value_and_conditions(self):
        args = ['query', 'datagraph', '--machine', str(self.root / 'machine'),
                '--kind', 'hardware', '--view', 'compare', '--progress', 'off']
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(args), 0)
        lines = output.getvalue().splitlines()
        self.assertTrue(any('gate duration 10 ns' in line for line in lines), lines)
        self.assertTrue(any('Conditions:' in line and 'FPGA' in line for line in lines), lines)

    def test_cli_explicit_legacy_performance_lookup(self):
        args = ['query', 'datagraph', '--machine', str(self.root / 'machine'), '--legacy',
                '--view', 'evidence', '--query', 'threshold', '--json', '--progress', 'off']
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(args), 0)
        data = json.loads(output.getvalue())['data']
        self.assertEqual(data['graph'], 'legacy')
        self.assertEqual({row['kind'] for row in data['results']}, {'performance'})

    def test_explicit_and_compatible_routes(self):
        data = self.query()
        self.assertEqual(data['graph'], 'data')
        self.assertEqual({row['kind'] for row in data['results']}, {'code', 'noise_model', 'hardware'})
        algebra = self.query('qec_query_algebragraph')
        self.assertEqual(algebra['graph'], 'algebra')
        self.assertEqual({row['kind'] for row in algebra['results']}, {'distance', 'decoder', 'circuit_optimization'})
        self.assertEqual(self.query(kind='decoder')['graph'], 'algebra')
        self.assertEqual(self.query(view='implementation')['graph'], 'algebra')
        self.assertEqual(self.query(kind='performance')['graph'], 'legacy')
        for tool, args in (
            ('qec_query_algebragraph', {'kind': 'code'}),
            ('qec_query_datagraph', {'graph': 'data', 'kind': 'performance'}),
            ('qec_query_datagraph', {'view': 'evidence', 'mention_limit': 101}),
            ('qec_query_datagraph', {'view': 'evidence', 'mention_offset': -1}),
        ):
            with self.subTest(tool=tool, args=args):
                self.assertEqual(self.session.invoke(tool, args)['error']['code'], 'INVALID_ARGUMENT')

    def test_data_evidence_has_independent_mention_pagination(self):
        page = self.query(kind='code', query='Shor code', view='evidence', mention_limit=1)
        entity = next(row for row in page['results'] if row['occurrences'] > 1)
        self.assertEqual(entity['mention_continuation'], 1)
        following, = self.query(identifier=entity['id'], view='evidence', mention_limit=1,
                                mention_offset=entity['mention_continuation'])['results']
        self.assertEqual(following['id'], entity['id'])
        self.assertEqual(following['occurrences'], entity['occurrences'])
        self.assertNotEqual(following['mentions'][0]['id'], entity['mentions'][0]['id'])
        result = self.session.invoke('qec_query_datagraph',
                                     {'kind': 'code', 'view': 'evidence', 'max_chars': 256})
        self.assertEqual(result['error']['code'], 'BUDGET_TOO_SMALL')
        self.assertIn({'view': 'evidence', 'limit': 1, 'mention_limit': 1},
                      result['error']['details']['suggestions'])

    def test_bibliography_link_must_be_unique(self):
        text = r'We compute the distance by exhaustive search. Our MWPM decoder implementation is at Ref.~\cite{repo}.'
        methods = extract_algorithms(text)
        item = {'kind': 'bib_entry', 'title': 'repo', 'data': {}, 'source': {'char_start': 7, 'line_start': 2},
                'latex': r'\bibitem{repo} Source code \url{https://example.org/original}'}
        version = {'id': 'v', 'snapshot_id': 's'}
        links = bibliography_links({'nodes': [item]}, version)
        bound, _ = implementation_sources(text, methods, links)
        result, = bound['decoder', 'Minimum-weight perfect matching']
        self.assertEqual(result['url'], 'https://example.org/original')
        self.assertEqual(result['url_source']['line_start'], 2)
        ambiguous = bibliography_links({'nodes': [item, item]}, version)
        self.assertFalse(implementation_sources(text, methods, ambiguous)[0])

    def test_inactive_or_paper_links_cannot_block_reproduction(self):
        for suffix in (r'\iffalse MWPM decoder implementation is at \url{https://github.com/example/code}\fi',
                       '% MWPM decoder implementation is here\n' + r'Data \url{https://example.org/data}',
                       r'MWPM decoder implementation described in \url{https://doi.org/10.1103/example}',
                       r'\iffalse MWPM decoder implementation: \begin{lstlisting}bad\end{lstlisting}\fi'):
            text = 'We use a MWPM decoder. ' + suffix
            with self.subTest(text=text):
                self.assertEqual(implementation_sources(text, extract_algorithms(text), {}), ({}, []))

    def test_experiment_joins_follow_revisions(self):
        from qecgraph.domain.research import make_record, ref
        from qecgraph.domain.research_store import publish_records
        version, = self.session.state['versions'].values()
        origin = {'id': version['id'], 'revision': version['snapshot_id']}

        def record(kind, name, data, revision='r1'):
            return make_record(kind, name, revision, data, source=origin, method='fixture')

        code = record('quantum_code', 'code:one', {'code_type': 'quantum', 'n': 3, 'k': 1})
        decoder = record('decoder', 'decoder:one', {'name': 'Example decoder'})
        other = record('decoder', 'decoder:one', {'name': 'New version'}, 'r2')
        experiment = record('experiment', 'exp:one', {'code_ref': ref(code), 'decoder_ref': ref(decoder),
                            'check_matrix_ref': None, 'noise_model_ref': None, 'source_ref': origin,
                            'circuit_ref': None})
        metric = record('metric', 'metric:one', {'event': 'logical failure', 'denominator': 'block', 'unit': 'rate'})
        point = record('performance_data_point', 'point:one', {'experiment_ref': ref(experiment),
                       'metric_ref': ref(metric), 'noise_model_instance_ref': None, 'value': None})
        publish_records(self.ws.registry, [code, decoder, other, experiment, metric, point])
        self.session = WorkspaceSession(self.root / 'machine', profile='research')
        row, = self.query(kind='decoder', code='code:one', view='compare')['results']
        self.assertEqual(row['name'], 'Example decoder')
        self.assertEqual(row['observations'][0]['conditions']['decoder_ref'], ref(decoder))
        point, = self.query(kind='performance', code='code:one', view='evidence')['results']
        self.assertEqual(point['conditions']['metric_ref'], ref(metric))
        self.assertIsNone(point['value'])
