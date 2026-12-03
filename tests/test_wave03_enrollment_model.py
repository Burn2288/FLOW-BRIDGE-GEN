"""ABSTRACT_MODEL, not production cryptography, PostgreSQL or native acceptance."""
from copy import deepcopy
from itertools import permutations

import pytest
from verification.wave03_enrollment_model import Denied, Model, ORIGINS


def enrolled(m, tx='TC', actor='C', key='KC', scope='user', purpose='enroll'):
    m.begin(tx, actor, key, scope, ORIGINS[scope], 'code-' + tx, purpose=purpose)
    m.prepare(tx, {key})
    m.confirm(actor, scope, 'code-' + tx, 'update-' + tx, purpose=purpose)
    m.activate(tx, {key}, actor)
    return tx


def login(m, tx='TC', actor='C', key='KC', scope='user', proof='proof-C', nonce='N'):
    m.challenge(nonce, tx, 'body')
    return m.login(tx, actor, {key}, scope, ORIGINS[scope], proof, nonce, 'body')


def test_copied_proof_first_attacker_key_never_enrolls_or_logs_in():
    m = Model()
    # Verified copied HMAC identifies C but does not prove D's candidate key.
    m.begin('TD', 'C', 'KD', 'user', ORIGINS['user'], 'code-D')
    m.prepare('TD', {'KD'})
    with pytest.raises(Denied):
        m.confirm('D', 'user', 'code-D', 'update-D')
    assert not m.credentials and not m.sessions and not m.consumed_proofs
    with pytest.raises(Denied):
        m.challenge('attacker-login', 'TD', 'body')
    enrolled(m)  # C confirms the code from the genuine local KC pane.
    with pytest.raises(Denied):
        m.activate('TD', {'KD'}, 'C')
    m.challenge('stolen', 'TC', 'body')
    with pytest.raises(Denied):
        m.login('TC', 'C', {'KD'}, 'user', ORIGINS['user'], 'copied-proof', 'stolen', 'body')
    assert not m.consumed_proofs
    assert m.resource(login(m), {'KC'}) == 'C'


@pytest.mark.parametrize('stage', ['prepare', 'activate', 'resource'])
def test_key_possession_required_at_each_stage(stage):
    m = Model()
    if stage == 'resource':
        enrolled(m)
        session = login(m)
        with pytest.raises(Denied):
            m.resource(session, {'KD'})  # Copied bound bearer is unusable.
        return
    m.begin('TC', 'C', 'KC', 'user', ORIGINS['user'], 'code-C')
    if stage == 'activate':
        m.prepare('TC', {'KC'})
        m.confirm('C', 'user', 'code-C', 'U')
    with pytest.raises(Denied):
        getattr(m, stage)('TC', {'KD'}, *(['C'] if stage == 'activate' else []))
    assert not m.credentials


@pytest.mark.parametrize('actor,scope,purpose,trusted', [
    ('D', 'user', 'enroll', True), ('C', 'admin', 'enroll', True),
    ('C', 'user', 'recover', True), ('C', 'user', 'enroll', False)])
def test_confirmation_binds_actor_scope_purpose_trusted_channel(actor, scope, purpose, trusted):
    m = Model()
    m.begin('TC', 'C', 'KC', 'user', ORIGINS['user'], 'code-C')
    m.prepare('TC', {'KC'})
    with pytest.raises(Denied):
        m.confirm(actor, scope, 'code-C', 'U', purpose=purpose, trusted_private=trusted)
    assert m.pending['TC'].state == 'WAIT_CONFIRM'


def test_confirmation_update_idempotency_and_rebinding_denial():
    m = Model()
    enrolled(m)
    before = deepcopy(m.__dict__)
    m.confirm('C', 'user', 'code-TC', 'update-TC')
    assert m.__dict__ == before
    with pytest.raises(Denied):
        m.confirm('D', 'user', 'code-TC', 'update-TC')


@pytest.mark.parametrize('change', ['actor', 'key', 'scope', 'origin', 'digest', 'fresh', 'nonce-expiry'])
def test_failed_exchange_does_not_consume_nonce_or_proof(change):
    m = Model()
    enrolled(m)
    m.challenge('N', 'TC', 'body')
    args = dict(credential='TC', actor='C', owned_keys={'KC'}, scope='user',
                origin=ORIGINS['user'], proof='P', nonce='N', digest='body', fresh=True)
    edits = {'actor': ('actor', 'D'), 'key': ('owned_keys', {'KD'}),
             'scope': ('scope', 'admin'), 'origin': ('origin', ORIGINS['admin']),
             'digest': ('digest', 'other'), 'fresh': ('fresh', False)}
    if change in edits:
        field, value = edits[change]
        args[field] = value
    else:
        m.now = 60
    before = deepcopy(m.__dict__)
    with pytest.raises(Denied):
        m.login(**args)
    assert m.__dict__ == before


