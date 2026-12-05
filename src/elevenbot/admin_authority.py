"""Current PostgreSQL ADMIN authority; legacy roles and env are never consulted."""
import hashlib
import json
from uuid import UUID

CAPABILITIES = {'ADMIN': ('operations.read', 'settings.visibility', 'support.operate',
                          'administrators.manage', 'pilots.manage')}

class AuthorityDenied(Exception):
    pass

class AuthorityUnavailable(AuthorityDenied):
    pass

class AuthorityTargetNotFound(LookupError):
    pass

class AuthorityConflict(Exception):
    pass


def telegram_id(value):
    if type(value) is not int or not 0 < value < 2**52:
        raise ValueError('invalid numeric Telegram ID')
    return value


def roster_digest(values):
    return hashlib.sha256(json.dumps(sorted(set(values)), separators=(',', ':')).encode()).hexdigest()


async def current_capabilities(conn, user, *, lock=True):
    if lock:
        await conn.execute('SELECT r1_lock_authority()')
    present = await conn.fetchval("""
        SELECT EXISTS(SELECT 1 FROM r1_authority_state s, r1_admin_members m
        JOIN identities i ON i.platform='telegram' AND i.external_id=m.telegram_id
        JOIN users u ON u.id=i.user_id WHERE s.id=1 AND u.id=$1 AND NOT u.blocked AND m.active
        AND (SELECT e.role FROM http_admin_role_events e WHERE e.subject_id=u.id ORDER BY e.revision DESC LIMIT 1)='ADMIN')
    """, user)
    if not present:
        return None
    capabilities = list(CAPABILITIES['ADMIN'])
    from .fixture_tariff import CAPABILITY, fixture_profile
    if fixture_profile() is not None:
        capabilities.append(CAPABILITY)
    protected = await conn.fetchval("SELECT EXISTS(SELECT 1 FROM r1_authority_state s JOIN identities i ON i.platform='telegram' AND i.external_id=s.global_admin WHERE i.user_id=$1)", user)
    return {'role': 'ADMIN', 'capabilities': capabilities, 'protected_owner': bool(protected)}


async def is_admin_telegram(conn, external):
    telegram_id(external)
    await conn.execute('SELECT r1_lock_authority()')
    return bool(await conn.fetchval("""SELECT EXISTS(SELECT 1 FROM r1_authority_state s,
        r1_admin_members m JOIN identities i ON i.platform='telegram' AND i.external_id=m.telegram_id
        JOIN users u ON u.id=i.user_id WHERE s.id=1 AND m.telegram_id=$1 AND NOT u.blocked AND m.active
        AND (SELECT e.role FROM http_admin_role_events e WHERE e.subject_id=u.id ORDER BY e.revision DESC LIMIT 1)='ADMIN')""", external))


async def require_admin(conn, actor):
    authority = await current_capabilities(conn, actor)
    if authority is None:
        raise AuthorityDenied('ADMIN_REQUIRED')
    return authority


def has_capability(authority, capability):
    return authority is not None and capability in authority['capabilities']


async def bootstrap_authority(conn, global_admin, approved_admins=(), approval=''):
    """Explicit DB-owner operation, never called by startup or environment loading.

    The caller supplies an approved roster, not legacy roles. A repeat validates
    the original digest without restoring subsequently revoked members.
    """
    global_admin = telegram_id(global_admin)
    admins = {global_admin, *(telegram_id(v) for v in approved_admins)}
    if not isinstance(approval, str) or not 1 <= len(approval.strip()) <= 200:
        raise ValueError('approval reference required')
    digest = roster_digest(admins)
    async with conn.transaction():
        await conn.execute('LOCK TABLE r1_authority_state IN EXCLUSIVE MODE')
        old = await conn.fetchrow('SELECT * FROM r1_authority_state WHERE id=1')
        if old:
            if old['global_admin'] != global_admin or old['roster_digest'] != digest:
                raise AuthorityConflict('BOOTSTRAP_IDENTITY_OR_ROSTER_CHANGED')
            return old['revision']
        # Bootstrap requires verified existing identities; creates no users/wallets.
        for external in admins:
            if not await conn.fetchval("""SELECT EXISTS(SELECT 1 FROM identities i JOIN users u ON u.id=i.user_id
                WHERE platform='telegram' AND external_id=$1 AND NOT u.blocked)""", external):
                raise ValueError('approved identity missing or blocked')
        await conn.execute('INSERT INTO r1_authority_state(id,global_admin,approval,roster_digest) VALUES(1,$1,$2,$3)', global_admin, approval.strip(), digest)
        owner = await conn.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1", global_admin)
        await conn.executemany('INSERT INTO r1_admin_members(telegram_id,actor_id,reason) VALUES($1,$2,$3)', [(v,owner,approval.strip()) for v in sorted(admins)])
        await conn.executemany("""INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason)
            SELECT user_id,$2,'ADMIN',$3 FROM identities WHERE platform='telegram' AND external_id=$1""", [(v,owner,approval.strip()) for v in sorted(admins)])
        return 0


