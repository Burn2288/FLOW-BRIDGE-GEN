"""Keep trusted review evidence and financial halt without disabling the owner.

Caller must run in the same transaction that records payment review and sets
settings.halted=true. There is no runtime unhalt operation. This does not clear
any financial restriction, modify a ledger, or change protected ADMIN authority.
"""

async def block_review_subject(conn, user, payment):
    if not conn.is_in_transaction():
        raise ValueError('financial review transaction required')
    protected=await conn.fetchval("""SELECT EXISTS(SELECT 1 FROM r1_authority_state s
        JOIN identities i ON i.platform='telegram' AND i.external_id=s.global_admin
        WHERE s.id=1 AND i.user_id=$1)""",user)
    if protected:
        await conn.execute("INSERT INTO audit_events(action,target) VALUES('financial_review_protected_admin_retained',$1)",payment)
    else:
        await conn.execute('UPDATE users SET blocked=true WHERE id=$1',user)
