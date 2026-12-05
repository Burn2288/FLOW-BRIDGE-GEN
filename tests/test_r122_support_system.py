"""R1-22 comprehensive test suite: cooldown policy, scoped report-only bans, EXIF-stripped image attachments,
operator inbox/replies/CAS close-reopen, concurrency, replay/idempotency, IDOR, and financial isolation.
"""
import asyncio
from dataclasses import replace
import io
import json
import os
from types import SimpleNamespace
from uuid import UUID, uuid4

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import asyncpg
from PIL import Image
import pytest

from elevenbot import r122_support as core
from elevenbot.core import ConsentRequired, Rejected, Service
from elevenbot.r122_telegram_support import CLOSED_TICKET_TEXT, TelegramSupportUI
from elevenbot.telegram import TelegramApp, buttons as tg_buttons
from test_r111_integration import ADMIN, USER, sessions
from test_ui import Bot


_HAS_DISPOSABLE_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL not configured')


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


def _make_image(fmt='JPEG', size=(32, 24), *, exif=False, animated=False):
    buf = io.BytesIO()
    if animated and fmt in ('PNG', 'WEBP'):
        frames = [Image.new('RGB', size, (10, 20, 30)), Image.new('RGB', size, (40, 50, 60))]
        frames[0].save(buf, format=fmt, save_all=True, append_images=frames[1:], duration=100, loop=0)
        return buf.getvalue()
    img = Image.new('RGB', size, (120, 180, 220))
    if fmt == 'JPEG' and exif:
        ex = img.getexif()
        ex[0x010E] = 'SECRET_EXIF_GPS_MARKER'
        ex[0x0131] = 'TestCameraExif'
        img.save(buf, format='JPEG', exif=ex.tobytes())
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


class _SupportBot(Bot):
    def __init__(self):
        super().__init__()
        self.files = {}

    def register_file(self, file_id, raw_bytes):
        self.files[file_id] = raw_bytes
        return file_id

    async def get_file(self, file_id):
        raw = self.files[file_id]
        return SimpleNamespace(file_id=file_id, file_path=f'files/{file_id}', file_size=len(raw))

    async def download_file(self, file_path, destination=None):
        file_id = file_path.split('/', 1)[1]
        data = self.files[file_id]
        if destination is not None:
            destination.write(data)
        return data


def _make_r122_app(pool, cfg, *, view=None):
    """Build aiohttp app with R1-22 mounted before web.py wiring is integrated."""
    from miniapp.backend.r122_support import register_r122_support
    from miniapp.backend.session_security import bearer, scoped_hash
    from miniapp.backend.web import create_app

    app = create_app(pool, cfg, view=view)
    if any(r.canonical == '/api/v1/uploads' for r in app.router.resources()):
        return app

    service = Service(pool, cfg)
    r122_sub = web.Application(client_max_size=12 * 1024)

    async def account(request, connection=None):
        token = bearer(request)
        if connection is None:
            async with pool.acquire() as conn:
                return await account(request, conn)
        conn = connection
        user = await conn.fetchval(
            'SELECT user_id FROM miniapp_sessions WHERE token_hash=$1 AND expires_at>now() AND NOT revoked FOR SHARE',
            scoped_hash(token, request['session_scope']),
        )
        if user is None:
            raise web.HTTPUnauthorized()
        external = await conn.fetchval(
            "SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",
            user,
        )
        from elevenbot.admin_authority import current_capabilities
        from elevenbot.admission import is_admitted

        if not await is_admitted(conn, cfg, external):
            raise web.HTTPForbidden()
        if request['session_scope'] == 'admin' and await current_capabilities(conn, user) is None:
            raise web.HTTPForbidden(text='SCOPE_DENIED')
        try:
            await service.authorize(conn, user, terms=True)
        except ConsentRequired:
            raise web.HTTPPreconditionRequired(text='CONSENT_REQUIRED') from None
        except Rejected:
            raise web.HTTPForbidden() from None
        return user

    register_r122_support(r122_sub, pool, cfg, account, view=view)

    @web.middleware
    async def r122_dispatch(request, handler):
        if request.path == '/api/v1/uploads' or request.path.startswith((
            '/api/v1/support',
            '/api/v1/admin/support',
            '/api/v1/admin/report-policy',
            '/api/v1/admin/report-bans',
        )):
            match = await r122_sub.router.resolve(request)
            if match.http_exception is not None:
                raise match.http_exception
            request._match_info = match
            return await match.handler(request)
        return await handler(request)

    app.middlewares.append(r122_dispatch)
    return app


