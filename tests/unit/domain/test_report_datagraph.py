import json
from html.parser import HTMLParser
from pathlib import Path
import tempfile
import unittest

from tools.report_datagraph import attach_assessments, collect, output_path, pages, render


class ReportParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.tags = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == 'script':
            self.current = ''
            self.scripts.append((dict(attrs), self.current))

    def handle_data(self, data):
        if self.current is not None:
            self.current += data
            self.scripts[-1] = self.scripts[-1][0], self.current

    def handle_endtag(self, tag):
        if tag == 'script':
            self.current = None


class FrozenSession:
    release = 'a' * 64

    def __init__(self, broken=False):
        self.broken = broken
        self.requests = []

    def invoke(self, tool, args):
        self.requests.append((tool, args))
        offset = args['offset']
        if tool == 'qec_list_papers':
            rows = [{'source_version_id': id, 'title': title} for id, title in (
                ('v1', 'First paper'), ('v2', 'Second paper'),
            )]
        elif args['kind'] == 'decoder':
            rows = [
                {'id': 'e1', 'name': 'Union-find', 'kind': 'decoder', 'origin': 'source_rules',
                 'source': {'source_version_id': 'v1', 'path': 'main.tex', 'line_start': 10},
                 'status': 'proposed', 'codes': ['Surface code'], 'relation': 'used_with',
                 'method_id': 'm1', 'implementation': {'status': 'author_reference'}},
                {'id': 'e2', 'name': 'Union-find', 'kind': 'decoder', 'origin': 'source_rules',
                 'source': {'source_version_id': 'v1', 'path': 'main.tex', 'line_start': 11},
                 'status': 'proposed', 'codes': [], 'method_id': 'm1',
                 'implementation': {'status': 'author_reference'}},
                {'id': 'e3', 'name': 'Union-find', 'kind': 'decoder', 'origin': 'research_record',
                 'source_versions': ['v2'], 'record': {'id': 'record', 'revision': 'revision'},
                 'status': 'draft', 'codes': []},
            ]
        else:
            rows = []
        more = offset + 1 < len(rows)
        return {'ok': True, 'data': {'knowledge_snapshot': self.release, 'total_matches': len(rows),
                                     'results': rows[offset:offset + 1], 'truncated': more,
                                     'continuation': (0 if self.broken else offset + 1) if more else None,
                                     'unindexed_versions': 1, 'outdated_versions': 2}}


