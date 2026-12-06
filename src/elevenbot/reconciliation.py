"""Read-only wallet diagnostics; one row per violated existing check."""

QUERY = '''
WITH wallet_values AS MATERIALIZED (
    SELECT w.user_id,w.mode,w.available,w.reserved,
           coalesce(l.a,0) AS ledger_available,coalesce(l.r,0) AS ledger_reserved,
           coalesce((SELECT sum(j.price) FROM jobs j
                     WHERE j.user_id=w.user_id AND j.mode=w.mode AND j.settlement IS NULL),0) AS jobs_reserved,
           CASE WHEN w.mode='live' THEN coalesce((SELECT sum(p.credits) FROM payments p
                     WHERE p.user_id=w.user_id AND p.status='refunding'),0) ELSE 0 END AS refunds_reserved,
           CASE WHEN w.mode='live' THEN coalesce((SELECT sum(r.dr) FROM ledger r
                     WHERE r.user_id=w.user_id AND r.task_quote_id IS NOT NULL),0) ELSE 0 END AS task_reserved
    FROM wallets w LEFT JOIN
         (SELECT user_id,mode,sum(da) a,sum(dr) r FROM ledger GROUP BY user_id,mode) l USING(user_id,mode)
), violations AS (
    SELECT *, 'wallet_vs_ledger'::text AS check_type FROM wallet_values
    WHERE available<>ledger_available OR reserved<>ledger_reserved
    UNION ALL
    SELECT *, 'reserved_vs_obligations'::text AS check_type FROM wallet_values
    WHERE reserved<>jobs_reserved+refunds_reserved+task_reserved
)
SELECT *,count(*) OVER() AS total FROM violations ORDER BY user_id,mode,check_type LIMIT $1
'''


