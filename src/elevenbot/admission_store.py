"""Inert shadow primitives; NOT wired to runtime authorization or admin APIs.

Caller is responsible for verified identity and independent admin authorization.
Never use these primitives as production authorization without a separately
reviewed role boundary, complete route integration and explicit cutover.
"""
from dataclasses import dataclass
import hashlib
import json
import logging
from uuid import UUID

from .admission import admitted


class PolicyUnavailable(Exception):
    pass


class PolicyDenied(Exception):
    pass


class VersionConflict(Exception):
    pass


class CutoverBlocked(Exception):
    pass


@dataclass(frozen=True)
class Decision:
    version: int
    allowed: bool
    role: str | None


def _identity(value):
    if type(value) is not int or not 0 < value < 2**52:
        raise ValueError('invalid subject')
    return value


def _payload(admins, testers):
    admins, testers = set(admins), set(testers)
    if not admins or admins & testers:
        raise ValueError('invalid membership')
    for user in admins | testers:
        _identity(user)
    canonical = json.dumps({'admins': sorted(admins), 'testers': sorted(testers)},
                           sort_keys=True, separators=(',', ':')).encode()
    return admins, testers, hashlib.sha256(canonical).hexdigest()


async def replace_policy(pool, *, expected_version, operation_id, actor, admins, testers,
                         authorize_admin):
    """Internal candidate API; external callers must never choose the authorizer.

    Authorization is deliberately injected for isolated tests. Production DB
    privileges and non-forgeable admin authentication are unresolved blockers.
    """
    actor = _identity(actor)
    if type(expected_version) is not int or expected_version < 0 or not isinstance(operation_id, UUID):
        raise ValueError('invalid update metadata')
    admins, testers, digest = _payload(admins, testers)
    async with pool.acquire() as conn, conn.transaction():
        if authorize_admin is None or not await authorize_admin(conn, actor):
            raise PolicyDenied('admin authorization required')
        state = await conn.fetchrow('SELECT version FROM admission_policy_shadow WHERE id=1 FOR UPDATE')
        if state is None:
            raise PolicyUnavailable('policy unavailable')
        previous = await conn.fetchrow('SELECT version,payload_sha256,actor_telegram_id FROM admission_policy_audit_shadow WHERE operation_id=$1', operation_id)
        if previous:
            if previous['payload_sha256'] != digest or previous['actor_telegram_id'] != actor:
                raise VersionConflict('operation mismatch')
            return previous['version']
        if state['version'] != expected_version:
            raise VersionConflict('policy version mismatch')
        await conn.execute('DELETE FROM admission_membership_shadow')
        await conn.executemany('INSERT INTO admission_membership_shadow(telegram_id,role) VALUES($1,$2)',
                               [(v, 'admin') for v in sorted(admins)] + [(v, 'tester') for v in sorted(testers)])
        version = state['version'] + 1
        await conn.execute('UPDATE admission_policy_shadow SET version=$1,initialized=true WHERE id=1', version)
        await conn.execute('INSERT INTO admission_policy_audit_shadow(operation_id,actor_telegram_id,version,payload_sha256) VALUES($1,$2,$3,$4)', operation_id, actor, version, digest)
        return version


async def decide_on(conn, telegram_id):
    """Caller supplies a verified Telegram ID; policy lock lasts caller transaction."""
    _identity(telegram_id)
    if not conn.is_in_transaction():
        raise ValueError('transaction required')
    sql = 'SELECT version,initialized FROM admission_policy_shadow WHERE id=1 FOR SHARE'
    state = await conn.fetchrow(sql)
    if state is None or not state['initialized']:
        raise PolicyUnavailable('policy unavailable')
    role = await conn.fetchval('SELECT role FROM admission_membership_shadow WHERE telegram_id=$1', telegram_id)
    return Decision(state['version'], role is not None, role)


async def require_on(conn, telegram_id):
    decision = await decide_on(conn, telegram_id)
    if not decision.allowed:
        raise PolicyDenied('access denied')
    return decision


async def shadow_compare(pool, config, telegram_id):
    """Return legacy decision and mismatch category; never enables DB policy."""
    # Historical comparison only, never consulted by live admission. Preserve
    # the old env snapshot so the inert diagnostic remains reproducible.
    legacy = (config.access_mode=='public' or telegram_id in config.admin_ids
              or telegram_id in config.pilot_user_ids)
    try:
        async with pool.acquire() as conn, conn.transaction():
            shadow = await decide_on(conn, telegram_id)
    except Exception:
        logging.getLogger(__name__).info('admission_shadow comparison=SHADOW_UNAVAILABLE')
        return legacy, 'SHADOW_UNAVAILABLE'
    category = 'MATCH' if legacy == shadow.allowed else 'MISMATCH'
    logging.getLogger(__name__).info('admission_shadow comparison=%s', category)
    return legacy, category