def _multipart_form(raw_bytes, *, purpose='support', filename='proof.jpg', content_type='image/jpeg'):
    form = aiohttp.FormData()
    form.add_field('purpose', purpose)
    form.add_field('file', raw_bytes, filename=filename, content_type=content_type)
    return form


async def _setup_users(env):
    from elevenbot.admission_store import mutate_pilot, read_policy, set_policy

    pool, cfg, service, global_owner = env
    cfg = replace(cfg, token='fixture', access_mode='private', admin_ids=(100,), pilot_user_ids=(101, 102))
    u101 = await service.identity(101)
    u102 = await service.identity(102)
    await service.accept(u101)
    await service.accept(u102)
    async with pool.acquire() as conn:
        rev = (await read_policy(conn))['revision']
        await set_policy(
            conn, actor=global_owner, mode='private', expected_revision=rev,
            operation_id=uuid4(), reason='r122 private pilot',
        )
        rev = (await read_policy(conn))['revision']
        await mutate_pilot(
            conn, actor=global_owner, telegram_id=101, enabled=True, expected_revision=rev,
            operation_id=uuid4(), reason='admit 101',
        )
        rev = (await read_policy(conn))['revision']
        await mutate_pilot(
            conn, actor=global_owner, telegram_id=102, enabled=True, expected_revision=rev,
            operation_id=uuid4(), reason='admit 102',
        )
    await sessions(pool, global_owner, u101)
    return pool, cfg, service, global_owner, u101, u102


# ---------------------------------------------------------------------------
# Section 1: Pure Unit Tests (no PostgreSQL required)
# ---------------------------------------------------------------------------

def test_r122_image_validation_exif_stripping_and_spoof_rejection():
    jpg_exif = _make_image('JPEG', (40, 30), exif=True)
    assert b'SECRET_EXIF_GPS_MARKER' in jpg_exif
    derived, mime, w, h, sha = core._validate_and_strip_image(jpg_exif, 'image/jpeg')
    assert mime == 'image/jpeg'
    assert (w, h) == (40, 30)
    assert len(sha) == 64
    assert b'SECRET_EXIF_GPS_MARKER' not in derived
    assert b'TestCameraExif' not in derived
    with Image.open(io.BytesIO(derived)) as cleaned:
        assert len(cleaned.getexif()) == 0

    for fmt, expected_mime in (('PNG', 'image/png'), ('WEBP', 'image/webp')):
        raw = _make_image(fmt, (16, 16))
        d, m, _, _, _ = core._validate_and_strip_image(raw, expected_mime)
        assert m == expected_mime and len(d) > 0

    with pytest.raises(core.SupportError) as exc_empty:
        core._validate_and_strip_image(b'', 'image/jpeg')
    assert exc_empty.value.status == 422

    with pytest.raises(core.SupportError) as exc_big:
        core._validate_and_strip_image(b'\xff\xd8\xff' + b'0' * core.MAX_ATTACHMENT_BYTES, 'image/jpeg')
    assert exc_big.value.status == 413

    for spoof in (
        b'GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;',
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b'%PDF-1.4\n1 0 obj\n<<>>\nendobj',
        b'\x00\x00\x00\x18ftypheic\x00\x00\x00\x00heic',
        _make_image('PNG', (12, 12), animated=True),
        _make_image('WEBP', (12, 12), animated=True),
    ):
        with pytest.raises(core.SupportError) as exc_mime:
            core._validate_and_strip_image(spoof, 'image/jpeg')
        assert exc_mime.value.status == 415

    # > 20,000,000 pixels (5001 * 4001 = 20,009,001 px)
    bomb = _make_image('PNG', (5001, 4001))
    with pytest.raises(core.SupportError) as exc_px:
        core._validate_and_strip_image(bomb, 'image/png')
    assert exc_px.value.status == 422


