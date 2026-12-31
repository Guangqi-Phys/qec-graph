import unittest

from qecgraph.domain.algorithm_extract import extract_algorithms, normalize_algorithm_name
from qecgraph.domain.method_sources import implementation_sources


class AlgorithmExtractionTests(unittest.TestCase):
    def test_distance_bound_continuation_requires_a_local_distance_problem(self):
        target = 'The problem is to give good upper bounds on the minimum distance of a QECC.'
        method = 'The strongest technique to date for this problem is the linear programming bound.'
        text = f'{target}\n{method}'
        row, = extract_algorithms(text)
        self.assertEqual((row['kind'], row['name']), ('distance', 'Linear programming'))
        self.assertEqual(text[row['start']:row['end']], 'linear programming')
        self.assertEqual(text[row['evidence_start']:row['evidence_end']], text)
        self.assertEqual(row['applicability'], 'unknown')
        self.assertEqual(extract_algorithms(f'{target}\n\n{method}'), [])
        self.assertEqual(extract_algorithms(f'The problem is to reduce runtime. {method}'), [])

    def test_computer_search_requires_an_explicit_circuit_optimization_goal(self):
        text = (
            r'More efficient circuits than shown in Fig.~\ref{fig2} can be found' '\n'
            'by computer search. Other circuits can be found by computer search.'
        )
        row, = extract_algorithms(text)
        self.assertEqual((row['kind'], row['name']), ('circuit_optimization', 'Computer search'))
        self.assertEqual(text[row['start']:row['end']], 'computer search')
        self.assertEqual(row['applicability'], 'unknown')

    def test_circuit_optimization_requires_an_explicit_method(self):
        text = (
            'We construct a fault-tolerant syndrome extraction circuit for surface codes. '
            'Our optimized circuits have a lower gate count. '
            'Integer linear programming (ILP) solves an unrelated problem. '
            'π: We use integer linear programming (ILP) to minimize the depth of '
            'syndrome-extraction circuits for CSS codes. '
            'We optimize syndrome-extraction circuits for color codes using ILP. '
            'The GateWeaver circuit optimisation method applies to toric codes.'
        )
        first, second, third = extract_algorithms(text)
        for row, literal, name, code, relation in (
            (first, 'integer linear programming', 'Integer linear programming', 'CSS codes', 'used_with'),
            (second, 'ILP', 'Integer linear programming', 'color codes', 'used_with'),
            (third, 'GateWeaver', 'GateWeaver', 'toric codes', 'applies_to'),
        ):
            self.assertEqual((row['kind'], row['name'], row['relation']),
                             ('circuit_optimization', name, relation))
            self.assertEqual(text[row['start']:row['end']], literal)
            self.assertEqual([text[a:b] for a, b in row['code_spans']], [code])
        self.assertEqual(normalize_algorithm_name('ilp', 'circuit_optimization'),
                         'Integer linear programming')

    def test_circuit_optimization_implementation_requires_local_attribution(self):
        text = (
            'We propose a circuit optimization method named GateWeaver. '
            'The GateWeaver implementation is available at https://example.invalid/optimizer. '
            'Our simulation code is available at https://example.invalid/simulation.'
        )
        methods = extract_algorithms(text)
        bound, unresolved = implementation_sources(text, methods, {})
        reference, = bound['circuit_optimization', 'GateWeaver']
        self.assertEqual(reference['status'], 'author_reference')
        self.assertEqual(text[reference['char_start']:reference['char_end']], 'https://example.invalid/optimizer')
        self.assertEqual([item['url'] for item in unresolved], ['https://example.invalid/simulation'])

    def test_latex_sources_keep_original_character_ranges(self):
        text = (
            '\\newcommand{\\example}{Named decoder called Inactive}\n'
            '\\begin{document}\n'
            '% A Tesseract decoder applies to toric codes.\n'
            '\\iffalse We use BP-OSD for CSS codes.\\fi\n'
            '\\verb|An AQ2 decoder|\n'
            'π efficiency at 90\\%: We use \\emph{minimum-weight perfect matching} '
            '(MWPM)~\\cite[the Libra decoder]{Ref-MWPM} for surface codes.\n'
            '\\begin{thebibliography}{99}\n'
            '\\bibitem{q} A belief-matching decoder.\n'
            '\\end{thebibliography}\\end{document}\n'
            'The Union-Find decoder applies to color codes.'
        )
        row, = extract_algorithms(text)
        self.assertEqual(row['name'], 'Minimum-weight perfect matching')
        self.assertEqual(row['relation'], 'used_with')
        self.assertEqual(row['codes'], ['Surface codes'])
        self.assertEqual(text[row['start']:row['end']], 'minimum-weight perfect matching')
        [[a, b]] = row['code_spans']
        self.assertEqual(text[a:b], 'surface codes')
        self.assertLessEqual(row['evidence_start'], row['start'])
        self.assertLessEqual(row['end'], row['evidence_end'])
        self.assertIn('π efficiency', text[row['evidence_start']:row['evidence_end']])
        self.assertGreater(len(text[:row['start']].encode()), row['start'])

    def test_distance_algorithm_and_code_in_both_orders(self):
        examples = (
            ('We compute the distance of CSS codes using integer linear programming (ILP).',
             'Integer linear programming', 'CSS codes', 'CSS codes'),
            ('The code distance of LDPC quantum codes was computed by MILP.',
             'Mixed-integer linear programming', 'Quantum LDPC codes', 'LDPC quantum codes'),
            ('We used MIP to compute the minimum distance of the lifted product codes.',
             'Mixed-integer programming', 'Lifted product codes', 'lifted product codes'),
            ('To estimate the code distance of the toric code, we use randomized search.',
             'Randomized search', 'Toric codes', 'toric code'),
        )
        for text, method, code, raw_code in examples:
            with self.subTest(text=text):
                row, = extract_algorithms(text)
                self.assertEqual((row['kind'], row['name']), ('distance', method))
                self.assertEqual((row['relation'], row['applicability']), ('used_with', 'stated'))
                self.assertEqual(row['codes'], [code])
                [[a, b]] = row['code_spans']
                self.assertEqual(text[a:b], raw_code)

    def test_distance_alias_does_not_capture_ordinary_decoding(self):
        text = 'We use mixed-integer programming (MIP) to decode color codes. The code distance is seven.'
        self.assertTrue(all(row['kind'] != 'distance' for row in extract_algorithms(text)))

    def test_named_distance_method_preserves_exact_literal(self):
        text = 'We propose a distance-finding algorithm called Falcon to estimate the code distance of stabilizer codes.'
        row, = extract_algorithms(text)
        self.assertEqual((row['kind'], row['name'], row['relation']), ('distance', 'Falcon', 'applies_to'))
        self.assertEqual(row['codes'], ['Stabilizer codes'])
        self.assertEqual(text[row['start']:row['end']], 'Falcon')

    def test_decoders_distinguish_use_from_stated_applicability(self):
        text = (
            'The union-find (UF) decoder can be applied to surface and colour codes. '
            'We decoded $\\llbracket 7,1,3 \\rrbracket$ codes using a syndrome lookup rule. '
            'We use the same mixed integer programming-based distance finding algorithm and decoder '
            'that we used for the qudit bivariate bicycle codes.'
        )
        union_find, lookup, distance = extract_algorithms(text)
        self.assertEqual((union_find['name'], union_find['relation']), ('Union-find', 'applies_to'))
        self.assertEqual(union_find['codes'], ['Surface codes', 'Color codes'])
        self.assertEqual([text[a:b] for a, b in union_find['code_spans']], ['surface', 'colour codes'])
        self.assertEqual((lookup['name'], lookup['relation']), ('Syndrome lookup', 'used_with'))
        self.assertEqual(lookup['codes'], ['[[7,1,3]]'])
        self.assertEqual([text[a:b] for a, b in lookup['code_spans']], [r'$\llbracket 7,1,3 \rrbracket$ codes'])
        self.assertEqual((distance['kind'], distance['relation']), ('distance', 'used_with'))
        self.assertEqual(distance['codes'], ['Qudit bivariate bicycle codes'])

    def test_coordinated_decoder_use(self):
        text = (
            'We evaluate two decoders: \\textit{BP-OSD} and '
            '\\textit{MWPM}, across distance-5 surface codes.'
        )
        first, second = extract_algorithms(text)
        self.assertEqual(first['name'], 'Belief propagation with ordered statistics decoding')
        self.assertEqual(second['name'], 'Minimum-weight perfect matching')
        for row in (first, second):
            self.assertEqual(row['relation'], 'used_with')
            self.assertEqual(row['codes'], ['Distance-5 Surface codes'])

    def test_codes_with_explicit_boundaries_in_benchmark_text(self):
        text = (
            'We evaluate threshold error rates for the XZZX code with rectangular boundaries '
            'using a minimum-weight perfect-matching decoder.'
        )
        row, = extract_algorithms(text)
        self.assertEqual(row['relation'], 'used_with')
        self.assertEqual(row['codes'], ['XZZX surface codes'])
        self.assertEqual([text[a:b] for a, b in row['code_spans']], ['XZZX code'])

    def test_equivalence_is_an_applicability_claim(self):
        text = 'In one dimension, matching is equivalent to decoding the repetition code using a majority vote rule.'
        row, = extract_algorithms(text)
        self.assertEqual(row['relation'], 'applies_to')
        self.assertEqual(row['codes'], ['Repetition codes'])
        self.assertIn('In one dimension', text[row['evidence_start']:row['evidence_end']])

    def test_applicability_precedes_coordinated_decoder_examples(self):
        text = (
            'Several decoders that apply to the surface code can be used directly for hyperbolic surface codes, '
            'such as minimum-weight perfect matching~\\cite{a} and the union-find decoder~\\cite{b}.'
        )
        mwpm, uf = extract_algorithms(text)
        self.assertEqual([mwpm['name'], uf['name']], ['Minimum-weight perfect matching', 'Union-find'])
        for row in (mwpm, uf):
            self.assertEqual(row['relation'], 'applies_to')
            self.assertEqual(row['codes'], ['Hyperbolic surface codes'])
            self.assertEqual([text[a:b] for a, b in row['code_spans']], ['hyperbolic surface codes'])

    def test_coordinated_code_arguments_can_repeat_a_preposition(self):
        text = (
            'BP decoders were analyzed in numerical simulations for tensor products of classical codes~\\cite{a} '
            'and to four-dimensional hyperbolic codes~\\cite{b}.'
        )
        row, = extract_algorithms(text)
        self.assertEqual(row['relation'], 'used_with')
        self.assertEqual(row['codes'], ['Tensor products of classical codes', 'Four-dimensional hyperbolic codes'])
        self.assertEqual([text[a:b] for a, b in row['code_spans']], [
            'tensor products of classical codes', 'four-dimensional hyperbolic codes',
        ])

    def test_does_not_infer_links_from_negation_or_cooccurrence(self):
        text = (
            'MWPM cannot be applied to color codes. We did not decode surface codes with MWPM. '
            'BP-OSD is an alternative; the prior section defines CSS codes. '
            'Difference in logical error rate between BP-OSD and Chromobius for color codes.'
        )
        rows = extract_algorithms(text)
        self.assertEqual(len(rows), 5)
        for row in rows:
            self.assertIsNone(row['relation'])
            self.assertEqual(row['applicability'], 'unknown')
            self.assertEqual(row['codes'], [])
            self.assertEqual(row['code_spans'], [])

    def test_negated_example_list_does_not_bind_codes(self):
        text = 'Neither of the decoders can be used for toric codes, such as MWPM and the union-find decoder.'
        rows = extract_algorithms(text)
        self.assertEqual([r['relation'] for r in rows], [None, None])

    def test_novel_names_require_naming_or_decoder_context(self):
        text = (
            'We introduce a decoder called Falcon for surface codes. '
            'The HyperBolt decoder applies to CSS codes. '
            'The CPU supplies a 100 MHz decoder clock. '
            'There is also a CC decoder clock and a fast decoder.'
        )
        rows = extract_algorithms(text)
        self.assertEqual([(r['name'], r['codes']) for r in rows], [
            ('Falcon', ['Surface codes']), ('HyperBolt', ['CSS codes']),
        ])

    def test_local_ml_expansion_and_glossary(self):
        text = (r'\newacronym{mwpm}{MWPM}{minimum-weight perfect matching} '
                'We discuss machine learning (ML). ML decoders are trained. '
                'We now consider maximum likelihood (ML). An ML decoder is evaluated.')
        rows = extract_algorithms(text)
        self.assertFalse(any('matching' in row['name'] for row in rows))
        self.assertEqual([r['name'] for r in rows if text[r['start']:r['end']] == 'ML'],
                         ['Machine learning', 'Maximum-likelihood decoding'])

    def test_query_aliases_keep_unknown_values(self):
        self.assertEqual(normalize_algorithm_name('mwpm', 'decoder'), 'Minimum-weight perfect matching')
        self.assertEqual(normalize_algorithm_name('BP+OSD', 'decoder'), 'Belief propagation with ordered statistics decoding')
        self.assertEqual(normalize_algorithm_name('milp', 'distance'), 'Mixed-integer linear programming')
        self.assertEqual(normalize_algorithm_name('  未登记的新方法  ', 'decoder'), '  未登记的新方法  ')

    def test_repeated_distance_subject_is_local_and_unambiguous(self):
        computation = 'The actual distance of each candidate code was computed using ILP.'
        row, = extract_algorithms('We scanned candidate BB codes. ' + computation)
        self.assertEqual((row['codes'], row['relation']), (['Bivariate bicycle codes'], 'used_with'))
        caption = (r'\caption{Examples of quasi-cyclic LDPC codes. All codes have weight-6 checks. '
                   'Code distance was computed by mixed integer programming.}')
        row, = extract_algorithms(caption)
        start, end = row['code_spans'][0]
        self.assertEqual(caption[start:end], 'quasi-cyclic LDPC codes')
        self.assertLessEqual(row['evidence_start'], start)
        for prefix in ('We scanned candidate BB codes and surface codes. ', 'We scanned candidate BB codes.\n\n',
                       'We scanned BB codes. ', 'We did not search candidate BB codes. '):
            self.assertIsNone(extract_algorithms(prefix + computation)[0]['relation'])
