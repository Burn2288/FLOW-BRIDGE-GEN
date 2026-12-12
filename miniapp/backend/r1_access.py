"""R1 admin/admission HTTP adapter over the shared PostgreSQL authority.

No env roster, account creation, or alternative authority is implemented here.
"""
import base64
import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

from aiohttp import web

_INT = re.compile(r'(0|[1-9][0-9]*)\Z', re.ASCII)
_PATHS = ('/api/v1/legal', '/api/v1/admin/legal', '/api/v1/consents', '/api/v1/admin/segments', '/api/v1/admin/communication-tests', '/api/v1/communication-clicks', '/api/v1/admin/statistics', '/api/v1/admin/roster/', '/api/v1/admin/admins', '/api/v1/admin/testers', '/api/v1/admin/admission-policy', '/api/v1/admin/referral-policy', '/api/v1/admin/audit', '/api/v1/admin/manual-credit', '/api/v1/admin/notification-')


def revision(value):
    if not isinstance(value, str) or len(value)>19 or _INT.fullmatch(value) is None or int(value) >= 2**63:
        raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
    return int(value)


def identity(value):
    number = revision(value)
    if not 0 < number < 2**52:
        raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
    return number


def request_id(request, *, required=False):
    value = request.headers.get('X-Request-ID')
    if value is None and not required:
        return str(uuid4())
    try:
        parsed = UUID(value)
        if str(parsed) != value:
            raise ValueError
        return value
    except (ValueError, TypeError, AttributeError):
        raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None


def is_r1(request):
    return request.headers.get('X-Contract-Version') == 'r1' or request.path.startswith(_PATHS) or request.path.startswith('/api/v1/admin/providers') or (request.path == '/api/v1/session' and request.method == 'GET')


@web.middleware
async def r1_errors(request, handler):
    if not is_r1(request):
        return await handler(request)
    rid = str(uuid4())
    try:
        rid = request_id(request)
        request['r1_request_id'] = rid
        response = await handler(request)
    except web.HTTPException as exc:
        code = exc.text if exc.text and re.fullmatch(r'[A-Z][A-Z0-9_]*', exc.text) else {
            400:'MALFORMED_REQUEST',401:'AUTH_REQUIRED',403:'ADMIN_REQUIRED',404:'NOT_FOUND',
            409:'STALE_REVISION',422:'INVALID_INPUT',429:'RATE_LIMITED',503:'AUTHORITY_UNAVAILABLE',
        }.get(exc.status, 'INTERNAL_ERROR')
        response = web.json_response({'error': {'code': code, 'message': code,
            'retryable': exc.status in (429,503), 'field_errors': [], 'remaining_seconds': None,
            'current_revision': None}, 'request_id': rid},status=exc.status)
    response.headers['X-Request-ID'] = rid
    return response