def test_r122_text_and_attachment_bounds():
    assert core._validate_text('a' * 2000) == 'a' * 2000
    assert core._validate_text('   ', allow_empty=True) == ''
    with pytest.raises(core.SupportError):
        core._validate_text('   ', allow_empty=False)
    with pytest.raises(core.SupportError):
        core._validate_text('a' * 2001)
    with pytest.raises(core.SupportError):
        core._validate_text('Я' * 4001)  # > 8000 UTF-8 bytes
    with pytest.raises(core.SupportError):
        core._validate_text('bad\x00text')

    u1, u2, u3, u4 = uuid4(), uuid4(), uuid4(), uuid4()
    assert len(core._parse_attachment_ids([str(u1), str(u2), str(u3)])) == 3
    with pytest.raises(core.SupportError):
        core._parse_attachment_ids([str(u1), str(u2), str(u3), str(u4)])
    with pytest.raises(core.SupportError):
        core._parse_attachment_ids([str(u1), str(u1)])


# ---------------------------------------------------------------------------
# Section 2: R1-22.01 Cooldown & Cross-Transport Race (Disposable PG)
# ---------------------------------------------------------------------------

@requires_pg
async def test_r122_01_cooldown_policy_concurrency_replay_and_validation_isolation(env):
    pool, cfg, _, global_owner, u101, _ = await _setup_users(env)
    bot = _SupportBot()
    tg = TelegramApp(pool, cfg, bot)
    tg_ui = TelegramSupportUI(tg, tg_buttons)
    app = _make_r122_app(pool, cfg, view=tg)

    async with TestClient(TestServer(app)) as client:
        # Default policy: 5 minutes = 300s
        r_pol = await client.get('/api/v1/admin/report-policy', headers=ADMIN)
        assert r_pol.status == 200
        pol = _unwrap(await r_pol.json())
        assert pol['cooldown_minutes'] == 5 and pol['cooldown_seconds'] == 300 and pol['revision'] == '0'

        # Non-admin denied; invalid / fractional / out-of-range minutes rejected
        assert (await client.get('/api/v1/admin/report-policy', headers=USER)).status == 403
        assert (await client.put('/api/v1/admin/report-policy', headers=USER, json={'cooldown_minutes': 1, 'expected_revision': '0'})).status == 403
        for bad in (-1, 1441, 1.5, True, '5'):
            r_bad = await client.put('/api/v1/admin/report-policy', headers=ADMIN, json={'cooldown_minutes': bad, 'expected_revision': '0'})
            assert r_bad.status == 422

        # Failed validation does NOT consume cooldown
        assert (await client.post('/api/v1/support', headers=USER, json={'text': '   '})).status == 422
        async with pool.acquire() as conn:
            st = await core.get_user_support_status(conn, u101)
            assert st['cooldown']['remaining_seconds'] == 0

        # Concurrent Telegram + Mini App create race -> 1 ticket created, 1 hit cooldown
        mini_req = uuid4()
        tg_req = uuid4()

        async def mini_create():
            return await client.post('/api/v1/support', headers=USER, json={'request_id': str(mini_req), 'text': 'From Mini App'})

        async def tg_create():
            async with pool.acquire() as conn, conn.transaction():
                return await core.create_support_ticket(conn, u101, request_id=tg_req, text='From Telegram')

        res_mini, res_tg = await asyncio.gather(mini_create(), tg_create(), return_exceptions=True)
        assert await pool.fetchval('SELECT count(*) FROM support_tickets WHERE owner_id=$1', u101) == 1

        if isinstance(res_tg, core.SupportError):
            assert res_tg.status == 429 and res_tg.retry_after_seconds > 0
            assert res_mini.status == 201
            winning_req, winning_text = mini_req, 'From Mini App'
        else:
            assert res_mini.status == 429
            assert int(res_mini.headers['Retry-After']) > 0
            assert (await res_mini.json())['error']['retry_after_seconds'] > 0
            winning_req, winning_text = tg_req, 'From Telegram'

        # Telegram UI shows remaining cooldown instead of opening draft
        await tg_ui.callback(u101, 101, 'supnew', '')
        assert 'Новое обращение можно создать через' in bot.sent[-1][0]

        # Idempotent replay before cooldown succeeds; mismatched payload conflicts 409
        r_replay = await client.post('/api/v1/support', headers=USER, json={'request_id': str(winning_req), 'text': winning_text})
        assert r_replay.status == 201
        assert _unwrap(await r_replay.json())['replay'] is True
        r_conflict = await client.post('/api/v1/support', headers=USER, json={'request_id': str(winning_req), 'text': 'Tampered text'})
        assert r_conflict.status == 409

        # Policy update with CAS (0 -> 1 -> 0 minutes)
        assert (await client.put('/api/v1/admin/report-policy', headers=ADMIN, json={'cooldown_minutes': 10, 'expected_revision': '99'})).status == 409
        r_upd1 = await client.put(
            '/api/v1/admin/report-policy',
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
            json={'cooldown_minutes': 0, 'expected_revision': '0', 'reason': 'Disable cooldown temporarily'},
        )
        assert r_upd1.status == 200
        upd1 = _unwrap(await r_upd1.json())
        assert upd1['cooldown_minutes'] == 0 and upd1['cooldown_seconds'] == 0 and upd1['revision'] == '1'

        # 0 disables only period check (second ticket now allowed, idempotency still works)
        r_second = await client.post('/api/v1/support', headers=USER, json={'request_id': str(uuid4()), 'text': 'Second ticket at 0m'})
        assert r_second.status == 201
        assert await pool.fetchval('SELECT count(*) FROM support_tickets WHERE owner_id=$1', u101) == 2


