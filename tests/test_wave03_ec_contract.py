"""Correction documentary integrity only, never auth/native/auditor evidence."""
import copy
import hashlib
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'd4ed4302fe9f65b7670a94cac15c6461fe2d7a8e'
WAVE = Path('docs/implementation/r1-implementation-01/wave03')
CORRECTION = WAVE / 'correction-r1'
MATRIX = CORRECTION / 'ec-closure-matrix.json'
CLASSES = {
    'SOURCE_INSPECTION', 'SYNTHETIC_STRUCTURAL', 'SYNTHETIC_MODEL', 'REAL_ISOLATED_PG',
    'HISTORICAL_NATIVE_PARTIAL', 'FRESH_NATIVE', 'EXACT_HEAD_CI', 'INDEPENDENT_AUDITOR',
}


def baseline(path):
    return subprocess.check_output(['git', 'show', BASE + ':' + str(path)], cwd=ROOT)


def safe_path(path):
    return isinstance(path, str) and not Path(path).is_absolute() and '..' not in Path(path).parts and ':' not in path


def validate_closure_matrix(matrix):
    """Check documentary completion, not whether the proposed protocol is sound."""
    errors = []
    if matrix.get('stage') not in {'PENDING_INTEGRATION', 'PROPOSED_FOR_REAUDIT'}:
        errors.append('unknown documentary stage')
    if matrix.get('protocol_approved') is not False or matrix.get('implementation_authorized') is not False:
        errors.append('protocol or implementation promotion forbidden')
    entries = matrix.get('entries', [])
    if len(entries) != 7 or {e['id'] for e in entries} != {f'EC{i:02}' for i in range(1, 8)}:
        errors.append('all seven unique EC entries required')
    for entry in entries:
        if entry['status'] not in {'PENDING_INTEGRATION', 'PROPOSED_FOR_REAUDIT'}:
            errors.append('invalid EC documentary status')
        if entry['summary_is_verbatim'] is not False:
            errors.append('unavailable audit cannot be quoted as verbatim')
        if not all(entry.get(k) for k in ('dependency_owner', 'supplied_remark_summary', 'base_refs',
                                         'base_findings', 'recommended_reconciliation', 'affected_contracts',
                                         'future_verification', 'actual_evidence', 'remaining_limits')):
            errors.append('EC content/evidence incomplete')
        ready = matrix.get('stage') == 'PROPOSED_FOR_REAUDIT' or entry['status'] == 'PROPOSED_FOR_REAUDIT'
        if ready and (entry['status'] != 'PROPOSED_FOR_REAUDIT' or not entry['canonical_correction_refs'] or not entry['integration_evidence']):
            errors.append('reaudit proposal requires all entries, canonical refs and integration evidence')
        for ref in entry['canonical_correction_refs']:
            path = ref.get('path', '')
            if not safe_path(path) or not path.startswith(str(CORRECTION) + '/') or not ref.get('section'):
                errors.append('canonical correction reference invalid')
                continue
            try:
                if '## ' + ref['section'] not in (ROOT / path).read_text():
                    errors.append('canonical section missing')
            except OSError:
                errors.append('canonical document missing')
        for proof in entry['actual_evidence'] + entry['integration_evidence']:
            path, head = proof.get('path'), proof.get('source_head', '')
            if not safe_path(path) or proof.get('classification') not in CLASSES or not re.fullmatch('[0-9a-f]{40}', head):
                errors.append('invalid evidence provenance')
                continue
            try:
                # Real source claims resolve exact Git objects, even after chief
                # supersedes live docs. A synthetic structural fixture only tests
                # the readiness shape and does not attest a historical revision.
                if proof['classification'] == 'SYNTHETIC_STRUCTURAL':
                    content = (ROOT / path).read_bytes()
                else:
                    content = subprocess.check_output(
                        ['git', 'show', head + ':' + path], cwd=ROOT, stderr=subprocess.DEVNULL)
                if hashlib.sha256(content).hexdigest() != proof.get('sha256'):
                    errors.append('evidence digest mismatch')
            except (OSError, subprocess.CalledProcessError):
                errors.append('evidence source missing')
    return errors


class CorrectionContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.matrix = json.loads((ROOT / MATRIX).read_text())
        cls.old = json.loads(baseline(WAVE / 'qualification-matrix.json'))

    def test_source_stage_or_complete_proposal_has_honest_evidence(self):
        self.assertEqual(validate_closure_matrix(self.matrix), [])
        self.assertEqual(set(self.matrix['evidence_classes']), CLASSES)

    def proposed_fixture(self):
        # SYNTHETIC documentary fixture using our own matrix sections. This only
        # proves the structural validator permits completion; not protocol closure.
        doc = copy.deepcopy(self.matrix)
        doc['stage'] = 'PROPOSED_FOR_REAUDIT'
        path = str(CORRECTION / 'EC_CLOSURE_MATRIX.md')
        proof = {'classification': 'SYNTHETIC_STRUCTURAL', 'path': path,
                 'sha256': hashlib.sha256((ROOT / path).read_bytes()).hexdigest(),
                 'source_head': 'a' * 40}
        for entry in doc['entries']:
            entry['status'] = 'PROPOSED_FOR_REAUDIT'
            entry['canonical_correction_refs'] = [{'path': path, 'section': entry['id'] + ' —'}]
            entry['integration_evidence'] = [copy.deepcopy(proof)]
        return doc

    def test_complete_reaudit_document_is_allowed_without_approving_protocol(self):
        self.assertEqual(validate_closure_matrix(self.proposed_fixture()), [])

    def test_missing_refs_evidence_or_stale_hash_prevents_documentary_completion(self):
        for field in ('canonical_correction_refs', 'integration_evidence'):
            with self.subTest(field=field):
                doc = self.proposed_fixture()
                doc['entries'][3][field] = []
                self.assertTrue(validate_closure_matrix(doc))
        doc = self.proposed_fixture()
        doc['entries'][0]['integration_evidence'][0]['sha256'] = '0' * 64
        self.assertIn('evidence digest mismatch', validate_closure_matrix(doc))
        doc = self.proposed_fixture()
        doc['entries'][1]['canonical_correction_refs'][0]['section'] = 'MISSING_SECTION'
        self.assertIn('canonical section missing', validate_closure_matrix(doc))

    def test_incomplete_duplicate_or_falsely_approved_entries_are_rejected(self):
        for mutate in (
            lambda d: d['entries'].pop(),
            lambda d: d['entries'].__setitem__(1, copy.deepcopy(d['entries'][0])),
            lambda d: d.update(protocol_approved=True),
            lambda d: d.update(implementation_authorized=True),
            lambda d: d['entries'][0].update(summary_is_verbatim=True),
        ):
            doc = copy.deepcopy(self.matrix)
            mutate(doc)
            self.assertTrue(validate_closure_matrix(doc))

    def test_exact_qualification_records_counts_and_27_edges_are_preserved(self):
        preserved = self.matrix['preserved_qualification']
        for field in ('child_tasks', 'lx_cases', 'scenarios'):
            self.assertEqual(preserved[field], self.old[field])
        tasks = preserved['child_tasks']
        self.assertEqual(len(tasks), 25)
        self.assertEqual(sum(len(t['dependency_ids']) for t in tasks), 27)
        self.assertEqual(preserved['edge_count'], 27)
        self.assertEqual(len(preserved['lx_cases']), 12)
        self.assertEqual(len(preserved['scenarios']), 16)
        self.assertTrue(all(c['execution'] == 'NOT_RUN' and c['acceptance'] == 'UNACCEPTED' for c in preserved['lx_cases']))
        self.assertTrue(all(s['execution'] == 'NOT_RUN' for s in preserved['scenarios']))
        self.assertEqual(self.matrix['acceptance_snapshot'], self.old['acceptance_snapshot'])
        self.assertEqual(self.matrix['acceptance_snapshot']['code'], 22)
        self.assertEqual(self.matrix['acceptance_snapshot']['strict_isolated'], 10)
        self.assertEqual(self.matrix['acceptance_snapshot']['native'], 0)

    def test_selected_device_transport_partition_and_lifecycle_refinements_are_present(self):
        rows = self.matrix['proposed_scenario_refinements']
        by_id = {r['scenario_id']: r for r in rows}
        self.assertEqual(len(rows), len(by_id))
        self.assertLessEqual({'EN03', 'EN05', 'EN06', 'EN07', 'EN08', 'EN09', 'EN10', 'EN11', 'EN12', 'EN15', 'EN16'}, set(by_id))
        self.assertTrue(all(r['execution'] == 'NOT_RUN' and r['replaces_existing_id'] is False for r in rows))
        self.assertEqual(by_id['EN11']['lx_ids'], ['LX04', 'LX07'])
        for row in rows:
            self.assertLessEqual(set(row['lx_ids']), {f'LX{i:02}' for i in range(1, 13)})
        # Check semantic anchors of the corrective cases, not implementation code.
        self.assertIn('healthy', by_id['EN11']['proposed_refinement'])
        self.assertIn('opposite-origin', by_id['EN11']['proposed_refinement'])
        self.assertIn('web_app_data', by_id['EN05']['proposed_refinement'])
        self.assertIn('GEN', by_id['EN07']['proposed_refinement'])
        self.assertIn('ADMIN', by_id['EN07']['proposed_refinement'])
        self.assertIn('B', by_id['EN03']['proposed_refinement'])
        self.assertIn('repeat204', by_id['EN15']['proposed_refinement'])

    def test_research_expiry_stays_fixed_and_no_automatic_renewal(self):
        self.assertEqual(self.matrix['research_window']['expires_at'], '2026-12-04T12:34:57Z')
        self.assertIs(self.matrix['research_window']['automatic_renewal_allowed'], False)
        self.assertEqual(self.matrix['research_window']['runtime_head'], 'eafb0a60a17519a0b8867d1734a0b4fd34d057f7')

    def test_markdown_and_machine_matrix_have_same_seven_entries_and_links_resolve(self):
        text = (ROOT / CORRECTION / 'EC_CLOSURE_MATRIX.md').read_text()
        self.assertEqual(set(re.findall(r'^## (EC\d{2}) —', text, re.M)), {e['id'] for e in self.matrix['entries']})
        for entry in self.matrix['entries']:
            self.assertIn(entry['base_findings'], text)
            self.assertIn(entry['recommended_reconciliation'], text)
            self.assertIn(entry['remaining_limits'], text)
        for path in (ROOT / CORRECTION).glob('*.md'):
            for target in re.findall(r'\]\(([^)]+)\)', path.read_text()):
                if not target.startswith('https://'):
                    self.assertTrue((path.parent / target.split('#')[0]).is_file(), (path, target))


if __name__ == '__main__':
    unittest.main()