async def read_report(conn, limit):
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('Report limit must be between 1 and 1000')
    rows = await conn.fetch(QUERY, limit)
    total = int(rows[0]['total']) if rows else 0
    details = []
    for row in rows:
        item = {'user_id': str(row['user_id']), 'mode': row['mode'], 'check': row['check_type']}
        if row['check_type'] == 'wallet_vs_ledger':
            item.update(available={'actual': int(row['available']), 'expected': int(row['ledger_available'])},
                        reserved={'actual': int(row['reserved']), 'expected': int(row['ledger_reserved'])})
        else:
            jobs, refunds, tasks = (int(row[k]) for k in ('jobs_reserved','refunds_reserved','task_reserved'))
            item.update(reserved={'actual': int(row['reserved']), 'expected': jobs+refunds+tasks},
                        components={'unsettled_jobs': jobs, 'refunding_payments': refunds, 'task_ledger': tasks})
        details.append(item)
    funding_rows = await conn.fetch("""
        WITH funding AS (
            SELECT user_id,mode,sum(available) AS available
            FROM wallet_funding_lots GROUP BY user_id,mode
        ), violations AS (
            SELECT 'funding_vs_wallet' AS reason,w.user_id,w.mode,
                   NULL::uuid AS ledger_id,w.available AS actual,
                   coalesce(f.available,0) AS expected
            FROM wallets w LEFT JOIN funding f USING(user_id,mode)
            WHERE w.available<>coalesce(f.available,0)
            UNION ALL
            SELECT 'allocation_ownership',d.user_id,d.mode,d.id,NULL,NULL
            FROM wallet_funding_allocations a JOIN ledger d ON d.id=a.debit_ledger_id
            JOIN wallet_funding_lots f ON f.id=a.lot_id
            WHERE (d.user_id,d.mode) IS DISTINCT FROM (f.user_id,f.mode)
            UNION ALL
            SELECT 'payment_provenance',f.user_id,f.mode,f.credit_ledger_id,NULL,NULL
            FROM wallet_funding_lots f
            LEFT JOIN ledger l ON l.id=f.credit_ledger_id
            LEFT JOIN payments p ON p.id=f.payment_id
            WHERE f.origin='PAID' AND (
                (f.user_id,f.mode,f.payment_id) IS DISTINCT FROM (l.user_id,l.mode,l.payment_id)
                OR p.user_id IS DISTINCT FROM f.user_id OR l.kind NOT IN ('payment','topup')
            )
        )
        SELECT *,count(*) OVER() AS total FROM violations
        ORDER BY user_id,mode,reason,ledger_id LIMIT $1
    """, limit)
    funding_mismatches = int(funding_rows[0]['total']) if funding_rows else 0
    funding_details = []
    for row in funding_rows:
        detail = {'status': 'MISMATCH', 'check': row['reason'],
                  'user_id': str(row['user_id']), 'mode': row['mode']}
        if row['ledger_id'] is not None:
            detail['ledger_id'] = str(row['ledger_id'])
        if row['actual'] is not None:
            detail['available'] = {'actual': int(row['actual']), 'expected': int(row['expected'])}
        funding_details.append(detail)
    obligations = await conn.fetch("""
        WITH findings AS (
            SELECT 'reward_ledger_identity' AS reason,r.referrer_id AS user_id,r.capture_id
            FROM referral_rewards r JOIN ledger c ON c.id=r.capture_id
            JOIN referral_policy_snapshots p ON p.reserve_ledger_id=r.reserve_id
            JOIN ledger l ON l.id=r.reward_ledger_id
            LEFT JOIN referral_attributions a ON a.user_id=c.user_id
            WHERE c.kind<>'task_capture' OR c.task_quote_id IS DISTINCT FROM p.quote_id
               OR a.referrer_id IS DISTINCT FROM r.referrer_id OR r.eligible_paid > -c.dr
               OR r.amount<>floor(r.eligible_paid::numeric*p.rate_bps/10000)
               OR l.user_id<>r.referrer_id OR l.kind<>'referral_reward' OR l.da<>r.amount
               OR l.event_key<>'referral-reward:'||c.id
            UNION ALL
            SELECT 'reversal_refund_identity',r.referrer_id,v.capture_id
            FROM referral_reversals v JOIN referral_rewards r USING(capture_id)
            JOIN ledger c ON c.id=v.capture_id JOIN ledger f ON f.id=v.refund_id
            LEFT JOIN ledger l ON l.id=v.ledger_id
            WHERE f.kind<>'task_refund' OR f.task_quote_id IS DISTINCT FROM c.task_quote_id
               OR f.user_id<>c.user_id OR f.da<>-c.dr OR v.amount<>r.amount
               OR (v.debited>0 AND (l.kind IS DISTINCT FROM 'referral_reversal'
                    OR l.user_id IS DISTINCT FROM r.referrer_id OR l.da IS DISTINCT FROM -v.debited))
            UNION ALL
            SELECT 'missing_referral_reversal',r.referrer_id,r.capture_id
            FROM referral_rewards r JOIN ledger c ON c.id=r.capture_id
            JOIN ledger f ON f.task_quote_id=c.task_quote_id AND f.kind='task_refund'
            WHERE NOT EXISTS(SELECT 1 FROM referral_reversals v WHERE v.capture_id=r.capture_id)
            UNION ALL
            SELECT 'negative_referral_debt',user_id,NULL::uuid FROM referral_debt_balances WHERE outstanding<0
        )
        SELECT *,count(*) OVER() AS total FROM findings
        ORDER BY user_id,reason,capture_id LIMIT $1
    """, limit)
    obligation_count = int(obligations[0]['total']) if obligations else 0
    review_rows = await conn.fetch('''SELECT c.payment_id,c.capture_id,c.affected_funding,c.payment_state,c.reason,
        r.eligible_paid,r.amount AS original_reward,coalesce(v.amount,0) AS recorded_reversal,
        count(*) OVER() AS total FROM referral_payment_review_cases c
        JOIN referral_rewards r USING(capture_id)
        LEFT JOIN referral_reversals v USING(capture_id)
        WHERE c.state='required'
        ORDER BY c.payment_id,c.capture_id LIMIT $1''', limit)
    review_count = int(review_rows[0]['total']) if review_rows else 0

    v2_rows = []
    try:
        if conn.is_in_transaction():
            async with conn.transaction():
                v2_rows = await _read_r118_v2_findings(conn, limit)
        else:
            v2_rows = await _read_r118_v2_findings(conn, limit)
    except Exception as exc:
        if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
            raise
        v2_rows = []

    v2_count = int(v2_rows[0]['total']) if v2_rows else 0
    mc_rows = []
    try:
        if conn.is_in_transaction():
            async with conn.transaction():
                mc_rows = await _read_r120_manual_credit_findings(conn, limit)
        else:
            mc_rows = await _read_r120_manual_credit_findings(conn, limit)
    except Exception as exc:
        if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
            raise
        mc_rows = []
    mc_count = int(mc_rows[0]['total']) if mc_rows else 0
    mc_details = [
        dict(status='MISMATCH', check=row['reason'], user_id=str(row['user_id']), ref_id=str(row['ref_id']) if row['ref_id'] else None)
        for row in mc_rows
    ]
    v2_details = [
        dict(
            status='MISMATCH',
            check=row['reason'],
            user_id=str(row['user_id']),
            ref_id=str(row['ref_id']) if row['ref_id'] else None,
        )
        for row in v2_rows
    ]
    combined_obligation_count = obligation_count + v2_count
    combined_obligation_details = [
        dict(status='MISMATCH', check=row['reason'], user_id=str(row['user_id']),
             capture_id=str(row['capture_id']) if row['capture_id'] else None)
        for row in obligations
    ] + v2_details

    return {'referral_obligation_mismatches': combined_obligation_count,
            'referral_obligations_truncated': obligation_count > len(obligations) or v2_count > len(v2_rows),
            'referral_obligation_details': combined_obligation_details,
            'r118_referral_v2_mismatches': v2_count,
            'r118_referral_v2_truncated': v2_count > len(v2_rows),
            'r118_referral_v2_details': v2_details,
            'r120_manual_credit_mismatches': mc_count,
            'r120_manual_credit_truncated': mc_count > len(mc_rows),
            'r120_manual_credit_details': mc_details,
            'referral_payment_reviews': review_count,
            'referral_payment_reviews_truncated': review_count > len(review_rows),
            'referral_payment_review_details': [dict(payment_id=str(row['payment_id']),
                capture_id=str(row['capture_id']), affected_funding=int(row['affected_funding']),
                payment_state=row['payment_state'], reason=row['reason'], status='RECONCILIATION_REQUIRED',
                affected_funding_basis='POTENTIAL_ALLOCATION', eligible_paid_total=int(row['eligible_paid']),
                original_reward=int(row['original_reward']), recorded_reversal=int(row['recorded_reversal']),
                unresolved_reward_amount_status='NOT_PROVEN')
                for row in review_rows],
            'wallet_mismatches': total, 'limit': limit, 'truncated': total > len(details),
            'details': details, 'funding_mismatches': funding_mismatches,
            'funding_details': funding_details,
            'funding_truncated': funding_mismatches > len(funding_details)}