class DataGraphReportTests(unittest.TestCase):
    def test_pagination_keeps_version_counts_evidence_and_provenance(self):
        session = FrozenSession()
        report = collect(session)
        self.assertEqual(report['release'], session.release)
        self.assertEqual(report['unindexed_versions'], 1)
        self.assertEqual(report['outdated_versions'], 2)
        self.assertEqual(report['papers'], {'v1': 'First paper', 'v2': 'Second paper'})
        group, = report['groups']
        self.assertEqual((group['mentions'], group['records'], group['versions']), (2, 1, 2))
        self.assertEqual(group['implementations'], {'author_reference': 1})
        self.assertEqual(group['used_with'], ['Surface code'])
        self.assertEqual(group['statuses'], {'proposed': 2, 'draft': 1})
        self.assertEqual(group['evidence'][0]['source']['line_start'], 10)
        self.assertEqual(group['evidence'][2]['record']['revision'], 'revision')
        self.assertTrue(all(args['release_id'] == session.release for _, args in session.requests))

    def test_report_uses_entity_id_to_follow_data_mentions(self):
        class EntitySession(FrozenSession):
            def invoke(self, tool, args):
                if tool != 'qec_query_datagraph' or (args.get('kind') != 'code' and 'identifier' not in args):
                    return super().invoke(tool, args)
                self.requests.append((tool, args))
                index = args.get('mention_offset', 0)
                mention = {'id': f'candidate-{index}', 'kind': 'code', 'name': 'Example code', 'codes': [],
                           'source': {'source_version_id': 'v1'}, 'origin': 'source_rules'}
                row = {'id': 'entity', 'kind': 'code', 'name': 'Example code', 'occurrences': 2,
                       'mentions': [mention], 'mention_continuation': 1 if index == 0 else None}
                return {'ok': True, 'data': {'knowledge_snapshot': self.release, 'total_matches': 1,
                                             'results': [row], 'truncated': False, 'continuation': None}}

        session = EntitySession()
        report = collect(session)
        decoder, code = report['groups']
        self.assertEqual(decoder['kind'], 'decoder')
        self.assertEqual(code['kind'], 'code')
        self.assertEqual(code['entity_id'], 'entity')
        self.assertEqual([item['id'] for item in code['evidence']], ['candidate-0', 'candidate-1'])
        self.assertIn(('qec_query_datagraph', {'identifier': 'entity', 'view': 'evidence', 'mention_offset': 1,
                                              'release_id': session.release, 'limit': 100, 'offset': 0}),
                      session.requests)

    def test_pagination_rejects_nonadvancing_continuation(self):
        with self.assertRaisesRegex(ValueError, 'invalid continuation'):
            list(pages(FrozenSession(broken=True), 'qec_list_papers'))

    def test_proposed_assessments_require_exact_method_evidence_and_release(self):
        report = collect(FrozenSession())
        item = {'method_id': 'm1', 'evidence_id': 'e2', 'status': 'needs_review',
                'reason': 'Check the recovery table.', 'artifact': None}
        sidecar = {'format': 'qecgraph.method-assessments/1', 'release': report['release'], 'items': [item]}
        with self.assertRaisesRegex(ValueError, 'unbound'):
            attach_assessments(report, sidecar)  # Cannot override an author reference.
        rows = report['groups'][0]['evidence']
        for row in rows[:2]:
            row['implementation']['status'] = 'not_found'
        for change in ({'release': 'old'}, {'items': [item, item]}, {'items': [dict(item, status='verified')]},
                       {'items': [dict(item, evidence_id='e3')]}):
            with self.assertRaises(ValueError):
                attach_assessments(report, {**sidecar, **change})
            self.assertNotIn('assessment', rows[1])
        attach_assessments(report, sidecar)
        self.assertEqual(rows[1]['assessment'], item)
        self.assertEqual(rows[1]['implementation']['status'], 'not_found')
        self.assertNotIn('assessment', rows[0])
        self.assertEqual(report['groups'][0]['assessments'], {'needs_review': 1})

    def test_untrusted_data_stays_inside_non_executable_json(self):
        report = collect(FrozenSession())
        untrusted = '</SCRIPT><img src=x onerror=alert(1)> & text'
        report['papers']['v1'] = untrusted
        report['groups'][0]['evidence'][0]['quote'] = untrusted
        html = render(report).decode()
        parser = ReportParser()
        parser.feed(html)
        self.assertEqual(len(parser.scripts), 2)
        attributes, payload = parser.scripts[0]
        self.assertEqual(attributes['type'], 'application/json')
        self.assertEqual(json.loads(payload), report)
        self.assertNotIn('img', parser.tags)
        self.assertNotIn('innerHTML', parser.scripts[1][1])
        self.assertIn("default-src 'none'", html)

    def test_protects_original_files_and_managed_paths(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            machine = root / 'mount'
            human = root / 'human'
            machine.mkdir()
            human.mkdir()
            other = root / 'existing.html'
            other.write_text('keep me')
            alias = root / 'alias'
            alias.symlink_to(human, target_is_directory=True)
            for path in (other, machine / 'out.html', human / 'out.html', alias / 'out.html'):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    output_path(path, machine)
            self.assertEqual(other.read_text(), 'keep me')
            own = root / 'report.html'
            own.write_bytes(render(collect(FrozenSession())))
            self.assertEqual(output_path(own, machine), own.resolve())
            alias_file = root / 'alias.html'
            alias_file.symlink_to(own)
            with self.assertRaises(ValueError):
                output_path(alias_file, machine)
