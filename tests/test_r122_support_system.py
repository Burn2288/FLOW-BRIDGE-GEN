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


# ---------------------------------------------------------------------------
# Section 7: DW02-B01, DW02-B02, DW02-B03 Correction-R1 Verification
# ---------------------------------------------------------------------------

def test_r122_dw02_b03_create_operator_reply_has_no_delivery_cb():
    import inspect

    sig = inspect.signature(core.create_operator_reply)
    assert 'delivery_cb' not in sig.parameters
    rec_sig = inspect.signature(core.record_and_deliver_operator_reply)
    assert 'delivery_cb' in rec_sig.parameters


@requires_pg
async def test_r122_dw02_b01_unified_owned_uploads_and_immutable_support_attachments(env):
    pool, cfg, _, _, u101, _ = await _setup_users(env)
    app = _make_r122_app(pool, cfg, view=SimpleNamespace(bot=_SupportBot()))

    # Verify support_attachments has NO duplicate media columns (only DM38 association columns).
    cols = {
        r['column_name']
        for r in await pool.fetch(
            "SELECT column_name FROM information_schema.columns WHERE table_name='support_attachments'"
        )
    }
    assert {'upload_id', 'ticket_id', 'owner_message_id', 'operator_reply_id', 'ordinal', 'attached_at'} <= cols
    assert not ({'payload', 'mime', 'mime_type', 'size', 'byte_size', 'sha256'} & cols)

    # Seed a cross-purpose generation upload in owned_uploads for u101.
    gen_id = uuid4()
    png_raw = _make_image('PNG', (16, 16))
    await pool.execute(
        """INSERT INTO owned_uploads(
               id, owner_id, purpose, storage_key, mime, size, sha256, width, height, filename, payload, state)
           VALUES($1, $2, 'generation', $3, 'image/png', $4, $5, 16, 16, 'gen.png', $6, 'staged')""",
        gen_id, u101, f'generation/{u101}/{gen_id}.png', len(png_raw), 'a' * 64, png_raw,
    )

    async with TestClient(TestServer(app)) as client:
        # Cross-purpose generation upload MUST be rejected with 404 on support create and attachment download.
        r_cross = await client.post(
            '/api/v1/support',
            headers=USER,
            json={'request_id': str(uuid4()), 'text': 'cross purpose', 'attachment_ids': [str(gen_id)]},
        )
        assert r_cross.status == 404
        assert (await client.get(f'/api/v1/support/attachments/{gen_id}', headers=USER)).status == 404

        # Upload & attach a valid support image -> stored in owned_uploads and referenced by support_attachments.
        ru = await client.post(
            '/api/v1/uploads',
            headers=USER,
            data=_multipart_form(_make_image('JPEG', (20, 20), exif=True), filename='s.jpg', content_type='image/jpeg'),
        )
        assert ru.status == 201
        att_id = UUID(_unwrap(await ru.json())['id'])

        rc = await client.post(
            '/api/v1/support',
            headers=USER,
            json={'request_id': str(uuid4()), 'text': 'with upload', 'attachment_ids': [str(att_id)]},
        )
        assert rc.status == 201

    ou = await pool.fetchrow('SELECT purpose, state, storage_key FROM owned_uploads WHERE id=$1', att_id)
    assert ou['purpose'] == 'support' and ou['state'] == 'attached' and ou['storage_key'].startswith(f'support/{u101}/')
    sa = await pool.fetchrow('SELECT upload_id, ticket_id, owner_message_id, ordinal FROM support_attachments WHERE upload_id=$1', att_id)
    assert sa is not None and sa['upload_id'] == att_id and sa['ordinal'] == 0

    # DELETE on attached owned_uploads or support_attachments MUST be rejected; UPDATE on support_attachments MUST be rejected.
    with pytest.raises((asyncpg.RaiseError, asyncpg.ForeignKeyViolationError)):
        await pool.execute('DELETE FROM owned_uploads WHERE id=$1', att_id)
    with pytest.raises(asyncpg.RaiseError, match='immutable ledger'):
        await pool.execute('DELETE FROM support_attachments WHERE upload_id=$1', att_id)
    with pytest.raises(asyncpg.RaiseError, match='immutable ledger'):
        await pool.execute('UPDATE support_attachments SET ordinal=1 WHERE upload_id=$1', att_id)


