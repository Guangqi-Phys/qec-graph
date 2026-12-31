from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.audit_console_import import audit_job, verify_archive


class AuditConsoleImportTests(unittest.TestCase):
    def setUp(self):
        self.job = {'id': 1, 'start': '1995-01-01T00:00+00:00', 'end': '1996-01-01T00:00+00:00',
                    'state': 'complete'}
        self.window = {'start': self.job['start'], 'end': self.job['end'], 'pos': 1, 'total': 1, 'restarts': 0}
        self.paper = 'quant-ph/9511003v1'
        self.item = {'paper': self.paper, 'published': '1995-11-03T09:45:25+00:00', 'state': 'imported',
                     'release': 'pinned', 'source_version_id': 'v1', 'sha256': 'digest',
                     'registered': 1, 'readable': 1}
        self.material = {'archive_sha256': 'digest', 'original_names': ['quant-ph_9511003v1.tar.gz'],
                         'status': 'processing_completed', 'format': 'tar_gzip', 'source_version_id': 'v1',
                         'processing_completed': True, 'source_version_conflict': False}
        self.state = {'materials': {'digest': self.material}}
        self.membership = {'paper': self.paper, 'start': self.window['start']}
        self.papers = {'v1': {'arxiv_id': self.paper, 'published_date': None}}

    def audit(self, memberships=None, historical=None):
        report = {'year': 1995, 'windows': [], 'findings': []}
        if memberships is None:
            memberships = [self.membership]
        checked = {'releases': {'pinned': self.state if historical is None else historical}, 'sources': {'v1': []}}
        audit_job(report, self.job, [self.window], memberships, [self.item], self.state, None,
                  self.papers, checked)
        return Counter(f['code'] for f in report['findings'])

    def test_complete_legacy_archive_accepts_compound_suffix(self):
        self.assertEqual(self.audit(), {})

    def test_submission_is_bound_to_version_and_displayed_separately_from_source(self):
        atom = {'id': self.paper, 'published': self.item['published'], 'updated': self.item['published'],
                'title': 'Submitted title', 'authors': ['Li, An', 'B. Smith']}
        self.item.update(arxiv_metadata=json.dumps(atom), title=atom['title'], updated=atom['updated'],
                         authors=', '.join(atom['authors']))
        self.material['arxiv_submissions'] = [atom]
        self.papers['v1'].update(title='TeX title', authors=['A. Li'], arxiv_title=atom['title'],
                                 arxiv_authors=atom['authors'], arxiv_submitted_at=atom['published'])
        self.assertEqual(self.audit(), {})
        self.papers['v1']['arxiv_authors'] = ['Li, An']
        self.assertEqual(self.audit(), {'console_submission_mismatch': 1})
        self.papers['v1']['arxiv_authors'] = atom['authors']
        self.material['arxiv_submissions'] = [dict(atom, id='quant-ph/9511003v2')]
        self.assertEqual(self.audit(), {'missing_registered_submission': 1})
        self.material['arxiv_submissions'] = [atom]
        self.item['title'] = 'Unrelated title'
        self.assertEqual(self.audit(), {'ledger_submission_mismatch': 1})
        self.item['arxiv_metadata'] = '{"id":1,"id":2}'
        self.assertEqual(self.audit(), {'invalid_submission_metadata': 1})

    def test_discovered_positions_do_not_mask_missing_membership(self):
        self.assertEqual(self.audit(memberships=[]),
                         {'window_position_mismatch': 1, 'item_outside_active_pages': 1})

    def test_active_paper_cannot_substitute_for_recorded_release_binding(self):
        self.assertEqual(self.audit(historical={'materials': {}}), {'recorded_release_binding_mismatch': 1})

    def test_date_checked_against_window_and_console_identity_checked_separately(self):
        self.item['published'] = self.job['end']
        self.papers['v1']['arxiv_id'] = None
        self.assertEqual(self.audit(), {'invalid_submission_order_or_bounds': 1, 'missing_console_arxiv_id': 1})


class AuditArchiveTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Path(folder.name)
        self.raw = b'original archive bytes'
        self.digest = sha256(self.raw).hexdigest()
        self.blob = self.archive / 'blobs' / 'sha256' / self.digest
        self.blob.parent.mkdir(parents=True)
        self.blob.write_bytes(self.raw)
        self.id = 'a' * 32
        self.row = {'paper': 'quant-ph/9511003v1', 'sha256': self.digest, 'receipt_id': self.id}
        self.name = 'quant-ph_9511003v1.tar.gz'
        self.receipt = self.archive / 'receipts' / (self.id + '.json')
        self.receipt.parent.mkdir()
        self.fields = {'id': self.id, 'size_bytes': len(self.raw), 'original_name': self.name,
                       'archive_sha256': self.digest}
        self.write_receipt()

    def write_receipt(self, **updates):
        self.receipt.write_text(json.dumps({**self.fields, **updates}), encoding='utf-8')

    def check_archive(self):
        return [code for code, _ in verify_archive(self.archive, self.row, [self.name], {})]

    def test_receipt_and_blob_checks_pass_with_original_bytes(self):
        self.assertEqual(self.check_archive(), [])

    def test_same_size_corruption_is_detected(self):
        self.blob.write_bytes(self.raw.upper())
        self.assertEqual(self.check_archive(), ['archive_blob_invalid'])

    def test_receipt_binds_size_digest_and_filename(self):
        for fields in ({'size_bytes': len(self.raw) + 1}, {'archive_sha256': '0' * 64},
                       {'original_name': 'quant-ph_9511003v1.ps'}):
            with self.subTest(fields=fields):
                self.write_receipt(**fields)
                self.assertEqual(self.check_archive(), ['archive_receipt_invalid'])

    def test_receipt_id_cannot_traverse_archive(self):
        self.row['receipt_id'] = '../private'
        self.assertEqual(self.check_archive(), ['archive_receipt_invalid'])


if __name__ == '__main__':
    unittest.main()
