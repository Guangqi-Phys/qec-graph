"""Source declaration membership is shared by exports and the pinned console."""
from pathlib import Path
import tempfile
import unittest

from qecgraph.console.library import Library
from qecgraph.core.graph import hash_text, read_json
from qecgraph.source.splitter import split_project
from qecgraph.workspace import Workspace


class LemmaViewTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.paper = self.root / 'main.tex'

    def split(self, text):
        self.paper.write_bytes(text.encode('utf-8'))
        paths = split_project(self.paper, 'declared', self.root / 'out')['paths']
        return read_json(paths['lemmagraph']), read_json(paths['graph'])

    def test_only_declared_results_survive_even_with_edges_to_other_kinds(self):
        view, graph = self.split(r"""\newtheorem{named}{Corollary}
\newtheorem{theorem}{Fact}
\begin{document}
\begin{definition}\label{d}A definition.\end{definition}
\begin{lemma}\label{l}See \ref{d}.\end{lemma}
\begin{proof}By Theorem 1.\end{proof}
\begin{thm*}\label{t}See \ref{l}.\end{thm*}
\begin{named}From \ref{t}.\end{named}
\begin{theorem}A differently headed result.\end{theorem}
\begin{proposition}Lemma 2 is useful.\end{proposition}
\begin{equation}a=b\end{equation}
\end{document}""")
        self.assertCountEqual([n['kind'] for n in view['nodes']], ['theorem', 'lemma', 'corollary'])
        self.assertTrue({'definition', 'proof', 'proposition', 'equation'} <= {n['kind'] for n in graph['nodes']})
        ids = {n['id'] for n in view['nodes']}
        self.assertEqual(len(view['edges']), 2)
        for edge in view['edges']:
            self.assertIn(edge['source'], ids)
            self.assertIn(edge['target'], ids)

    def test_no_mentions_restatements_inactive_illustrations_or_bibliography(self):
        view, _ = self.split(r"""\begin{document}
\newcommand{\myresult}{
{\bf Theorem 1.} In a macro.}
% {\bf Lemma 1.} Commented.
\iffalse
{\bf Theorem 2.} Inactive.
\fi
\begin{verbatim}
{\bf Lemma 3.} A sample.
\end{verbatim}
{\bf Lemma \ref{earlier}:} Restated in the proof.
This uses {\em Theorem 1}. See also Corollary 2.

Theorem 3.1 of a different article is useful.

Theorem 2 shows the converse.

Theorem 2. of Smith~\cite{smith} gives this result.

Theorem 2. \ref{test}

\textbf{Theorem 2} (see Smith~\cite{smith}).

\textbf{Theorem 2.} See~\ref{smith} for its statement.

An inline formula $
\textbf{Theorem 2.} x=y
$ ends here.

\newcommand{\loud}[1]{}
% \def\loud#1{\noindent{\bf #1 }}
\loud{Theorem 2.} This macro discards the heading.

\begin{thebibliography}{1}
\bibitem{one}
{\bf Theorem 3.} In the bibliography.
\end{thebibliography}
\end{document}""")
        self.assertEqual(view['nodes'], [])

    def test_conjecture_environments_and_nested_proof_leave_source_intact(self):
        view, graph = self.split(r"""\newtheorem{custom}{Conjecture}
\begin{document}
\begin{conjecture}\label{first}
This case has no proof.
\end{conjecture}
\begin{conj*}Another case.\end{conj*}
\begin{custom}A third case.
\begin{proof}Nested proof text.\end{proof}
\end{custom}
\begin{proof}Separate proof text.\end{proof}
We conjecture that another result holds. See Conjecture~\ref{first}.
\end{document}""")
        self.assertEqual([n['kind'] for n in view['nodes']], ['conjecture'] * 3)
        self.assertEqual(sum(n['kind'] == 'proof' for n in graph['nodes']), 2)
        third, = [n for n in view['nodes'] if 'third case' in n['latex']]
        original, = [n for n in graph['nodes'] if n['id'] == third['id']]
        self.assertIn('Nested proof text', original['latex'])
        self.assertEqual(third['latex'], r'\begin{custom}A third case.')
        self.assertEqual(third['content_sha256'], hash_text(third['latex']))
        self.assertEqual(third['source']['line_end'], 7)
        self.assertNotIn('fragment_path', third)

    def test_registered_paragraph_after_legacy_preamble_and_proclaim(self):
        # An endinput in a preamble conditional must not mask the registered body.
        text = r"""\ifx\fmtname\plain
\endinput
\fi
\begin{document}
This suggests the following conjecture.
\paragraph{Conjecture.}
Let $A$ and $B$ satisfy
$$ A+B=1. $$
Then $A$ is nonzero.

This conjecture remains open.
\iffalse
\paragraph{Conjecture 2.} Inactive.
\fi

\proclaim{Conjecture} Suppose $V$ is a vector space.
$$\dim V>1.$$
\endproclaim
\demo An argument.\enddemo
\end{document}"""
        view, _ = self.split(text)
        items = sorted(view['nodes'], key=lambda n: n['source']['char_start'])
        self.assertEqual([n['kind'] for n in items], ['conjecture', 'conjecture'])
        for item, (first, last) in zip(items, [(6, 9), (16, 18)]):
            span = item['source']
            self.assertEqual((span['line_start'], span['line_end']), (first, last))
            self.assertEqual(item['latex'], '\n'.join(text.splitlines()[first - 1:last]))
            self.assertEqual(item['latex'], text[span['char_start']:span['char_end']])

    def test_console_search_conjecture_number_and_source_without_proof(self):
        workspace = Workspace(self.root)
        workspace.prepare()
        text = r"""\documentclass{article}
\title{Conjectures in context}\begin{document}
{\bf Conjecture 4.} A claim about $V$.
\begin{proof}An argument about $V$.\end{proof}

\textbf{Conjecture 40.} A different claim.

\begin{conjecture}An embedded case.
\begin{proof}Only in SourceGraph.\end{proof}
\end{conjecture}
\end{document}""".replace('\n', '\r\n')
        (self.root / 'inputs' / 'main.tex').write_bytes(text.encode())
        workspace.sync()
        library = Library(workspace.registry.root)
        self.assertEqual(library.search('lemma', '', kind='conjecture')['total'], 3)
        self.assertEqual(library.search('lemma', '', kind='proof')['total'], 0)
        self.assertEqual(library.search('lemma', 'Only in SourceGraph')['total'], 0)
        for query, expected in [('Conjecture 4', r'{\bf Conjecture 4.} A claim about $V$.'),
                                ('embedded case', r'\begin{conjecture}An embedded case.')]:
            hit, = library.search('lemma', query, kind='conjecture')['results']
            source = library.detail('source', hit['source_id'])
            self.assertEqual(source['text'], expected)
            span = hit['source']
            self.assertEqual(text[span['char_start']:span['char_end']], expected)
            self.assertEqual(span['path'], 'main.tex')
        self.assertGreater(library.search('source', 'Only in SourceGraph', kind='proof')['total'], 0)

    def test_styled_titles_and_grouped_body(self):
        view, _ = self.split(r"""\newtheorem{nice}{\textit{Theorem}}
\begin{document}\textbf{Theorem A.} First statement.

\begin{nice}A custom heading.\end{nice}
\textbf{Theorem} Let $A=B$.

\begin{quote}\textbf{Theorem 2 (Distance lemma).} {\it First part.

Second part.}\end{quote}
Other text.
\end{document}""")
        self.assertEqual([n['kind'] for n in view['nodes']], ['theorem'] * 4)
        named, = [n for n in view['nodes'] if 'First part' in n['latex']]
        self.assertTrue(named['latex'].endswith('Second part.}'))

    def test_multiple_headings_equations_and_reused_numbers(self):
        text = r"""\begin{document}
\proclaim{Theorem 12}
For every $x$,
\begin{equation}x=x\end{equation}
as claimed.
\endproclaim
\demo This is the proof.\enddemo

\proclaim{Theorem 12}
A different statement.
\endproclaim

\begin{quote}
{\em Lemma~1.1}: Let $A=B$.
{\em Proof:} Clear.
\end{quote}

\bigskip\noindent{\bf Theorem 5.} First result.\\
{\bf Corollary:} Second result.
\end{document}"""
        view, _ = self.split(text)
        items = sorted(view['nodes'], key=lambda n: n['source']['char_start'])
        self.assertEqual([n['title'] for n in items],
                         ['Theorem 12', 'Theorem 12', 'Lemma 1.1', 'Theorem 5', 'Corollary'])
        self.assertEqual(len({n['id'] for n in items}), 5)
        self.assertIn('as claimed.', items[0]['latex'])
        self.assertNotIn('proof', items[0]['latex'])
        self.assertNotIn('Clear', items[2]['latex'])
        self.assertNotIn('Second', items[3]['latex'])
        self.assertTrue(all(n['verification_status'] == 'not_verified' for n in items))

    def test_console_preserves_precise_source_and_ignores_semantic_proposals(self):
        text = r"""\documentclass{article}\title{QEC Results}\begin{document}
Résumé of the results.

\textbf{Lemma 4.} A genuine statement.
\begin{proof}This is a proof.\end{proof}

\begin{equation}x=y\end{equation}
\end{document}""".replace('\n', '\r\n')
        workspace = Workspace(self.root)
        workspace.prepare()
        (self.root / 'inputs' / 'main.tex').write_bytes(text.encode('utf-8'))
        workspace.sync()
        library = Library(workspace.registry.root)
        for kind in ('assumption', 'theorem'):
            library.session.visible[kind, 'rev'] = {
                'id': kind, 'kind': 'ai_extraction', 'revision': 'rev',
                'data': {'extraction_kind': kind, 'extracted': {'statement': 'Lemma 42. Generated.'}}}
        entry, = library.search('lemma', '')['results']
        self.assertEqual(entry['kind'], 'lemma')
        self.assertEqual(library.search('lemma', 'Generated')['total'], 0)
        self.assertGreater(library.search('source', '', kind='proof')['total'], 0)
        details = library.detail('lemma', entry['id'])['details']
        self.assertEqual(details['verification_status'], 'not_verified')
        location = details['source']
        self.assertEqual((location['line_start'], location['line_end']), (4, 4))
        raw = library.detail('source', entry['source_id'])['text']
        self.assertEqual(raw, text[location['char_start']:location['char_end']])
        self.assertEqual(raw, r'\textbf{Lemma 4.} A genuine statement.')
        self.assertEqual(hash_text(raw), details['content_sha256'])

    def test_numbered_search_keeps_both_occurrences_without_matching_other_numbers(self):
        workspace = Workspace(self.root)
        workspace.prepare()
        (self.root / 'inputs' / 'main.tex').write_text(r"""\documentclass{article}
\title{Numbered results}\begin{document}
{\bf Theorem 12.} Alpha.

{\bf Theorem 12.} Beta.

{\bf Theorem 120.} Gamma, referring to Theorem 12.
\end{document}""", encoding='utf-8')
        workspace.sync()
        library = Library(workspace.registry.root)
        for query in ('Theorem 12', 'theorem~12'):
            hits = library.search('lemma', query)['results']
            self.assertEqual([item['title'] for item in hits], ['Theorem 12', 'Theorem 12'])
            self.assertNotEqual(hits[0]['id'], hits[1]['id'])
        self.assertEqual(library.search('lemma', 'Gamma')['total'], 1)
