"""Run existing financial scenarios with explicit synthetic R1 authority.

The original financial assertions are reused unchanged; no env roster fallback
is reintroduced into the product. These are disposable/local provider fixtures.
"""
import pytest_asyncio
from elevenbot.admin_authority import bootstrap_authority
from elevenbot.admission_store import import_pilots
from test_financial import (
    test_A02_twenty_confirmations, test_A03_insufficient, test_A04_two_quotes,
    test_A07_ownership,test_A14_settlement_race,test_A05_payment_duplicates,
    test_A06_payment_mismatch,test_A20_refund,test_A16_budget_race,
    test_DB_constraints,test_A22_demo_isolation,test_foreign_payload_and_charge_reuse,
    test_precheckout_never_credits,test_transaction_rollback,
)
from test_generation_finance import test_provider_finance,test_manual_reconciliation_records_evidence_without_wallet_credit
from test_task_wallet import test_confirmation_uses_live_wallet_and_server_quote


@pytest_asyncio.fixture
async def env(uninitialized_env):
    pool,cfg,svc,user=uninitialized_env
    async with pool.acquire() as conn:
        await bootstrap_authority(conn,100,[],approval='R1 disposable financial regression owner')
        await import_pilots(conn,actor=user,telegram_ids=[],approval='R1 disposable financial regression public fixture',mode='public')
    yield uninitialized_env
