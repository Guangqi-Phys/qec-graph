"""The console uses one published machine release for every graph."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qecgraph.console.library import Library
from qecgraph.domain.research import make_record, ref
from qecgraph.domain.research_store import publish_records
from qecgraph.workspace import Workspace


PAPER = r"""\documentclass{article}
\newtheorem{theorem}{Theorem}
\title{A Résumé of Quantum Decoding}
\author{Ada Example}
\begin{document}
\maketitle
\section{Simulation Results}
We use the minimum-weight perfect matching decoder for surface codes.

A concrete open question remains.

\begin{theorem}\label{thm:toy}
The decoder accepts the zero syndrome.
\end{theorem}

We compute the distance of CSS codes using integer linear programming.
We examine the $[[7,1,3]]$ Steane code under circuit-level noise.
On the Sycamore processor, we measured a gate duration of 20 ns.
We propose a circuit optimization method named GateWeaver.
\end{document}
"""


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = Workspace(self.root)
        self.workspace.prepare()
        (self.root / 'inputs' / 'paper.tex').write_bytes(PAPER.replace('\n', '\r\n').encode('utf-8'))
        self.workspace.sync()
        self.machine = self.workspace.registry.root
        self.library = Library(self.machine)

    def test_paper_titles_source_search_and_unverified_lemma(self):
        report = self.library.summary()
        self.assertEqual(report['papers'], 1)
        self.assertGreater(report['counts']['source'], 5)
        self.assertGreaterEqual(report['counts']['lemma'], 1)
        self.assertEqual(report['counts']['thoughts'], 0)
        paper, = self.library.search('papers', 'RÉSUMÉ of QUANTUM')['results']
        self.assertEqual(paper['title'], 'A Résumé of Quantum Decoding')
        self.assertEqual(paper['kind'], 'paper')
        self.assertEqual(self.library.detail('papers', paper['id'])['details']['authors'], ['Ada Example'])
        self.assertEqual(self.library.detail('source', paper['source_id'])['text'],
                         PAPER.replace('\n', '\r\n'))
        theorem, = self.library.search('lemma', 'zero syndrome', kind='theorem')['results']
        self.assertEqual(theorem['paper_id'], paper['id'])
        details = self.library.detail('lemma', theorem['id'])
        self.assertIn('The decoder accepts', details['text'])
        self.assertEqual(details['details']['verification_status'], 'not_verified')
        self.assertTrue(details['details']['relations'])
        source = self.library.detail('source', theorem['source_id'])
        self.assertIn(r'\label{thm:toy}', source['text'])

    def test_method_alias_filter_and_exact_evidence(self):
        data, = self.library.search('algebra', 'mwpm', kind='decoder')['results']
        self.assertEqual(data['title'], 'Minimum-weight perfect matching')
        self.assertEqual(self.library.search('data', 'mwpm', kind='decoder')['total'], 0)
        self.assertEqual(self.library.search('algebra', 'mwpm', kind='distance')['total'], 0)
        self.assertGreater(self.library.search('algebra', 'paper.tex', kind='decoder')['total'], 0)
        detail = self.library.detail('algebra', data['id'])
        self.assertEqual(detail['details']['status'], 'proposed')
        self.assertEqual(detail['details']['relation'], 'used_with')
        source = self.library.detail('source', data['source_id'])
        location = source['details']['source']
        raw = PAPER.replace('\n', '\r\n')
        self.assertEqual(source['text'], raw[location['char_start']:location['char_end']])
        self.assertEqual(location['line_start'], 8)

    def test_method_comparison_groups_only_matched_evidence(self):
        result = self.library.search('algebra', 'mwpm', kind='decoder', view='compare')
        group, = result['results']
        self.assertEqual(group['source_versions'], 1)
        self.assertEqual(group['occurrences'], 1)
        self.assertEqual(group['applicable_to'], [])
        self.assertTrue(group['used_with'])
        self.assertEqual(self.library.detail('algebra', group['example_id'])['title'], group['name'])
        self.assertEqual(self.library.search('algebra', 'mwpm', kind='distance', view='compare')['total'], 0)
        method, = self.library.search('algebra', 'gateweaver', kind='circuit_optimization')['results']
        self.assertEqual(method['title'], 'GateWeaver')
        self.assertEqual(self.library.search('data', '', kind='circuit_optimization')['total'], 0)
        with self.assertRaises(ValueError):
            self.library.search('papers', '', view='compare')

    def test_entity_search_compare_and_exact_sources_across_papers(self):
        second = PAPER.replace('A Résumé of Quantum Decoding', 'An Independent QEC Experiment')
        second = second.replace('under circuit-level noise.', 'under circuit-level noise.\n'
                                'A separate trial also uses circuit-level noise.')
        (self.root / 'inputs' / 'other.tex').write_text(second, encoding='utf-8')
        self.workspace.sync()
        library = Library(self.machine)

        entity, = library.search('data', 'An Independent QEC Experiment', kind='noise_model')['results']
        self.assertEqual(entity['source_versions'], 2)
        self.assertEqual(entity['occurrences'], 3)
        self.assertEqual(library.summary()['counts']['data'], library.search('data', '')['total'])
        self.assertEqual(library.summary()['counts']['algebra'], library.search('algebra', '')['total'])
        comparison = library.search('data', '', kind='noise_model', view='compare')
        row, = comparison['results']
        self.assertEqual(comparison['occurrences'], entity['occurrences'])
        self.assertEqual(row['example_id'], entity['id'])
        self.assertEqual(row['source_versions'], entity['source_versions'])

        with patch('qecgraph.console.library._MENTION_LIMIT', 1):
            first = library.detail('data', entity['id'])['details']
            other = library.detail('data', entity['id'], mention_offset=first['mention_continuation'])['details']
            last = library.detail('data', entity['id'], mention_offset=other['mention_continuation'])['details']
            self.assertIsNone(last['mention_continuation'])
        mentions = first['mentions'] + other['mentions'] + last['mentions']
        self.assertEqual(first['papers'], last['papers'])
        self.assertCountEqual(first['papers'], [
            {'paper_id': paper_id, 'title': title}
            for paper_id, title in {(m['paper_id'], m['paper_title']) for m in mentions}
        ])
        self.assertEqual(len(first['mentions']), 1)
        self.assertEqual(len(first['papers']), 2)
        self.assertEqual({m['paper_title'] for m in mentions},
                         {'A Résumé of Quantum Decoding', 'An Independent QEC Experiment'})
        self.assertEqual(len({m['source_id'] for m in mentions}), 3)
        for mention in mentions:
            paper = library.detail('papers', mention['paper_id'])
            self.assertEqual(paper['source_version_id'], mention['source_version_id'])
            original = library.detail('source', paper['source_id'])['text']
            excerpt = library.detail('source', mention['source_id'])
            span = excerpt['details']['source']
            self.assertEqual(span['source_version_id'], mention['source_version_id'])
            self.assertEqual(excerpt['text'], original[span['char_start']:span['char_end']])
            self.assertIn('circuit-level noise', excerpt['text'])

    def test_hardware_measurement_visible_in_cards_comparison_and_source(self):
        card, = self.library.search('data', 'Sycamore', kind='hardware')['results']
        self.assertEqual(str(card['value']), '20')
        self.assertEqual(card['value_unit'], 'ns')
        self.assertEqual(card['conditions']['platform'], 'Sycamore')
        comparison, = self.library.search('data', '', kind='hardware', view='compare')['results']
        self.assertEqual(comparison['example_id'], card['id'])
        self.assertEqual(comparison['value'], card['value'])
        detail = self.library.detail('data', card['id'])['details']
        self.assertEqual(detail['value_unit'], card['value_unit'])
        self.assertEqual(detail['conditions'], card['conditions'])
        source, = detail['mentions']
        self.assertEqual(source['conditions'], card['conditions'])
        self.assertIn('Sycamore processor', self.library.detail('source', source['source_id'])['text'])

    def test_paginates_without_a_query_and_pins_release(self):
        first = self.library.search('source', '', limit=3)
        next_page = self.library.search('source', '', offset=first['continuation'], limit=3)
        self.assertEqual(first['total'], next_page['total'])
        self.assertTrue({item['id'] for item in first['results']}.isdisjoint(
            item['id'] for item in next_page['results']))
        initial = self.library.release
        (self.root / 'inputs' / 'other.tex').write_text(
            PAPER.replace('A Résumé of Quantum Decoding', 'Later machine version'), encoding='utf-8')
        self.workspace.sync()
        fresh = Library(self.machine)
        self.assertNotEqual(fresh.release, initial)
        self.assertEqual(fresh.summary()['papers'], 2)
        self.assertEqual(self.library.summary()['papers'], 1)
        self.assertEqual(Library(self.machine, initial).search('papers', 'Later machine version')['total'], 0)

    def test_thought_records_show_source_and_typed_relations(self):
        session = self.library.session
        node = next(node for node in session.knowledge.nodes.values()
                    if 'A concrete open question remains.' == node.get('latex', '').strip())
        source = node['source']
        origin = {'id': source['source_version_id'], 'revision': source['snapshot_id']}
        locator = {key: source[key] for key in (
            'source_version_id', 'snapshot_id', 'path', 'char_start', 'char_end')}
        locator.update(node_id=node['original_node_id'], node_content_sha256=node['content_sha256'])
        evidence = {'status': 'known', 'source_ref': origin, 'source_locator': locator, 'method': 'source_quote'}
        quote = node['latex']

        def thought(name, **relations):
            fields = {'category': 'open_question', 'statement': quote, 'source_quote': quote,
                      'attribution': 'author_explicit', 'source_ref': origin, 'related_refs': None, **relations}
            return make_record('research_thought', name, 'r1', fields, source=origin,
                               method='source_quote', evidence={
                                   '/data/statement': evidence, '/data/source_quote': evidence,
                               })

        earlier = thought('thought:earlier')
        later = thought('thought:later', addresses_refs=[ref(earlier)])
        publish_records(self.workspace.registry, [earlier, later])
        library = Library(self.machine)
        matches = library.search('thoughts', 'CONCRETE open question', kind='research_thought')
        self.assertEqual(matches['total'], 2)
        card = next(item for item in matches['results'] if item['id'] == later['id'])
        detail = library.detail('thoughts', card['id'])
        self.assertEqual(detail['details']['relations']['addresses_refs'], [ref(earlier)])
        self.assertEqual(library.detail('source', card['source_id'])['text'], quote)
        card['source']['char_start'] = 0
        self.assertEqual(library.detail('source', card['source_id'])['text'], quote)

    def test_rejects_unregistered_selectors_and_reads_only_machine(self):
        hidden = self.root / 'human'
        hidden.mkdir(exist_ok=True)
        (hidden / 'private.md').write_text('Unregistered secret token', encoding='utf-8')
        with (
            patch('qecgraph.workspace.Workspace.config', side_effect=AssertionError('Workspace config touched')),
            patch('qecgraph.llm.client.LLMClient.complete_json', side_effect=AssertionError('Provider touched')),
        ):
            library = Library(self.machine)
            self.assertEqual(library.search('source', 'Unregistered secret token')['total'], 0)
            with self.assertRaises(KeyError):
                library.detail('source', str(hidden / 'private.md'))
            with self.assertRaises(ValueError):
                library.search('data', '', limit=0)
            with self.assertRaises(ValueError):
                library.search('unregistered', '')
