"""Documentation/provenance checks only. No crypto, storage, SDK or native tests."""
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / 'docs/implementation/r1-implementation-01/wave03/correction-r1'
MATRIX = json.loads((DIRECTORY / 'client-matrix.json').read_text(encoding='utf-8'))


class ClientContractDocumentationTests(unittest.TestCase):
    def test_baseline_provenance_matches_recorded_observation_only(self):
        evidence = json.loads((DIRECTORY / MATRIX['baseline_evidence']).read_text(encoding='utf-8'))
        desktop, android, ios = MATRIX['clients']
        self.assertEqual(evidence['runtime_head'], 'eafb0a60a17519a0b8867d1734a0b4fd34d057f7')
        self.assertEqual(evidence['client'], 'Telegram Desktop' + desktop['observed_version'])
        self.assertEqual(evidence['os'], desktop['observed_os'])
        self.assertTrue(evidence['prior_named_app_consent'])
        self.assertFalse(evidence['native_acceptance_promoted'])
        for trial in evidence['observed_sequence']:
            self.assertEqual(trial['reply_taps'], 1)
            self.assertEqual(trial['additional_launch_prompts'], 0)
        for client in (android, ios):
            self.assertIsNone(client['observed_version'])
            self.assertIsNone(client['observed_os'])
            self.assertEqual(client['historical_research_after_consent'], 'UNKNOWN')

    def test_no_proposed_client_support_is_promoted_from_desktop_history(self):
        self.assertEqual({c['family'] for c in MATRIX['clients']}, {'Desktop', 'Android', 'iOS'})
        for client in MATRIX['clients']:
            for field in ('new_enrollment', 'crypto_storage', 'keyboard_named_partition_continuity'):
                self.assertEqual(client[field], 'UNKNOWN')
            self.assertEqual(client['native_qualification'], 'NOT_RUN')
            self.assertTrue(client['future_version_required'])

    def test_both_origins_and_all_clients_remain_in_every_case(self):
        self.assertEqual(MATRIX['scopes'], {'user': 'https://flowgen.jcmir.ru',
                                         'admin': 'https://admin.flowgen.jcmir.ru'})
        for origin in MATRIX['scopes'].values():
            parsed = urlsplit(origin)
            self.assertEqual(parsed.scheme, 'https')
            self.assertFalse(parsed.query or parsed.fragment or parsed.path or parsed.username)
        cases = MATRIX['qualification']
        self.assertEqual([c['id'] for c in cases], [f'C{i:02}' for i in range(1, 13)])
        for case in cases:
            self.assertEqual(set(case['families']), {'Desktop', 'Android', 'iOS'})
            self.assertEqual(set(case['scopes']), {'user', 'admin'})
            self.assertEqual(case['status'], 'NOT_RUN')
            self.assertTrue(case['variants'])
        self.assertEqual(MATRIX['qualification_scenario_cells'], 12 * 3 * 2)

    def test_expiry_and_acceptance_are_not_extended(self):
        self.assertEqual(MATRIX['wave02_expiry_utc'], '2026-12-04T12:34:57Z')
        self.assertIs(MATRIX['auto_extend_expiry'], False)
        self.assertIs(MATRIX['implementation_authorized'], False)
        self.assertEqual(MATRIX['acceptance'], {'code': 22, 'strict': 10, 'native': 0})
        self.assertEqual(MATRIX['base_head'], 'd4ed4302fe9f65b7670a94cac15c6461fe2d7a8e')
        self.assertEqual(MATRIX['base_tree'], 'bc2255afc41415c7eac0ba4668c5d16063d60e3d')

    def test_single_candidate_has_distinct_initial_and_daily_action_budgets(self):
        self.assertEqual(MATRIX['recommendation'],
                         'initial_keyboard_explicit_sendData_close_then_named_original_key_return')
        self.assertEqual(MATRIX['initial_minimum_gestures_per_scope'], 3)
        self.assertEqual(MATRIX['daily_required_reply_taps_per_scope'], 1)
        self.assertEqual(MATRIX['classification'], 'DESIGN_ONLY_UNAPPROVED_NO_NATIVE_SUPPORT_CLAIM')

    def test_loss_isolation_and_uncertain_delivery_variants_are_not_collapsed(self):
        cases = {c['name']: c for c in MATRIX['qualification']}
        self.assertEqual(len(cases['storage-loss']['variants']), 3)
        self.assertEqual(len(cases['origin-and-bot-isolation']['variants']), 2)
        self.assertEqual(len(cases['cancel-and-uncertain-delivery']['variants']), 3)
        self.assertIn('targeted-recovery', cases)
        self.assertIn('account-switch', cases)
        self.assertIn('client-os-webview-update', cases)
        text = (DIRECTORY / 'S4_CLIENT_STORAGE_UX.md').read_text(encoding='utf-8')
        self.assertIn('72 scenario cells', text)
        self.assertIn('2026-12-04T12:34:57Z', text)
        self.assertTrue((DIRECTORY / '../../wave02/evidence/native-trial-eafb0a6.json').is_file())


if __name__ == '__main__':
    unittest.main()