def register_access_routes(app, pool, cfg, account):
    """Register API04–11 and the authorized correction API139. Session actor always comes from account()."""
    def success(data, request, *, status=200, replay=None):
        result = {'data': data, 'request_id': request['r1_request_id']}
        if replay is not None:
            result.update(replay=replay, audit_id=None, event_ids=[])
        return web.json_response(result, status=status)

    def member(row, domain, snapshot_revision):
        stamp = row.get('updated_at', row.get('granted_at'))
        if hasattr(stamp,'isoformat'):
            stamp=stamp.isoformat()
        if not stamp:
            raise web.HTTPServiceUnavailable(text='AUTHORITY_UNAVAILABLE')
        data = {'telegram_id': str(row['telegram_id']), 'user_id': row.get('user_id'),
                'active': bool(row.get('active',row.get('state')!='revoked')),
                'revision': str(snapshot_revision), 'updated_at': stamp}
        if domain == 'authority':
            data.update(state=row['state'],protected_owner=bool(row.get('protected_owner',row.get('protected'))))
        return data

    def cursor_encode(payload):
        raw=json.dumps(payload,sort_keys=True,separators=(',',':')).encode()
        mac=hmac.digest(cfg.token.encode(),b'r1-access-cursor\0'+raw,'sha256')
        return base64.urlsafe_b64encode(raw+mac).decode().rstrip('=')

    def cursor_decode(token, domain, query):
        try:
            if len(token)>1024:
                raise ValueError
            raw=base64.b64decode(token+'='*((-len(token))%4),altchars=b'-_',validate=True)
            content,mac=raw[:-32],raw[-32:]
            if not hmac.compare_digest(mac,hmac.digest(cfg.token.encode(),b'r1-access-cursor\0'+content,'sha256')):
                raise ValueError
            data=json.loads(content)
            if data['domain']!=domain or data['search']!=query or type(data['after']) is not int:
                raise ValueError
            return data
        except (ValueError, KeyError, TypeError, UnicodeError):
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None

    async def fetch_list(conn,domain,query,after=0,limit=101):
        # Bound in SQL before materialization; same existing identities/users.
        if domain=='authority':
            sql='''SELECT m.telegram_id,i.user_id::text AS user_id,m.active,m.revision,
                COALESCE((SELECT a.recorded_at FROM r1_authority_audit a WHERE a.telegram_id=m.telegram_id ORDER BY a.revision DESC LIMIT 1),m.created_at) AS updated_at,(m.telegram_id=s.global_admin) AS protected_owner,
                CASE WHEN NOT m.active THEN 'revoked' WHEN i.user_id IS NULL THEN 'pending' ELSE 'active' END AS state
                FROM r1_admin_members m CROSS JOIN r1_authority_state s
                LEFT JOIN identities i ON i.platform='telegram' AND i.external_id=m.telegram_id
                WHERE s.id=1 AND m.telegram_id>$1 AND ($2::bigint IS NULL OR m.telegram_id=$2)
                ORDER BY m.telegram_id LIMIT $3'''
        else:
            sql='''SELECT m.telegram_id,i.user_id::text AS user_id,m.active,m.revision,COALESCE((SELECT a.recorded_at FROM r1_pilot_audit a WHERE a.telegram_id=m.telegram_id ORDER BY a.revision DESC LIMIT 1),m.created_at) AS updated_at
                FROM r1_pilot_members m LEFT JOIN identities i ON i.platform='telegram' AND i.external_id=m.telegram_id
                WHERE m.telegram_id>$1 AND ($2::bigint IS NULL OR m.telegram_id=$2)
                ORDER BY m.telegram_id LIMIT $3'''
        return await conn.fetch(sql,after,int(query) if query else None,limit)

    async def listing(request):
        from elevenbot.admin_authority import require_admin
        domain='authority' if request.path.endswith('/admins') else 'pilot'
        if set(request.query)-{'cursor','limit','search'}:
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        query=request.query.get('search','')
        if query:
            identity(query)
        try:
            limit=int(request.query.get('limit','20'))
            if not 1<=limit<=100:
                raise ValueError
        except ValueError:
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
        cursor=cursor_decode(request.query['cursor'],domain,query) if request.query.get('cursor') else None
        async with pool.acquire() as conn,conn.transaction():
            actor=await account(request,conn)
            await require_admin(conn,actor)
            state=await conn.fetchval('SELECT revision FROM '+('r1_authority_state' if domain=='authority' else 'r1_pilot_state')+' WHERE id=1')
            if state is None:
                raise web.HTTPServiceUnavailable(text='AUTHORITY_UNAVAILABLE')
            if cursor and cursor['revision']!=state:
                raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
            rows=await fetch_list(conn,domain,query,cursor['after'] if cursor else 0,limit+1)
            next_cursor=cursor_encode({'domain':domain,'search':query,'revision':state,'after':rows[limit-1]['telegram_id']}) if len(rows)>limit else None
            response=success({'items':[member(dict(row),domain,state) for row in rows[:limit]],
                'next_cursor':next_cursor,'as_of':datetime.now(timezone.utc).isoformat()},request)
            response.headers['ETag']='"'+str(state)+'"'
            return response

    async def observed_profiles(conn):
        # The existing inbox is short-lived. Expose observations, never pretend
        # this is a persistent username directory or Telegram live lookup.
        rows = await conn.fetch("""SELECT update_id,created_at,
            COALESCE(payload#>'{message,from_user}',payload#>'{message,from}',
                     payload#>'{callback_query,from_user}',payload#>'{callback_query,from}',
                     payload#>'{pre_checkout_query,from_user}',payload#>'{pre_checkout_query,from}') AS sender
            FROM (SELECT update_id,created_at,payload FROM inbox ORDER BY update_id DESC LIMIT 5000) recent
            ORDER BY update_id DESC""")
        profiles = {}
        for row in rows:
            sender = row['sender']
            if isinstance(sender, str):
                sender = json.loads(sender)
            if not isinstance(sender, dict):
                continue
            external = sender.get('id')
            if type(external) is not int or not 0 < external < 2**52 or external in profiles:
                continue
            def name(key):
                value = sender.get(key)
                return value[:128] if isinstance(value, str) else None
            username = sender.get('username')
            if not isinstance(username, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}', username):
                username = None
            profiles[external] = {'telegram_id': str(external), 'username': username,
                'first_name': name('first_name'), 'last_name': name('last_name'),
                'observed_at': row['created_at'].isoformat(), 'source': 'telegram_inbox_observation'}
        return profiles

    async def lookup_profile(request):
        from elevenbot.admin_authority import require_admin
        if (set(request.query) not in ({'username'}, {'telegram_id'})
                or len(request.query) != 1):
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        username = request.query.get('username')
        if username is not None:
            username = username.removeprefix('@')
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}', username):
                raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        external = identity(request.query['telegram_id']) if username is None else None
        async with pool.acquire() as conn, conn.transaction():
            actor = await account(request, conn)
            await require_admin(conn, actor)
            profiles = await observed_profiles(conn)
            candidates = ([external] if external is not None else
                          [key for key, value in profiles.items()
                           if value['username'] and value['username'].casefold() == username.casefold()])
            known = await conn.fetch("""SELECT external_id,user_id::text AS user_id FROM identities
                WHERE platform='telegram' AND external_id=ANY($1::bigint[])""", candidates)
            if len(known) > 1:
                raise web.HTTPConflict(text='AMBIGUOUS_USERNAME')
            profile = None
            if known:
                row = known[0]
                profile = {'telegram_id': str(row['external_id']), 'user_id': row['user_id'],
                           'username': None, 'first_name': None, 'last_name': None,
                           'observed_at': None, 'source': None}
                profile.update(profiles.get(row['external_id'], {}))
            return success({'profile': profile, 'coverage': 'latest_5000_retained_inbox_updates',
                'notice': 'DB observation only; usernames may change or be unavailable after inbox cleanup'}, request)

    async def member_details(request):
        from elevenbot.admin_authority import require_admin
        if (set(request.query) - {'domain', 'telegram_id', 'before_revision', 'limit', 'history_source'}
                or len(request.query) != len(set(request.query))):
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        domain = request.query.get('domain')
        if domain not in ('admins', 'testers') or 'telegram_id' not in request.query:
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        external = identity(request.query['telegram_id'])
        history_source = request.query.get('history_source', 'membership')
        if history_source not in ('membership', 'legacy') or (history_source == 'legacy' and domain != 'admins'):
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        before = revision(request.query['before_revision']) if 'before_revision' in request.query else 2**63-1
        try:
            limit = int(request.query.get('limit', '20'))
            if not 1 <= limit <= 50:
                raise ValueError
        except ValueError:
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
        # Names below are a server-controlled two-value allowlist, never SQL input.
        table = 'r1_admin_members' if domain == 'admins' else 'r1_pilot_members'
        audit = 'r1_authority_audit' if domain == 'admins' else 'r1_pilot_audit'
        async with pool.acquire() as conn, conn.transaction():
            actor = await account(request, conn)
            await require_admin(conn, actor)
            member_row = await conn.fetchrow('SELECT created_at FROM ' + table + ' WHERE telegram_id=$1', external)
            if member_row is None:
                raise web.HTTPNotFound(text='TARGET_NOT_FOUND')
            profiles = await observed_profiles(conn)
            grant = await conn.fetchrow('SELECT actor_id,recorded_at FROM ' + audit +
                ' WHERE telegram_id=$1 AND enabled ORDER BY revision DESC LIMIT 1', external)
            if grant is None and domain == 'admins':
                grant = await conn.fetchrow("""SELECT e.actor_id,e.recorded_at
                    FROM http_admin_role_events e JOIN identities i ON i.user_id=e.subject_id
                    WHERE i.platform='telegram' AND i.external_id=$1 AND e.role='ADMIN'
                    ORDER BY e.revision DESC LIMIT 1""", external)
            # Bootstrap role events preserve the grant actor even after self-revoke.
            # Bootstrap member actor exists for admins; pilot import has no actor
            # column. Do not invent a person from an approval string.
            actor_id = grant['actor_id'] if grant else (await conn.fetchval(
                'SELECT actor_id FROM r1_admin_members WHERE telegram_id=$1 AND NOT EXISTS '
                '(SELECT 1 FROM r1_authority_audit WHERE telegram_id=$1)', external) if domain == 'admins' else None)
            by_external = await conn.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1", actor_id) if actor_id else None
            rows = await conn.fetch("""SELECT * FROM (
                SELECT operation_id,revision,actor_id,enabled,reason,recorded_at,
                       lag(enabled) OVER (ORDER BY revision) AS before_active
                FROM """ + audit + """ WHERE telegram_id=$1) history
                WHERE revision<$2 ORDER BY revision DESC LIMIT $3""", external, before, limit+1)
            if history_source == 'legacy':
                audit = 'http_admin_role_events'
                rows = await conn.fetch("""SELECT * FROM (
                    SELECT revision,actor_id,role AS after_role,reason,recorded_at,
                        lag(role) OVER (ORDER BY revision) AS before_role
                    FROM http_admin_role_events WHERE subject_id=(SELECT user_id FROM identities
                        WHERE platform='telegram' AND external_id=$1)) history
                    WHERE revision<$2 ORDER BY revision DESC LIMIT $3""", external, before, limit+1)
            events = [{'source_namespace': audit, 'source_id': str(row.get('operation_id', row['revision'])),
                'revision': str(row['revision']), 'actor_user_id': str(row['actor_id']) if row['actor_id'] else None,
                'before_active': row.get('before_active'), 'after_active': row.get('enabled'),
                'before_role': row.get('before_role'), 'after_role': row.get('after_role'),
                'reason': row['reason'], 'occurred_at': row['recorded_at'].isoformat()} for row in rows[:limit]]
            return success({'telegram_id': str(external), 'profile': profiles.get(external),
                'added_at': (grant['recorded_at'] if grant else member_row['created_at']).isoformat(),
                'added_by': {'user_id': str(actor_id), 'telegram_id': str(by_external) if by_external else None,
                             'profile': profiles.get(by_external)} if actor_id else None,
                'history': events, 'next_before_revision': str(rows[limit-1]['revision']) if len(rows)>limit else None,
                'profile_coverage': 'latest_5000_retained_inbox_updates'}, request)

    app.router.add_get('/api/v1/admin/roster/lookup', lookup_profile)
    app.router.add_get('/api/v1/admin/roster/member', member_details)

    async def mutate(request):
        import asyncpg
        from elevenbot.admin_authority import (mutate_admin,AuthorityConflict,AuthorityDenied,
            AuthorityUnavailable,AuthorityTargetNotFound)
        from elevenbot.admission_store import mutate_pilot
        domain='authority' if '/admins' in request.path else 'pilot'
        rid=request_id(request,required=True)
        try:
            op=UUID(request.headers.get('Idempotency-Key'))
            if str(op)!=request.headers['Idempotency-Key']:
                raise ValueError
        except (ValueError,TypeError,AttributeError,KeyError):
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
        numeric_admin_revoke='/admins/by-telegram-id/' in request.path
        try:
            body=await request.json()
        except (ValueError,UnicodeError):
            if numeric_admin_revoke:
                raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
            raise web.HTTPBadRequest(text='MALFORMED_REQUEST') from None
        revoke=bool(request.match_info)
        path_id=request.match_info.get('id',request.match_info.get('telegram_id'))
        fields={'expected_revision','reason'}| (set() if revoke else {'telegram_id'})
        if not isinstance(body,dict) or set(body)!=fields:
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        expected=revision(body['expected_revision']);reason=body['reason']
        if (not isinstance(reason,str) or not 1<=len(reason.strip())<=200
                or '\x00' in reason or any(0xD800<=ord(char)<=0xDFFF for char in reason)):
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        for attempt in range(3):
            try:
                async with pool.acquire() as conn,conn.transaction():
                    await conn.execute('SELECT r1_lock_authority_write()')
                    if numeric_admin_revoke and not await conn.fetchval('SELECT EXISTS(SELECT 1 FROM r1_authority_state WHERE id=1)'):
                        raise web.HTTPServiceUnavailable(text='AUTHORITY_UNAVAILABLE')
                    actor=await account(request,conn)
                    if revoke and domain=='authority' and not numeric_admin_revoke:
                        try: target=UUID(path_id)
                        except ValueError: raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
                        external=await conn.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",target)
                        if external is None:raise web.HTTPNotFound(text='TARGET_NOT_FOUND')
                    else:
                        external=identity(path_id if revoke else body['telegram_id'])
                    prior=await conn.fetchval('SELECT r1_receipt_exists($1,$2,$3)',domain,op,actor)
                    if domain=='authority':
                        result=await mutate_admin(conn,actor=actor,telegram_id=external,enabled=not revoke,
                            expected_revision=expected,operation_id=op,reason=reason,return_member=True)
                        return success(result,request,status=200 if revoke else 201,replay=prior)
                    result=await mutate_pilot(conn,actor=actor,telegram_id=external,enabled=not revoke,
                        expected_revision=expected,operation_id=op,reason=reason,return_member=True)
                    return success(result,request,status=200 if revoke else 201,replay=prior)
            except (asyncpg.DeadlockDetectedError,asyncpg.SerializationError):
                if attempt==2:raise web.HTTPServiceUnavailable(text='AUTHORITY_UNAVAILABLE') from None
            except AuthorityConflict as exc:
                code='PROTECTED_OWNER' if 'PROTECTED_OWNER' in str(exc) else 'IDEMPOTENCY_CONFLICT' if 'OPERATION_CONFLICT' in str(exc) else 'STALE_REVISION'
                if code=='PROTECTED_OWNER':raise web.HTTPForbidden(text=code) from None
                raise web.HTTPConflict(text=code) from None
            except AuthorityUnavailable:
                raise web.HTTPServiceUnavailable(text='AUTHORITY_UNAVAILABLE') from None
            except AuthorityTargetNotFound:
                raise web.HTTPNotFound(text='TARGET_NOT_FOUND') from None
            except AuthorityDenied:
                raise web.HTTPForbidden(text='ADMIN_REQUIRED') from None

    for path in ('/api/v1/admin/admins','/api/v1/admin/testers'):
        app.router.add_get(path,listing)
        app.router.add_post(path,mutate)
        app.router.add_post(path+('/{id}/revoke' if path.endswith('/admins') else '/{telegram_id}/revoke'),mutate)

    app.router.add_post('/api/v1/admin/admins/by-telegram-id/{telegram_id}/revoke',mutate)

    async def policy(request):
        from elevenbot.admin_authority import require_admin,AuthorityConflict,AuthorityDenied
        from elevenbot.admission_store import read_policy,set_policy,PolicyUnavailable
        if request.method=='GET':
            try:
                async with pool.acquire() as conn,conn.transaction():
                    actor=await account(request,conn)
                    await require_admin(conn,actor)
                    value=await read_policy(conn)
                    return success({'mode':value['mode'],'revision':str(value['revision'])},request)
            except PolicyUnavailable:
                raise web.HTTPServiceUnavailable(text='AUTHORITY_UNAVAILABLE') from None
        request_id(request,required=True)
        try:
            operation=UUID(request.headers.get('Idempotency-Key'))
            if str(operation)!=request.headers['Idempotency-Key']:raise ValueError
        except (ValueError,TypeError,AttributeError,KeyError):
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
        try:body=await request.json()
        except (ValueError,UnicodeError):raise web.HTTPBadRequest(text='MALFORMED_REQUEST') from None
        if not isinstance(body,dict) or set(body)!={'mode','expected_revision','reason'} or body['mode'] not in ('private','public'):
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        expected=revision(body['expected_revision'])
        if not isinstance(body['reason'],str) or not 1<=len(body['reason'].strip())<=200:
            raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        try:
            async with pool.acquire() as conn,conn.transaction():
                await conn.execute('SELECT r1_lock_authority_write()')
                actor=await account(request,conn)
                prior=await conn.fetchval('SELECT r1_receipt_exists($1,$2,$3)','policy',operation,actor)
                value=await set_policy(conn,actor=actor,mode=body['mode'],expected_revision=expected,
                    operation_id=operation,reason=body['reason'])
                return success({'mode':body['mode'],'revision':str(value)},request,replay=prior)
        except AuthorityConflict as exc:
            raise web.HTTPConflict(text='IDEMPOTENCY_CONFLICT' if 'OPERATION_CONFLICT' in str(exc) else 'STALE_REVISION') from None
        except AuthorityDenied:
            raise web.HTTPForbidden(text='ADMIN_REQUIRED') from None
    app.router.add_get('/api/v1/admin/admission-policy',policy)
    app.router.add_put('/api/v1/admin/admission-policy',policy)
