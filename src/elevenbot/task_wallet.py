"""Reserve the live wallet before dispatch and settle from durable outcomes."""
from uuid import UUID

from .core import Rejected
from .referral_rewards import functional_test_enabled, lock_referral_settlement, post_task_rewards, record_payment_reviews


async def lock_task_settlement_fence(conn, user_id=None, *, mode='live'):
    """Acquire canonical FINANCE_CONTRACT lock order before task_dispatch / quote locks:
    1) referral_policy_heads FOR SHARE (when present)
    2) referral settlement advisory lock (921181, 52)
    3) affected wallets in deterministic (user_id, mode) order
    """
    if mode not in ('demo', 'live'):
        raise ValueError(f'Unsupported wallet mode: {mode}')
    try:
        async with conn.transaction():
            await conn.fetchval("SELECT revision FROM referral_policy_heads WHERE id='default' FOR SHARE")
    except Exception as exc:
        if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
            raise
    await lock_referral_settlement(conn)
    if user_id is None:
        return
    uid_val = user_id if isinstance(user_id, UUID) else UUID(str(user_id))
    referrer_id = None
    try:
        async with conn.transaction():
            referrer_id = await conn.fetchval(
                'SELECT referrer_id FROM referral_attributions WHERE user_id=$1',
                uid_val,
            )
    except Exception as exc:
        if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
            raise
    wallet_users = [uid_val]
    if referrer_id is not None and referrer_id != uid_val:
        wallet_users.append(referrer_id)
    for w_uid in sorted(wallet_users, key=lambda item: str(item)):
        await conn.fetchval(
            "SELECT available FROM wallets WHERE user_id=$1 AND mode=$2 FOR UPDATE",
            w_uid, mode,
        )


async def check_task_balance(conn, user, amount, *, mode='live'):
    if mode not in ('demo', 'live'):
        raise ValueError(f'Unsupported wallet mode: {mode}')
    available = await conn.fetchval("""
        SELECT available FROM wallets WHERE user_id=$1 AND mode=$2 FOR UPDATE
        """, user, mode)
    if await conn.fetchval("SELECT EXISTS(SELECT 1 FROM wallet_debts WHERE user_id=$1 AND mode=$2 AND amount>0) "
                           "OR EXISTS(SELECT 1 FROM topup_orders WHERE user_id=$1 AND mode=$2 AND state='review')",user,mode):
        raise Rejected('Расходы ограничены до урегулирования платежа. Обратитесь в поддержку.')
    if not available or available < amount:
        raise Rejected('Недостаточно токенов')


async def reserve_task_tokens(conn, user, quote_id, amount, *, mode='live'):
    if mode not in ('demo', 'live'):
        raise ValueError(f'Unsupported wallet mode: {mode}')
    if amount:
        await conn.execute("""
            INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,task_quote_id)
            VALUES(gen_random_uuid(),$1,$4,'task-reserve:'||$2::uuid,'task_reserve',-$3::bigint,$3,$2)
            """, user, quote_id, amount, mode)


async def settle_task_tokens(conn, quote_id=None):
    if not hasattr(conn, 'transaction'):
        async with conn.acquire() as acquired:
            return await settle_task_tokens(acquired, quote_id)
    if not conn.is_in_transaction():
        async with conn.transaction():
            return await settle_task_tokens(conn, quote_id)
    await lock_task_settlement_fence(conn)
    # Completed work is charged even when Telegram delivery has to be retried.
    # Ambiguous provider outcomes retain their hold for reconciliation.
    await conn.execute("""
        WITH terminal AS (
            SELECT r.user_id,r.mode,r.task_quote_id,r.dr AS amount,
                CASE
                    WHEN d.state='completed' OR v.status='succeeded' OR i.status IN ('ready','delivered')
                        THEN 'task_capture'
                    WHEN d.state IN ('interrupted','rejected')
                        THEN 'task_release'
                END AS kind
            FROM ledger r
            JOIN task_dispatch d ON d.quote_id=r.task_quote_id
            JOIN task_price_quotes q ON q.id=d.quote_id
            LEFT JOIN video_jobs v ON v.id=d.quote_id
            LEFT JOIN anymodel_image_jobs i ON i.update_id=q.update_id AND i.user_id=q.user_id
            WHERE r.kind='task_reserve'
              AND ($1::uuid IS NULL OR d.quote_id=$1)
              AND d.state IN ('completed','delegated','interrupted','uncertain','rejected')
              AND NOT EXISTS (
                  SELECT 1 FROM ledger s WHERE s.task_quote_id=r.task_quote_id
                      AND s.kind IN ('task_capture','task_release')
              )
        )
        INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,task_quote_id)
        SELECT gen_random_uuid(),user_id,mode,'task-settlement:'||task_quote_id,kind,
            CASE WHEN kind='task_release' THEN amount ELSE 0 END,-amount,task_quote_id
        FROM terminal WHERE kind IS NOT NULL ORDER BY user_id,task_quote_id
        ON CONFLICT (event_key) DO NOTHING
        """, quote_id)
    if functional_test_enabled():
        await post_task_rewards(conn, quote_id)
    if quote_id is None:
        await record_payment_reviews(conn)
