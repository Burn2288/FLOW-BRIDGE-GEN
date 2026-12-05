"""Disposable current ADMIN authority across HTTP and Telegram instances."""
from dataclasses import replace
from uuid import uuid4

from aiohttp.test_utils import TestClient, TestServer

from elevenbot.admin_authority import mutate_admin
from miniapp.backend.web import create_app
from test_ft022_referrals import signed_start

USER = {'Host': 'flowgen.jcmir.ru', 'Origin': 'https://flowgen.jcmir.ru'}
ADMIN = {'Host': 'admin.flowgen.jcmir.ru', 'Origin': 'https://admin.flowgen.jcmir.ru'}


async def change(pool, owner, external, enabled, revision, operation=None):
    async with pool.acquire() as conn:
        return await mutate_admin(conn, actor=owner, telegram_id=external, enabled=enabled,
            expected_revision=revision, operation_id=operation or uuid4(), reason='synthetic approved change')


async def login(client, cfg, subject, launch, *, admin=False, status=200):
    origin = ADMIN if admin else USER
    response = await client.post('/api/v1/session', headers=origin,
        json={'initData': signed_start(cfg.token, subject, launch)})
    assert response.status == status
    if status == 200:
        return {**origin, 'Authorization': 'Bearer ' + (await response.json())['token']}


async def test_http_role_is_not_pilot_admission_and_revocation_is_immediate(env):
    pool, cfg, service, owner = env
    user = await service.identity(101)
    await service.accept(user)
    cfg = replace(cfg, token='fixture', access_mode='private', admin_ids=(100,101))
    path = '/api/v1/admin/capabilities'
    report_path = '/api/v1/admin/operations?start=2026-01-01T00:00:00Z&end=2026-01-02T00:00:00Z'
    async with TestClient(TestServer(create_app(pool,cfg))) as first, TestClient(TestServer(create_app(pool,cfg))) as second:
        user_headers = await login(first,cfg,101,'fixture-user-launch')
        assert (await first.get(path,headers=user_headers)).status == 403
        await pool.execute("""INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason)
            VALUES($1,$2,'READ_ONLY_ADMIN','legacy role must not promote')""", user, owner)
        await login(first,cfg,101,'legacy-admin-launch',admin=True,status=403)
        await change(pool,owner,101,True,0)
        headers = await login(first,cfg,101,'approved-admin-launch',admin=True)
        # A user bearer cannot become admin merely by changing Host.
        assert (await first.get(path,headers={**user_headers,**ADMIN})).status == 401
        for client in (first,second):
            response = await client.get(path+'?role=OWNER_ADMIN',headers=headers)
            assert response.status == 200
            actual = await response.json()
            assert actual['role'] == 'ADMIN' and actual['protected_owner'] is False
            assert {'operations.read','support.operate','settings.visibility'} <= set(actual['capabilities'])
        report = await second.get(report_path,headers=headers)
        assert report.status == 200 and (await report.json())['current_state']['registered_users'] == 2
        await change(pool,owner,101,False,1)
        for client in (first,second):
            assert (await client.get(path,headers=headers)).status == 403
            assert (await client.get(report_path,headers=headers)).status == 403
        assert (await second.get('/api/v1/profile',headers=user_headers)).status == 200


async def test_trusted_role_event_is_serialized_and_replay_safe(env):
    import asyncio
    import asyncpg
    import pytest
    from elevenbot.admin_authority import AuthorityConflict

    pool, _, service, owner = env
    target = await service.identity(101)
    # The retired D-04 writer cannot revive a legacy authority after cutover.
    with pytest.raises(asyncpg.RaiseError):
        await pool.fetchval('SELECT change_http_admin_role($1,$2,$3,$4,$5,$6)',
            target,owner,'READ_ONLY_ADMIN',0,uuid4(),'obsolete writer')
    operation = uuid4()
    first, second = await asyncio.gather(change(pool,owner,101,True,0,operation),
                                        change(pool,owner,101,True,0,operation))
    assert first == second
    with pytest.raises(AuthorityConflict,match='CONFLICT'):
        await change(pool,owner,101,False,0)
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        await mutate_admin(conn,actor=owner,telegram_id=101,enabled=False,expected_revision=first,
            operation_id=uuid4(),reason='rolled back revoke')
        await tx.rollback()
    last = await change(pool,owner,101,False,first)
    assert last > first
    assert await pool.fetchval('SELECT count(*) FROM http_admin_role_events WHERE subject_id=$1',target) == 2


