import unittest

from qecgraph.domain.auto_data import extract_data


class AutomaticDataTests(unittest.TestCase):
    def test_literal_parameters_and_explicit_experiment_conditions(self):
        source = (
            'Préface α. '
            r'The threshold for the $\llbracket 7,\,1,\,3\rrbracket$ Steane code '
            r'is $p_c \approx 0.7\%$ at physical error rate $p=10^{-2}$ '
            r'under circuit-level noise using a MWPM decoder.'
        )
        code, performance = extract_data(source)
        self.assertEqual((code['n'], code['k'], code['d']), (7, 1, 3))
        self.assertEqual(code['distance_relation'], 'reported')
        self.assertEqual(source[code['start']:code['end']], r'\llbracket 7,\,1,\,3\rrbracket')
        self.assertEqual(performance['code_spans'], [[code['start'], code['end']]])
        self.assertEqual(performance['codes'], ['[[7, 1, 3]] Steane code'])
        self.assertEqual(performance['value'], 0.007)
        self.assertEqual(performance['value_relation'], 'approximate')
        self.assertEqual(performance['reported_value'], r'0.7\%')
        self.assertEqual(performance['conditions'], {
            'physical_error_rate': 0.01,
            'physical_error_rate_relation': 'reported',
            'decoder': 'MWPM',
            'noise_model': 'circuit-level noise',
        })
        first, last = performance['evidence_start'], performance['evidence_end']
        self.assertIn('Steane code', source[first:last])
        self.assertTrue(source[first:last].endswith('MWPM decoder'))

    def test_plain_families_and_prose_cooccurrences(self):
        source = (
            r'We discuss the surface code and the Steane code, and report a threshold of $0.9\%$. '
            r'The Steane code achieves a threshold of $0.7\%$ using this union-find decoder. '
            r'The threshold is $0.8\%$ for the surface code and the Steane code.'
        )
        rows = extract_data(source)
        first, second, ambiguous = [row for row in rows if row['kind'] == 'performance']
        self.assertEqual(first['code_spans'], [])
        self.assertEqual(second['codes'], ['Steane code'])
        self.assertEqual(second['conditions'], {'decoder': 'union-find'})
        start, end = second['code_spans'][0]
        self.assertEqual(start, source.index('Steane code achieves'))
        self.assertEqual(source[start:end], 'Steane code')
        self.assertEqual(ambiguous['code_spans'], [])

    def test_preserves_uncertainty_and_bound_direction(self):
        source = (
            r'For the surface code, the upper bound on the threshold is $\approx10.9\%$. '
            r'The error threshold is in excess of $3.4\%$. '
            r'After one round of error correction, we find a logical error rate of $4.9^{+1.0}_{-0.9}\%$.'
        )
        upper, lower, rate = [row for row in extract_data(source) if row['kind'] == 'performance']
        self.assertEqual(upper['codes'], ['Surface code'])
        self.assertEqual(upper['value_relation'], 'upper_bound')
        self.assertEqual(lower['value_relation'], 'lower_bound')
        self.assertEqual(rate['conditions'], {'rounds': 1})
        self.assertEqual(rate['value'], 0.049)
        self.assertEqual(rate['reported_value'], r'4.9^{+1.0}_{-0.9}\%')

    def test_percent_inside_and_outside_math_and_decimal_exponents(self):
        source = (
            r'A pseudo-threshold is close to 1$\%$ under the circuit-based noise model. '
            r'The logical error rate is $\overline{p}\approx 1.25 \times 10^{-6}$.'
        )
        threshold, rate = extract_data(source)
        self.assertEqual(threshold['value'], 0.01)
        self.assertEqual(threshold['reported_value'], r'1$\%$')
        self.assertEqual(threshold['conditions'], {'noise_model': 'circuit-based noise model'})
        self.assertEqual(rate['value'], 1.25e-6)

    def test_skips_rate_changes_ranges_and_bare_notation(self):
        source = (
            r'An optional argument [7,1,3] and a bracket list [[7,1,3]]. '
            r'The logical error rate increased by $3.2\%$. '
            r'The threshold is $0.3\%$ to $0.7\%$. '
            r'The logical failure rate is $0.12 / r$. '
            r'The threshold is around 0.1–0.2.'
        )
        self.assertEqual(extract_data(source), [])

    def test_subsystem_and_nonadditive_dimensions_are_distinct(self):
        source = (
            r'A $[[9,1,4,3]]$ subsystem code. '
            r'A $((9,6,3))$ nonadditive code. '
            r'A $[[n,k,d]]$ quantum code.'
        )
        subsystem, nonadditive, symbolic = extract_data(source)
        self.assertEqual((subsystem['n'], subsystem['k'], subsystem['r'], subsystem['d']), (9, 1, 4, 3))
        self.assertEqual((nonadditive['n'], nonadditive['k'], nonadditive['K'], nonadditive['d']), (9, None, 6, 3))
        self.assertIsNone(symbolic['d'])
        self.assertEqual(symbolic['reported_notation'], '[[n,k,d]]')

    def test_discards_tex_comments_macros_inactive_and_literal_text(self):
        source = r'''
\newcommand{\entrysample}{\begin{document} The Steane code.}
The Steane code.
\begin{document}
% The Toric code reaches a threshold of 4\%.
\newcommand{\sample}{The Toric code reaches a threshold of 4\%.}
\verb|The Toric code reaches a threshold of 4\%.|
\begin{verbatim}
The Toric code reaches a threshold of 4\%.
\end{verbatim}
\iffalse The Toric code reaches a threshold of 4\%.
\else The surface code reaches a threshold of 1\%.
\fi
\end{document}
The Toric code reaches a threshold of 4\%.
'''
        code, performance = extract_data(source)
        self.assertEqual(code['name'], 'Surface code')
        self.assertEqual(performance['codes'], ['Surface code'])
        self.assertEqual(performance['value'], 0.01)
        self.assertEqual(source[performance['start']:performance['end']], r'1\%')