async def _read_r118_v2_findings(conn, limit):
    return await conn.fetch("""
        WITH v2_findings AS (
            SELECT 'v2_reward_floor_and_identity'::text AS reason, r.referrer_id AS user_id, r.id AS ref_id
            FROM referral_topup_rewards r
            LEFT JOIN referral_policy_versions pv ON pv.id = r.policy_version_id
            LEFT JOIN ledger c ON c.id = r.credit_ledger_id
            LEFT JOIN ledger l ON l.id = r.reward_ledger_id
            LEFT JOIN referral_attributions a ON a.user_id = r.payer_user_id
            WHERE r.amount <> floor(r.basis_units::numeric * r.rate_bps / 10000)
               OR pv.trigger_mode IS DISTINCT FROM 'TOPUP_V2'
               OR a.referrer_id IS DISTINCT FROM r.referrer_id
               OR r.referrer_id = r.payer_user_id
               OR c.kind NOT IN ('payment', 'topup')
               OR c.user_id IS DISTINCT FROM r.payer_user_id
               OR c.payment_id IS DISTINCT FROM r.payment_id
               OR l.user_id IS DISTINCT FROM r.referrer_id
               OR l.kind IS DISTINCT FROM 'referral_reward'
               OR l.da IS DISTINCT FROM r.amount
               OR l.event_key IS DISTINCT FROM 'referral-topup-reward:' || r.credit_ledger_id
            UNION ALL
            SELECT 'v2_lot_capture_reward_overlap'::text, r.referrer_id, r.capture_id
            FROM referral_rewards r
            LEFT JOIN (
                SELECT a.debit_ledger_id,
                       coalesce(sum(a.amount) FILTER (
                           WHERE f.origin = 'PAID' AND f.referral_policy_marker = 'CAPTURE_V1'
                       ), 0)::bigint AS eligible_v1_paid
                FROM wallet_funding_allocations a
                JOIN wallet_funding_lots f ON f.id = a.lot_id
                GROUP BY a.debit_ledger_id
            ) alloc ON alloc.debit_ledger_id = r.reserve_id
            WHERE r.eligible_paid > coalesce(alloc.eligible_v1_paid, 0)
            UNION ALL
            SELECT 'v2_reversal_bounds'::text, r.referrer_id, v.id
            FROM referral_topup_reversals v
            JOIN referral_topup_rewards r ON r.id = v.topup_reward_id
            LEFT JOIN ledger l ON l.id = v.ledger_id
            WHERE v.cumulative_reversed > r.amount
               OR v.delta_reversed <> v.debited + v.debt_added
               OR v.cumulative_returned_minor > v.original_minor
               OR (v.debited = 0 AND v.ledger_id IS NOT NULL)
               OR (v.debited > 0 AND (
                    l.id IS NULL
                    OR l.kind IS DISTINCT FROM 'referral_reversal'
                    OR l.user_id IS DISTINCT FROM r.referrer_id
                    OR l.da IS DISTINCT FROM -v.debited
                  ))
            UNION ALL
            SELECT 'v2_reversal_sum_exceeds_reward'::text, r.referrer_id, r.id
            FROM referral_topup_rewards r
            JOIN (
                SELECT topup_reward_id, sum(delta_reversed)::bigint AS total_reversed
                FROM referral_topup_reversals
                GROUP BY topup_reward_id
            ) rev ON rev.topup_reward_id = r.id
            WHERE rev.total_reversed > r.amount
            UNION ALL
            SELECT 'referral_debt_balance_consistency'::text, calc.user_id, NULL::uuid
            FROM (
                WITH expected AS (
                    SELECT user_id, sum(delta)::bigint AS expected_outstanding
                    FROM (
                        SELECT r.referrer_id AS user_id, v.debt_added::bigint AS delta
                        FROM referral_reversals v JOIN referral_rewards r USING(capture_id)
                        UNION ALL
                        SELECT r.referrer_id, -d.amount::bigint
                        FROM referral_debt_repayments d JOIN referral_rewards r USING(capture_id)
                        UNION ALL
                        SELECT rr.user_id, -rr.amount::bigint
                        FROM referral_restoration_repayments rr
                        UNION ALL
                        SELECT r.referrer_id, v.debt_added::bigint
                        FROM referral_topup_reversals v JOIN referral_topup_rewards r ON r.id = v.topup_reward_id
                        UNION ALL
                        SELECT r.referrer_id, -d.amount::bigint
                        FROM referral_topup_debt_repayments d JOIN referral_topup_rewards r ON r.id = d.topup_reward_id
                    ) events
                    GROUP BY user_id
                )
                SELECT coalesce(e.user_id, b.user_id) AS user_id,
                       coalesce(e.expected_outstanding, 0) AS expected_outstanding,
                       coalesce(b.outstanding, 0) AS actual_outstanding
                FROM expected e
                FULL OUTER JOIN referral_debt_balances b ON b.user_id = e.user_id
            ) calc
            WHERE calc.expected_outstanding < 0
               OR calc.actual_outstanding < 0
               OR calc.expected_outstanding <> calc.actual_outstanding
        )
        SELECT *, count(*) OVER() AS total
        FROM v2_findings
        ORDER BY user_id, reason, ref_id
        LIMIT $1
    """, limit)


