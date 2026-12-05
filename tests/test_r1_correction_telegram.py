"""Correction S3: real PostgreSQL/shared HTTP authority, synthetic Telegram only.

No native launch, provider execution, payment or external Telegram request occurs.
Existing queued jobs and saved media below are inert local test fixtures.
"""
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

from aiohttp.test_utils import TestClient, TestServer
import pytest

from elevenbot.admin_authority import bootstrap_authority, current_capabilities, is_admin_telegram, mutate_admin
from elevenbot.admission import is_admitted
from elevenbot.admission_store import import_pilots
from elevenbot.aggregate import make_snapshot
from elevenbot.core import Service
from elevenbot.discovery import SnapshotStore
from elevenbot.interaction import MOCK_IMAGE
from elevenbot.telegram import TelegramApp
from miniapp.backend.web import create_app
from test_admin_access import event
from test_ft022_referrals import signed_start
from test_ui import Bot

ADMIN = {'Host': 'admin.flowgen.jcmir.ru', 'Origin': 'https://admin.flowgen.jcmir.ru',
         'X-Contract-Version': 'r1'}


@pytest.fixture
def admin_already_signed_in():
    # Exercise real DB authority, not the common legacy-session feature stub.
    pass


class TelegramTransport(Bot):
    async def answer_callback_query(self, *args, **kwargs):
        self.answers.append((args, kwargs))


def launch_labels(markup):
    return [[button.text for row in markup.inline_keyboard for button in row if button.web_app]]


def inline_routes(markup):
    return {button.text: button.callback_data for row in markup.inline_keyboard for button in row}


async def setup_access(uninitialized_env, tmp_path, *, active_admin=False):
    pool, base, provisioning, owner = uninitialized_env
    member = None
    if active_admin:
        member = await provisioning.identity(201)
        await provisioning.accept(member)
    async with pool.acquire() as conn:
        await bootstrap_authority(conn, 100, [201] if active_admin else [],
                                  approval='synthetic correction Telegram authority')
        await import_pilots(conn, actor=owner, telegram_ids=[201, 202],
                            approval='synthetic correction Telegram admission')
    cfg = replace(base, access_mode='private', token='fixture',
                  admin_ids=(201, 202), admin_password='synthetic-retired-password',
                  pilot_user_ids=(999999,), catalogue_path=str(tmp_path / 'catalogue.json'))
    SnapshotStore(cfg.catalogue_path).write(make_snapshot([], [], [{'provider': 'clodex', 'scope': 'key_available'}]))
    service = Service(pool, cfg)
    data_owner = member or owner
    async with pool.acquire() as conn:
        await service.movement(conn, data_owner, 'live', 'correction-preserved-funding', 'pilot_grant', 417, 0)
    image = await service.save_image_work(data_owner, -92001, 'fixture/image', 'preserved prompt',
                                         SimpleNamespace(image=MOCK_IMAGE, filename='test.png'))
    # Materialize an inert queued job using the demo wallet; never start a worker.
    quote, _ = await provisioning.quote(data_owner, 'preserved queued fixture', 'demo')
    job = await provisioning.confirm(data_owner, quote)
    assert await pool.fetchval('SELECT status FROM jobs WHERE id=$1', job) == 'queued'
    return pool, cfg, service, owner, member, data_owner, image, job


async def preserved_data(pool, user):
    result = {}
    for table in ('wallets', 'ledger', 'quotes', 'jobs', 'image_works', 'task_price_quotes'):
        result[table] = [row['value'] for row in await pool.fetch(
            f'SELECT to_jsonb(t) AS value FROM {table} t WHERE user_id=$1 ORDER BY to_jsonb(t)::text', user)]
    for table in ('files', 'deliveries'):
        result[table] = [row['value'] for row in await pool.fetch(
            f'SELECT to_jsonb(t) AS value FROM {table} t JOIN jobs j ON j.id=t.job_id '
            'WHERE j.user_id=$1 ORDER BY to_jsonb(t)::text', user)]
    return result


