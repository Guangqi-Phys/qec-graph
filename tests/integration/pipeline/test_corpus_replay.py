"""Exercise the prepared artifact handoff through the public workspace sync."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from qecgraph.llm.client import LLMResult
from qecgraph.llm.review import read_bound_proposal
from qecgraph.preparation.build import Build
from qecgraph.preparation.pipeline import prepare_material
from qecgraph.render.human import build_human
from qecgraph.workspace import Workspace
from qecgraph.workspace_query import WorkspaceSession
from tests.support import enable_fixture_ai


def _compile(tree, entry, root, **_options):
    tree.materialize(root / 'project')
    return Build(entry, 'pdflatex', root, success=True, inputs=list(tree.files))


class CorpusReplayTests(unittest.TestCase):
    def test_prepared_sync_rebuild_and_read_without_raw_parser(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            original = root / 'original'
            original.mkdir()
            main = (b'\\documentclass{article}\n\\title{Prepared collection}\\author{Ada Example}\n'
                    b'\\begin{document}\n\\section{Independent stages}\n'
                    b'Before child \\input{child} after child.\n\\end{document}\n')
            (original / 'main.tex').write_bytes(main)
            (original / 'child.tex').write_bytes(b'Quantum code evidence.')
            workspace = Workspace(root / 'workspace')
            workspace.prepare()
            bundle = workspace.path('inputs/prepared-paper')

            receipt = prepare_material(original, bundle, entry='main.tex', compiler=_compile)
            workspace.path('inputs/legacy.tex').write_bytes(main)

            with patch('qecgraph.source.parser.parse_project', side_effect=AssertionError('raw parser ran')), \
                    patch('qecgraph.workspace.unpack', side_effect=AssertionError('raw unpack ran')):
                replayed = workspace.rebuild(include_inputs=True)
                published = replayed['sync']
                self.assertEqual(replayed['release_id'], published['release_id'])
                self.assertEqual(published['counts']['processed'], 1)
                self.assertTrue(workspace.path('inputs/legacy.tex').is_file())
                material = published['inputs'][0]
                self.assertEqual(material['preparation']['material_sha256'], receipt['manifest_sha256'])
                self.assertTrue(workspace.validate()['valid'])
                replayed = workspace.rebuild()
                self.assertEqual(replayed['release_id'], published['release_id'])
                self.assertEqual(workspace.sync()['release_id'], published['release_id'])

            session = WorkspaceSession(workspace.registry.root, published['release_id'], profile='research')
            candidates = session.invoke('qec_search', {'query': 'Before child', 'kind': 'paragraph'})
            self.assertTrue(candidates['ok'], candidates)
            identifier = candidates['data']['results'][0]['id']
            fetched = session.invoke('qec_fetch', {'identifier': identifier})
            self.assertTrue(fetched['ok'], fetched)
            source = fetched['data']
            self.assertIn('Quantum code evidence.', source['text'])
            self.assertEqual(source['source']['path'], 'entry.tex')
            self.assertEqual(source['source']['source_kind'], 'prepared_entry')
            self.assertNotIn('original_ranges', source)
            proof = session.invoke('qec_fetch', {'identifier': material['source_version_id']})
            self.assertTrue(proof['ok'], proof)
            self.assertEqual([f['source']['path'] for f in proof['data']['files']], ['entry.tex'])
            self.assertEqual(proof['data']['files'][0]['text'], (bundle / 'entry.tex').read_text())

            (bundle / 'entry.tex').write_text('Corrupt prepared entry', encoding='utf-8')
            with self.assertRaises(ValueError):
                workspace.sync()
            current = json.loads(workspace.path('machine/CURRENT.json').read_bytes())
            self.assertEqual(current['revision'], published['release_id'])

    def test_partial_preparation_retries_keep_the_published_snapshot(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = Workspace(root / 'workspace')
            workspace.prepare()
            source = workspace.path('inputs/paper.tex')
            source.write_text(r'\documentclass{article}\begin{document}See \ref{undefined}.\end{document}',
                              encoding='utf-8')
            bundle = root / 'prepared'
            receipt = prepare_material(source, bundle, compiler=_compile)
            self.assertEqual(receipt['status'], 'partial', receipt)
            published = workspace.sync()['inputs'][0]
            self.assertTrue(published['processing_completed'])

            for replay in (lambda: workspace.sync(prepared=(bundle,)), workspace.rebuild):
                material = replay()['inputs'][0]
                self.assertEqual(material['status'], 'prepared_partial')
                self.assertTrue(material['retained_prior_extraction'])
                self.assertEqual(material['source_snapshot_id'], published['source_snapshot_id'])

    def test_prepared_ai_proposal_and_note_cite_the_prepared_entry(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = Workspace(root / 'workspace')
            workspace.prepare()
            enable_fixture_ai(workspace.root)
            source = root / 'original.tex'
            quote = 'The prepared code has three checks.'
            source.write_text('\\documentclass{article}\n\\begin{document}\n' + quote
                              + '\n\\end{document}\n', encoding='utf-8')
            bundle = root / 'prepared'
            prepare_material(source, bundle, compiler=_compile)
            prepared_text = (bundle / 'entry.tex').read_text(encoding='utf-8')
            line = prepared_text.count('\n', 0, prepared_text.index(quote)) + 1
            citation = f'entry.tex:{line}'
            thought = {'category': 'side_result', 'statement': quote, 'source_quote': quote,
                       'attribution': 'author_explicit', 'source_refs': [citation]}

            def provider(messages, schema, **kwargs):
                self.assertIn(f'{line} | {quote}', messages[1].content)
                self.assertNotIn('original.tex', messages[1].content)
                items = [thought] if 'source_quote' in json.dumps(schema) else []
                data = {'items': items, 'unresolved': []}
                kwargs['validate'](data)
                return LLMResult(data, json.dumps(data), 'fake', {}, None, 1, False, 'prepared-run', 'f' * 64)

            with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'offline-test-key'}), patch(
                    'qecgraph.llm.client.LLMClient.complete_json', side_effect=provider) as client:
                result = workspace.sync(prepared=(bundle,))
            self.assertEqual(client.call_count, 4)
            material = result['inputs'][0]
            binding = next(row for row in material['ai_extraction']['written'] if row['skill'] == 'extract_thoughts')
            proposal = read_bound_proposal(workspace.registry, binding, material)
            self.assertEqual(proposal['items'][0]['source_refs'], [citation])
            self.assertEqual(build_human(workspace.root, result['release_id'])['status'], 'current')
            note = next(workspace.path('human').rglob('*.md')).read_text(encoding='utf-8')
            self.assertIn(citation.replace('.', '\\.'), note)
