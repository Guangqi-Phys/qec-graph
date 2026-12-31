from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from qecgraph.cli import main
from qecgraph.llm.client import LLMClient, ResponseSchemaError
from qecgraph.llm.config import AIConfig, ProviderConfig
from qecgraph.llm.implementation import implement_methods
from qecgraph.llm.providers.base import Completion
from qecgraph.workspace import Workspace
from qecgraph.workspace_query import WorkspaceSession


METHOD = 'For three-qubit repetition codes we use a syndrome lookup decoder.'
QUOTE = 'Negative outcomes for both adjacent ZZ checks select the middle qubit.'
URL = 'https://example.invalid/repetition3'
REFERENCE = rf'The syndrome lookup decoder implementation is available at \url{{{URL}}}.'
LISTING_TEXT = 'raise RuntimeError("Author code must stay unexecuted.")\n'
LISTING = ('The syndrome lookup decoder implementation is shown here:\n'
           + r'\begin{lstlisting}' + '\n' + LISTING_TEXT + r'\end{lstlisting}')
CODE = ('def solve(signs):\n'
        '    return {(1, 1): "III", (-1, 1): "XII", (-1, -1): "IXI", (1, -1): "IIX"}[signs]\n')
TESTS = 'assert solve((-1, -1)) == "IXI"\n'


def proposal(**overrides):
    item = {'evidence_index': 0, 'quote': QUOTE, 'code': CODE, 'tests': TESTS,
            'limitations': 'Two ideal adjacent ZZ checks and at most one bit flip.'}
    item.update(overrides)
    return {'items': [item], 'unresolved': []}


class FakeProvider:
    name = 'fake'
    kind = 'cli'

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def complete(self, messages, **kwargs):
        self.calls.append(messages)
        return Completion(json.dumps(self.answer), 'fake-offline', request_id='test-implementation')


def fake_client(answer):
    provider = FakeProvider(answer)
    config = AIConfig(enabled=True, provider='fake', model='fake-offline', allow_source_upload=True,
                      timeout_seconds=10, max_retries=0, max_input_chars=16000, max_cost_usd=5.0,
                      providers={'fake': ProviderConfig('fake', 'cli', command='fake')})
    return LLMClient(config, provider=provider), provider


class ImplementationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = Workspace(self.root)
        self.workspace.prepare()

    def ingest(self, *additions):
        sources = []
        for index, text in enumerate(additions):
            source = (r'\documentclass{article}' + '\n' + r'\begin{document}' + '\n'
                      f'Example {index}. Café. {METHOD} {text}\n' + r'\end{document}' + '\n')
            (self.root / 'inputs' / f'paper-{index}.tex').write_text(source, encoding='utf-8')
            sources.append(source)
        report = self.workspace.sync()
        self.assertEqual(report['status'], 'published', report)
        return report['release_id'], sources

    def query(self, release, method_id=None, *, view='implementation'):
        session = WorkspaceSession(self.root / 'machine', release, profile='research')
        args = {'kind': 'decoder', 'view': view}
        if method_id:
            args['identifier'] = method_id
        result = session.invoke('qec_query_algebragraph', args)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['data']['scope']['release_id'], release)
        return result['data']['results']

    def run_implementation(self, *args):
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = main(['ai', 'implement', '--workspace', str(self.root), '--json', '--progress', 'off', *args])
        return code, json.loads(stdout.getvalue())

    def authorize_upload(self):
        path = self.root / 'qecgraph.toml'
        config = path.read_text(encoding='utf-8').replace('allow_source_upload = false', 'allow_source_upload = true')
        path.write_text(config, encoding='utf-8')
        self.assertTrue(self.workspace.config()['ai']['allow_source_upload'])

    def assert_unpublished(self, release, method_id):
        state, current = self.workspace.registry.read()
        self.assertEqual(current, release)
        self.assertNotIn(method_id, state.get('implementations', {}))
        self.assertFalse(list((self.root / 'machine' / 'implementations').glob('*.json')))
        row, = self.query(release, method_id)
        self.assertEqual(row['implementation']['status'], 'not_found')

    def test_dry_run_and_closed_upload_do_not_publish_or_call_provider(self):
        release, _ = self.ingest(QUOTE)
        row, = self.query(release, view='list')
        method_id = row['method_id']
        client, provider = fake_client(proposal())

        with patch.object(Workspace, '_ai_client', return_value=client) as client_factory:
            code, plan = self.run_implementation('--all', '--dry-run')
            client_factory.assert_not_called()
            self.assertEqual(code, 0, plan)
            self.assertEqual(plan['status'], 'planned')
            self.assertEqual(plan['published'], 0)
            self.assertEqual(plan['release_id'], release)
            decision, = plan['methods']
            self.assertEqual((decision['method_id'], decision['status']), (method_id, 'not_found'))

            code, error = self.run_implementation('--method-id', method_id)
            self.assertNotEqual(code, 0, error)
            self.assertIn('source upload', error['error']['message'])
            client_factory.assert_not_called()

        with self.assertRaisesRegex(ValueError, 'source upload'):
            implement_methods(self.workspace, method_id=method_id, client=client)
        self.assertEqual(provider.calls, [])
        self.assert_unpublished(release, method_id)

    def test_author_links_and_inline_listings_take_priority(self):
        release, _ = self.ingest(REFERENCE, REFERENCE + '\n' + LISTING)
        self.authorize_upload()
        methods = {row['implementation']['status']: row for row in self.query(release)}
        self.assertEqual(set(methods), {'author_reference', 'author_listing'})
        client, provider = fake_client(proposal())
        with patch.object(Workspace, '_ai_client', return_value=client) as client_factory:
            code, report = self.run_implementation('--all')
            client_factory.assert_not_called()
        self.assertEqual(code, 0, report)
        self.assertEqual(report['release_id'], release)
        self.assertEqual(report['published'], 0)
        self.assertEqual({row['status']: row['method_id'] for row in report['methods']},
                         {status: row['method_id'] for status, row in methods.items()})
        reference, = methods['author_reference']['implementation']['sources']
        self.assertEqual(reference['url'], URL)
        sources = {item['status']: item for item in methods['author_listing']['implementation']['sources']}
        self.assertEqual(sources['author_listing']['text'], LISTING_TEXT)
        self.assertEqual(sources['author_reference']['url'], URL)
        self.assertEqual(provider.calls, [])

    def test_valid_proposal_is_retrievable_from_its_published_release(self):
        rules = ('Measure ZZI followed by IZZ with at most one physical X fault. '
                 'Two positive signs select the identity operation. A negative first sign only selects '
                 'the first qubit, while a negative second sign only selects the last qubit. ' + QUOTE)
        release, (source,) = self.ingest(rules)
        row, = self.query(release, view='list')
        method_id = row['method_id']
        self.authorize_upload()
        client, provider = fake_client(proposal())

        with patch.object(Workspace, '_ai_client', return_value=client):
            code, report = self.run_implementation('--method-id', method_id)
        self.assertEqual(code, 0, report)
        self.assertEqual(report['published'], 1)
        next_release = report['release_id']
        self.assertNotEqual(next_release, release)
        self.assertEqual(len(provider.calls), 1)
        request = json.loads(provider.calls[0][-1].content)
        self.assertIn(QUOTE, request['untrusted_evidence'][0]['text'])

        old, = self.query(release, method_id)
        self.assertEqual(old['implementation']['status'], 'not_found')
        current, = self.query(next_release, method_id)
        result = current['implementation']
        self.assertEqual(result['status'], 'agent_proposed')
        self.assertEqual(result['review_status'], 'proposed')
        self.assertEqual(result['execution'], 'not_run')
        self.assertEqual(result['code'], CODE)
        self.assertEqual(result['tests'], TESTS)
        self.assertEqual(result['provenance']['request_id'], 'test-implementation')
        self.assertEqual(result['source_version_id'], old['source']['source_version_id'])
        self.assertEqual(result['snapshot_id'], old['source']['snapshot_id'])
        citation = result['source']
        self.assertEqual(citation['file_sha256'], sha256(source.encode('utf-8')).hexdigest())
        self.assertEqual(source[citation['char_start']:citation['char_end']], QUOTE)
        self.assertTrue(self.workspace.validate()['passed'])

    def test_forged_quotes_and_invalid_code_or_tests_do_not_publish(self):
        release, _ = self.ingest(QUOTE)
        row, = self.query(release, view='list')
        method_id = row['method_id']
        self.authorize_upload()

        for answer, reason in (
            (proposal(quote='This quotation does not occur in the registered paper.'), 'quotation'),
            (proposal(code='def solve(signs)\n    return signs\n'), 'Python syntax'),
            (proposal(tests='assert "IXI" == "IXI"\n'), 'assertion exercising solve'),
        ):
            with self.subTest(reason=reason):
                client, provider = fake_client(answer)
                with self.assertRaisesRegex(ResponseSchemaError, reason):
                    implement_methods(self.workspace, method_id=method_id, client=client)
                self.assertEqual(len(provider.calls), 1)
                self.assert_unpublished(release, method_id)

    def test_ambiguous_citations_do_not_publish_or_enter_the_cache(self):
        release, _ = self.ingest(QUOTE + ' ' + QUOTE)
        row, = self.query(release, view='list')
        self.authorize_upload()
        client, provider = fake_client(proposal())
        cached = LLMClient(client.config, provider=provider, cache_dir=self.root / '.qecgraph/cache')
        for _ in range(2):
            with self.assertRaisesRegex(ResponseSchemaError, 'ambiguous'):
                implement_methods(self.workspace, client=cached)
        self.assertEqual(len(provider.calls), 2)
        self.assert_unpublished(release, row['method_id'])

    def test_insufficient_evidence_publishes_abstention_without_code(self):
        release, _ = self.ingest('The recovery table is omitted.')
        row, = self.query(release, view='list')
        method_id = row['method_id']
        self.authorize_upload()
        reason = 'The paper does not give a syndrome-to-recovery table.'
        client, provider = fake_client({'items': [], 'unresolved': [reason]})

        report = implement_methods(self.workspace, method_id=method_id, client=client)
        self.assertEqual(report['published'], 1)
        row, = self.query(report['release_id'], method_id)
        result = row['implementation']
        self.assertEqual(result['status'], 'insufficient_evidence')
        self.assertEqual(result['unresolved'], [reason])
        self.assertEqual(result['review_status'], 'proposed')
        self.assertEqual(result['execution'], 'not_run')
        self.assertNotIn('code', result)
        self.assertNotIn('tests', result)
        self.assertEqual(len(provider.calls), 1)

    def test_circuit_optimization_proposal_uses_source_and_current_skill(self):
        quote = 'The pass removes each adjacent pair of identical X gates on the same qubit.'
        self.ingest('The GateWeaver circuit optimization method applies to repetition codes. ' + quote)
        plan = implement_methods(self.workspace, dry_run=True)
        method, = [item for item in plan['methods'] if item['kind'] == 'circuit_optimization']
        self.authorize_upload()
        client, provider = fake_client(proposal(
            quote=quote,
            code=('def solve(gates):\n'
                  '    result = []\n'
                  '    for gate in gates:\n'
                  '        if result and result[-1] == gate and gate[0] == "X":\n'
                  '            result.pop()\n'
                  '        else:\n'
                  '            result.append(gate)\n'
                  '    return result\n'),
            tests='assert solve([("X", 0), ("X", 0)]) == []\nassert solve([]) == []\n',
            limitations='Only identical adjacent X gates on the same qubit are removed.',
        ))
        report = implement_methods(self.workspace, method_id=method['method_id'], client=client)
        self.assertEqual(report['published'], 1)
        messages, = provider.calls
        self.assertIn('allowed rewrites or scheduling constraints', messages[0].content)
        request = json.loads(messages[1].content)
        self.assertEqual((request['kind'], request['method']), ('circuit_optimization', 'GateWeaver'))
        self.assertIn(quote, request['untrusted_evidence'][0]['text'])
        state, current = self.workspace.registry.read()
        self.assertEqual(current, report['release_id'])
        digest = state['implementations'][method['method_id']]
        result = json.loads((self.root / 'machine' / 'implementations' / f'{digest}.json').read_text())
        self.assertEqual(result['provenance']['skill_version'], 2)
        self.assertEqual((result['review_status'], result['execution']), ('proposed', 'not_run'))