async def admin_login(client, cfg, external):
    response = await client.post('/api/v1/session', headers=ADMIN, json={
        'launch_proof': signed_start(cfg.token, external, str(uuid4())),
        'requested_scope': 'admin', 'origin': ADMIN['Origin']})
    assert response.status == 201, await response.text()
    return ADMIN | {'Authorization': 'Bearer ' + (await response.json())['data']['token']}


@pytest.mark.parametrize('revoke_transport', ['domain', 'api139'])
async def test_pending_revoke_before_first_telegram_login_never_grants_admin(
        uninitialized_env, tmp_path, revoke_transport):
    pool, cfg, service, owner, _, data_owner, image, job = await setup_access(uninitialized_env, tmp_path)
    before = await preserved_data(pool, data_owner)
    history = await service.history(data_owner)
    identities = await pool.fetchval('SELECT count(*) FROM identities')
    async with pool.acquire() as conn:
        await mutate_admin(conn, actor=owner, telegram_id=202, enabled=True,
                           expected_revision=0, operation_id=uuid4(), reason='synthetic pending assignment')
    if revoke_transport == 'domain':
        async with pool.acquire() as conn:
            await mutate_admin(conn, actor=owner, telegram_id=202, enabled=False,
                               expected_revision=1, operation_id=uuid4(), reason='withdraw before first login')
    else:
        view = TelegramApp(pool, cfg, TelegramTransport())
        try:
            async with TestClient(TestServer(create_app(pool, cfg, view=view))) as client:
                session = await admin_login(client, cfg, 100)
                response = await client.post('/api/v1/admin/admins/by-telegram-id/202/revoke',
                    headers=session | {'Idempotency-Key': str(uuid4()), 'X-Request-ID': str(uuid4())},
                    json={'expected_revision': '1', 'reason': 'withdraw before first login'})
                assert response.status == 200, await response.text()
                member = (await response.json())['data']
                assert member['user_id'] is None and member['telegram_id'] == '202'
                assert member['state'] == 'revoked' and member['active'] is False
        finally:
            await view.topups.client.close()
    async with pool.acquire() as conn:
        await bootstrap_authority(conn, 100, [], approval='synthetic correction Telegram authority')
        await import_pilots(conn, actor=owner, telegram_ids=[201, 202],
                            approval='synthetic correction Telegram admission')
    assert await pool.fetchval('SELECT count(*) FROM identities') == identities
    assert not await pool.fetchval('SELECT active FROM r1_admin_members WHERE telegram_id=202')
    assert await preserved_data(pool, data_owner) == before
    assert await is_admitted(pool, cfg, 202)  # admission is separate from ADMIN
    bot = TelegramTransport()
    app = TelegramApp(pool, cfg, bot)
    try:
        await app.handle(event(92001, '/start', chat=202))
        user = await pool.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=202")
        assert user is not None
        await service.accept(user)
        assert await current_capabilities(pool, user) is None
        assert not await is_admin_telegram(pool, 202)
        assert not await pool.fetchval("SELECT EXISTS(SELECT 1 FROM http_admin_role_events WHERE subject_id=$1 AND role='ADMIN')", user)
        assert launch_labels(await app.main_menu(202)) == [['Приложение']]
        await app.handle(event(92002, '/aggregators', chat=202))
        assert 'Тарифы моделей' not in inline_routes(bot.sent[-1][1])
        assert '📣 Рассылки' not in inline_routes(bot.sent[-1][1])
        await app.handle(event(92003, '/price_report', chat=202))
        assert bot.sent[-1][0] == 'Войдите через /admin.'
        await app.handle(event(92004, callback='tariffs', chat=202))
        assert bot.answers[-1][1]['text'] == 'Войдите через /admin.'
        assert not app.has_admin_session(202)
        assert await preserved_data(pool, data_owner) == before
        assert await service.history(data_owner) == history
        assert (await service.image_work(data_owner, image))['image'] == MOCK_IMAGE
        assert await pool.fetchval('SELECT status FROM jobs WHERE id=$1', job) == 'queued'
    finally:
        await app.topups.client.close()


