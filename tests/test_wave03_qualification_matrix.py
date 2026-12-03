# HISTORICAL d4ed430 WAVE03 artifact; not corrected-contract or real-protocol evidence.
"""WAVE03 traceability only; no auth implementation, DB or Telegram fixtures."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'docs/implementation/r1-implementation-01'
WAVE = PACKAGE / 'wave03'
FROZEN = ROOT / 'docs/planning/ftl1-manual-acceptance-r1'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


class QualificationMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.matrix = read_json(WAVE / 'qualification-matrix.json')
        cls.register = read_json(PACKAGE / 'EXECUTION_REGISTER.json')

    def test_all_25_frozen_criteria_dependencies_and_statuses_are_preserved(self):
        tasks = self.matrix['child_tasks']
        registered = {t['task_id']: t for t in self.register['tasks']}
        self.assertEqual(len(tasks), 25)
        self.assertEqual({t['id'] for t in tasks}, set(registered))
        roadmap = (FROZEN / 'ROADMAP.md').read_text(encoding='utf-8').splitlines()
        for task in tasks:
            with self.subTest(task=task['id']):
                old = registered[task['id']]
                self.assertEqual(task['frozen_criterion'], old['criterion'])
                self.assertEqual(task['dependency_ids'], old['dependency_ids'])
                self.assertEqual(task['code_snapshot'], old['implementation_status'])
                self.assertEqual(task['strict_snapshot'], old['acceptance_status'])
                row = roadmap[task['frozen_ref']['line'] - 1].split('|')
                self.assertEqual(row[1].strip(), task['id'])
                self.assertEqual(row[2].strip().split(','), task['dependency_ids'])
                self.assertEqual(row[3].strip(), task['frozen_criterion'])

    def test_27_edges_are_acyclic_and_launch_predecessor_cannot_be_bypassed(self):
        graph = {t['id']: t['dependency_ids'] for t in self.matrix['child_tasks']}
        self.assertEqual(sum(map(len, graph.values())), 27)
        self.assertEqual({d for deps in graph.values() for d in deps if d not in graph}, {'R1-01.05'})
        for first in ('R1-05.01', 'R1-07.01'):
            self.assertEqual(set(graph[first]), {'R1-02.05', 'R1-03.05'})
        done, visiting = set(), set()

        def visit(node):
            self.assertNotIn(node, visiting, 'cycle in mandatory predecessors')
            if node in done or node not in graph:
                return
            visiting.add(node)
            for dependency in graph[node]:
                visit(dependency)
            visiting.remove(node)
            done.add(node)

        for node in graph:
            visit(node)
        self.assertEqual(len(done), 25)

    def test_every_lx_and_lifecycle_variant_has_traceable_coverage(self):
        cases = self.matrix['lx_cases']
        scenarios = self.matrix['scenarios']
        self.assertEqual(len(cases), 12)
        self.assertEqual({c['id'] for c in cases}, {f'LX{i:02}' for i in range(1, 13)})
        self.assertEqual(len(scenarios), 16)
        scenario_ids = {f'EN{i:02}' for i in range(1, 17)}
        self.assertEqual({s['id'] for s in scenarios}, scenario_ids)
        self.assertEqual({s for c in cases for s in c['scenario_ids']}, scenario_ids)
        lx_ids = {c['id'] for c in cases}
        self.assertEqual({lx for t in self.matrix['child_tasks'] for lx in t['lx_ids']}, lx_ids)
        for task in self.matrix['child_tasks']:
            self.assertTrue(task['lx_ids'])
            self.assertLessEqual(set(task['lx_ids']), lx_ids)
        for case in cases:
            self.assertTrue(case['actors'])
            self.assertLessEqual(set(case['actors']), set('ABCDE'))
            self.assertEqual(case['execution'], 'NOT_RUN')
            self.assertEqual(case['acceptance'], 'UNACCEPTED')
            ref = case['frozen_ref']
            self.assertIn('| ' + ref['id'] + ' |', (ROOT / ref['path']).read_text(encoding='utf-8'))

    def test_first_presenter_attacker_key_and_recovery_are_not_replaced_by_replay(self):
        lx07 = next(c for c in self.matrix['lx_cases'] if c['id'] == 'LX07')
        self.assertLessEqual({'EN03', 'EN04', 'EN05', 'EN06', 'EN07', 'EN11'}, set(lx07['scenario_ids']))
        scenarios = {s['id']: s for s in self.matrix['scenarios']}
        for risk in ('EN03', 'EN04', 'EN05', 'EN06', 'EN07', 'EN11'):
            self.assertLessEqual({'C', 'D'}, set(scenarios[risk]['actors']))
            self.assertEqual(set(scenarios[risk]['origins']), {'user', 'admin'})
            self.assertEqual(scenarios[risk]['evidence_class_required'], 'FRESH_NATIVE')
        self.assertEqual({scenarios[x]['phase'] for x in ('EN08', 'EN10', 'EN11')}, {'recovery'})
        self.assertEqual(scenarios['EN09']['phase'], 'negative')
        self.assertEqual(scenarios['EN12']['phase'], 'negative')

    def test_narrow_owner_exception_and_unaccepted_counts_remain_separate(self):
        policy = self.matrix['policy']
        self.assertEqual(policy['recurring_reply_taps'], {'user': 1, 'admin': 1})
        self.assertIs(policy['per_login_approval'], False)
        self.assertIs(policy['telegram_consent_is_enrollment'], False)
        self.assertIs(policy['key_possession_alone_is_actor_binding'], False)
        self.assertEqual(policy['initial_confirmation'], 'PERMITTED_DESIGN_ONLY')
        self.assertEqual(policy['new_device_confirmation'], 'PERMITTED_DESIGN_ONLY')
        self.assertEqual(policy['recovery_confirmation'], 'PERMITTED_DEFINED_RECOVERY_DESIGN_ONLY')
        self.assertEqual(self.matrix['acceptance_snapshot'], {
            'code': 22, 'strict_isolated': 10, 'tasks_denominator': 25,
            'native': 0, 'lx_denominator': 12, 'promoted': False,
        })
        self.assertIs(self.matrix['authority']['auth_protocol_implementation_authorized'], False)
        self.assertIs(self.matrix['authority']['audit_entry_ready'], True)
        self.assertEqual(self.matrix['authority']['independent_audit_verdict'], 'NOT_REVIEWED')
        self.assertEqual(self.matrix['authority']['integrated_contract'], 'ENROLLMENT_CONTRACT.md')
        self.assertTrue(all(s['execution'] == 'NOT_RUN' for s in self.matrix['scenarios']))

    def test_admin_copy_proof_coverage_requires_an_eligible_victim(self):
        scenarios = {s['id']: s for s in self.matrix['scenarios']}
        for case in ('EN03', 'EN04', 'EN05', 'EN06', 'EN11'):
            row = scenarios[case]
            self.assertEqual(row['eligible_victims_by_scope'], {'user': ['C', 'D'], 'admin': ['B']})
            self.assertEqual(row['attacker_actors'], ['E'])
            self.assertLessEqual({'B', 'E'}, set(row['actors']))
            self.assertIn('currently eligible victim', row['binding_test_precondition'])
        lx07 = next(c for c in self.matrix['lx_cases'] if c['id'] == 'LX07')
        self.assertLessEqual({'B', 'E'}, set(lx07['actors']))

    def test_independent_audit_and_implementation_gates_are_not_policy_pass(self):
        choices = self.matrix['architecture_choices']
        self.assertEqual(len(choices), 8)
        self.assertEqual({c['id'] for c in choices}, {f'W03-A{i:02}' for i in range(1, 9)})
        self.assertTrue(all(c['status'] == 'PROPOSED_FOR_INDEPENDENT_AUDIT' for c in choices))
        for choice in choices:
            self.assertTrue(choice['resolution'])
            self.assertTrue((WAVE / choice['resolution_ref']).is_file())
            self.assertIn(choice['resolution_section'], range(1, 11))
        self.assertTrue(all(c['owner'] in {'S1', 'S2', 'S1+S2'} for c in choices))
        entry = self.matrix['audit_entry_checks']
        self.assertEqual(len(entry), 10)
        self.assertEqual(len({e['id'] for e in entry}), 10)
        for check in entry:
            self.assertIs(check['verified'], True)
            self.assertEqual(check['verification_scope'], 'DOCUMENTARY_READINESS_ONLY_NOT_PROTOCOL_APPROVAL')
            self.assertTrue((WAVE / check['evidence_ref']).is_file())
        self.assertEqual(self.matrix['later_implementation_gates'], [
            'INDEPENDENT_CONTRACT_AUDIT_PASS', 'FINDINGS_RESOLVED', 'EXPLICIT_IMPLEMENTATION_AUTHORIZATION',
        ])
        self.assertEqual(set(self.matrix['evidence_classes']), {
            'HISTORICAL_NATIVE_PARTIAL', 'SYNTHETIC_STRUCTURAL', 'SYNTHETIC_MODEL',
            'ISOLATED', 'CI', 'FRESH_NATIVE', 'INDEPENDENT_AUDIT',
        })

    def test_markdown_and_json_do_not_diverge_on_tasks_lx_or_threat_rows(self):
        text = (WAVE / 'QUALIFICATION_MATRIX.md').read_text(encoding='utf-8')
        for group, pattern in (('child_tasks', r'R1-\d{2}\.\d{2}'), ('lx_cases', r'LX\d{2}'), ('scenarios', r'EN\d{2}'), ('architecture_choices', r'W03-A\d{2}')):
            rows = [line for line in text.splitlines() if re.match(r'^\| ' + pattern + r' \|', line)]
            self.assertEqual(len(rows), len(self.matrix[group]))
            self.assertEqual({line.split('|')[1].strip() for line in rows}, {r['id'] for r in self.matrix[group]})
        for task in self.matrix['child_tasks']:
            row = next(line for line in text.splitlines() if line.startswith('| ' + task['id'] + ' |')).split('|')
            self.assertEqual(row[2].strip().split(','), task['dependency_ids'])
            self.assertEqual(row[3].strip(), task['frozen_criterion'])
            self.assertEqual(row[4].strip(), task['code_snapshot'])
            self.assertEqual(row[5].strip(), task['strict_snapshot'])
            self.assertEqual(row[6].strip().split(','), task['lx_ids'])
        for case in self.matrix['lx_cases']:
            row = next(line for line in text.splitlines() if line.startswith('| ' + case['id'] + ' |')).split('|')
            self.assertEqual(row[2].strip().split(','), case['actors'])
            self.assertEqual(row[4].strip().split(','), case['scenario_ids'])
            self.assertEqual(row[5].strip(), case['proposed_criterion'])
            self.assertEqual(row[6].strip(), 'NOT_RUN / UNACCEPTED')
        for case in self.matrix['scenarios']:
            row = next(line for line in text.splitlines() if line.startswith('| ' + case['id'] + ' |')).split('|')
            self.assertEqual(row[3].strip().split(','), case['actors'])
            self.assertEqual(row[5].strip(), case['criterion'])
            self.assertEqual(row[6].strip(), 'NOT_RUN')

    def test_local_document_links_resolve_and_client_inputs_are_explicit(self):
        for path in WAVE.glob('*.md'):
            for target in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf-8')):
                if not target.startswith('https://'):
                    self.assertTrue((path.parent / target.split('#')[0]).is_file(), (path.name, target))
        for case in self.matrix['lx_cases']:
            self.assertEqual(case['required_client_inputs'], ['Desktop', 'Android', 'iOS_if_available'])


if __name__ == '__main__':
    unittest.main()
