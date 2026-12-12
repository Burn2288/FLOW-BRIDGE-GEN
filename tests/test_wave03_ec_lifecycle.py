"""Structural EC05 proposal checks only; no auth simulation/runtime evidence."""
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
MATRIX = json.loads((ROOT / 'docs/implementation/r1-implementation-01/wave03/'
                    'correction-r1/lifecycle-matrix.json').read_text(encoding='utf-8'))
CASES = {row['id']: row for row in MATRIX['cases']}


@pytest.mark.parametrize('case_id', ['logout', 'add', 'remove_one', 'replace_known', 'recover_unknown'])
def test_ordinary_lifecycle_has_no_collateral_revocation(case_id):
    row = CASES[case_id]
    assert row['other_healthy_same_origin'] == 'unchanged'
    assert row['other_origin'] == 'unchanged'
    assert row['authorization_epoch_change'] == 'none'
    assert row['other_actors'] == 'unchanged'


def test_logout_add_and_unknown_recovery_do_not_masquerade_as_replacement():
    assert CASES['logout']['target_sessions_after'] == 'presented_token_only_revoked'
    assert CASES['logout']['credential_generation_change'] == 'none'
    for name in ('add', 'recover_unknown'):
        assert CASES[name]['credential_generation_change'] == 'new_slot_1'
        assert CASES[name]['target_sessions_after'] == 'existing_unchanged_new_session_requires_login'
    assert 'old_slots_unchanged' in CASES['recover_unknown']['target_after']
    assert 'НЕ отключено' in CASES['recover_unknown']['control_message']
    emergency = MATRIX['unapproved_emergency_reset']
    assert emergency['enabled'] is False
    assert emergency['included_in_ordinary_recovery'] is False
    assert emergency['requires_separate_product_decision'] is True


def test_independent_authority_and_actual_loss_have_distinct_blast_radius():
    admin = CASES['revoke_admin_admitted']
    assert admin['authorization_epoch_change'] == 'admin_plus_1'
    assert admin['other_origin'] == 'user_unchanged'
    pilot = CASES['remove_pilot_still_admitted']
    assert pilot['authorization_epoch_change'] == 'none'
    assert pilot['target_sessions_after'] == pilot['other_origin'] == 'unchanged'
    for name in ('revoke_admin_last_admission', 'exclude_last_admission'):
        assert CASES[name]['authorization_epoch_change'] == 'admin_and_user_plus_1'
        assert CASES[name]['target_after'].endswith('no_admission')
    assert 'no valid ADMIN' in CASES['exclude_last_admission']['precondition']


def test_generation_and_receipt_fences_prevent_stale_resurrection():
    generations = MATRIX['generations']
    assert generations['ordinary_scope_epoch_bump'] is False
    assert generations['reuse_old_version'] is False
    assert generations['erase_revocation_tombstones'] is False
    assert generations['regrant_resurrects_credentials'] is False
    assert generations['live_authority_check'] is True
    for name in ('remove_one', 'replace_known'):
        assert CASES[name]['credential_generation_change'] == 'selected_slot_plus_1'
    receipt = MATRIX['completed_replacement_receipt']
    assert {'original_intent', 'new_generation', 'new_key_thumbprint', 'new_authorization_epoch'} <= set(receipt['immutable_fields'])
    assert receipt['retry_proof'] == 'fresh_same_new_key_PoP'
    assert receipt['retry_checks'] == 'current_new_version_and_live_authority'
    assert receipt['retry_effect'] == 'safe_metadata_only'
    for field in ('retry_old_generation_check', 'second_activation', 'bearer_returned', 'later_revoked_key_restores_trust'):
        assert receipt[field] is False


def test_concurrency_is_per_target_and_authority_loss_fences_completion():
    races = {row['case']: row for row in MATRIX['concurrency']}
    for name in ('same_target_different_intents', 'remove_vs_replace_same_version'):
        assert races[name]['max_winners'] == 1
        assert races[name]['loser_changes_winner'] is False
    assert races['different_targets_same_origin']['may_both_commit'] is True
    assert races['different_targets_same_origin']['shared_generation_bump'] is False
    assert races['authority_loss_vs_completion']['post_loss_active_trust'] is False
    assert races['exact_completed_retry']['activations_added'] == 0
    assert races['exact_completed_retry']['generations_added'] == 0
    assert races['same_uuid_changed_intent']['effects'] == 0


def test_api03_cleanup_exception_and_existing_revoke_contracts_are_preserved():
    api = MATRIX['compatibility']
    assert api['API03']['repeat_status'] == 204
    assert api['API03']['key_or_current_role_required'] is False
    assert api['API03']['returns_actor_or_trust'] is False
    assert api['API03']['origin_and_token_grammar_retained'] is True
    assert api['API06']['target'] == 'user_uuid'
    assert api['API139']['target'] == 'canonical_telegram_id'
    for name in ('API06', 'API139'):
        assert api[name]['current_actor_before_replay'] is True
        assert api[name]['mutation_receipt'] == 'existing_immutable_Member'


def test_every_case_preserves_data_owner_and_honest_classification():
    assert len(CASES) == len(MATRIX['cases']) == 10
    for row in CASES.values():
        assert row['data_effect'] == 'preserve_all'
        assert row['other_actors'] == 'unchanged'
        assert row['global_admin_effect'] == 'role_identity_admission_preserved'
        assert row['implemented'] is False
    protected = CASES['protected_owner_denied']
    assert protected['target_after'] == 'unchanged'
    assert protected['authorization_epoch_change'] == 'none'
    assert MATRIX['classification'] == 'PROPOSED_FOR_REAUDIT_NOT_IMPLEMENTED'
    assert MATRIX['acceptance'] == {'code': '22/25', 'strict': '10/25', 'native': '0/12', 'promoted': False}
    assert MATRIX['evidence']['native_proven'] is False
    assert MATRIX['evidence']['device_generation_runtime_proven'] is False
    assert MATRIX['research_expiry_utc'] == '2026-12-04T12:34:57Z'
    assert MATRIX['research_expiry_renewal'] is False
