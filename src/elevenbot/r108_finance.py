"""Read-only financial statistics from persisted payment/credit provenance.

No live/provider calls, FX conversion, balance writes or guessed legacy real tags.
Caller supplies a read-only repeatable-read transaction and statement timeout.
"""
from datetime import datetime, timedelta
import re


_FACTS = """
WITH candidates AS (
 SELECT id FROM payments WHERE created_at>=$1 AND created_at<$2
 UNION
 SELECT payment_id FROM ledger WHERE created_at>=$1 AND created_at<$2
   AND kind IN ('payment','topup') AND payment_id IS NOT NULL
), credited AS (
 SELECT payment_id,user_id,min(created_at) AS credited_at,
        bool_or(mode='live' AND kind='topup') AS live_topup,
        sum(da)::numeric AS credited_tokens
 FROM ledger JOIN candidates ON candidates.id=ledger.payment_id
 WHERE kind IN ('payment','topup') AND da>0 AND dr=0
 GROUP BY payment_id,user_id
), facts AS (
 SELECT p.id,p.user_id,p.provider,p.currency,p.amount::numeric AS amount,
        c.credited_at IS NOT NULL AS credited,
        CASE WHEN t.mode='demo' THEN 'test'
          WHEN p.provider='platega' AND t.mode='live' AND t.user_id=p.user_id
            AND p.status IN ('succeeded','refunded','refunding','review')
            AND t.state IN ('paid','refunded','review') AND p.creation_state='created'
            AND t.merchant_id<>'00000000-0000-0000-0000-000000000000'::uuid
            AND c.live_topup AND c.credited_tokens=p.credits
            AND p.remote_id IS NOT NULL AND p.charge_id='platega:'||p.remote_id::text
            AND p.remote_status IN ('CONFIRMED','PARTIALLY_REFUNDED','CHARGEBACKED','DISPUTED')
            THEN 'real' ELSE 'unknown' END AS provenance,
        CASE WHEN p.status='review' OR t.state='review' THEN 'review'
          WHEN p.status='refunding' THEN 'refunding'
          WHEN p.status='refunded' OR t.state='refunded' THEN 'refunded'
          WHEN t.returned_minor>0 OR p.remote_status='PARTIALLY_REFUNDED' THEN 'partially_refunded'
          WHEN p.status='succeeded' THEN 'confirmed' ELSE p.status END AS state,
        CASE WHEN p.status IN ('review','refunding') OR t.state='review' THEN NULL
          WHEN t.returned_minor>0 AND t.returned_minor<=p.amount AND EXISTS(
             SELECT 1 FROM topup_adjustments a
             WHERE a.payment_id=p.id AND a.returned_minor=t.returned_minor)
            THEN t.returned_minor::numeric
          WHEN p.status='refunded' AND EXISTS(
             SELECT 1 FROM ledger r WHERE r.payment_id=p.id AND r.user_id=p.user_id
               AND r.mode='live' AND r.kind='refund' AND -r.dr=p.credits)
            THEN p.amount::numeric
          WHEN p.status='succeeded' AND coalesce(t.returned_minor,0)=0
            AND p.remote_status IS DISTINCT FROM 'PARTIALLY_REFUNDED'
            THEN 0::numeric ELSE NULL END AS refund
 FROM candidates ids JOIN payments p ON p.id=ids.id LEFT JOIN topup_orders t ON t.payment_id=p.id
 LEFT JOIN credited c ON c.payment_id=p.id AND c.user_id=p.user_id
 WHERE coalesce(c.credited_at,p.created_at)>=$1 AND coalesce(c.credited_at,p.created_at)<$2
   AND ($3::text IS NULL OR p.currency=$3)
)
"""