@requires_pg
async def test_r122_dw02_b02_strictly_immutable_support_tickets_and_event_status_authority(env):
    pool, cfg, _, global_owner, u101, _ = await _setup_users(env)

    # Create a ticket and verify support_tickets itself rejects UPDATE (immutable_row untouched).
    async with pool.acquire() as conn, conn.transaction():
        created = await core.create_support_ticket(conn, u101, request_id=uuid4(), text='Immutable base row')
        tid = UUID(created['id'])

    with pytest.raises(asyncpg.RaiseError, match='immutable ledger'):
        await pool.execute("UPDATE support_tickets SET status='open' WHERE id=$1", tid)
    with pytest.raises(asyncpg.RaiseError, match='immutable ledger'):
        await pool.execute('DELETE FROM support_tickets WHERE id=$1', tid)

    # Close via append-only support_ticket_status_events (revision 0 -> 1).
    async with pool.acquire() as conn, conn.transaction():
        closed = await core.set_ticket_status(
            conn, global_owner, tid, target_status='closed', expected_revision=0, reason='Close via events',
        )
        assert closed['status'] == 'closed' and closed['revision'] == '1'

    # Base support_tickets row still has status='open' while canonical projection is 'closed'.
    assert await pool.fetchval('SELECT status FROM support_tickets WHERE id=$1', tid) == 'open'
    async with pool.acquire() as conn:
        u_det = await core.get_user_ticket(conn, u101, tid)
        o_det = await core.get_operator_ticket(conn, global_owner, tid)
        closed_inbox = await core.list_operator_inbox(conn, global_owner, status_filter='closed')
        open_inbox = await core.list_operator_inbox(conn, global_owner, status_filter='open')
        assert u_det['status'] == 'closed' and u_det['revision'] == '1'
        assert o_det['status'] == 'closed' and o_det['revision'] == '1'
        assert any(t['id'] == str(tid) for t in closed_inbox['items'])
        assert not any(t['id'] == str(tid) for t in open_inbox['items'])

    # Trigger enforces TICKET_CLOSED for both support_messages and support_operator_replies from events.
    with pytest.raises((asyncpg.CheckViolationError, asyncpg.RaiseError), match='TICKET_CLOSED'):
        await pool.execute('INSERT INTO support_messages(ticket_id, request_id, body) VALUES($1,$2,$3)', tid, uuid4(), 'raw closed')
    with pytest.raises((asyncpg.CheckViolationError, asyncpg.RaiseError), match='TICKET_CLOSED'):
        await pool.execute(
            'INSERT INTO support_operator_replies(ticket_id, actor_id, request_id, body) VALUES($1,$2,$3,$4)',
            tid, global_owner, uuid4(), 'raw closed op',
        )

    # Sequence guard rejects out-of-order status event revision.
    with pytest.raises((asyncpg.CheckViolationError, asyncpg.RaiseError), match='STALE_REVISION'):
        await pool.execute(
            """INSERT INTO support_ticket_status_events(id, ticket_id, revision, status, actor_id, reason)
               VALUES($1, $2, 5, 'open', $3, 'skip rev')""",
            uuid4(), tid, global_owner,
        )

    # Reopen (revision 1 -> 2) restores writes without ever updating support_tickets.
    async with pool.acquire() as conn, conn.transaction():
        reopened = await core.set_ticket_status(
            conn, global_owner, tid, target_status='open', expected_revision=1, reason='Reopen via events',
        )
        assert reopened['status'] == 'open' and reopened['revision'] == '2'
        msg = await core.append_support_message(conn, u101, tid, request_id=uuid4(), text='After reopen')
        assert msg['author'] == 'owner'

    # If elevenbot_app exists, verify it does NOT hold UPDATE privilege on support_tickets.
    if await pool.fetchval("SELECT to_regrole('elevenbot_app') IS NOT NULL"):
        has_upd = await pool.fetchval(
            "SELECT has_table_privilege('elevenbot_app', 'support_tickets', 'UPDATE')"
        )
        assert has_upd is False