async def _read_r120_manual_credit_findings(conn, limit):
    return await conn.fetch("""
        WITH mc_findings AS (
            SELECT 'manual_credit_ledger_mismatch'::text AS reason, r.target_user_id AS user_id, r.operation_id AS ref_id
            FROM manual_credit_receipts r
            LEFT JOIN ledger l ON l.id = r.ledger_id
            WHERE l.id IS NULL
               OR l.kind IS DISTINCT FROM 'manual_credit'
               OR l.user_id IS DISTINCT FROM r.target_user_id
               OR l.mode IS DISTINCT FROM r.mode
               OR l.da IS DISTINCT FROM r.amount
               OR l.event_key IS DISTINCT FROM 'manual-credit:' || r.operation_id
            UNION ALL
            SELECT 'manual_credit_funding_lot_mismatch'::text, r.target_user_id, r.operation_id
            FROM manual_credit_receipts r
            LEFT JOIN wallet_funding_lots f ON f.credit_ledger_id = r.ledger_id
            WHERE f.id IS NULL
               OR f.origin IS DISTINCT FROM 'PROMOTIONAL'
               OR f.payment_id IS NOT NULL
        )
        SELECT *, count(*) OVER() AS total
        FROM mc_findings
        ORDER BY user_id, reason, ref_id
        LIMIT $1
    """, limit)
