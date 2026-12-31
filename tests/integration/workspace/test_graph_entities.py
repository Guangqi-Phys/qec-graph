"""Cross-paper identities are separate from occurrence and record revision IDs."""
import tempfile
from pathlib import Path
import unittest

from qecgraph.console.library import Library
from qecgraph.domain.data_query import query
from qecgraph.domain.research import make_record, ref
from qecgraph.domain.research_store import publish_records
from qecgraph.workspace import Workspace


class GraphEntityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ws = Workspace(folder.name)
        self.ws.prepare()
        self.root = Path(folder.name)

    def add(self, name, body):
        tex = '\\documentclass{article}\n\\begin{document}\n' + body + '\n\\end{document}'
        (self.root / 'inputs' / (name + '.tex')).write_text(tex)
        self.ws.sync()
        self.session = Library(self.root / 'machine').session

    def rows(self, **args):
        return query(self.session, {'view': 'evidence', **args})['results']

    def test_stable_instance_across_versions_without_parameter_inference(self):
        self.add('one', r'The $[[7,1,3]]$ Steane code and a $[[7,1,3]]$ code have equal parameters.')
        first, = self.rows()
        self.add('two', 'We compare the seven-qubit Steane code to surface codes and Bacon-Shor codes.')
        same, = self.rows()
        self.assertEqual(same['id'], first['id'])
        self.assertEqual(same['occurrences'], 2)
        self.assertEqual(len(same['source_versions']), 2)
        self.assertEqual([m['source']['source_version_id'] for m in same['mentions']], same['source_versions'])
        self.assertEqual((same['n'], same['k'], same['d']), (7, 1, 3))
        for version in same['source_versions']:
            scoped, = self.rows(source_version_id=version)
            self.assertEqual((scoped['id'], scoped['occurrences']), (first['id'], 1))
            self.assertEqual(scoped['source_versions'], [version])

    def test_noise_aliases_and_channel_distinctions(self):
        self.add('one', 'Depolarising channel. Amplitude damping noise. Temporally-correlated depolarizing noise. '
                        'Non-Markovian dephasing noise. Pauli-twirled amplitude-damping noise. '
                        'Circuit-level depolarizing noise. Dephasing noise.')
        self.add('two', 'Depolarizing noise model. Amplitude-damping channel. Temporally correlated depolarizing noise.')
        names = {r['name']: len(r['source_versions']) for r in self.rows(kind='noise_model')}
        self.assertEqual(names, {'Depolarizing noise': 2, 'Amplitude-damping noise': 2,
                                 'Temporally correlated depolarizing noise': 2, 'Dephasing noise': 1,
                                 'Non-markovian dephasing noise': 1, 'Pauli-twirled amplitude-damping noise': 1,
                                 'Circuit-level depolarizing noise': 1})

    def test_hardware_filters_negated_simulation_and_targets_preserving_observed_units(self):
        self.add('one', 'On the FPGA, gate duration is 10 ns in our simulation. '
                        'On the FPGA, gate duration is 10 ns (target). '
                        'The processor does not have gate duration of 10 ns. '
                        'The FPGA gate duration is 10.5 ns at room temperature. '
                        'The threshold for surface codes is 0.02. '
                        '% Shor code under Pauli noise.')
        result, = self.rows()
        self.assertEqual((result['kind'], result['value'], result['value_unit']), ('hardware', '10.5', 'ns'))
        self.assertIn('at room temperature', result['mentions'][0]['quote'])
        self.assertEqual(result['conditions'], {'platform': 'FPGA'})

    def test_registered_owners_survive_same_labels_and_exact_references(self):
        self.add('one', 'We consider the Shor code.')
        v, = self.session.state['versions'].values()
        source = {'id': v['id'], 'revision': v['snapshot_id']}

        def record(kind, identifier, **data):
            return make_record(kind, identifier, 'r1', data, source=source, method='fixture')

        one = record('quantum_code', 'code:a', name='Shor’s code', code_type='quantum', n=9, k=1)
        two = record('quantum_code', 'code:b', name='Shor’s code', code_type='quantum', n=9, k=1)
        noise = record('noise_model', 'noise:a', name='Depolarising channel',
                       idle=None, loss=None, erasure=None, leakage=None)
        decoder = record('decoder', 'decoder:a', name='Example decoder')
        experiment = record('experiment', 'exp:a', code_ref=ref(one), decoder_ref=ref(decoder),
                            noise_model_ref=ref(noise), circuit_ref=None, check_matrix_ref=None,
                            source_ref=source)
        publish_records(self.ws.registry, [one, noise, decoder, experiment])
        self.session = Library(self.root / 'machine').session
        owner, = self.rows(code='Shor code', names=['Shor’s code'], view='compare')
        self.assertEqual(owner['occurrences'], 3)
        self.assertEqual(self.rows(names=['Depolarizing noise'], view='compare')[0]['occurrences'], 2)
        self.assertEqual(len(self.rows(graph='algebra')), 1)
        publish_records(self.ws.registry, [two])
        self.session = Library(self.root / 'machine').session
        results = self.rows(kind='code', view='compare')
        self.assertEqual(len({r['entity_id'] for r in results}), 2)
        self.assertEqual(sorted(r['occurrences'] for r in results), [1, 2])
        self.assertEqual(next(r for r in results if r['occurrences'] == 2)['entity_id'], owner['entity_id'])

    def test_ai_data_roles_are_separate_and_keep_the_original_record(self):
        self.add('one', 'We consider three constructions.')
        v, = self.session.state['versions'].values()
        source = {'id': v['id'], 'revision': v['snapshot_id']}
        for i, item in enumerate((
            dict(metric='Estimated logical error threshold', value=0.01, code='Surface code', decoder='MWPM',
                 noise_model='Depolarizing noise', conditions={'platform': 'FPGA'}),
            dict(metric='Encoding depth', value=13, code='Steane code', decoder='No error correction'),
            dict(metric='Decoding time per round', value=0.61, unit='µs', conditions={'platform': 'FPGA'}),
            dict(metric='Decoding time per round', value=0.3, unit='µs'),
            dict(metric='Gate duration', value=3, unit='time steps'),
        )):
            identifier = f'example-{i}'
            item['source_refs'] = ['one.tex:3']
            self.session.visible[identifier, 'r1'] = {
                'kind': 'ai_extraction', 'id': identifier, 'revision': 'r1', 'field_evidence': {},
                'data': {'extracted': item, 'extraction_kind': 'data', 'source_ref': source}}
        rows = {row['kind']: row for row in self.rows()}
        self.assertEqual(set(rows), {'code', 'noise_model', 'hardware'})
        self.assertEqual(rows['code']['name'], 'Steane code')
        self.assertEqual(rows['hardware']['value'], 0.61)
        self.assertEqual(rows['hardware']['occurrences'], 1)
        noise, = rows['noise_model']['mentions']
        self.assertNotIn('metric', noise['data']['extracted'])
        decoder, = self.rows(graph='algebra')
        self.assertEqual(decoder['record'], noise['record'])
        self.assertEqual(decoder['observations'][0]['value'], 0.01)
        self.assertEqual(len(self.rows(graph='legacy')), 5)