def test_same_proof_race_permutations_have_one_winner():
    # Sequential orders model the database's required serialized commit point.
    for order in permutations(('TC1', 'TC2')):
        m = Model()
        enrolled(m, 'TC1')
        enrolled(m, 'TC2', key='KC2')
        for tx in order:
            m.challenge('N-' + tx, tx, 'body')
        winners = 0
        for tx in order:
            try:
                m.login(tx, 'C', {'KC', 'KC2'}, 'user', ORIGINS['user'], 'same-proof', 'N-' + tx, 'body')
                winners += 1
            except Denied:
                pass
        assert winners == len(m.sessions) == 1


def test_recovery_one_winner_revokes_old_keys_and_sessions():
    for order in permutations(('R1', 'R2')):
        m = Model()
        enrolled(m)
        old_session = login(m)
        for tx in order:
            m.begin(tx, 'C', tx, 'user', ORIGINS['user'], 'code-' + tx, purpose='recover')
            m.prepare(tx, {tx})
            m.confirm('C', 'user', 'code-' + tx, 'update-' + tx, purpose='recover')
        m.activate(order[0], {order[0]}, 'C')
        with pytest.raises(Denied):
            m.activate(order[1], {order[1]}, 'C')
        with pytest.raises(Denied):
            m.resource(old_session, {'KC'})
        assert sum(c.active for c in m.credentials.values()) == 1


def test_revocation_orders_and_no_rights_resurrection():
    m = Model()
    enrolled(m, actor='B', key='KB', scope='admin')
    session = login(m, actor='B', key='KB', scope='admin')
    m.admins.remove('B')
    m.revoke_scope('B', 'admin')
    with pytest.raises(Denied):
        m.resource(session, {'KB'})
    m.admins.add('B')
    with pytest.raises(Denied):
        m.resource(session, {'KB'})
    with pytest.raises(Denied):
        login(m, actor='B', key='KB', scope='admin', proof='fresh', nonce='N2')


def test_confirmation_expiry_and_preparation_gate():
    m = Model()
    m.begin('TC', 'C', 'KC', 'user', ORIGINS['user'], 'code-C')
    with pytest.raises(Denied):
        m.confirm('C', 'user', 'code-C', 'U')
    m.prepare('TC', {'KC'})
    m.now = 300
    with pytest.raises(Denied):
        m.confirm('C', 'user', 'code-C', 'U')
    assert not m.credentials


def test_logout_idempotent_fixed_expiry():
    m = Model()
    enrolled(m)
    session = login(m)
    before = deepcopy(m.sessions)
    m.resource(session, {'KC'})
    assert m.sessions == before
    m.logout(session)
    m.logout(session)
    with pytest.raises(Denied):
        m.resource(session, {'KC'})


def test_session_expiry_and_consumed_nonce_with_new_proof():
    m = Model()
    enrolled(m)
    session = login(m)
    before = deepcopy(m.__dict__)
    with pytest.raises(Denied):
        m.login('TC', 'C', {'KC'}, 'user', ORIGINS['user'], 'fresh-P', 'N', 'body')
    assert m.__dict__ == before
    m.now = 600
    with pytest.raises(Denied):
        m.resource(session, {'KC'})


def test_revoke_before_activation_and_scope_recovery_separation():
    m = Model()
    enrolled(m, 'user-B', actor='B', key='KU', scope='user')
    enrolled(m, 'admin-B', actor='B', key='KA', scope='admin')
    admin_session = login(m, tx='admin-B', actor='B', key='KA', scope='admin')
    enrolled(m, 'recovery-B', actor='B', key='KR', scope='user', purpose='recover')
    assert m.resource(admin_session, {'KA'}) == 'B'
    assert not m.credentials['user-B'].active
    m.begin('pending', 'B', 'K2', 'admin', ORIGINS['admin'], 'pending-code')
    m.prepare('pending', {'K2'})
    m.confirm('B', 'admin', 'pending-code', 'pending-U')
    m.admins.remove('B')
    m.revoke_scope('B', 'admin')
    with pytest.raises(Denied):
        m.activate('pending', {'K2'}, 'B')
    assert 'pending' not in m.credentials


def test_begin_wrong_origin_and_rebinding_are_denied():
    m = Model()
    with pytest.raises(Denied):
        m.begin('TC', 'C', 'KC', 'user', ORIGINS['admin'], 'code-C')
    assert not m.pending
    m.begin('TC', 'C', 'KC', 'user', ORIGINS['user'], 'code-C')
    before = deepcopy(m.__dict__)
    with pytest.raises(Denied):
        m.begin('TC', 'C', 'KD', 'user', ORIGINS['user'], 'code-D')
    assert m.__dict__ == before


def test_explicit_counterexample_socially_engineered_actor_can_authorize_attacker_code():
    # Negative limit, not a guarantee: bot sender alone cannot infer human intent.
    m = Model()
    m.begin('TD', 'C', 'KD', 'user', ORIGINS['user'], 'attacker-code')
    m.prepare('TD', {'KD'})
    m.confirm('C', 'user', 'attacker-code', 'deceived-C-update')
    m.activate('TD', {'KD'}, 'C')
    session = login(m, tx='TD', key='KD')
    assert m.resource(session, {'KD'}) == 'C'