# ---------------------------------------------------------------------------
# Section 3: R1-22.02 Scoped Report-Only Ban/Unban & Global Isolation
# ---------------------------------------------------------------------------

@requires_pg
async def test_r122_02_report_only_ban_unban_audit_and_non_blocking_isolation(env):
    from elevenbot.admin_authority import mutate_admin

    pool, cfg, service, global_owner, u101, u102 = await _setup_users(env)
    bot = _SupportBot()
    tg = TelegramApp(pool, cfg, bot)
    tg_ui = TelegramSupportUI(tg, tg_buttons)
    app = _make_r122_app(pool, cfg, view=tg)

    # Seed inbox username ambiguity for two users sharing same username
    async with pool.acquire() as conn:
        for uid_val in (101, 102):
            await conn.execute(
                'INSERT INTO inbox(update_id, payload) VALUES($1, $2::jsonb)',
                9000 + uid_val,
                json.dumps({'message': {'from': {'id': uid_val, 'username': 'sharedname'}}}),
            )
        with pytest.raises(core.SupportError) as exc_amb:
            await core.lookup_target_user(conn, global_owner, username='sharedname')
        assert exc_amb.value.code == 'TARGET_AMBIGUOUS' and exc_amb.value.status == 409

    async with TestClient(TestServer(app)) as client:
        # Create an open ticket before report-ban
        r_t = await client.post('/api/v1/support', headers=USER, json={'request_id': str(uuid4()), 'text': 'Open before ban'})
        assert r_t.status == 201
        open_tid = _unwrap(await r_t.json())['id']

        # Non-admin denied
        assert (await client.post(f'/api/v1/admin/report-bans/{u101}/ban', headers=USER, json={'reason': 'x'})).status == 403

        # Ban u101 for report_create only
        r_ban = await client.post(
            f'/api/v1/admin/report-bans/{u101}/ban',
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
            json={'expected_revision': '0', 'reason': 'Spam reports'},
        )
        assert r_ban.status == 200
        ban_dto = _unwrap(await r_ban.json())
        assert ban_dto['banned'] is True and ban_dto['scope'] == 'report_create' and ban_dto['revision'] == '1'

        # Stale revision 0 -> 409
        assert (await client.post(
            f'/api/v1/admin/report-bans/{u101}/unban',
            headers=ADMIN,
            json={'expected_revision': '0', 'reason': 'stale'},
        )).status == 409

        # users.blocked MUST remain False
        assert await pool.fetchval('SELECT blocked FROM users WHERE id=$1', u101) is False

        # New ticket creation blocked (HTTP 403 REPORT_BANNED + TG notice)
        r_new = await client.post('/api/v1/support', headers=USER, json={'request_id': str(uuid4()), 'text': 'Blocked create'})
        assert r_new.status == 403 and (await r_new.json())['error']['code'] == 'REPORT_BANNED'
        await tg_ui.callback(u101, 101, 'supnew', '')
        assert 'Создание обращений ограничено' in bot.sent[-1][0]

        # Open ticket append, history, wallet, works, catalogue, consent ALL remain allowed!
        r_append = await client.post(
            f'/api/v1/support/{open_tid}/messages',
            headers=USER,
            json={'request_id': str(uuid4()), 'text': 'Reply during report ban'},
        )
        assert r_append.status == 201
        assert (await client.get('/api/v1/support', headers=USER)).status == 200
        assert (await client.get(f'/api/v1/support/{open_tid}', headers=USER)).status == 200
        assert (await client.get('/api/v1/wallet', headers=USER)).status == 200
        assert (await client.get('/api/v1/works', headers=USER)).status == 200
        assert (await client.get('/api/v1/catalogue', headers=USER)).status == 200
        assert await service.has_current_consent(pool, u101) is True

        # Admin list & lookup shows active ban
        r_bans = await client.get(f'/api/v1/admin/report-bans?query=101', headers=ADMIN)
        assert r_bans.status == 200
        assert _unwrap(await r_bans.json())['items'][0]['user_id'] == str(u101)

        # Grant and revoke second admin: revoked admin gets 403
        async with pool.acquire() as conn:
            admin_rev = await conn.fetchval('SELECT revision FROM r1_authority_state WHERE id=1')
            await mutate_admin(
                conn, actor=global_owner, telegram_id=102, enabled=True, expected_revision=admin_rev,
                operation_id=uuid4(), reason='temp admin',
            )
            admin_rev = await conn.fetchval('SELECT revision FROM r1_authority_state WHERE id=1')
            await mutate_admin(
                conn, actor=global_owner, telegram_id=102, enabled=False, expected_revision=admin_rev,
                operation_id=uuid4(), reason='revoke temp admin',
            )
        revoked_admin_hdr = {'Host': 'admin.flowgen.jcmir.ru', 'Origin': 'https://admin.flowgen.jcmir.ru', 'Authorization': 'Bearer ' + 'a' * 43, 'X-Contract-Version': 'r1'}
        # Note: a*43 belongs to global_owner; create session specifically for u102 admin
        from miniapp.backend.session_security import scoped_hash
        tok102 = 'd' * 43
        await pool.execute(
            "INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval '10 minutes')",
            scoped_hash(tok102, 'admin'), uuid4().bytes, u102,
        )
        assert (await client.post(
            f'/api/v1/admin/report-bans/{u101}/unban',
            headers={**revoked_admin_hdr, 'Authorization': 'Bearer ' + tok102},
            json={'expected_revision': '1', 'reason': 'revoked'},
        )).status == 403

        # Unban restores ticket creation and preserves immutable audit log
        r_unban = await client.post(
            f'/api/v1/admin/report-bans/{u101}/unban',
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
            json={'expected_revision': '1', 'reason': 'Ban expired'},
        )
        assert r_unban.status == 200 and _unwrap(await r_unban.json())['banned'] is False
        assert await pool.fetchval('SELECT count(*) FROM support_report_ban_audit WHERE user_id=$1', u101) == 2
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute('DELETE FROM support_report_ban_audit WHERE user_id=$1', u101)

        # After setting cooldown to 0, user can create a new ticket again
        await client.put('/api/v1/admin/report-policy', headers=ADMIN, json={'cooldown_minutes': 0, 'expected_revision': '0'})
        assert (await client.post('/api/v1/support', headers=USER, json={'request_id': str(uuid4()), 'text': 'After unban'})).status == 201