def enable_authoritative_policy():
    raise CutoverBlocked('authoritative cutover and rollback are not implemented')

# R1 live policy is deliberately separate from the historical shadow candidate.
async def current_admission(conn, telegram_id):
    from .admin_authority import telegram_id as validate, is_admin_telegram
    validate(telegram_id)
    if await is_admin_telegram(conn, telegram_id):
        return True
    if await conn.fetchval('SELECT EXISTS(SELECT 1 FROM r1_authority_state s,r1_admin_members m WHERE s.id=1 AND m.telegram_id=$1 AND m.active)', telegram_id):
        return True
    return bool(await conn.fetchval('''SELECT EXISTS(SELECT 1 FROM r1_pilot_state s,
        r1_pilot_members m WHERE s.id=1 AND m.telegram_id=$1 AND m.active)''', telegram_id))


async def import_pilots(conn, *, actor, telegram_ids, approval, mode="private"):
    from .admin_authority import require_admin, telegram_id, roster_digest, AuthorityConflict
    ids = {telegram_id(v) for v in telegram_ids}
    if not isinstance(approval, str) or not 1 <= len(approval.strip()) <= 200:
        raise ValueError('approval reference required')
    if mode not in ('private','public'):
        raise ValueError('invalid admission mode')
    digest = roster_digest(ids)
    async with conn.transaction():
        await require_admin(conn, actor)
        await conn.execute('LOCK TABLE r1_pilot_state IN EXCLUSIVE MODE')
        old = await conn.fetchrow('SELECT * FROM r1_pilot_state WHERE id=1')
        if old:
            if old['import_digest'] != digest:
                raise AuthorityConflict('IMPORT_ROSTER_CHANGED')
            return old['revision']
        await conn.execute('INSERT INTO r1_pilot_state(id,import_digest,approval,mode) VALUES(1,$1,$2,$3)', digest, approval.strip(), mode)
        await conn.executemany('INSERT INTO r1_pilot_members(telegram_id) VALUES($1)', [(v,) for v in sorted(ids)])
        return 0


async def list_pilots(conn, query='', *, after=0, limit=100):
    if type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=100:
        raise ValueError('invalid pagination')
    state = await conn.fetchval('SELECT revision FROM r1_pilot_state WHERE id=1')
    if state is None:
        raise PolicyUnavailable('ADMISSION_UNAVAILABLE')
    rows = await conn.fetch('''SELECT m.telegram_id,m.active,m.revision,i.user_id FROM r1_pilot_members m
        LEFT JOIN identities i ON i.platform='telegram' AND i.external_id=m.telegram_id
        WHERE m.telegram_id::text LIKE $1 AND m.telegram_id>$2 ORDER BY m.telegram_id LIMIT $3''', '%' + str(query) + '%',after,limit+1)
    next_cursor = rows[limit-1]['telegram_id'] if len(rows)>limit else None
    rows = rows[:limit]
    return {'revision': state, 'next_cursor': next_cursor, 'items': [dict(telegram_id=r['telegram_id'],active=r['active'],revision=r['revision'],user_id=str(r['user_id']) if r['user_id'] else None) for r in rows]}


async def mutate_pilot(conn, *, actor, telegram_id, enabled, expected_revision, operation_id, reason,
                       return_member=False):
    from .admin_authority import _mutate
    raw=await _mutate(conn, 'pilot_member', actor, telegram_id, enabled, expected_revision, operation_id, reason)
    member=json.loads(raw) if isinstance(raw,str) else raw
    return member if return_member else int(member['revision'])


async def read_policy(conn):
    row = await conn.fetchrow('SELECT mode,revision FROM r1_pilot_state WHERE id=1')
    if row is None:
        raise PolicyUnavailable('ADMISSION_UNAVAILABLE')
    return dict(row)


async def set_policy(conn, *, actor, mode, expected_revision, operation_id, reason):
    from .admin_authority import AuthorityConflict, AuthorityDenied
    if mode not in ('private','public') or type(expected_revision) is not int or expected_revision < 0 or not isinstance(operation_id, UUID):
        raise ValueError('invalid policy metadata')
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=200:
        raise ValueError('reason required')
    try:
        return await conn.fetchval('SELECT r1_set_admission_policy($1,$2,$3,$4,$5)',actor,mode,expected_revision,operation_id,reason.strip())
    except Exception as exc:
        message=str(exc)
        if 'CONFLICT' in message:
            raise AuthorityConflict(message) from None
        if 'ADMIN_REQUIRED' in message or '_UNAVAILABLE' in message:
            raise AuthorityDenied(message) from None
        raise
