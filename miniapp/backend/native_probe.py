"""Expiring, non-authenticating observer for owner-approved native research.

No account/session creation, proof storage, bot messages or authority mutation.
Missing-proof reports are untrusted telemetry until matched with real client
observations. The normal session endpoint and replay policy are unchanged.
"""
import json
import os
import re
import secrets
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from aiohttp import web
from .session_security import ORIGINS, request_scope

CASES = frozenset(('reply-user', 'reply-admin', 'inline-user', 'inline-admin'))
CLIENT_VALUE = re.compile(r'[A-Za-z0-9._-]{0,32}\Z')


def register_native_probe(app, pool, cfg, verify_identity):
    enabled = os.environ.get('R1_NATIVE_PROBE_ENABLED') == 'true'
    try:
        until = int(os.environ.get('R1_NATIVE_PROBE_UNTIL', '0'))
    except ValueError:
        until = 0
    timestamps = deque(maxlen=20)
    root = Path(__file__).resolve().parents[1] / 'frontend'

    def active():
        return (enabled and time.time() < until and cfg.Global_admin
                and cfg.access_mode == 'private'
                and not cfg.generation_enabled and not cfg.payments_enabled)

    def guard(request):
        if not active():
            raise web.HTTPNotFound()
        return request_scope(request)

    async def page(request):
        guard(request)
        return web.Response(body=(root / 'native-probe.html').read_bytes(), content_type='text/html')

    async def script(request):
        guard(request)
        return web.Response(body=(root / 'native-probe.js').read_bytes(), content_type='text/javascript')

    async def observe(request):
        scope = guard(request)
        try:
            body = await request.json()
            if not isinstance(body, dict) or set(body) != {'case', 'init_data', 'platform', 'sdk_version'}:
                raise ValueError()
            case, raw = body['case'], body['init_data']
            if case not in CASES or case.rsplit('-', 1)[1] != scope:
                raise ValueError()
            if not isinstance(raw, str) or len(raw) > 8192:
                raise ValueError()
            if any(not isinstance(body[k], str) or not CLIENT_VALUE.fullmatch(body[k])
                   for k in ('platform', 'sdk_version')):
                raise ValueError()
        except (ValueError, TypeError):
            raise web.HTTPBadRequest(text='INVALID_PROBE_FIELDS') from None
        now = time.monotonic()
        if len(timestamps) == timestamps.maxlen and now - timestamps[0] < 60:
            raise web.HTTPTooManyRequests(text='PROBE_RATE_LIMIT')
        timestamps.append(now)
        report = {
            'event': 'native_launch_probe', 'probe_id': secrets.token_hex(12),
            'observed_at': datetime.now(timezone.utc).isoformat(),
            'case': case, 'scope': scope, 'origin': ORIGINS[scope],
            'platform_reported': body['platform'], 'sdk_version_reported': body['sdk_version'],
            'init_data_present': bool(raw), 'signature_valid': False,
            'approved_owner_verified': False, 'current_admin': False, 'protected_owner': False,
            'session_created': False, 'client_fields_are_untrusted': True,
            'native_observation_required': True,
        }
        status = 200
        if raw:
            try:
                external, _ = verify_identity(raw, cfg.token, now=time.time())
            except (ValueError, AttributeError):
                status = 401
            else:
                report['signature_valid'] = True
                if external != cfg.Global_admin:
                    status = 403
                else:
                    from elevenbot.admin_authority import current_capabilities
                    async with pool.acquire() as conn, conn.transaction():
                        actor = await conn.fetchval(
                            "SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1", external)
                        authority = await current_capabilities(conn, actor) if actor else None
                    report['approved_owner_verified'] = True
                    report['current_admin'] = authority is not None
                    report['protected_owner'] = bool(authority and authority['protected_owner'])
        report['result'] = ('SIGNED_OWNER_PROOF_VERIFIED' if report['approved_owner_verified']
                            else 'MISSING_SIGNED_INIT_DATA' if not raw else 'PROOF_REJECTED')
        # Never log the body, proof, digest, Telegram ID, username or credentials.
        print(json.dumps(report, ensure_ascii=True), flush=True)
        return web.json_response(report, status=status)

    # A default deployment retains the exact contracted route inventory.
    # An enabled observer still checks its expiry on every request.
    if active():
        app.router.add_get('/_native/launch', page)
        app.router.add_get('/_native/launch.js', script)
        app.router.add_post('/api/v1/native/launch-probe', observe)

    def record_owner_session(external, scope, authority):
        # Called only after the standard signed-proof/replay transaction commits.
        if active() and external == cfg.Global_admin:
            print(json.dumps({
                'event': 'native_owner_session_created',
                'observed_at': datetime.now(timezone.utc).isoformat(),
                'scope': scope, 'origin': ORIGINS[scope], 'session_created': True,
                'standard_signature_and_replay_checks': True,
                'current_admin': authority is not None,
                'protected_owner': bool(authority and authority['protected_owner']),
                'native_client_observation_required': True,
            }), flush=True)
    return record_owner_session