# ---------------------------------------------------------------------------
# Section 4: R1-22.03 Owned Attachments, EXIF Strip, 413/415, IDOR 404
# ---------------------------------------------------------------------------

@requires_pg
async def test_r122_03_attachments_upload_download_limits_exif_and_idor(env):
    from miniapp.backend.session_security import scoped_hash

    pool, cfg, _, _, u101, u102 = await _setup_users(env)
    app = _make_r122_app(pool, cfg, view=SimpleNamespace(bot=_SupportBot()))
    tok102 = 'e' * 43
    await pool.execute(
        "INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval '10 minutes')",
        scoped_hash(tok102, 'user'), uuid4().bytes, u102,
    )
    user102_hdr = {**USER, 'Authorization': 'Bearer ' + tok102}

    async with TestClient(TestServer(app)) as client:
        # Invalid uploads do NOT consume cooldown
        r_svg = await client.post(
            '/api/v1/uploads',
            headers=USER,
            data=_multipart_form(b'<svg></svg>', filename='x.jpg', content_type='image/jpeg'),
        )
        assert r_svg.status == 415
        r_big = await client.post(
            '/api/v1/uploads',
            headers=USER,
            data=_multipart_form(b'\xff\xd8\xff' + b'1' * (5 * 1024 * 1024 + 10), filename='big.jpg'),
        )
        assert r_big.status == 413
        async with pool.acquire() as conn:
            assert (await core.get_user_support_status(conn, u101))['cooldown']['remaining_seconds'] == 0

        # Upload 3 valid images (JPEG with EXIF, PNG, WebP) + 1 extra
        jpg_raw = _make_image('JPEG', (30, 20), exif=True)
        att_ids = []
        for raw, fn, ct in (
            (jpg_raw, 'a.jpg', 'image/jpeg'),
            (_make_image('PNG', (20, 20)), 'b.png', 'image/png'),
            (_make_image('WEBP', (20, 20)), 'c.webp', 'image/webp'),
        ):
            ru = await client.post('/api/v1/uploads', headers=USER, data=_multipart_form(raw, filename=fn, content_type=ct))
            assert ru.status == 201
            att_ids.append(_unwrap(await ru.json())['id'])

        r_4th = await client.post('/api/v1/uploads', headers=USER, data=_multipart_form(_make_image('PNG'), filename='d.png', content_type='image/png'))
        assert r_4th.status == 201
        fourth_id = _unwrap(await r_4th.json())['id']

        # 4th image on create denied 422 without consuming cooldown
        assert (await client.post('/api/v1/support', headers=USER, json={'text': '4 images', 'attachment_ids': [*att_ids, fourth_id]})).status == 422
        async with pool.acquire() as conn:
            assert (await core.get_user_support_status(conn, u101))['cooldown']['remaining_seconds'] == 0

        # Foreign staged upload cannot be bound by u102
        assert (await client.post('/api/v1/support', headers=user102_hdr, json={'text': 'steal', 'attachment_ids': [att_ids[0]]})).status == 404

        # Image-only ticket (empty text) with 3 attachments succeeds
        r_img_only = await client.post('/api/v1/support', headers=USER, json={'request_id': str(uuid4()), 'text': '', 'attachment_ids': att_ids})
        assert r_img_only.status == 201
        ticket = _unwrap(await r_img_only.json())
        assert len(ticket['messages'][0]['attachments']) == 3

        # Owner & Admin can download attachment with EXIF stripped and nosniff headers; foreign user & missing UUID get identical 404
        r_dl = await client.get(f'/api/v1/support/attachments/{att_ids[0]}', headers=USER)
        assert r_dl.status == 200
        assert r_dl.headers['X-Content-Type-Options'] == 'nosniff'
        assert r_dl.headers['Content-Type'] == 'image/jpeg'
        dl_bytes = await r_dl.read()
        assert b'SECRET_EXIF_GPS_MARKER' not in dl_bytes

        assert (await client.get(f'/api/v1/support/attachments/{att_ids[0]}', headers=ADMIN)).status == 200
        r_foreign = await client.get(f'/api/v1/support/attachments/{att_ids[0]}', headers=user102_hdr)
        r_missing = await client.get(f'/api/v1/support/attachments/{uuid4()}', headers=user102_hdr)
        assert r_foreign.status == 404 and r_missing.status == 404
        assert (await r_foreign.json())['error']['code'] == (await r_missing.json())['error']['code'] == 'NOT_FOUND'