async def list_admins(conn, query='', *, after=0, limit=100):
    if type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=100:
        raise ValueError('invalid pagination')
    state = await conn.fetchrow('SELECT revision,global_admin FROM r1_authority_state WHERE id=1')
    if state is None:
        raise AuthorityDenied('AUTHORITY_UNAVAILABLE')
    rows = await conn.fetch("""SELECT m.telegram_id,m.active,m.revision,m.created_at,i.user_id
        FROM r1_admin_members m LEFT JOIN identities i ON i.platform='telegram' AND i.external_id=m.telegram_id
        WHERE m.telegram_id::text LIKE $1 AND m.telegram_id>$2 ORDER BY m.telegram_id LIMIT $3""", '%' + str(query) + '%',after,limit+1)
    next_cursor = rows[limit-1]['telegram_id'] if len(rows)>limit else None
    rows = rows[:limit]
    return {'revision': state['revision'], 'next_cursor': next_cursor, 'items': [dict(telegram_id=r['telegram_id'], user_id=str(r['user_id']) if r['user_id'] else None,
        role='ADMIN', state=('active' if r['user_id'] else 'pending') if r['active'] else 'revoked',
        revision=r['revision'], granted_at=r['created_at'].isoformat(), protected=r['telegram_id']==state['global_admin'],
        protected_owner=r['telegram_id']==state['global_admin']) for r in rows]}



async def _mutate(conn, domain, actor, external, enabled, expected_revision, operation_id, reason):
    telegram_id(external)
    if type(enabled) is not bool or type(expected_revision) is not int or expected_revision < 0 or not isinstance(operation_id, UUID):
        raise ValueError('invalid mutation metadata')
    if (not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 200
            or '\x00' in reason or any(0xD800<=ord(char)<=0xDFFF for char in reason)):
        raise ValueError('reason required')
    try:
        return await conn.fetchval(f'SELECT r1_mutate_{domain}($1,$2,$3,$4,$5,$6)', actor, external, enabled, expected_revision, operation_id, reason.strip())
    except Exception as exc:
        message = str(exc)
        if any(code in message for code in ('REVISION_CONFLICT', 'OPERATION_CONFLICT', 'PROTECTED_OWNER')):
            raise AuthorityConflict(message) from None
        if 'TARGET_NOT_FOUND' in message:
            raise AuthorityTargetNotFound(message) from None
        if '_UNAVAILABLE' in message:
            raise AuthorityUnavailable(message) from None
        if 'ADMIN_REQUIRED' in message:
            raise AuthorityDenied(message) from None
        raise


async def mutate_admin(conn, *, actor, telegram_id, enabled, expected_revision, operation_id, reason,
                       return_member=False):
    """One authority command for API05/06/139 and internal callers.

    The default integer revision preserves the domain API. HTTP callers request
    the immutable original Member, which must never be rebuilt from live roster.
    """
    raw = await _mutate(conn, 'authority_member', actor, telegram_id, enabled,
                        expected_revision, operation_id, reason)
    member = json.loads(raw) if isinstance(raw,str) else raw
    return member if return_member else int(member['revision'])
