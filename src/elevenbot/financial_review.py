"""Preserve the old sticky economic block without disabling protected ADMIN.

Only the two trusted review paths that previously blocked the whole account use
this marker. Unrelated review states and the isolated music halt exception keep
existing semantics. No runtime action clears a hold or changes a ledger.
"""
from .core import Rejected

HOLD='financial_review_protected_admin_retained'

async def economic_hold(conn,user):
    return bool(await conn.fetchval('SELECT EXISTS(SELECT 1 FROM audit_events WHERE action=$1 AND target=$2)',HOLD,user))

async def require_economic_admission(conn,user):
    await conn.fetchval('SELECT id FROM users WHERE id=$1 FOR SHARE',user)
    if await economic_hold(conn,user):
        raise Rejected('Финансовые операции на проверке. Новые заказы временно недоступны.')

async def block_review_subject(conn,user,payment):
    if not conn.is_in_transaction():
        raise ValueError('financial review transaction required')
    await conn.fetchval('SELECT id FROM users WHERE id=$1 FOR UPDATE',user)
    protected=await conn.fetchval("""SELECT EXISTS(SELECT 1 FROM r1_authority_state s
        JOIN identities i ON i.platform='telegram' AND i.external_id=s.global_admin
        WHERE s.id=1 AND i.user_id=$1)""",user)
    if protected:
        await conn.execute("""INSERT INTO audit_events(action,target) VALUES('financial_review_protected_admin_retained',$1)
            ON CONFLICT(target) WHERE action='financial_review_protected_admin_retained' DO NOTHING""",user)
        await conn.execute("INSERT INTO audit_events(action,target) VALUES('financial_review_payment',$1)",payment)
    else:
        await conn.execute('UPDATE users SET blocked=true WHERE id=$1',user)