@pytest.mark.parametrize('transport', ['uuid', 'telegram_id'])
async def test_http_revoke_invalidates_existing_telegram_controls_and_admin_session(
        uninitialized_env, tmp_path, transport):
    pool, cfg, service, owner, member, data_owner, image, job = await setup_access(
        uninitialized_env, tmp_path, active_admin=True)
    before = await preserved_data(pool, data_owner)
    history = await service.history(data_owner)
    bot = TelegramTransport()
    app = TelegramApp(pool, cfg, bot)
    restarted = None
    try:
        await app.handle(event(92101, '/aggregators', chat=201))
        routes = inline_routes(bot.sent[-1][1])
        old_callback = routes['Тарифы моделей']
        old_message = (await app.navigation.read(201)).active_id
        assert launch_labels(await app.main_menu(201)) == [['Приложение', 'Админ панель']]
        async with TestClient(TestServer(create_app(pool, cfg, view=app))) as client:
            owner_session = await admin_login(client, cfg, 100)
            member_session = await admin_login(client, cfg, 201)
            assert (await client.get('/api/v1/admin/admins', headers=member_session)).status == 200
            path = (f'/api/v1/admin/admins/{member}/revoke' if transport == 'uuid' else
                    '/api/v1/admin/admins/by-telegram-id/201/revoke')
            response = await client.post(path, headers=owner_session | {
                'Idempotency-Key': str(uuid4()), 'X-Request-ID': str(uuid4())},
                json={'expected_revision': '0', 'reason': 'synthetic cross-client current authority revoke'})
            assert response.status == 200, await response.text()
            assert (await response.json())['data']['active'] is False
            # An earlier, correctly scoped HTTP session cannot retain ADMIN.
            assert (await client.get('/api/v1/admin/admins', headers=member_session)).status == 403
            count = len(bot.sent)
            await app.handle(event(92102, callback=old_callback, chat=201, source_message_id=old_message))
            assert len(bot.sent) == count
            assert bot.answers[-1][1]['text'] == 'Войдите через /admin.'
            assert launch_labels(await app.main_menu(201)) == [['Приложение']]
            await app.refresh_balance_keyboard(201)
            assert (await app.navigation.read(201)).keyboard_labels == ()
            await app.handle(event(92103, '/price_report', chat=201))
            assert bot.sent[-1][0] == 'Войдите через /admin.'
            assert not app.has_admin_session(201)
            # A process restart and a repeat of the original approved rosters
            # validate the receipt/digest; they cannot restore revoked rights.
            async with pool.acquire() as conn:
                await bootstrap_authority(conn, 100, [201], approval='synthetic correction Telegram authority')
                await import_pilots(conn, actor=owner, telegram_ids=[201, 202],
                                    approval='synthetic correction Telegram admission')
            restarted = TelegramApp(pool, cfg, bot)
            assert launch_labels(await restarted.main_menu(201)) == [['Приложение']]
            await restarted.handle(event(92104, callback=old_callback, chat=201, source_message_id=old_message))
            assert bot.answers[-1][1]['text'] == 'Войдите через /admin.'
            assert (await client.get('/api/v1/admin/admins', headers=member_session)).status == 403
            assert await is_admitted(pool, cfg, 201)
            assert await current_capabilities(pool, member) is None
            assert not await pool.fetchval('SELECT active FROM r1_admin_members WHERE telegram_id=201')
            assert await preserved_data(pool, data_owner) == before
            assert await service.history(data_owner) == history
            assert (await service.image_work(data_owner, image))['image'] == MOCK_IMAGE
            assert await pool.fetchval('SELECT status FROM jobs WHERE id=$1', job) == 'queued'
    finally:
        await app.topups.client.close()
        if restarted is not None:
            await restarted.topups.client.close()