@requires_pg
async def test_r122_dw02_b03_durable_operator_reply_post_commit_delivery_and_replay(env):
    pool, cfg, _, global_owner, u101, _ = await _setup_users(env)

    delivered_http = []
    fail_http_notify = {'flag': False}

    class _TrackingBot(_SupportBot):
        async def send_message(self, chat, text, reply_markup=None):
            if 'Ответ оператора' in str(text):
                if fail_http_notify['flag']:
                    raise RuntimeError('Simulated post-commit delivery failure')
                delivered_http.append((chat, text))
            return await super().send_message(chat, text, reply_markup)

    bot = _TrackingBot()
    tg = TelegramApp(pool, cfg, bot)
    tg_ui = TelegramSupportUI(tg, tg_buttons)
    app = _make_r122_app(pool, cfg, view=tg)

    async with pool.acquire() as conn, conn.transaction():
        t = await core.create_support_ticket(conn, u101, request_id=uuid4(), text='Delivery ordering ticket')
        tid = UUID(t['id'])

    # (a) Commit -> exactly 1 notification + visible in TG & Mini App; (d) Replay -> 1 DB row & 1 delivery total.
    async with TestClient(TestServer(app)) as client:
        rep_req = str(uuid4())
        r1 = await client.post('/api/v1/admin/support/reply', headers=ADMIN, json={'ticket_id': str(tid), 'request_id': rep_req, 'text': 'First reply'})
        assert r1.status == 201
        assert len(delivered_http) == 1

        # Replay same request_id -> 1 DB row & ZERO duplicate notifications!
        r1_replay = await client.post('/api/v1/admin/support/reply', headers=ADMIN, json={'ticket_id': str(tid), 'request_id': rep_req, 'text': 'First reply'})
        assert r1_replay.status == 201
        assert _unwrap(await r1_replay.json())['replay'] is True
        assert len(delivered_http) == 1
        assert await pool.fetchval('SELECT count(*) FROM support_operator_replies WHERE ticket_id=$1', tid) == 1

        # Visible in Mini App and Telegram
        assert 'First reply' in json.dumps(_unwrap(await (await client.get(f'/api/v1/support/{tid}', headers=USER)).json()))
        await tg_ui.callback(u101, 101, 'supthread', f'{tid}:0')
        assert 'First reply' in bot.sent[-1][0]

        # (b) Delivery failure -> HTTP 201 + durable reply saved & visible in both clients.
        fail_http_notify['flag'] = True
        r2 = await client.post('/api/v1/admin/support/reply', headers=ADMIN, json={'ticket_id': str(tid), 'request_id': str(uuid4()), 'text': 'Durable despite failure'})
        assert r2.status == 201
        assert _unwrap(await r2.json())['delivery_ok'] is False
        assert await pool.fetchval('SELECT count(*) FROM support_operator_replies WHERE ticket_id=$1', tid) == 2
        assert 'Durable despite failure' in json.dumps(_unwrap(await (await client.get(f'/api/v1/support/{tid}', headers=USER)).json()))
        await tg_ui.callback(u101, 101, 'supthread', f'{tid}:0')
        assert 'Durable despite failure' in bot.sent[-1][0]

    # (c) record_and_deliver_operator_reply: rollback/commit failure -> 0 DB rows & 0 delivery calls!
    cb_calls = []

    async def cb(reply):
        cb_calls.append(reply['id'])

    class _FailingCommitPool:
        def __init__(self, real_pool):
            self._pool = real_pool

        def acquire(self):
            real_acq = self._pool.acquire()

            class _Ctx:
                async def __aenter__(self_inner):
                    conn = await real_acq.__aenter__()

                    class _FailTxConn:
                        def __getattr__(self_c, name):
                            return getattr(conn, name)

                        def transaction(self_c):
                            real_tx = conn.transaction()

                            class _FailTx:
                                async def __aenter__(self_t):
                                    return await real_tx.__aenter__()

                                async def __aexit__(self_t, exc_type, exc, tb):
                                    await real_tx.__aexit__(RuntimeError, RuntimeError('forced commit failure'), None)
                                    if exc_type is None:
                                        raise RuntimeError('forced commit failure')
                                    return False

                            return _FailTx()

                    return _FailTxConn()

                async def __aexit__(self_inner, exc_type, exc, tb):
                    return await real_acq.__aexit__(exc_type, exc, tb)

            return _Ctx()

    before_cnt = await pool.fetchval('SELECT count(*) FROM support_operator_replies WHERE ticket_id=$1', tid)
    with pytest.raises(RuntimeError, match='forced commit failure'):
        await core.record_and_deliver_operator_reply(
            _FailingCommitPool(pool),
            global_owner,
            tid,
            request_id=uuid4(),
            text='Must roll back and never deliver',
            delivery_cb=cb,
        )
    assert await pool.fetchval('SELECT count(*) FROM support_operator_replies WHERE ticket_id=$1', tid) == before_cnt
    assert cb_calls == []

    # record_and_deliver_operator_reply success + replay -> 1 DB row & 1 callback call.
    direct_req = uuid4()
    out1 = await core.record_and_deliver_operator_reply(
        pool, global_owner, tid, request_id=direct_req, text='Direct durable reply', delivery_cb=cb,
    )
    out2 = await core.record_and_deliver_operator_reply(
        pool, global_owner, tid, request_id=direct_req, text='Direct durable reply', delivery_cb=cb,
    )
    assert out1['replay'] is False and out1['delivery_ok'] is True
    assert out2['replay'] is True and out2['delivery_ok'] is None
    assert len(cb_calls) == 1
    assert await pool.fetchval('SELECT count(*) FROM support_operator_replies WHERE ticket_id=$1', tid) == before_cnt + 1
