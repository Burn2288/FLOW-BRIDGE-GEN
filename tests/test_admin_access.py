from dataclasses import replace
from datetime import datetime, timezone

import pytest
from aiogram.types import Update

from elevenbot import admin_access
from elevenbot.admin_access import PASSWORD_PROMPT, SESSION_SECONDS
from elevenbot.telegram import TelegramApp
from test_ui import Bot


@pytest.fixture
def admin_already_signed_in():
    # This module exercises the real gate, including a fresh process.
    pass


def event(number, text=None, *, chat=100, callback=None, reply=None, source_message_id=None):
    actor={'id':chat,'is_bot':False,'first_name':'Fixture'}
    message={'message_id':number,'date':int(datetime.now(timezone.utc).timestamp()),
             'chat':{'id':chat,'type':'private'},'from':actor}
    if callback:
        # Legacy route tests inject a standalone keyboard. Its ID must not
        # collide with a panel emitted by a fake bot during the same test.
        message['message_id'] = 1_000_000 + number if source_message_id is None else source_message_id
        message['from'] = {'id':999,'is_bot':True,'first_name':'Fixture bot'}
        return Update.model_validate({'update_id':number,'callback_query':{
            'id':str(number),'from':actor,'chat_instance':'fixture','message':message,'data':callback,
        }})
    message['text']=text
    if reply is not None:
        message['reply_to_message']={**message,'message_id':reply[0],'text':reply[1],
                                     'from':{'id':999,'is_bot':reply[1]==PASSWORD_PROMPT,'first_name':'Fixture'}}
    return Update.model_validate({'update_id':number,'message':message})


@pytest.fixture
async def r1_access_env(env):
    """Explicit approved synthetic DB roster, never an environment escalation."""
    from elevenbot.admin_authority import bootstrap_authority
    from elevenbot.admission_store import import_pilots
    pool,cfg,svc,owner=env
    async with pool.acquire() as conn:
        if not await conn.fetchval('SELECT EXISTS(SELECT 1 FROM r1_authority_state)'):
            await bootstrap_authority(conn,100,[],'synthetic admin access fixture')
        if not await conn.fetchval('SELECT EXISTS(SELECT 1 FROM r1_pilot_state)'):
            await import_pilots(conn,actor=owner,telegram_ids=[101,102],approval='synthetic admission fixture',mode='public')
    tester=await svc.identity(101);await svc.accept(tester)
    second=await svc.identity(102);await svc.accept(second)
    return pool,replace(cfg,access_mode='private',admin_ids=(100,),pilot_user_ids=(101,102),admin_password='fixture-password'),svc,owner,tester,second


async def snapshot(pool):
    tables=('http_admin_role_events','r1_authority_state','r1_admin_members',
            'task_manual_tariffs','task_price_rules','task_price_rates',
            'task_price_conversions','task_ruble_equivalent','task_markup_modes',
            'task_price_accounting','ledger','settings','payments','approved_models')
    return {name:await pool.fetch(f'SELECT * FROM {name}') for name in tables}


async def test_empty_password_and_unlisted_chat_are_closed(r1_access_env):
    from elevenbot.admin_authority import current_capabilities
    pool,cfg,_,owner,tester,_=r1_access_env
    app=TelegramApp(pool,replace(cfg,admin_password=''),Bot())
    before=await snapshot(pool)
    for chat in (100,101):
        await app.handle(event(chat,'/admin',chat=chat))
        assert not app.admin_access.active(chat,'')
    assert await snapshot(pool)==before
    async with pool.acquire() as conn:
        assert await current_capabilities(conn,owner)
        assert await current_capabilities(conn,tester) is None


@pytest.mark.parametrize('chat',[100,101])
async def test_admin_inventory_commands_reject_retired_password_session(r1_access_env,chat):
    pool,cfg,_,_,_,_=r1_access_env
    app=TelegramApp(pool,cfg,Bot())
    before=await snapshot(pool)
    commands=('/models','/functions','/admit clodex fixture images.generate',
              '/revoke clodex fixture images.generate','/markup_value fixture 1',
              '/tariff clodex fixture images.generate','/voice_tariff fixture',
              '/tariff_set fixture','/tariff_scope fixture',
              '/refund 00000000-0000-0000-0000-000000000000')
    for number,command in enumerate(commands,100):
        await app.handle(event(number,command,chat=chat))
        assert not app.admin_access.active(chat,cfg.admin_password)
    assert await snapshot(pool)==before


@pytest.mark.parametrize('chat',[100,101])
async def test_price_commands_denied_without_current_route_authority(uninitialized_env,chat):
    pool,cfg,svc,_=uninitialized_env
    subject=await svc.identity(chat)
    await svc.accept(subject)
    cfg=replace(cfg,access_mode='private',admin_ids=(100,),pilot_user_ids=(101,),admin_password='fixture-password')
    app=TelegramApp(pool,cfg,Bot())
    before=await snapshot(pool)
    for number,command in enumerate(('/price_rate USD 100','/markup clodex 10','/price_account clodex'),300):
        await app.handle(event(number,command,chat=chat))
    assert await snapshot(pool)==before