async def test_telegram_authority_lookup_outage_denies_cached_controls(uninitialized_env, tmp_path, monkeypatch):
    pool, cfg, _, _, _, data_owner, _, _ = await setup_access(uninitialized_env, tmp_path, active_admin=True)
    before = await preserved_data(pool, data_owner)
    bot = TelegramTransport()
    app = TelegramApp(pool, cfg, bot)
    try:
        await app.handle(event(92201, '/aggregators', chat=201))
        old_callback = inline_routes(bot.sent[-1][1])['Тарифы моделей']
        old_message = (await app.navigation.read(201)).active_id
        async def unavailable(*args, **kwargs):
            raise OSError('synthetic authority lookup outage')
        from elevenbot import admin_authority
        monkeypatch.setattr(admin_authority, 'is_admin_telegram', unavailable)
        assert launch_labels(await app.main_menu(201)) == [['Приложение']]
        count = len(bot.sent)
        await app.handle(event(92202, callback=old_callback, chat=201, source_message_id=old_message))
        assert len(bot.sent) == count
        assert bot.answers[-1][1]['text'] == 'Доступ к закрытому пилоту ограничен.'
        assert not app.has_admin_session(201)
        assert await preserved_data(pool, data_owner) == before
    finally:
        await app.topups.client.close()


async def test_inline_home_refreshes_real_role_and_restart_preserves_legacy_card(uninitialized_env, tmp_path, monkeypatch):
    pool, cfg, _, owner, member, data_owner, _, _ = await setup_access(
        uninitialized_env, tmp_path, active_admin=True)
    before = await preserved_data(pool, data_owner)
    bot = TelegramTransport()
    app = TelegramApp(pool, cfg, bot)
    restarted = None
    try:
        await app.handle(event(93001, '/aggregators', chat=201))
        legacy = (await app.navigation.read(201)).active_id
        await app.handle(event(93002, '/menu', chat=201))
        assert launch_labels(bot.sent[-1][1]) == [['Приложение', 'Админ панель']]
        async with pool.acquire() as conn:
            await mutate_admin(conn, actor=owner, telegram_id=201, enabled=False,
                expected_revision=0, operation_id=uuid4(), reason='synthetic inline revoke')
        await app.handle(event(93003, '/unknown', chat=201))
        assert launch_labels(bot.markup_edits[-1][2]) == [['Приложение']]
        assert legacy in (await app.navigation.read(201)).panel_ids.values()
        assert legacy not in bot.deleted
        restarted = TelegramApp(pool, cfg, bot)
        await restarted.handle(event(93004, '/unknown', chat=201))
        assert bot.markup_edits[-1][2] is None  # restart retires unknown controls in place
        await restarted.handle(event(93007, '/menu', chat=201))
        async with pool.acquire() as conn:
            await mutate_admin(conn, actor=owner, telegram_id=201, enabled=True,
                expected_revision=1, operation_id=uuid4(), reason='synthetic inline regrant')
        await restarted.handle(event(93005, '/unknown', chat=201))
        assert launch_labels(bot.markup_edits[-1][2]) == [['Приложение', 'Админ панель']]
        from elevenbot import admin_authority
        async def offline(*args):
            raise OSError('synthetic role lookup unavailable')
        monkeypatch.setattr(admin_authority, 'is_admin_telegram', offline)
        await restarted.handle(event(93006, '/unknown', chat=201))
        assert launch_labels(bot.markup_edits[-1][2]) == [['Приложение']]
        assert not app.has_admin_session(201)
        assert not restarted.has_admin_session(201)
        assert not any(hasattr(markup, 'keyboard') for _, markup in bot.sent)
        assert await preserved_data(pool, data_owner) == before
    finally:
        await app.topups.client.close()
        if restarted:
            await restarted.topups.client.close()