async def test_support_reply_is_owned_and_revocable(env):
    pool, cfg, service, global_owner = env
    operator = await service.identity(101)
    owner = await service.identity(102)
    stranger = await service.identity(103)
    for user in (operator,owner,stranger):
        await service.accept(user)
    cfg = replace(cfg,token='fixture',access_mode='private',admin_ids=(100,101),pilot_user_ids=(102,103))
    async with TestClient(TestServer(create_app(pool,cfg))) as app:
        own_headers = await login(app,cfg,102,'support-owner-fixture')
        other_headers = await login(app,cfg,103,'support-stranger-fixture')
        user_operator = await login(app,cfg,101,'support-operator-user')
        owner_path = '/api/v1/support'
        payload = {'request_id':str(uuid4()),'text':'Synthetic request'}
        assert (await app.post(owner_path,json={**payload,'attachment':'fixture'},headers=own_headers)).status == 400
        created = await app.post(owner_path,json=payload,headers=own_headers)
        assert created.status == 200
        ticket = await created.json()
        repeat = await app.post(owner_path,json=payload,headers=own_headers)
        assert repeat.status == 200 and (await repeat.json())['id'] == ticket['id']
        owner_detail = owner_path+'?ticket_id='+ticket['id']
        assert (await app.get(owner_detail,headers=other_headers)).status == 404
        path = '/api/v1/admin/support/reply'
        body = {'ticket_id':str(ticket['id']),'request_id':str(uuid4()),'text':'Synthetic reply'}
        assert (await app.post(path,json=body,headers=user_operator)).status == 403
        await pool.execute("""INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason)
            VALUES($1,$2,'SUPPORT_OPERATOR','legacy must not promote')""",operator,global_owner)
        await login(app,cfg,101,'support-legacy',admin=True,status=403)
        await change(pool,global_owner,101,True,0)
        headers = await login(app,cfg,101,'support-approved',admin=True)
        inbox = await app.get('/api/v1/admin/support',headers=headers)
        assert inbox.status == 200 and (await inbox.json())['tickets'][0]['id'] == str(ticket['id'])
        detail = await app.get('/api/v1/admin/support?ticket_id='+str(ticket['id']),headers=headers)
        assert detail.status == 200 and (await detail.json())['messages'][0]['body'] == 'Synthetic request'
        saved = await app.post(path,json=body,headers=headers)
        replay = await app.post(path,json=body,headers=headers)
        assert saved.status == replay.status == 200 and await saved.json() == await replay.json()
        await change(pool,global_owner,101,False,1)
        assert (await app.post(path,json=body,headers=headers)).status == 403
        detail = await app.get(owner_detail,headers=own_headers)
        assert detail.status == 200
        history = await detail.json()
    assert history['status'] == 'answered'
    assert {item['body'] for item in history['messages']} == {'Synthetic request','Synthetic reply'}
    assert await pool.fetchval('SELECT count(*) FROM support_operator_replies') == 1


async def test_telegram_operations_report_uses_current_database_role(env):
    from elevenbot.telegram import TelegramApp
    from test_admin_access import event
    from test_ui import Bot

    pool, cfg, service, owner = env
    actor = await service.identity(101)
    await service.accept(actor)
    first,second = TelegramApp(pool,cfg,Bot()),TelegramApp(pool,cfg,Bot())
    await first.handle(event(600,'/operations',chat=101))
    assert first.bot.sent[-1][0] == 'Обзор операций недоступен.'
    await pool.execute("""INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason)
        VALUES($1,$2,'READ_ONLY_ADMIN','legacy must not promote')""",actor,owner)
    await first.handle(event(601,'/operations',chat=101))
    assert first.bot.sent[-1][0] == 'Обзор операций недоступен.'
    await change(pool,owner,101,True,0)
    await first.handle(event(602,'/operations',chat=101))
    text = first.bot.sent[-1][0]
    assert 'Пользователи сейчас: 2' in text and 'В очереди сейчас: 0' in text
    assert 'Модели:' in text and 'Платежи:' in text
    await second.handle(event(603,'/operations',chat=101))
    assert second.bot.sent[-1][0] == text
    await change(pool,owner,101,False,1)
    for index, app in enumerate((first,second),start=604):
        await app.handle(event(index,'/operations',chat=101))
        assert app.bot.sent[-1][0] == 'Обзор операций недоступен.'
