import gzip
import io
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from qecgraph.source.entry import legacy_document
from qecgraph.source.metadata import literal_metadata
from qecgraph.source.package import PackageError, SourceTree, unpack
from qecgraph.source.parser import parse_project
from qecgraph.workspace import Workspace


OLD_LATEX = r'''\documentstyle[aps,twocolumn]{revtex}
\begin{document}
\title{An old article}
\section{Statement}\label{sec:statement}
A source sentence.
\end{document}
'''
PLAIN = r'''\magnification=\magstep1
\centerline{A Plain TeX article}
A source sentence.
\vfill\eject\end
'''
AMS = r'''\input amstex.tex
\documentstyle{amsppt}
\topmatter
\title A title delimited by TeX macros \endtitle
\author Example Researcher \endauthor
\abstract A source sentence. \endabstract
\endtopmatter
A document sentence.
\enddocument
\bye
'''


class LegacyTexTests(unittest.TestCase):
    def parse(self, text):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / 'main.tex'
            original = text.encode()
            path.write_bytes(original)
            parsed = parse_project(path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(parsed['files'][0]['text'], text)
            return parsed

    def test_conventional_tex_roots_keep_existing_branch_discovery(self):
        conditional = r'''\ifdefined\dynamicclass
\documentclass{article}
\else
\documentclass[twocolumn]{article}
\fi
\begin{document}
Source.
\end{document}
'''
        tree = SourceTree('tar.gz', {'conditional.tex': conditional.encode(), 'conditional': conditional.encode()})
        self.assertEqual(tree.entrypoints(), ['conditional.tex'])

    def test_legacy_and_extensionless_documents_need_literal_root_evidence(self):
        tree = SourceTree('tar.gz', {
            'article': OLD_LATEX.encode(), 'notes.tex': b'A fragment only.', 'partial': OLD_LATEX.split(r'\end{document}')[0].encode(),
            'guide': br'\def\example{\documentclass{article}\begin{document}\end{document}}',
            'second.tex': OLD_LATEX.encode(), 'asset.eps': OLD_LATEX.encode(),
        })
        self.assertEqual(tree.entrypoints(), ['article', 'second.tex'])
        for source in (OLD_LATEX, PLAIN, AMS):
            with self.subTest(source=source[:40]):
                tree = unpack(gzip.compress(source.encode()))
                self.assertEqual(tree.entrypoints(), ['main.tex'])
                self.assertEqual(tree.files['main.tex'], source.encode())

    def test_workspace_accepts_only_an_unambiguous_verified_extensionless_root(self):
        def package(names):
            data = io.BytesIO()
            with zipfile.ZipFile(data, 'w') as archive:
                for name, text in names.items():
                    archive.writestr(name, text)
            return data.getvalue()

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = Workspace(root)
            workspace.init(no_ingest=True)
            known_source = OLD_LATEX.encode()
            report = workspace.ingest_raw([
                ('one.zip', package({'manuscript': known_source})),
                ('two.zip', package({'first': OLD_LATEX, 'second': OLD_LATEX.replace('An old article', 'Other article')})),
            ])
            published, unresolved = report['inputs']
            self.assertTrue(published['processing_completed'])
            self.assertEqual(published['entrypoint'], 'manuscript')
            snapshot = root / 'machine' / 'source_snapshots' / published['source_snapshot_id']
            self.assertEqual((snapshot / 'sources' / 'manuscript').read_bytes(), known_source)
            self.assertEqual(unresolved['status'], 'needs_entrypoint')
            self.assertEqual(unresolved['entrypoint_candidates'], ['first', 'second'])

    def test_standalone_binary_documents_have_distinct_diagnostics(self):
        for magic, kind in ((b'%!PS-Adobe-2.0', 'PostScript'), (b'%PDF-1.7', 'PDF')):
            with self.subTest(kind=kind), self.assertRaises(PackageError) as failure:
                unpack(gzip.compress(magic + b'\n' + OLD_LATEX.encode()))
            self.assertEqual(failure.exception.status, 'unsupported_format')
            self.assertIn(kind + ' document supplied without TeX source', str(failure.exception))

    def test_plain_tex_end_preserves_source_and_bad_latex_still_fails(self):
        parsed = self.parse(PLAIN)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        self.assertIn('legacy_tex_document', [d['code'] for d in parsed['diagnostics']])
        self.assertTrue(any('A source sentence.' in block['latex'] for block in parsed['blocks']))
        broken = self.parse(OLD_LATEX.replace(r'\end{document}', r'\end'))
        self.assertIn('latex_parse_error', [d['code'] for d in broken['diagnostics']])

    def test_forced_plain_tex_end_ignores_source_tail_even_when_it_is_malformed(self):
        source = PLAIN.replace('A source sentence.', 'A Unicode source sentence ü.').replace('\n', '\r\n')
        source += r'\newcommand{\unfinished}{Text after the terminal command.'
        tree = unpack(gzip.compress(source.encode()))
        self.assertEqual(tree.entrypoints(), ['main.tex'])
        self.assertEqual(tree.files['main.tex'], source.encode())

        parsed = self.parse(source)
        diagnostics = {d['code']: d for d in parsed['diagnostics']}
        self.assertFalse([d for d in diagnostics.values() if d['severity'] == 'error'])
        terminal = diagnostics['legacy_tex_document']['source']
        tail = diagnostics['text_after_end_document']['source']
        self.assertEqual(terminal['line_start'], 4)
        self.assertEqual(source[terminal['char_start']:terminal['char_end']], r'\end')
        self.assertEqual(tail['char_start'], terminal['char_end'])
        self.assertEqual(tail['char_end'], len(source))
        self.assertTrue(any('A Unicode source sentence ü.' in b['latex'] for b in parsed['blocks']))
        self.assertFalse(any('Text after the terminal command.' in b['latex'] for b in parsed['blocks']))

    def test_ambiguous_plain_tex_end_with_tail_is_not_inferred(self):
        preamble = "\\magnification=\\magstep1\n"
        for fragment in (
            "\\end\nTrailing text.\n",
            "%\\vfill\\eject\\end\nTrailing text.\n",
            "\\iffalse\n\\vfill\\eject\\end\n\\fi\nTrailing text.\n",
            "\\def\\unused{\n\\vfill\\eject\\end\n}\nTrailing text.\n",
            "{\n\\vfill\\eject\\end\n}\nTrailing text.\n",
            "\\begin{verbatim}\n\\vfill\\eject\\end\n\\end{verbatim}\nTrailing text.\n",
            "\\vfill\\eject\\endinput\nTrailing text.\n",
        ):
            with self.subTest(fragment=fragment):
                self.assertIsNone(legacy_document(preamble + fragment))

    def test_ams_tex_front_matter_and_missing_library_are_source_bound(self):
        parsed = self.parse(AMS)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        missing = next(d for d in parsed['diagnostics'] if d['code'] == 'legacy_tex_library_unavailable')
        self.assertEqual(missing['source']['line_start'], 1)
        self.assertIn('was not loaded', missing['message'])
        metadata = literal_metadata(AMS)
        self.assertEqual(metadata['title'], 'A title delimited by TeX macros')
        self.assertEqual(metadata['authors'], ['Example Researcher'])
        unbound = self.parse(AMS.replace('A document sentence.', r'\input{missing-chapter}'))
        self.assertIn('missing_include', [d['code'] for d in unbound['diagnostics'] if d['severity'] == 'error'])

    def test_literal_def_and_decorated_closure_keep_statement_offsets(self):
        source = r"""\documentclass{article}
\def\be{\begin{equation}}
\def\ee{\end{equation}}
\def\eea{\end{array}}
\newcommand{\enlem}{\hfill $\Diamond$ \vspace*{1ex}\end{lemma}}
\begin{document}
\begin{lemma}A bound.\enlem
\be\begin{array}{ll}a&b\eea\ee
\end{document}
"""
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        lemma, = [b for b in parsed['blocks'] if b['kind'] == 'lemma']
        self.assertEqual(lemma['latex'], r'\begin{lemma}A bound.\enlem')
        equation, = [b for b in parsed['blocks'] if b['kind'] == 'equation']
        self.assertEqual(equation['latex'], r'\be\begin{array}{ll}a&b\eea\ee')
        for invalid in (source.replace(r'\def\eea{',r'\def\eea#1{'),
                        source.replace(r'\hfill', r'\unknown'),
                        source.replace(r'\begin{document}', r'\def\eea{}\begin{document}')):
            with self.subTest(invalid=invalid):
                self.assertTrue(any(d['severity'] == 'error' for d in self.parse(invalid)['diagnostics']))

    def test_declaration_alias_consumes_opaque_arguments_and_does_not_invent_equations(self):
        source = r"""\documentclass{article}
\newcommand{\nc}{\newcommand}
\nc{\rnc}{\renewcommand}
\nc{\eqBegin}{\begin{equation}}
\nc{\eqEnd}{\end{equation}}
\rnc{\foo}{\begin{lemma}This is a macro body.\end{lemma}}
\begin{document}
\eqBegin a=b.\eqEnd
\end{document}
"""
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        self.assertFalse([b for b in parsed['blocks'] if b['kind'] == 'lemma'])
        equation, = [b for b in parsed['blocks'] if b['kind'] == 'equation']
        self.assertEqual(equation['latex'], r'\eqBegin a=b.\eqEnd')

    def test_known_unmatched_prose_braces_require_an_otherwise_strict_parse(self):
        source = r"""\documentclass{article}
\begin{document}
Refer to Eq.~({\ref{eq:one}) and {{\em collective} noise.
\section{Next}
\begin{equation}\label{eq:one}a=b.\end{equation}
\end{document}
"""
        parsed = self.parse(source)
        warnings = [d for d in parsed['diagnostics'] if d['code'] == 'unmatched_prose_brace']
        self.assertEqual({d['source']['char_start'] for d in warnings},
                         {source.index(r'{\ref'), source.index(r'{{\em')})
        self.assertTrue(all(d['severity'] == 'warning' for d in warnings))
        self.assertTrue(any(b.get('title_tex') == 'Next' for b in parsed['blocks']))
        for invalid in (source.replace(r'{\em collective}', 'some text'),
                        source.replace('a=b.', 'a=b.{')):
            with self.subTest(invalid=invalid):
                diags = self.parse(invalid)['diagnostics']
                self.assertTrue(any(d['severity'] == 'error' for d in diags))
                self.assertNotIn('unmatched_prose_brace', [d['code'] for d in diags])

    def test_graphics_library_local_percent_catcode_and_missing_document_include(self):
        with TemporaryDirectory() as folder:
            entry = Path(folder) / 'main.tex'
            library = Path(folder) / 'psfig.tex'
            original = (r'{\catcode`\%=12\global\gdef\epsf@start{%!}}' '\n'
                        r'{\catcode`\%=12\global\let\epsf@percent=%\global\def\epsf@bblit{%BoundingBox}}')
            library.write_text(original)
            entry.write_text(r"""\documentclass{article}
\input{psfig}
\input{tcilatex}
\begin{document}
\begin{lemma}Visible.\end{lemma}
\end{document}
""")
            parsed = parse_project(entry)
            self.assertEqual(library.read_text(), original)
            self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
            self.assertEqual(2, sum(d['code'] == 'literal_percent_in_graphics_macro' for d in parsed['diagnostics']))
            self.assertIn('legacy_tex_library_unavailable', [d['code'] for d in parsed['diagnostics']])
            entry.write_text(entry.read_text().replace('tcilatex', 'chapter'))
            self.assertIn('missing_include', [d['code'] for d in parse_project(entry)['diagnostics']])

    def test_empty_one_argument_macro_and_standalone_date_do_not_hide_the_abstract(self):
        source = r"""\documentclass{article}
\newcommand{\ignore}[1]{}
\begin{document}
\maketitle
\date
\begin{abstract}Test abstract.\end{abstract}
\ignore{Unfinished $math and \begin{lemma}Discarded.\end{lemma}}
\begin{lemma}Visible.\end{lemma}
\end{document}
"""
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        self.assertTrue({'missing_date_argument', 'discarded_macro_argument'} <=
                        {d['code'] for d in parsed['diagnostics']})
        lemma, = [b for b in parsed['blocks'] if b['kind'] == 'lemma']
        self.assertEqual(lemma['latex'], r'\begin{lemma}Visible.\end{lemma}')
        self.assertTrue(any(b['kind'] == 'abstract' for b in parsed['blocks']))
        self.assertTrue(any(d['severity'] == 'error' for d in self.parse(
            source.replace(r'\ignore}[1]{}', r'\ignore}[1]{#1}'))['diagnostics']))

    def test_redefined_accent_and_math_opener_are_scoped_and_do_not_expand(self):
        source = r"""\documentclass{article}
\def\H{{\cal H}}
\def\(#1|#2)a{\langle#1|#2\rangle_a}
\begin{document}
A space $\H$ with a pairing.
\begin{equation}\label{eq:one}
\(x|y)a = z
\end{equation}
\end{document}
"""
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        equation, = [b for b in parsed['blocks'] if b['kind'] == 'equation']
        self.assertIn(r'\(x|y)a', equation['latex'])
        ordinary = source.replace(r'\def\(#1|#2)a', r'\def\pair#1#2')
        self.assertTrue(any(d['severity'] == 'error' for d in self.parse(ordinary)['diagnostics']))

    def test_missing_graphics_extensions_require_matching_package_evidence(self):
        for name, use in (('txdtools', r'\usepackage{texdraw}'),
                          ('diagrams', '\\diagramstyle[height=8mm]\n\\begin{diagram}x\\end{diagram}')):
            with self.subTest(library=name):
                source = OLD_LATEX.replace(r'\begin{document}', '\\input{' + name + '}\n' + use + '\n\\begin{document}')
                self.assertIn('legacy_tex_library_unavailable', [d['code'] for d in self.parse(source)['diagnostics']])
                unknown = self.parse(source.replace(use, ''))
                self.assertIn('missing_include', [d['code'] for d in unknown['diagnostics']])

    def test_unclosed_prose_groups_keep_exact_coordinates_and_reject_unknown_arguments(self):
        source = r"""\documentclass{article}
\begin{document}
An earlier sentence.
{It is a new paragraph about quantum codes.
The text includes an aside {(a block of qubits).
\section{Final section}
{\small
\begin{thebibliography}{1}
\bibitem{one} Source.
\end{thebibliography}
\end{document}
"""
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        sites = [d['source']['char_start'] for d in parsed['diagnostics'] if d['code'] == 'unmatched_prose_brace']
        self.assertEqual({source.index(part) for part in ('{It is', '{(a block', r'{\small')}, set(sites))
        self.assertTrue(any(b['kind'] == 'bib_entry' and b['bibliography_key'] == 'one' for b in parsed['blocks']))
        malformed = source.replace('aside {', r'aside \opaque{')
        diags = self.parse(malformed)['diagnostics']
        self.assertIn('latex_parse_error', [d['code'] for d in diags])
        self.assertNotIn('unmatched_prose_brace', [d['code'] for d in diags])

    def test_starred_chapter_import_uses_original_nested_files_and_inherits_aliases(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = root / 'thesis.tex'
            (root / 'body/parts').mkdir(parents=True)
            chapter = root / 'body/chapter.tex'
            section = root / 'body/parts/sec.tex'
            source = r"""\documentclass{book}
\usepackage{import}
\newcommand{\ble}{\begin{lemma}}
\newcommand{\ele}{\end{lemma}}
\begin{document}
\chapter{Overview}
\subimport*{body/}{chapter}
%\input{body/chapter}
\end{document}"""
            entry.write_text(source)
            chapter.write_text(r'\subinputfrom{parts/}{sec.tex}')
            original = 'Unaccented text.\n' + r'\ble A nested statement. \ele'
            section.write_text(original)
            parsed = parse_project(entry)
            self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
            self.assertEqual([i['to'] for i in parsed['includes']], ['body/chapter.tex', 'body/parts/sec.tex'])
            [statement] = [b for b in parsed['blocks'] if b['kind'] == 'lemma']
            self.assertEqual(statement['latex'], original.splitlines()[1])
            self.assertEqual(statement['source']['path'], 'body/parts/sec.tex')
            self.assertEqual(statement['source']['line_start'], 2)
            for literal, code in [(r'\import{../}{other}', 'path_outside_project'),
                                  (r'\subimport{\dir}{chapter}', 'dynamic_path'),
                                  (r'\includefrom{body/}{absent}', 'missing_include')]:
                entry.write_text(source.replace(r'\subimport*{body/}{chapter}', literal))
                result = parse_project(entry)
                self.assertIn(code, [d['code'] for d in result['diagnostics']])
                self.assertEqual([f['path'] for f in result['files']], ['thesis.tex'])

    def test_preamble_file_aliases_are_scoped_and_visible_in_later_chapters(self):
        with TemporaryDirectory() as tmp:
            entry = Path(tmp) / 'main.tex'
            decl = Path(tmp) / 'symbols.tex'
            chapter = Path(tmp) / 'chapter.tex'
            entry.write_text(r"""\documentclass{article}
\include{symbols}
\begin{document}
\begin{equation}\begin{array}{c}x\Earray\end{equation}
\input{chapter}
\end{document}""")
            decl.write_text(r"""\newcommand{\Barray}{\begin{array}}
\newcommand{\Earray}{\end{array}}
\newcommand{\unpaired}{\end{equation}}
\def\(#1|#2)a{\langle#1|#2\rangle_a}""")
            chapter.write_text(r"""\begin{equation}\(x|y)a=0\end{equation}
\unpaired""")
            parsed = parse_project(entry)
            self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
            self.assertEqual(2, sum(b['kind'] == 'equation' for b in parsed['blocks']))
            self.assertEqual({f['text'] for f in parsed['files']},
                             {p.read_text() for p in (entry, decl, chapter)})
            for replacement in (r"\input{symbols}\renewcommand{\Earray}{}",
                                r"{\input{symbols}}", r"\iffalse\input{symbols}\fi"):
                original = entry.read_text()
                entry.write_text(original.replace(r"\include{symbols}", replacement))
                self.assertIn('latex_parse_error', [d['code'] for d in parse_project(entry)['diagnostics']])
                entry.write_text(original)

    def test_stray_running_text_and_colored_paragraph_require_strict_reparse(self):
        source = r"""\documentclass{article}
\newcommand{\blue}[1]{\textcolor{black}{#1}}
\begin{document}
This holds in {the limit of many applications of this rule.
{\blue{we note that $x$ is positive,}
\begin{equation}x>0\end{equation}
\end{document}"""
        result = self.parse(source)
        self.assertFalse([d for d in result['diagnostics'] if d['severity'] == 'error'])
        offsets = {d['source']['char_start'] for d in result['diagnostics']
                   if d['code'] == 'unmatched_prose_brace'}
        self.assertEqual(offsets, {source.index('{the limit'), source.index(r'{\blue{')})
        for invalid in (source.replace('in {the', r'in \emph{the'),
                        source.replace(r'{\blue{', r'{\unknown{')):
            codes = [d['code'] for d in self.parse(invalid)['diagnostics']]
            self.assertIn('latex_parse_error', codes)
            self.assertNotIn('unmatched_prose_brace', codes)

    def test_stray_outer_group_around_complete_proof_box_is_diagnosed(self):
        text = r"""\documentclass{article}
\begin{document}
An argument.
{\vbox{\hrule height0.6pt\hbox{%
   \vrule height1.3ex width0.6pt\hskip0.8ex
   \vrule width0.6pt}\hrule height0.6pt
  }
\section{Next}
\end{document}"""
        parsed = self.parse(text)
        [warning] = [d for d in parsed['diagnostics'] if d['code'] == 'unmatched_prose_brace']
        self.assertEqual(warning['source']['char_start'], text.index(r"{\vbox"))
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        malformed = text.replace(r'\hskip', r'\unknown')
        self.assertIn('latex_parse_error', [d['code'] for d in self.parse(malformed)['diagnostics']])

    def test_labeled_environment_alias_preserves_original_label_and_coordinates(self):
        source = r'''\documentstyle{article}
\newcommand{\namedEquation}[1]{\begin{equation}\label{#1}}
\newcommand{\closeEquation}{\end{equation}}
\begin{document}
\namedEquation{eq:literal} a=b. \closeEquation
A reference to Eq.~\ref{eq:literal}.
\end{document}
'''
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        equation = next(block for block in parsed['blocks'] if block['kind'] == 'equation')
        self.assertEqual(equation['labels'], ['eq:literal'])
        span = equation['source']
        self.assertEqual(equation['latex'], source[span['char_start']:span['char_end']])
        self.assertTrue(any(ref['targets'] == ['eq:literal'] for block in parsed['blocks'] for ref in block['references']))

    def test_legacy_empty_picture_box_and_redefined_accent_do_not_swallow_math(self):
        source = r'''\documentstyle{article}
\def\d{\delta}
\begin{document}
\begin{figure}
\begin{picture}(81,81)
\put(12.5,5){\dashbox{1}(0,80){$$}}
\end{picture}
\caption{A $\d$-bounded example.}
\end{figure}
\end{document}
'''
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        figure = next(block for block in parsed['blocks'] if block['kind'] == 'figure')
        self.assertIn(r'\dashbox{1}(0,80){$$}', figure['latex'])
        self.assertEqual(figure['title_tex'], r'A $\d$-bounded example.')
        broken = self.parse(source.replace(r'\end{figure}', "Invalid $x\n" + r'\end{figure}'))
        self.assertIn('latex_parse_error', [d['code'] for d in broken['diagnostics']])

    def test_unclosed_group_at_parenthesized_reference_preserves_original_source(self):
        source = r'''\documentstyle{article}
\begin{document}
\section{First section}\label{sec:first}
A Unicode example ü refers to Section ({\ref{sec:first}).
\section{Following section}
This section must remain visible.
\end{document}
'''
        parsed = self.parse(source)
        recovery, = [d for d in parsed['diagnostics'] if d['code'] == 'legacy_unclosed_reference_group']
        self.assertEqual(recovery['severity'], 'warning')
        span = recovery['source']
        self.assertEqual(span['line_start'], 4)
        self.assertEqual(span['char_start'], source.index(r'{\ref'))
        self.assertEqual(source[span['char_start']:span['char_end']], '{')
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        self.assertTrue(any(block['title_tex'] == 'Following section' for block in parsed['blocks']))
        reference = next(ref for block in parsed['blocks'] for ref in block['references']
                         if ref['targets'] == ['sec:first'])
        span = reference['source']
        self.assertEqual(source[span['char_start']:span['char_end']], r'\ref{sec:first}')

        variants = (
            (source.replace(r'({\ref{sec:first})', r'({\ref{sec:first}})'), None),
            (source.replace(r'\documentstyle', r'\documentclass'), 'latex_parse_error'),
            (source.replace(r'\section{Following section}', r'\section{Following section} $'),
             'latex_parse_error'),
        )
        for variant, error in variants:
            with self.subTest(variant=variant):
                codes = [d['code'] for d in self.parse(variant)['diagnostics']]
                self.assertNotIn('legacy_unclosed_reference_group', codes)
                if error:
                    self.assertIn(error, codes)
                else:
                    self.assertNotIn('latex_parse_error', codes)

    def test_primitive_ket_delimiter_does_not_consume_equation_end(self):
        source = r'''\documentclass{amsproc}
\def\ket{\rangle}
\begin{document}
\section{Example}
The value is $|0\ket$.
\begin{equation}\label{eq:example}
|0\ket = |1\ket
\end{equation}
\end{document}
'''
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        equation, = [block for block in parsed['blocks'] if block['kind'] == 'equation']
        self.assertEqual(equation['labels'], ['eq:example'])
        self.assertIn(r'|1\ket', equation['latex'])
        broken = self.parse(source.replace(r'\def\ket{\rangle}', r'\def\ket#1{\rangle}'))
        self.assertIn('latex_parse_error', [d['code'] for d in broken['diagnostics']])

    def test_terminal_bibliography_recovery_preserves_bibitems_and_ignores_tail(self):
        source = r'''\documentclass{article}
\begin{document}
Cite the two items \cite{one,two}.
\thebibliography{}
\bibitem{one} An original reference,
{Publisher, Place, 1989).
\bibitem{two} A following reference.
\end{document}
\newcommand{\example}{This unfinished group is after the document.
\end
'''
        parsed = self.parse(source)
        diagnostics = {d['code']: d for d in parsed['diagnostics']}
        self.assertFalse([d for d in diagnostics.values() if d['severity'] == 'error'])
        self.assertIn('text_after_end_document', diagnostics)
        recovery = diagnostics['unclosed_bibliography_publication_group']
        self.assertEqual(recovery['severity'], 'warning')
        self.assertEqual(recovery['source']['char_start'], source.index('{Publisher'))
        self.assertEqual(recovery['source']['char_end'], source.index('{Publisher') + 1)
        entries = [block for block in parsed['blocks'] if block['kind'] == 'bib_entry']
        self.assertEqual([entry['bibliography_key'] for entry in entries], ['one', 'two'])
        self.assertIn('{Publisher, Place, 1989).', entries[0]['latex'])
        self.assertFalse(any('unfinished group' in block['latex'] for block in parsed['blocks']))
        ordinary_prose = self.parse(source.replace(r'\thebibliography{}', r'\section{Prose}'))
        self.assertIn('latex_parse_error', [d['code'] for d in ordinary_prose['diagnostics']])

    def test_literal_dollar_in_citation_key_and_bibliography_entry(self):
        source = r'''\documentclass{article}
\begin{document}
\section{Example}\label{sec:example}
Cite \cite[see \ref{sec:example}]{Author$Name:98,Other:99}.
\begin{thebibliography}{99}
\bibitem{Author$Name:98} A reference.
\bibitem{Other:99} Another reference.
\end{thebibliography}
\end{document}
'''
        parsed = self.parse(source)
        self.assertFalse([d for d in parsed['diagnostics'] if d['severity'] == 'error'])
        keys = [block['bibliography_key'] for block in parsed['blocks'] if block['kind'] == 'bib_entry']
        self.assertEqual(keys, ['Author$Name:98', 'Other:99'])
        references = [ref for block in parsed['blocks'] for ref in block['references']]
        self.assertIn(['Author$Name:98', 'Other:99'], [ref['targets'] for ref in references])
        broken = self.parse(source.replace(r'Author$Name:98,Other:99}', r'Author$Name:98,Other:99'))
        self.assertIn('latex_parse_error', [d['code'] for d in broken['diagnostics']])
        broken_note = self.parse(source.replace(r'see \ref{sec:example}', r'see $x'))
        self.assertIn('latex_parse_error', [d['code'] for d in broken_note['diagnostics']])


if __name__ == '__main__':
    unittest.main()