# ---------------------------------------------------------------------------
# Section 5: R1-22.04 Inbox, Replies, Delivery Resilience, Close/Reopen CAS
# ---------------------------------------------------------------------------

@requires_pg
async def test_r122_04_inbox_replies_delivery_failure_and_close_reopen_cas(env):
    pool, cfg, _, global_owner, u101, _ = await _setup_users(env)

    class _FailingNotifyBot(_SupportBot):
        async def send_message(self, chat, text, reply_markup=None):
            if 'Ответ оператора' in str(text):
                raise RuntimeError('Simulated Telegram delivery error')
            return await super().send_message(chat, text, reply_markup)

    bot = _FailingNotifyBot()
    tg = TelegramApp(pool, cfg, bot)
    tg_ui = TelegramSupportUI(tg, tg_buttons)
    app = _make_r122_app(pool, cfg, view=tg)

    async with TestClient(TestServer(app)) as client:
        # User creates ticket via Telegram UI
        photo_id = bot.register_file('ph-1', _make_image('JPEG', (20, 20), exif=True))
        await tg_ui.callback(u101, 101, 'supnew', '')
        ctx = await tg.svc.aggregate_context(u101)
        await tg_ui.handle_message(
            u101, 101,
            SimpleNamespace(text=None, caption='Нужна помощь по TG', photo=[SimpleNamespace(file_id=photo_id)], document=None),
            ctx,
        )
        await tg_ui.callback(u101, 101, 'supprev', '')
        await tg_ui.callback(u101, 101, 'supsend', '')

        # Admin sees ticket in inbox & detail
        r_inbox = await client.get('/api/v1/admin/support?status=open', headers=ADMIN)
        assert r_inbox.status == 200
        tid = _unwrap(await r_inbox.json())['items'][0]['id']
        r_det = await client.get(f'/api/v1/admin/support/{tid}', headers=ADMIN)
        assert r_det.status == 200
        det = _unwrap(await r_det.json())
        assert det['status'] == 'open' and len(det['messages'][0]['attachments']) == 1

        # Operator reply succeeds durably even when notification delivery fails
        r_rep = await client.post(
            '/api/v1/admin/support/reply',
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
            json={'ticket_id': tid, 'text': 'Ответ сохранён несмотря на сбой уведомления'},
        )
        assert r_rep.status == 201

        # Visible in both Mini App and Telegram
        r_user_det = await client.get(f'/api/v1/support/{tid}', headers=USER)
        assert 'Ответ сохранён несмотря на сбой уведомления' in json.dumps(_unwrap(await r_user_det.json()), ensure_ascii=False)
        await tg_ui.callback(u101, 101, 'supthread', f'{tid}:0')
        assert 'Ответ сохранён несмотря на сбой уведомления' in bot.sent[-1][0]

        # Open reply draft in Telegram BEFORE admin closes (stale composer)
        await tg_ui.callback(u101, 101, 'supreply', tid)

        # Admin closes ticket via CAS (revision 0 -> 1)
        r_close = await client.post(
            f'/api/v1/admin/support/{tid}/status',
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
            json={'status': 'closed', 'expected_revision': '0', 'reason': 'Issue resolved'},
        )
        assert r_close.status == 200
        assert _unwrap(await r_close.json())['status'] == 'closed'

        # Stale Telegram composer sends message -> shows exact CLOSED_TICKET_TEXT without writing
        ctx2 = await tg.svc.aggregate_context(u101)
        await tg_ui.handle_message(u101, 101, SimpleNamespace(text='Late reply', caption=None, photo=None, document=None), ctx2)
        await tg_ui.callback(u101, 101, 'supreplysend', '')
        assert CLOSED_TICKET_TEXT in bot.sent[-1][0]

        # Both owner append and operator reply return 409 TICKET_CLOSED
        r_u_closed = await client.post(f'/api/v1/support/{tid}/messages', headers=USER, json={'request_id': str(uuid4()), 'text': 'nope'})
        assert r_u_closed.status == 409 and (await r_u_closed.json())['error']['code'] == 'TICKET_CLOSED'
        r_a_closed = await client.post('/api/v1/admin/support/reply', headers=ADMIN, json={'ticket_id': tid, 'text': 'nope'})
        assert r_a_closed.status == 409 and (await r_a_closed.json())['error']['code'] == 'TICKET_CLOSED'

        # Reopen with CAS (revision 1 -> 2) restores replies
        assert (await client.post(
            f'/api/v1/admin/support/{tid}/status',
            headers=ADMIN,
            json={'status': 'open', 'expected_revision': '0', 'reason': 'stale'},
        )).status == 409
        r_reopen = await client.post(
            f'/api/v1/admin/support/{tid}/status',
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
            json={'status': 'open', 'expected_revision': '1', 'reason': 'Follow-up needed'},
        )
        assert r_reopen.status == 200 and _unwrap(await r_reopen.json())['status'] == 'open'
        assert (await client.post(f'/api/v1/support/{tid}/messages', headers=USER, json={'request_id': str(uuid4()), 'text': 'Back open'})).status == 201


