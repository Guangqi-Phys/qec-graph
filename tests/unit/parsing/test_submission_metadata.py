import unittest

from qecgraph.knowledge import KnowledgeView
from qecgraph.source.metadata import literal_metadata


class SubmissionMetadataTests(unittest.TestCase):
    def test_non_name_fragment_leaves_authors_empty_for_submission_fallback(self):
        source = r'\author{$\mbox{First Author}^1$ and $\mbox{Second Author}^2$}'
        identifier = 'quant-ph/0601001v2'
        paper = dict(literal_metadata(source), arxiv_id=identifier, field_evidence={})
        self.assertEqual(paper['authors'], [])
        submission = {'id': identifier, 'title': 'Example', 'published': '2006-01-01',
                      'authors': ['First Author', 'Second Author']}
        KnowledgeView._apply_arxiv_submission(
            paper, [('a' * 64, {'arxiv_submissions': [submission]})], [identifier])
        self.assertEqual(paper['authors'], submission['authors'])
        self.assertEqual(paper['field_evidence']['authors']['status'], 'arxiv_submission')

    def test_adjacent_author_after_multiline_affiliation_preserves_unicode(self):
        source = r'''\begin{document}
\author{Ana Pérez} \email{ana@example.test}
\affiliation{University
  Department} \ \author{Étienne Roy}
\maketitle
'''
        self.assertEqual(literal_metadata(source)['authors'], ['Ana Pérez', 'Étienne Roy'])

    def test_ignores_nested_comment_declared_and_body_authors(self):
        source = r'''\newcommand{\cached}{%
\author{Declared Author}}
% \author{Comment Author}
\author{Literal Author} \affiliation{\author{Nested Author}} % \author{Comment Author}
\affiliation{University} \maketitle \author{Body Author}
\author{Other Body Author}
'''
        self.assertEqual(literal_metadata(source)['authors'], ['Literal Author'])