_PAYMENTS = _FACTS + """
, summary AS (
 SELECT count(DISTINCT user_id) FILTER(WHERE provenance='real'
          AND state IN ('confirmed','partially_refunded')) AS union_payers,
        coalesce(bool_or(provenance='unknown' AND state IN
          ('confirmed','partially_refunded','refunded','refunding','review')),false) AS unknown_paid
 FROM facts
), grouped AS (
 SELECT provenance||'_'||state AS classification,provider,currency,
        count(*)::text AS payment_count,
        count(DISTINCT user_id) FILTER(WHERE credited)::text AS paying_users,
        sum(amount)::text AS amount,
        CASE WHEN bool_and(refund IS NOT NULL) THEN sum(refund)::text END AS refund_amount,
        CASE WHEN bool_and(refund IS NOT NULL) THEN sum(amount-refund)::text END AS net_amount
 FROM facts GROUP BY provenance,state,provider,currency
 ORDER BY provenance,state,provider,currency LIMIT 201
)
SELECT g.*,s.union_payers::text,s.unknown_paid FROM grouped g CROSS JOIN summary s
"""

_FUNDING = """
SELECT kind,mode,sum(da)::text AS amount,'internal_wallet_unit'::text AS unit
FROM ledger WHERE created_at>=$1 AND created_at<$2 AND da>0 AND dr=0
 AND kind IN ('payment','topup','demo_grant','pilot_grant','referral_reward')
GROUP BY kind,mode ORDER BY kind,mode LIMIT 201
"""


async def read_statistics_finance(conn, start, end, *, currency=None):
    """Return bounded credit-cohort statistics for aware UTC [start,end).

    Payment amount/refund/net use source currency minor units (XTR is integral).
    Cohort date is first credited ledger time, else invoice creation time.
    Returns are cumulative as of the caller's snapshot, not refund cash flow in
    this window. Review/refunding refund and net are unavailable. Group payer
    counts describe credited users in that classification, not a real-user sum.
    Total paying_users is DISTINCT currently confirmed/partially-refunded real
    payers; unknown paid provenance makes that total unavailable, never zero.
    """
    if (not all(isinstance(value, datetime) and value.utcoffset() == timedelta(0)
                for value in (start, end)) or start >= end):
        raise ValueError('Expected aware UTC start < end')
    if currency is not None and (not isinstance(currency, str) or not re.fullmatch('[A-Z]{3}', currency)):
        raise ValueError('Expected canonical currency')
    rows = await conn.fetch(_PAYMENTS, start, end, currency)
    funding = await conn.fetch(_FUNDING, start, end)
    payment_overflow, funding_overflow = len(rows)>200, len(funding)>200
    unknown = bool(not payment_overflow and rows and rows[0]['unknown_paid'])
    payers = None if unknown or payment_overflow else rows[0]['union_payers'] if rows else '0'
    groups = [] if payment_overflow else [
        {**{key: row[key] for key in ('classification','provider','currency','payment_count',
                                      'paying_users','amount','refund_amount','net_amount')},
         'unit': 'minor_currency_unit'} for row in rows]
    notes = [
        'Payment cohorts use first credit time (otherwise invoice time), UTC [start,end). '
        'Gross amounts are payment records, including unconfirmed invoices in separate states, '
        'not a combined revenue total. Currencies/providers/classifications are never summed. '
        'Refunds are cumulative confirmed returns for the cohort as of this snapshot; '
        'review/refunding or unproven return amounts have null refund/net. '
        'Real provenance requires persisted live Platega order, linked receipt and credited ledger. '
        'Legacy Stars has no persisted real/test gateway tag and remains unknown even if credited. '
        'paying_users is the distinct union of real confirmed/partially-refunded payers, '
        'excluding refunded/review/refunding; classification group users are credited cohort users. '
        'Funding groups are additive ledger credit kinds in internal wallet units, '
        'separate from money, include demo/pilot/referral, exclude releases/refunds, '
        'and are not filtered by external currency.'
    ]
    if unknown:
        notes.append('Real-only payer total unavailable: confirmed/returned/review payment provenance is unknown.')
    if payment_overflow:
        notes.append('Payment groups unavailable: group limit 200 exceeded; no partial totals returned.')
    if funding_overflow:
        notes.append('Funding groups unavailable: group limit 200 exceeded; no partial totals returned.')
    return {'payment_groups': groups,
            'funding_groups': [] if funding_overflow else [dict(row) for row in funding],
            'paying_users': payers, 'coverage_note': ' '.join(notes),
            'payment_groups_truncated': payment_overflow, 'funding_groups_truncated': funding_overflow}