# ---------------------------------------------------------------------------
# Section 6: R1-22.05 (AC22) Concurrency Race, DB Triggers, Financial Isolation
# ---------------------------------------------------------------------------

@requires_pg
async def test_r122_05_concurrency_close_race_idor_and_financial_isolation(env, confirmed_credit):
    pool, cfg, service, global_owner, u101, u102 = await _setup_users(env)
    await confirmed_credit(pool, cfg, u101, 500, charge='r122-05-u101')
    await confirmed_credit(pool, cfg, u102, 500, charge='r122-05-u102')

    async def snapshot_finances():
        return {
            'wallets': await pool.fetch('SELECT user_id, mode, available, reserved FROM wallets ORDER BY user_id, mode'),
            'ledger': await pool.fetch('SELECT id, user_id, kind, da, dr FROM ledger ORDER BY id'),
            'quotes': await pool.fetch('SELECT id, user_id, state FROM task_price_quotes ORDER BY id'),
            'jobs': await pool.fetch('SELECT id, user_id, status FROM jobs ORDER BY id'),
            'works': await pool.fetch('SELECT id, user_id FROM image_works ORDER BY id'),
            'consents': await pool.fetch('SELECT user_id, document_version_id, content_hash FROM legal_consents ORDER BY user_id, document_version_id'),
        }

    before = await snapshot_finances()

    async with pool.acquire() as conn, conn.transaction():
        t = await core.create_support_ticket(conn, u101, request_id=uuid4(), text='Race ticket')
        tid = UUID(t['id'])

    # Concurrent close vs owner append race (enforced linearly by FOR UPDATE / FOR SHARE + DB trigger)
    op_rep_req = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        r1 = await core.create_operator_reply(conn, global_owner, tid, request_id=op_rep_req, text='Op reply')
        r2 = await core.create_operator_reply(conn, global_owner, tid, request_id=op_rep_req, text='Op reply')
        assert r1['id'] == r2['id'] and r1['replay'] is False and r2['replay'] is True
        with pytest.raises(core.SupportError) as exc_rep_conf:
            await core.create_operator_reply(conn, global_owner, tid, request_id=op_rep_req, text='Tampered op reply')
        assert exc_rep_conf.value.code == 'IDEMPOTENCY_CONFLICT' and exc_rep_conf.value.status == 409

    async def do_close():
        async with pool.acquire() as conn, conn.transaction():
            return await core.set_ticket_status(
                conn, global_owner, tid, target_status='closed', expected_revision='0', reason='Concurrent close',
            )

    async def do_append():
        async with pool.acquire() as conn, conn.transaction():
            return await core.append_support_message(
                conn, u101, tid, request_id=uuid4(), text='Concurrent append',
            )

    res_close, res_append = await asyncio.gather(do_close(), do_append(), return_exceptions=True)
    assert not isinstance(res_close, Exception)
    if isinstance(res_append, core.SupportError):
        assert res_append.code == 'TICKET_CLOSED' and res_append.status == 409
    else:
        assert res_append['author'] == 'owner'

    # Direct DB trigger blocks inserting into closed ticket even bypassing Python helper
    with pytest.raises((asyncpg.CheckViolationError, asyncpg.RaiseError), match='TICKET_CLOSED'):
        await pool.execute(
            'INSERT INTO support_messages(ticket_id, request_id, body) VALUES($1, $2, $3)',
            tid, uuid4(), 'bypass attempt',
        )

    # IDOR check: u102 cannot read or append to u101's ticket
    async with pool.acquire() as conn:
        with pytest.raises(core.SupportError) as exc_r:
            await core.get_user_ticket(conn, u102, tid)
        assert exc_r.value.status == 404
        with pytest.raises(core.SupportError) as exc_a:
            await core.append_support_message(conn, u102, tid, request_id=uuid4(), text='idor')
        assert exc_a.value.status == 404

    # Ban u101, verify zero financial/consent/library mutation, unban, verify identical snapshots
    async with pool.acquire() as conn, conn.transaction():
        await core.ban_user_reports(conn, global_owner, u101, expected_revision='0', reason='Isolation check')
        await core.unban_user_reports(conn, global_owner, u101, expected_revision='1', reason='Restore')
    after = await snapshot_finances()
    assert before == after