async def test_password_updates_skip_inbox_and_cannot_create_authority(r1_access_env):
    from elevenbot.admin_authority import current_capabilities
    pool,cfg,_,owner,tester,_=r1_access_env
    password=cfg.admin_password
    bot=Bot();app=TelegramApp(pool,cfg,bot)
    before=await snapshot(pool)
    # Exercise secret ingestion directly, independently of user-menu dispatch.
    await app.enqueue_updates([event(0,f'/admin {password}'),event(1,'/admin')])
    assert app.admin_access.prompts
    prompt=app.admin_access.prompts[100][0]
    await app.enqueue_updates([event(2,'fixture-wrong'),event(3,password,reply=(prompt,PASSWORD_PROMPT))])
    assert {0,2,3}.issubset(bot.deleted) and 1 not in bot.deleted
    assert not app.admin_access.active(100,password)
    assert await pool.fetchval('SELECT count(*) FROM inbox')==0
    assert await pool.fetchval('SELECT offset_id FROM poll_state WHERE id=1')==4
    assert await snapshot(pool)==before
    async with pool.acquire() as conn:
        assert await current_capabilities(conn,owner)
        assert await current_capabilities(conn,tester) is None
    await app.enqueue_updates([event(4,'/price_report',reply=(3,password))])
    payload=await pool.fetchval('SELECT payload::text FROM inbox WHERE update_id=4')
    assert password not in payload and 'reply_to_message' not in payload
    await app.handle(event(5,'/admin_logout'))
    assert not app.admin_access.active(100,password)
    # Logging out of the retired password mechanism cannot revoke DB ADMIN.
    async with pool.acquire() as conn:
        assert await current_capabilities(conn,owner)
    await app.enqueue_updates([event(7,'fixture-stale',reply=(1001,PASSWORD_PROMPT))])
    assert not await pool.fetchval('SELECT 1 FROM inbox WHERE update_id=7') and 7 in bot.deleted


async def test_admin_attempt_limit_expiry_restart_and_password_change(r1_access_env,monkeypatch):
    from elevenbot.admin_authority import current_capabilities
    pool,cfg,_,owner,_,_=r1_access_env
    clock=[0];monkeypatch.setattr(admin_access,'monotonic',lambda:clock[0])
    access=admin_access.AdminAccess()
    access.challenge(100,10)
    for _ in range(admin_access.ATTEMPT_LIMIT-1):
        assert access.verify(100,cfg.admin_password,'incorrect',10)=='incorrect'
    assert access.verify(100,cfg.admin_password,'incorrect',10)=='locked'
    assert not access.active(100,cfg.admin_password)
    clock[0]+=admin_access.ATTEMPT_WINDOW
    access.challenge(100,11)
    assert access.verify(100,cfg.admin_password,cfg.admin_password,11)=='ok'
    assert not access.active(100,cfg.admin_password)
    clock[0]+=SESSION_SECONDS
    assert not access.active(100,cfg.admin_password)
    assert not admin_access.AdminAccess().active(100,cfg.admin_password)
    assert not access.active(100,'rotated-password')
    async with pool.acquire() as conn:
        assert await current_capabilities(conn,owner)


async def test_user_and_admin_editions_share_settings_with_current_db_revoke(r1_access_env):
    import uuid
    from elevenbot.admin_authority import current_capabilities,mutate_admin
    from elevenbot.core import Rejected
    pool,cfg,svc,owner,tester,second=r1_access_env
    app=TelegramApp(pool,cfg,Bot())
    async with pool.acquire() as conn:
        rev=await conn.fetchval('SELECT revision FROM r1_authority_state WHERE id=1')
        await mutate_admin(conn,actor=owner,telegram_id=102,enabled=True,expected_revision=rev,operation_id=uuid.uuid4(),reason='synthetic second ADMIN')
        assert (await current_capabilities(conn,owner))['capabilities']==(await current_capabilities(conn,second))['capabilities']
        assert await current_capabilities(conn,tester) is None
    await app.pricing.set_rule(second,102,'anymodel','','percent','25')
    before=await pool.fetch('SELECT * FROM task_price_rules')
    # Existing client/service instances must lose privileges immediately.
    async with pool.acquire() as conn:
        rev=await conn.fetchval('SELECT revision FROM r1_authority_state WHERE id=1')
        await mutate_admin(conn,actor=owner,telegram_id=102,enabled=False,expected_revision=rev,operation_id=uuid.uuid4(),reason='synthetic revoke')
    with pytest.raises(Rejected):
        await app.pricing.set_rule(second,102,'anymodel','','percent','50')
    assert await pool.fetch('SELECT * FROM task_price_rules')==before
    async with pool.acquire() as conn:
        assert await current_capabilities(conn,second) is None
        assert await current_capabilities(conn,owner)
    # Both clients retain the same user account and the same persisted catalogue.
    assert await svc.identity(102)==second
    assert await pool.fetchval('SELECT EXISTS(SELECT 1 FROM users WHERE id=$1)',second)
