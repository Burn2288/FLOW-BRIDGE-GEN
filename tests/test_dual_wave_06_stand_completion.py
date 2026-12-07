"""DUAL-WAVE-06 Stand Completion & Functional Remainders (R1-02 / R1-04 / R1-09 / R1-10 / R1-21 / R1-25).

Covers:
1) Pure non-PG unit test verifying ``run_synthetic_restore_drill`` fails closed on
   live VDS or non-TEST local DSNs before attempting any PostgreSQL connection.
2) Disposable PostgreSQL + real TestClient(TestServer(create_app(...))) + TelegramApp
   end-to-end functional integration covering:
   - R1-21 legal terms update -> 428 re-consent gate -> R1-09 segment exclusion ->
     consent re-acceptance flipping ``r121_consent_current`` False -> True
   - R1-10 non-anonymous poll mapped to ``campaign_polls`` & ``poll_current_answers`` ->
     R1-09 ``/api/v1/admin/segments/sources`` & ``poll_answer`` / ``poll_nonresponse``
   - R1-04 pilot access toggle (``private`` <-> ``public``, tester revoke & grant
     without resurrecting unrelated revoked users)
   - R1-02 session lifecycle (user scope denied 403 on admin endpoints, ``DELETE /api/v1/session``
     -> 204, subsequent ``GET /api/v1/session`` -> 401, replay ``launch_proof`` -> 409,
     fresh ``launch_proof`` -> 201 + 200)
   - Zero payments and zero reconciliation mismatches across all 6 metrics.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from uuid import UUID, uuid4

from aiohttp.test_utils import TestClient, TestServer
import pytest

from elevenbot import r110_polls as polls
from elevenbot.broadcasts import Broadcasts
from elevenbot.core import Service
from elevenbot.r125_vds_prep import run_synthetic_restore_drill
from elevenbot.reconciliation import read_report
from elevenbot.telegram import TelegramApp
from miniapp.backend.web import create_app
from miniapp.tests.test_miniapp import signed
from test_r124_user_sections_parity import (
    ADMIN_TG,
    USER_C_TG,
    USER_D_TG,
    _ParityBot,
    _host_headers,
    _login_scope,
    _mutation_headers,
    _unwrap,
    requires_pg,
)


def test_r125_disposable_guard_rejects_live_vds_dsn(monkeypatch):
    """Non-PG unit test: restore drill rejects live VDS and non-TEST local DSNs before connecting."""
    async def _forbid_connect(*args, **kwargs):
        raise AssertionError('asyncpg.connect must not be called for rejected DSNs')

    monkeypatch.setattr('elevenbot.r125_vds_prep.asyncpg.connect', _forbid_connect)
    monkeypatch.delenv('DISPOSABLE_POSTGRES_PROFILE', raising=False)

    for bad_dsn in (
        'postgresql://elevenbot:pw@103.65.231.24:5432/elevenbot',
        'postgresql://elevenbot:pw@127.0.0.1:5432/elevenbot',
    ):
        work_dir = Path(f'_dw06_rejected_{uuid4().hex}')
        with pytest.raises(ValueError, match='Refusing restore drill'):
            asyncio.run(run_synthetic_restore_drill(bad_dsn, work_dir=work_dir))
        assert not work_dir.exists()

    monkeypatch.setenv('DISPOSABLE_POSTGRES_PROFILE', 'github-service')
    work_dir = Path(f'_dw06_rejected_{uuid4().hex}')
    with pytest.raises(ValueError, match='Refusing restore drill'):
        asyncio.run(
            run_synthetic_restore_drill(
                'postgresql://elevenbot:pw@127.0.0.1:5432/elevenbot',
                work_dir=work_dir,
            )
        )
    assert not work_dir.exists()


@requires_pg
async def test_dw06_r109_r110_r121_r104_r102_stand_integration(env):
    """End-to-end disposable PG + HTTP + Telegram integration for DW06 stand completion."""
    pool, cfg, _svc, owner = env
    cfg_live = replace(
        cfg,
        token='fixture',
        mode='clodex',
        access_mode='public',
        payment_backend='platega',
        topup_mode='live',
        generation_enabled=True,
        payments_enabled=True,
        bot_username='dw06_stand_bot',
        support='Тестовая поддержка DW06',
        voices_file=(cfg.voices_file or 'voices.example.json'),
    )
    svc = Service(pool, cfg_live)
    c_uid = await svc.identity(USER_C_TG)
    await svc.accept(c_uid)
    await pool.execute("UPDATE identities SET telegram_private=true WHERE platform='telegram'")

    bot = _ParityBot()
    tg = TelegramApp(pool, cfg_live, bot)
    app = create_app(pool, cfg_live, view=tg)

    async with TestClient(TestServer(app)) as client:
        admin_h = await _login_scope(client, cfg_live, ADMIN_TG, 'admin')

        c_proof_1 = signed(cfg_live.token, USER_C_TG, query_id=uuid4().hex)
        c_login_resp = await client.post(
            '/api/v1/session',
            json={
                'launch_proof': c_proof_1,
                'requested_scope': 'user',
                'origin': _host_headers('user')['Origin'],
            },
            headers=_host_headers('user'),
        )
        assert c_login_resp.status == 201, await c_login_resp.text()
        c_token_1 = _unwrap(await c_login_resp.json())['token']
        c_h = {**_host_headers('user'), 'Authorization': f'Bearer {c_token_1}'}
        assert await pool.fetchval('SELECT r121_consent_current($1)', c_uid) is True

        # 1) R1-21 legal terms publish -> 428 on fresh /api/v1/session -> R1-09 excludes C until re-accepted
        terms_before = _unwrap(await (await client.get('/api/v1/legal/terms', headers=_host_headers('user'))).json())
        r_draft = await client.post(
            '/api/v1/admin/legal/terms/draft',
            json={
                'markdown': '# DW06 Terms V2\n\nUpdated legal edition for stand completion.',
                'expected_revision': terms_before['revision'],
                'reason': 'DW06 legal update',
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_draft.status == 200, await r_draft.text()
        draft = _unwrap(await r_draft.json())

        r_prev = await client.post(
            '/api/v1/admin/legal/terms/preview',
            json={'draft_version': draft['id'], 'expected_revision': draft['revision']},
            headers=_mutation_headers(admin_h),
        )
        assert r_prev.status == 200, await r_prev.text()
        prev_legal = _unwrap(await r_prev.json())['preview']

        r_pub = await client.post(
            '/api/v1/admin/legal/terms/publish',
            json={
                'expected_revision': draft['revision'],
                'preview_id': prev_legal['id'],
                'fingerprint': prev_legal['fingerprint'],
                'reason': 'DW06 publish legal v2',
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_pub.status == 200, await r_pub.text()

        assert await pool.fetchval('SELECT r121_consent_current($1)', c_uid) is False
        r_c_428 = await client.post(
            '/api/v1/session',
            json={
                'launch_proof': signed(cfg_live.token, USER_C_TG, query_id=uuid4().hex),
                'requested_scope': 'user',
                'origin': _host_headers('user')['Origin'],
            },
            headers=_host_headers('user'),
        )
        assert r_c_428.status == 428
        assert (await client.get('/api/v1/session', headers=c_h)).status == 428

        # Admin re-accepts updated legal bundle so admin endpoints work while C stays unconsented.
        docs_v2 = _unwrap(await (await client.get('/api/v1/legal', headers=_host_headers('user'))).json())['documents']
        r_adm_accept = await client.post(
            '/api/v1/consents',
            json={'documents': docs_v2},
            headers=_mutation_headers(admin_h),
        )
        assert r_adm_accept.status == 200, await r_adm_accept.text()

        r_seg_all = await client.post(
            '/api/v1/admin/segments',
            json={
                'name': 'DW06 all eligible',
                'expected_revision': '0',
                'predicate': {'combine': 'ALL', 'clauses': [{'type': 'all_eligible'}]},
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_seg_all.status == 201, await r_seg_all.text()
        seg_all = _unwrap(await r_seg_all.json())

        r_prev_unconsented = await client.post(
            '/api/v1/admin/segments/preview',
            json={'id': seg_all['id'], 'expected_revision': seg_all['revision']},
            headers=_mutation_headers(admin_h),
        )
        assert r_prev_unconsented.status == 200, await r_prev_unconsented.text()
        prev_unconsented = _unwrap(await r_prev_unconsented.json())
        assert prev_unconsented['unique_count'] == '1'
        assert {'reason': 'no_consent', 'count': '1'} in prev_unconsented['exclusions']
        unconsented_members = {
            r['user_id']
            for r in await pool.fetch(
                'SELECT user_id FROM audience_preview_members WHERE preview_id=$1',
                UUID(prev_unconsented['preview_id']),
            )
        }
        assert unconsented_members == {owner}

        # User C re-accepts updated legal documents -> r121_consent_current flips False -> True.
        r_c_accept = await client.post(
            '/api/v1/consents',
            json={'documents': docs_v2},
            headers=_mutation_headers(c_h),
        )
        assert r_c_accept.status == 200, await r_c_accept.text()
        assert _unwrap(await r_c_accept.json())['current'] is True
        assert await pool.fetchval('SELECT r121_consent_current($1)', c_uid) is True
        assert (await client.get('/api/v1/session', headers=c_h)).status == 200

        r_prev_consented = await client.post(
            '/api/v1/admin/segments/preview',
            json={'id': seg_all['id'], 'expected_revision': seg_all['revision']},
            headers=_mutation_headers(admin_h),
        )
        assert r_prev_consented.status == 200, await r_prev_consented.text()
        prev_consented = _unwrap(await r_prev_consented.json())
        assert prev_consented['unique_count'] == '2'
        consented_members = {
            r['user_id']
            for r in await pool.fetch(
                'SELECT user_id FROM audience_preview_members WHERE preview_id=$1',
                UUID(prev_consented['preview_id']),
            )
        }
        assert consented_members == {owner, c_uid}

        # 2) R1-10 non-anonymous poll mapped to campaign_polls & poll_current_answers + R1-09 poll clauses
        opt_a = str(uuid4())
        opt_b = str(uuid4())
        poll_body = {
            'kind': 'poll',
            'title': 'DW06 stand poll',
            'expected_revision': '0',
            'reason': 'DW06 integration poll',
            'segment_id': seg_all['id'],
            'segment_revision': seg_all['revision'],
            'content': {
                'question': 'Which DW06 option?',
                'options': [{'id': opt_a, 'text': 'Alpha'}, {'id': opt_b, 'text': 'Beta'}],
                'multiple_answers': False,
                'anonymous': False,
                'close_at': None,
            },
        }
        async with pool.acquire() as conn:
            poll_draft = await polls.save_draft(conn, owner, poll_body, uuid4())
            poll_prev = await polls.preview(
                conn, cfg_live, owner, poll_draft['id'], {'expected_revision': poll_draft['revision']}
            )
            campaign = await polls.confirm(
                conn,
                cfg_live,
                owner,
                poll_draft['id'],
                {
                    'expected_revision': poll_draft['revision'],
                    'preview_id': poll_prev['preview']['id'],
                    'fingerprint': poll_prev['preview']['fingerprint'],
                    'reason': 'DW06 confirm poll',
                },
            )

        queue = Broadcasts(pool, test_transport=True, cfg=cfg_live)
        mapping: dict[int, str] = {}
        msg_seq = 1000
        while (claim := await queue.claim()) is not None:
            row, chat = claim
            assert row['id'] == UUID(campaign['queue_campaign_id'])
            assert await queue.dispatch(row['id'], chat, row['_claim_token'])
            msg_seq += 1
            async with pool.acquire() as conn:
                spec = await polls.delivery_spec(conn, row['id'])
                message = {
                    'chat': {'id': chat},
                    'message_id': msg_seq,
                    'poll': {
                        'id': f"dw06-native-{spec['poll_version_id']}-{chat}",
                        'question': spec['question'],
                        'options': [{'text': text} for text in spec['options']],
                        'type': 'regular',
                        'is_anonymous': False,
                        'allows_multiple_answers': spec['allows_multiple_answers'],
                    },
                }
                receipt = await polls.record_sent_poll(
                    conn,
                    row['id'],
                    chat,
                    message,
                    row['_claim_token'],
                    isolated=False,
                    verified_transport=True,
                )
                mapping[chat] = receipt['poll_id']
            assert await queue.complete(row['id'], chat, 'sent', message['message_id'], claim_token=row['_claim_token'])

        assert set(mapping) == {ADMIN_TG, USER_C_TG}
        async with pool.acquire() as conn:
            # User C answers option 0 (Alpha); admin 100 does not respond.
            ingest = await polls.ingest_answer(conn, 501, mapping[USER_C_TG], USER_C_TG, [0], verified_update=True)
            assert ingest == {'disposition': 'applied', 'reason': None, 'replay': False}

        r_sources = await client.get('/api/v1/admin/segments/sources', headers=admin_h)
        assert r_sources.status == 200, await r_sources.text()
        sources = _unwrap(await r_sources.json())
        assert sources['poll_source_available'] is True
        assert sources['polls']
        assert any(item['poll_version_id'] == campaign['poll_version_id'] for item in sources['polls'])

        c_poll_answer = {
            'type': 'poll_answer',
            'poll_version_id': campaign['poll_version_id'],
            'option_ids': [opt_a],
            'match': 'any',
        }
        c_poll_nonresp = {
            'type': 'poll_nonresponse',
            'poll_version_id': campaign['poll_version_id'],
        }

        async def _save_and_preview(name: str, predicate: dict) -> tuple[str, set[UUID]]:
            r_seg = await client.post(
                '/api/v1/admin/segments',
                json={'name': name, 'expected_revision': '0', 'predicate': predicate},
                headers=_mutation_headers(admin_h),
            )
            assert r_seg.status == 201, await r_seg.text()
            seg = _unwrap(await r_seg.json())
            r_p = await client.post(
                '/api/v1/admin/segments/preview',
                json={'id': seg['id'], 'expected_revision': seg['revision']},
                headers=_mutation_headers(admin_h),
            )
            assert r_p.status == 200, await r_p.text()
            pdata = _unwrap(await r_p.json())
            matched = {
                r['user_id']
                for r in await pool.fetch(
                    'SELECT user_id FROM audience_preview_members WHERE preview_id=$1',
                    UUID(pdata['preview_id']),
                )
            }
            return pdata['unique_count'], matched

        cnt_ans, mem_ans = await _save_and_preview(
            'DW06 poll_answer',
            {'combine': 'ALL', 'clauses': [c_poll_answer]},
        )
        assert cnt_ans == '1' and mem_ans == {c_uid}

        cnt_non, mem_non = await _save_and_preview(
            'DW06 poll_nonresponse',
            {'combine': 'ALL', 'clauses': [c_poll_nonresp]},
        )
        assert cnt_non == '1' and mem_non == {owner}

        cnt_any, mem_any = await _save_and_preview(
            'DW06 both ANY',
            {'combine': 'ANY', 'clauses': [c_poll_answer, c_poll_nonresp]},
        )
        assert cnt_any == '2' and mem_any == {owner, c_uid}

        cnt_all, mem_all = await _save_and_preview(
            'DW06 both ALL',
            {'combine': 'ALL', 'clauses': [c_poll_answer, c_poll_nonresp]},
        )
        assert cnt_all == '0' and mem_all == set()

        # 3) R1-04 pilot access toggle (private <-> public, revoke then grant without resurrecting unrelated revoked)
        r_grant_d = await client.post(
            '/api/v1/admin/testers',
            json={'telegram_id': str(USER_D_TG), 'expected_revision': '0', 'reason': 'DW06 add tester D'},
            headers=_mutation_headers(admin_h),
        )
        assert r_grant_d.status == 201, await r_grant_d.text()
        r_rev_d = await client.post(
            f'/api/v1/admin/testers/{USER_D_TG}/revoke',
            json={'expected_revision': '1', 'reason': 'DW06 revoke tester D'},
            headers=_mutation_headers(admin_h),
        )
        assert r_rev_d.status == 200, await r_rev_d.text()

        pol_0 = _unwrap(await (await client.get('/api/v1/admin/admission-policy', headers=admin_h)).json())
        assert pol_0['mode'] == 'public' and pol_0['revision'] == '2'

        r_priv = await client.put(
            '/api/v1/admin/admission-policy',
            json={'mode': 'private', 'expected_revision': '2', 'reason': 'DW06 switch private'},
            headers=_mutation_headers(admin_h),
        )
        assert r_priv.status == 200, await r_priv.text()
        assert _unwrap(await r_priv.json()) == {'mode': 'private', 'revision': '3'}

        r_rev_c = await client.post(
            f'/api/v1/admin/testers/{USER_C_TG}/revoke',
            json={'expected_revision': '3', 'reason': 'DW06 revoke C'},
            headers=_mutation_headers(admin_h),
        )
        assert r_rev_c.status == 200, await r_rev_c.text()
        assert (await client.get('/api/v1/session', headers=c_h)).status == 403

        r_grant_c = await client.post(
            '/api/v1/admin/testers',
            json={'telegram_id': str(USER_C_TG), 'expected_revision': '4', 'reason': 'DW06 re-grant C'},
            headers=_mutation_headers(admin_h),
        )
        assert r_grant_c.status == 201, await r_grant_c.text()
        assert (await client.get('/api/v1/session', headers=c_h)).status == 200

        testers = _unwrap(await (await client.get('/api/v1/admin/testers', headers=admin_h)).json())['items']
        by_tg = {item['telegram_id']: item for item in testers}
        assert by_tg[str(USER_C_TG)]['active'] is True
        assert by_tg[str(USER_D_TG)]['active'] is False

        r_pub_pol = await client.put(
            '/api/v1/admin/admission-policy',
            json={'mode': 'public', 'expected_revision': '5', 'reason': 'DW06 restore public'},
            headers=_mutation_headers(admin_h),
        )
        assert r_pub_pol.status == 200, await r_pub_pol.text()
        assert _unwrap(await r_pub_pol.json()) == {'mode': 'public', 'revision': '6'}

        # 4) R1-02 session lifecycle
        assert (await client.get('/api/v1/admin/segments', headers=c_h)).status == 403
        assert (await client.get('/api/v1/admin/testers', headers=c_h)).status == 403
        assert (await client.get('/api/v1/admin/legal/export', headers=c_h)).status == 403

        assert (await client.delete('/api/v1/session', headers=c_h)).status == 204
        assert (await client.get('/api/v1/session', headers=c_h)).status == 401

        r_replay = await client.post(
            '/api/v1/session',
            json={
                'launch_proof': c_proof_1,
                'requested_scope': 'user',
                'origin': _host_headers('user')['Origin'],
            },
            headers=_host_headers('user'),
        )
        assert r_replay.status == 409

        c_proof_2 = signed(cfg_live.token, USER_C_TG, query_id=uuid4().hex)
        r_fresh = await client.post(
            '/api/v1/session',
            json={
                'launch_proof': c_proof_2,
                'requested_scope': 'user',
                'origin': _host_headers('user')['Origin'],
            },
            headers=_host_headers('user'),
        )
        assert r_fresh.status == 201, await r_fresh.text()
        c_h_2 = {**_host_headers('user'), 'Authorization': f"Bearer {_unwrap(await r_fresh.json())['token']}"}
        assert (await client.get('/api/v1/session', headers=c_h_2)).status == 200

    # 5) Zero payments & 6 reconciliation invariants
    assert await pool.fetchval('SELECT count(*) FROM payments') == 0
    async with pool.acquire() as conn:
        rep = await read_report(conn, 100)
    for metric in (
        'wallet_mismatches',
        'funding_mismatches',
        'referral_obligation_mismatches',
        'r118_referral_v2_mismatches',
        'r120_manual_credit_mismatches',
        'referral_payment_reviews',
    ):
        assert rep[metric] == 0, f'{metric}={rep[metric]}'
