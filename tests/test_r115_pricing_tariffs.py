"""R1-15 tests: exact Decimal/Fraction pricing, versioned tariffs, immutable quotes, financial invariants."""
import asyncio
from contextlib import asynccontextmanager, nullcontext
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
import sys
import types
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from elevenbot.config import Config
from elevenbot.core import Rejected
from elevenbot.pricing import BOT_TOKEN, NoProviderPrice, Pricing, ProviderCost, Request
from elevenbot.providers import UnknownOutcome
from elevenbot.submission import ProviderRefused
from test_provider_extensibility import app_with_fixture
from test_r111_integration import ADMIN, USER, sessions
from test_ui import Bot

_NO_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') != 'YES'
_SKIP_NO_PG = pytest.mark.skipif(_NO_PG, reason='Disposable PostgreSQL not configured locally')


def _require_r115():
    return pytest.importorskip('elevenbot.r115_pricing')


def _require_r115_http():
    return pytest.importorskip('miniapp.backend.r115_tariffs')


def _retail(calc):
    return int(calc['retail_units'] if 'retail_units' in calc else calc['total'])


# ---------------------------------------------------------------------------
# 1. Exact Arithmetic Unit Tests (FE01-FE03, FN01-FN03, Bounds, Precision)
# ---------------------------------------------------------------------------

def test_r115_01_exact_arithmetic_fe01_fe02_fe03_and_single_final_ceil():
    r115 = _require_r115()
    now = datetime.now(timezone.utc)
    future = now + timedelta(hours=1)

    # FE01: 0.125 * 80 = 10, + 500 bps (5%) = 10.5 -> ceil = 11
    fe01 = r115.calculate_retail(
        provider_amount=Decimal('0.125'),
        source_unit='USD',
        source_currency='USD',
        conversion_num=80,
        conversion_den=1,
        markup_kind='percent',
        markup_bps=500,
        fx_source='cbr:2026-12-05',
        fx_expires_at=future,
        cost_observed_at=now,
        now=now,
    )
    assert _retail(fe01) == 11

    # FE02: 0.03 * 10/3 = 0.1, + 0 fixed -> ceil(0.1) = 1
    fe02 = r115.calculate_retail(
        provider_amount=Decimal('0.03'),
        source_unit='USD',
        source_currency='USD',
        conversion_num=10,
        conversion_den=3,
        markup_kind='fixed',
        markup_fixed=0,
        fx_source='cbr:2026-12-05',
        fx_expires_at=future,
        cost_observed_at=now,
        now=now,
    )
    assert _retail(fe02) == 1

    # FE03: 2 darkflow_token + 1 fixed = 3 (no FX needed for darkflow_token)
    fe03 = r115.calculate_retail(
        provider_amount=Decimal('2'),
        source_unit=BOT_TOKEN,
        source_currency=BOT_TOKEN,
        conversion_num=1,
        conversion_den=1,
        markup_kind='fixed',
        markup_fixed=1,
        cost_observed_at=now,
        now=now,
    )
    assert _retail(fe03) == 3

    # No intermediate rounding before markup: (0.01 * 1/3) * 1.5 = 0.005 -> single final ceil = 1 (not 2)
    no_mid_round = r115.calculate_retail(
        provider_amount=Decimal('0.01'),
        source_unit='USD',
        source_currency='USD',
        conversion_num=1,
        conversion_den=3,
        markup_kind='percent',
        markup_bps=5000,
        fx_source='cbr:2026-12-05',
        fx_expires_at=future,
        cost_observed_at=now,
        now=now,
    )
    assert _retail(no_mid_round) == 1

    # Exact 12 decimal places allowed.
    tiny = r115.calculate_retail(
        provider_amount=Decimal('0.000000000001'),
        source_unit=BOT_TOKEN,
        source_currency=BOT_TOKEN,
        conversion_num=1,
        conversion_den=1,
        markup_kind='fixed',
        markup_fixed=0,
        cost_observed_at=now,
        now=now,
    )
    assert _retail(tiny) == 1


def test_r115_01_fail_closed_validation_bounds_fx_staleness_and_zero_retail():
    r115 = _require_r115()
    now = datetime.now(timezone.utc)
    future = now + timedelta(hours=1)
    base_kwargs = dict(
        provider_amount=Decimal('1'),
        source_unit='USD',
        source_currency='USD',
        conversion_num=10,
        conversion_den=1,
        markup_kind='percent',
        markup_bps=1000,
        fx_source='cbr:2026-12-05',
        fx_expires_at=future,
        cost_observed_at=now,
        now=now,
    )

    # FN01: Unknown / None cost -> COST_UNKNOWN
    with pytest.raises(r115.PricingError) as exc_none:
        r115.calculate_retail(**{**base_kwargs, 'provider_amount': None})
    assert exc_none.value.code == 'COST_UNKNOWN'

    # >12 decimal places rejected
    with pytest.raises(r115.PricingError):
        r115.calculate_retail(**{**base_kwargs, 'provider_amount': Decimal('0.0000000000001')})

    # float, NaN, Inf, bool, negative rejected
    for bad_amount in (0.125, Decimal('NaN'), Decimal('Infinity'), Decimal('-1'), True, False):
        with pytest.raises(r115.PricingError):
            r115.calculate_retail(**{**base_kwargs, 'provider_amount': bad_amount})

    # Non-positive conversion rejected
    for bad_num, bad_den in ((0, 1), (-1, 1), (1, 0), (1, -5)):
        with pytest.raises(r115.PricingError):
            r115.calculate_retail(**{**base_kwargs, 'conversion_num': bad_num, 'conversion_den': bad_den})

    # Percent / fixed XOR and bounds strictly enforced
    for bad_markup in (
        {'markup_kind': 'percent', 'markup_bps': None, 'markup_fixed': 10},
        {'markup_kind': 'percent', 'markup_bps': 100, 'markup_fixed': 10},
        {'markup_kind': 'percent', 'markup_bps': -1, 'markup_fixed': None},
        {'markup_kind': 'percent', 'markup_bps': 100_001, 'markup_fixed': None},
        {'markup_kind': 'fixed', 'markup_bps': None, 'markup_fixed': -1},
        {'markup_kind': 'fixed', 'markup_bps': None, 'markup_fixed': 1_000_001},
        {'markup_kind': 'fixed', 'markup_bps': 100, 'markup_fixed': 10},
    ):
        with pytest.raises(r115.PricingError):
            r115.calculate_retail(**{**base_kwargs, **bad_markup})

    # Retail overflow > 1_000_000 -> PRICE_OVERFLOW
    with pytest.raises(r115.PricingError) as exc_ovf:
        r115.calculate_retail(**{**base_kwargs, 'provider_amount': Decimal('200000'), 'conversion_num': 10})
    assert exc_ovf.value.code == 'PRICE_OVERFLOW'

    # Retail == 0 denied without free_route_approved=True, allowed with free_route_approved=True
    zero_kwargs = {**base_kwargs, 'provider_amount': Decimal('0'), 'markup_kind': 'fixed', 'markup_bps': None, 'markup_fixed': 0}
    with pytest.raises(r115.PricingError) as exc_zero:
        r115.calculate_retail(**zero_kwargs)
    assert exc_zero.value.code == 'ZERO_RETAIL_FORBIDDEN'
    free_ok = r115.calculate_retail(**{**zero_kwargs, 'free_route_approved': True})
    assert _retail(free_ok) == 0

    # FN02: Missing or expired FX for non-darkflow_token
    with pytest.raises(r115.PricingError) as exc_fx:
        r115.calculate_retail(**{**base_kwargs, 'fx_source': ''})
    assert exc_fx.value.code == 'FX_MISSING'
    with pytest.raises(r115.PricingError) as exc_fx_no_exp:
        r115.calculate_retail(**{**base_kwargs, 'fx_expires_at': None})
    assert exc_fx_no_exp.value.code == 'FX_MISSING'
    with pytest.raises(r115.PricingError) as exc_fx_exp:
        r115.calculate_retail(**{**base_kwargs, 'fx_expires_at': now - timedelta(seconds=1)})
    assert exc_fx_exp.value.code == 'RATE_STALE'

    # FN03: Cost freshness (missing both timestamps, expired valid_until, valid_until < observed, stale >15m)
    with pytest.raises(r115.PricingError) as exc_no_fresh:
        r115.calculate_retail(**{**base_kwargs, 'cost_observed_at': None, 'cost_valid_until': None})
    assert exc_no_fresh.value.code == 'RATE_STALE'
    with pytest.raises(r115.PricingError) as exc_exp_valid:
        r115.calculate_retail(**{
            **base_kwargs,
            'cost_observed_at': now - timedelta(minutes=5),
            'cost_valid_until': now - timedelta(seconds=1),
        })
    assert exc_exp_valid.value.code == 'RATE_STALE'
    with pytest.raises(r115.PricingError) as exc_exp_valid_only:
        r115.calculate_retail(**{
            **base_kwargs,
            'cost_observed_at': None,
            'cost_valid_until': now - timedelta(seconds=1),
        })
    assert exc_exp_valid_only.value.code == 'RATE_STALE'
    with pytest.raises(r115.PricingError) as exc_inv_order:
        r115.calculate_retail(**{**base_kwargs, 'cost_observed_at': now, 'cost_valid_until': now - timedelta(minutes=1)})
    assert exc_inv_order.value.code == 'VALIDATION_ERROR'
    stale_obs = now - timedelta(minutes=16)
    with pytest.raises(r115.PricingError) as exc_stale:
        r115.calculate_retail(**{**base_kwargs, 'cost_observed_at': stale_obs, 'cost_valid_until': None})
    assert exc_stale.value.code == 'RATE_STALE'
    valid_override = r115.calculate_retail(**{
        **base_kwargs,
        'cost_observed_at': stale_obs,
        'cost_valid_until': now + timedelta(minutes=5),
    })
    assert _retail(valid_override) == 11

    # DW01-A01: expected_source_unit / expected_source_currency mismatch -> UNIT_MISMATCH
    with pytest.raises(r115.PricingError) as exc_u_mis:
        r115.calculate_retail(**{**base_kwargs, 'expected_source_unit': 'EUR'})
    assert exc_u_mis.value.code == 'UNIT_MISMATCH'
    with pytest.raises(r115.PricingError) as exc_c_mis:
        r115.calculate_retail(**{**base_kwargs, 'expected_source_currency': 'EUR'})
    assert exc_c_mis.value.code == 'UNIT_MISMATCH'

    # DW01-A02: Canonical darkflow_token requires both unit & currency == darkflow_token and strict 1:1 ratio
    with pytest.raises(r115.PricingError) as exc_tok_cur:
        r115.calculate_retail(**{
            **base_kwargs, 'source_unit': BOT_TOKEN, 'source_currency': 'USD',
            'conversion_num': 1, 'conversion_den': 1,
        })
    assert exc_tok_cur.value.code == 'UNIT_MISMATCH'
    with pytest.raises(r115.PricingError) as exc_tok_unit:
        r115.calculate_retail(**{
            **base_kwargs, 'source_unit': 'USD', 'source_currency': BOT_TOKEN,
            'conversion_num': 1, 'conversion_den': 1,
        })
    assert exc_tok_unit.value.code == 'UNIT_MISMATCH'
    with pytest.raises(r115.PricingError) as exc_tok_ratio:
        r115.calculate_retail(**{
            **base_kwargs, 'source_unit': BOT_TOKEN, 'source_currency': BOT_TOKEN,
            'conversion_num': 2, 'conversion_den': 1, 'fx_source': '', 'fx_expires_at': None,
        })
    assert exc_tok_ratio.value.code == 'VALIDATION_ERROR'
    tok_ok = r115.calculate_retail(
        provider_amount=Decimal('5'),
        source_unit=BOT_TOKEN,
        source_currency=BOT_TOKEN,
        conversion_num=1,
        conversion_den=1,
        markup_kind='fixed',
        markup_fixed=2,
        cost_observed_at=now,
        now=now,
    )
    assert _retail(tok_ok) == 7


async def test_r115_01_provider_cost_unit_mismatch_and_migration_079_triggers(monkeypatch):
    """Verify DW01-A01 UNIT_MISMATCH fails closed before quote insert and DW01-A03 SQL triggers exist."""
    from pathlib import Path
    r115 = _require_r115()

    sql = (Path(__file__).resolve().parents[1] / 'migrations' / '079_r115_pricing_tariffs.sql').read_text(encoding='utf-8')
    for token in (
        'r115_require_approved_binding',
        'r115_protect_approved_binding',
        'approved_models_r115_binding_protect',
        "USING ERRCODE = '23503'",
        'r115_tariff_heads',
        'pricing_policy_versions',
        'r115_tariff_previews',
        'r115_tariff_audit',
        'task_price_quotes',
    ):
        assert token in sql

    binding_id = uuid4()
    user_id = uuid4()
    now = datetime.now(timezone.utc)
    tariff = {
        'id': uuid4(), 'binding_id': binding_id, 'revision': 1, 'state': 'published',
        'source_cost': Decimal('0.125'), 'source_currency': 'USD', 'source_unit': 'USD',
        'basis': 'request', 'conversion_num': 80, 'conversion_den': 1, 'conversion_revision': 'fx-1',
        'fx_source': 'cbr:test', 'fx_expires_at': now + timedelta(hours=1),
        'cost_observed_at': now, 'cost_valid_until': None,
        'markup_kind': 'percent', 'markup_bps': 500, 'markup_fixed': None,
        'retail_unit': BOT_TOKEN, 'rounding': 'CEILING', 'free_route_approved': False,
    }
    monkeypatch.setattr(r115, 'resolve_published_tariff', AsyncMock(return_value=dict(tariff)))

    inserted = []

    class FakeConn:
        def is_in_transaction(self):
            return False

        @asynccontextmanager
        async def transaction(self):
            yield

        async def execute(self, sql_text, *args):
            if 'INSERT INTO task_price_quotes' in sql_text:
                inserted.append(args[0])
            return 'OK'

        async def fetchval(self, sql_text, *args):
            if 'SELECT binding_id FROM approved_models' in sql_text:
                return binding_id
            return None

        async def fetchrow(self, sql_text, *args):
            return None

    class FakePool:
        @asynccontextmanager
        async def acquire(self):
            yield FakeConn()

    import elevenbot.financial_review as fr_mod
    import elevenbot.model_capabilities as cap_mod
    import elevenbot.r114_routing as r114_mod
    from elevenbot.core import Service

    monkeypatch.setattr(Service, 'authorize', AsyncMock(return_value=None))
    monkeypatch.setattr(fr_mod, 'require_economic_admission', AsyncMock(return_value=None))
    monkeypatch.setattr(r114_mod, 'enforce_launch_allowed', AsyncMock(return_value=None))
    monkeypatch.setattr(r114_mod, 'build_quote_routing_snapshot', AsyncMock(return_value={'binding_id': str(binding_id)}))
    monkeypatch.setattr(cap_mod, 'snapshot', AsyncMock(return_value=None))

    class WrongUnitAdapter:
        async def cost(self, req):
            return ProviderCost(Decimal('0.125'), 'EUR', True, 'fixture:api', '1 request')

    pricing = Pricing(FakePool(), Config(token='fixture'), {'fixture': WrongUnitAdapter()})
    req = Request('fixture', 'fixture/img', 'images.generate', 'Fixture', 'sunset')
    with pytest.raises(r115.PricingError) as exc:
        await pricing.quote(user_id, req)
    assert exc.value.code == 'UNIT_MISMATCH'
    assert inserted == []


# ---------------------------------------------------------------------------
# 2. Standalone Pricing.py Immutable Snapshot Unit Tests (Always Runnable)
# ---------------------------------------------------------------------------

async def test_r115_03_pricing_quote_insert_and_unexpired_confirm_immutability(monkeypatch):
    """Self-contained verification of Pricing.quote / insert / confirm_once R1-15 snapshot semantics."""
    binding_id = uuid4()
    tariff_v1_id = uuid4()
    tariff_v2_id = uuid4()
    user_id = uuid4()
    now = datetime.now(timezone.utc)

    current_tariff = {
        'id': tariff_v1_id,
        'binding_id': binding_id,
        'revision': 1,
        'state': 'published',
        'source_cost': Decimal('0.125'),
        'source_currency': 'USD',
        'source_unit': 'USD',
        'basis': 'request',
        'conversion_num': Decimal('80'),
        'conversion_den': Decimal('1'),
        'conversion_revision': 'fx-rev-1',
        'fx_source': 'cbr:2026-12-05',
        'fx_expires_at': now + timedelta(hours=1),
        'cost_observed_at': now,
        'cost_valid_until': None,
        'markup_kind': 'percent',
        'markup_bps': 500,
        'markup_fixed': None,
        'retail_unit': BOT_TOKEN,
        'rounding': 'CEILING',
        'free_route_approved': False,
    }

    # Provide minimal r115_pricing stub ONLY if not yet integrated in this isolated worktree.
    if 'elevenbot.r115_pricing' not in sys.modules:
        try:
            __import__('elevenbot.r115_pricing')
        except ImportError:
            stub = types.ModuleType('elevenbot.r115_pricing')
            stub.QUOTE_TTL_MINUTES = 10
            stub.UNKNOWN_PRICE_TEXT = 'Цена недоступна. Запуск закрыт.'

            def _stub_calc(**kw):
                from fractions import Fraction
                from math import ceil
                amt = Fraction(Decimal(str(kw['provider_amount'])))
                base = amt * Fraction(int(kw['conversion_num']), int(kw['conversion_den']))
                if kw['markup_kind'] == 'percent':
                    mk = base * Fraction(int(kw['markup_bps']), 10000)
                else:
                    mk = Fraction(int(kw['markup_fixed']))
                total = ceil(base + mk)
                return {'retail_units': total, 'total': str(total), 'base': str(float(base)), 'markup': str(float(mk))}

            async def _stub_resolve(conn, bid):
                return dict(current_tariff) if str(bid) == str(binding_id) else None

            stub.calculate_retail = _stub_calc
            stub.resolve_published_tariff = _stub_resolve
            stub.compute_input_hash = lambda req: 'a' * 64
            monkeypatch.setitem(sys.modules, 'elevenbot.r115_pricing', stub)
    else:
        import elevenbot.r115_pricing as r115_mod
        monkeypatch.setattr(r115_mod, 'resolve_published_tariff', AsyncMock(side_effect=lambda conn, bid: dict(current_tariff)))

    quotes_store = {}
    pinned_store = []

    class FakeConn:
        def is_in_transaction(self):
            return False

        @asynccontextmanager
        async def transaction(self):
            yield

        async def execute(self, sql, *args):
            if 'INSERT INTO task_price_quotes' in sql and 'snapshot_schema_version' in sql:
                qid = args[0]
                quotes_store[qid] = {
                    'id': qid,
                    'user_id': args[1],
                    'request': args[5],
                    'price': args[6],
                    'ttl_minutes': args[7],
                    'binding_id': args[8],
                    'tariff_version_id': args[12],
                    'input_hash': args[13],
                    'retail_units': args[14],
                    'unit': args[15],
                    'source_cost': args[16],
                    'source_currency': args[17],
                    'source_unit': args[18],
                    'snapshot_schema_version': 1,
                    'state': 'pending',
                    'expired': False,
                }
            elif "UPDATE task_price_quotes SET state='superseded'" in sql and len(args) == 1:
                if args[0] in quotes_store:
                    quotes_store[args[0]]['state'] = 'superseded'
            elif "UPDATE task_price_quotes SET state='superseded'" in sql and 'snapshot_schema_version IS NULL' in sql:
                for row in quotes_store.values():
                    if row['user_id'] == args[0] and row['state'] == 'pending' and row['snapshot_schema_version'] is None:
                        row['state'] = 'superseded'
            elif "UPDATE task_price_quotes SET state='accepted'" in sql:
                quotes_store[args[0]]['state'] = 'accepted'
            return 'OK'

        async def fetchval(self, sql, *args):
            if 'SELECT binding_id FROM approved_models' in sql:
                return binding_id
            return None

        async def fetchrow(self, sql, *args):
            if 'FROM task_ruble_equivalent' in sql:
                return None
            if 'FROM task_price_quotes' in sql:
                row = quotes_store.get(args[0])
                if not row or row['user_id'] != args[1] or row['state'] != 'pending':
                    return None
                return {
                    'request': row['request'],
                    'price': row['price'],
                    'expired': row['expired'],
                    'snapshot_schema_version': row['snapshot_schema_version'],
                }
            return None

    class FakePool:
        @asynccontextmanager
        async def acquire(self):
            yield FakeConn()

    import elevenbot.financial_review as fr_mod
    import elevenbot.model_capabilities as cap_mod
    import elevenbot.r114_routing as r114_mod
    from elevenbot.core import Service

    monkeypatch.setattr(Service, 'authorize', AsyncMock(return_value=None))
    monkeypatch.setattr(Service, 'reserve_interaction_on', AsyncMock(return_value=True))
    monkeypatch.setattr(fr_mod, 'require_economic_admission', AsyncMock(return_value=None))
    monkeypatch.setattr(r114_mod, 'enforce_launch_allowed', AsyncMock(return_value=None))
    monkeypatch.setattr(r114_mod, 'build_quote_routing_snapshot', AsyncMock(return_value={
        'binding_id': str(binding_id), 'category': 'image', 'route_id': None,
        'route_revision': 1, 'provider_config_version': None, 'selection_reason': 'deterministic_priority',
        'allow_paid_fallback_after_unknown': False,
    }))
    monkeypatch.setattr(r114_mod, 'pin_job_snapshot', AsyncMock(side_effect=lambda c, q: pinned_store.append(q.id)))
    monkeypatch.setattr(cap_mod, 'snapshot', AsyncMock(return_value=None))

    cost_calls = []

    class FakeAdapter:
        async def cost(self, req):
            cost_calls.append(req.model)
            raise NoProviderPrice()

    pricing = Pricing(FakePool(), Config(token='fixture'), {'fixture': FakeAdapter()})
    req = Request('fixture', 'fixture/img', 'images.generate', 'Fixture', 'sunset')

    # 1. Create Quote A under Tariff N (FE01 = 11 tokens), verify additive snapshot columns + 10m TTL.
    quote_a = await pricing.quote(user_id, req)
    assert quote_a.price['total'] == '11'
    assert quote_a.price['retail_units'] == 11
    assert quote_a.price['rounding'] == 'CEILING'
    assert quote_a.price['unit'] == BOT_TOKEN
    assert quote_a.price['tariff_version_id'] == str(tariff_v1_id)
    stored_a = quotes_store[quote_a.id]
    assert stored_a['snapshot_schema_version'] == 1
    assert stored_a['ttl_minutes'] == 10
    assert stored_a['retail_units'] == 11
    assert stored_a['unit'] == BOT_TOKEN
    assert stored_a['tariff_version_id'] == tariff_v1_id
    assert stored_a['binding_id'] == binding_id
    assert len(cost_calls) == 1

    # 2. Mutate current published tariff to N+1 (retail = 25), then create Quote B for the SAME user & binding!
    current_tariff.update(id=tariff_v2_id, revision=2, markup_kind='fixed', markup_bps=None, markup_fixed=15)
    quote_b = await pricing.quote(user_id, req)
    assert quote_b.price['total'] == '25'
    # DW01-A04: Creating Quote B for the SAME user & binding MUST NOT supersede unexpired immutable Quote A!
    assert quotes_store[quote_a.id]['state'] == 'pending'

    # 3. Confirm unexpired Quote A -> MUST accept at EXACT immutable 11 without repricing or calling provider cost!
    prepared_totals = []

    async def prepare(conn, q):
        prepared_totals.append(q.price['total'])

    cost_calls_before_confirm = len(cost_calls)
    accepted, ok = await pricing.confirm(user_id, quote_a.id, 1001, prepare)
    assert ok is True
    assert accepted.id == quote_a.id
    assert accepted.price['total'] == '11'
    assert accepted.price['tariff_version_id'] == str(tariff_v1_id)
    assert prepared_totals == ['11']
    assert len(cost_calls) == cost_calls_before_confirm  # No repricing cost lookup on unexpired R1-15 quote!
    assert pinned_store == [quote_a.id]

    # 4. Expire Quote B, then change tariff to N+2 (retail = 30).
    quotes_store[quote_b.id]['expired'] = True
    current_tariff.update(id=uuid4(), revision=3, markup_fixed=20)

    # 5. Confirm expired Quote B -> supersedes Quote B and returns replacement Quote C at 30 with ok=False!
    replacement, ok_b = await pricing.confirm(user_id, quote_b.id, 1002, prepare)
    assert ok_b is False
    assert quotes_store[quote_b.id]['state'] == 'superseded'
    assert replacement.id != quote_b.id
    assert replacement.price['total'] == '30'
    assert prepared_totals == ['11']  # Replacement did not reserve or prepare!


# ---------------------------------------------------------------------------
# 3. HTTP / Route Contract Tests (API48, API49, API50, API51, API59-61)
# ---------------------------------------------------------------------------

async def test_r115_http_routes_api48_to_api61_and_tampered_total_rejected(monkeypatch):
    r115 = _require_r115()
    http_mod = _require_r115_http()

    actor_id = uuid4()
    other_id = uuid4()
    bid = str(uuid4())
    qid = str(uuid4())
    ver_id = str(uuid4())
    prev_id = str(uuid4())

    class FakeConn:
        async def execute(self, *args, **kwargs):
            return 'OK'

        @asynccontextmanager
        async def transaction(self):
            yield

    class FakePool:
        @asynccontextmanager
        async def acquire(self):
            yield FakeConn()

    async def fake_account(request, conn=None):
        auth = request.headers.get('Authorization', '')
        if not auth.startswith('Bearer '):
            raise web.HTTPUnauthorized()
        return actor_id if auth.endswith('a' * 43) else other_id

    import elevenbot.admin_authority as auth_mod

    async def fake_caps(conn, user, lock=True):
        return {'role': 'ADMIN', 'capabilities': ['settings.visibility'], 'protected_owner': True} if user == actor_id else None

    monkeypatch.setattr(auth_mod, 'current_capabilities', fake_caps)
    monkeypatch.setattr(r115, 'get_quote_dto', AsyncMock(side_effect=lambda c, u, q: (
        {'id': str(q), 'retail_units': 11, 'unit': BOT_TOKEN, 'state': 'pending'}
        if u == actor_id else (_ for _ in ()).throw(r115.PricingError('NOT_FOUND', 'Not found', 404))
    )))
    monkeypatch.setattr(r115, 'cancel_quote', AsyncMock(side_effect=[
        {'id': qid, 'state': 'cancelled'},
        r115.PricingError('CANCEL_NOT_ALLOWED', 'Already accepted', 409),
    ]))
    monkeypatch.setattr(r115, 'list_tariffs', AsyncMock(return_value={'items': [{'binding_id': bid, 'retail_units': 11}], 'next_cursor': None}))
    monkeypatch.setattr(r115, 'get_tariff', AsyncMock(return_value={'binding_id': bid, 'revision': '1', 'price_available': True}))
    monkeypatch.setattr(r115, 'save_tariff_draft', AsyncMock(return_value={'binding_id': bid, 'revision': '2', 'draft_version': ver_id}))
    monkeypatch.setattr(r115, 'preview_tariff', AsyncMock(return_value={'preview_id': prev_id, 'fingerprint': 'f' * 64, 'retail_units': 15}))
    monkeypatch.setattr(r115, 'publish_tariff', AsyncMock(return_value={'binding_id': bid, 'revision': '3', 'published_version': ver_id}))
    monkeypatch.setattr(r115, 'rollback_tariff', AsyncMock(return_value={'binding_id': bid, 'revision': '4', 'published_version': str(uuid4())}))
    monkeypatch.setattr(r115, 'list_tariff_versions', AsyncMock(return_value={'items': [], 'audit': [], 'next_cursor': None}))

    app = web.Application()
    http_mod.register_r115_tariffs(app, FakePool(), Config(token='fixture'), fake_account)

    async with TestClient(TestServer(app)) as client:
        # API48: owner succeeds, foreign user gets 404, unauthenticated gets 401
        r_unauth = await client.get(f'/api/v1/quotes/{qid}')
        assert r_unauth.status == 401
        r_owner = await client.get(f'/api/v1/quotes/{qid}', headers=ADMIN)
        assert r_owner.status == 200
        r_other = await client.get(f'/api/v1/quotes/{qid}', headers=USER)
        assert r_other.status == 404

        # API49: cancel pending -> 200, cancel accepted -> 409
        r_c1 = await client.post(f'/api/v1/quotes/{qid}/cancel', headers=ADMIN)
        assert r_c1.status == 200
        r_c2 = await client.post(f'/api/v1/quotes/{qid}/cancel', headers=ADMIN)
        assert r_c2.status == 409

        # API50: admin tariffs list/get, non-admin -> 403
        assert (await client.get('/api/v1/admin/tariffs', headers=USER)).status == 403
        assert (await client.get('/api/v1/admin/tariffs', headers=ADMIN)).status == 200
        assert (await client.get(f'/api/v1/admin/tariffs/{bid}', headers=ADMIN)).status == 200

        # Client tampered total/retail_units rejected with 422 on draft/preview
        tampered = {
            'source_cost': '0.125', 'source_currency': 'USD', 'source_unit': 'USD',
            'conversion_num': 80, 'conversion_den': 1, 'conversion_revision': 'fx-1',
            'markup_kind': 'percent', 'markup_bps': 500, 'expected_revision': '1',
            'reason': 'tamper', 'retail_units': 1, 'total': '1',
        }
        r_tamper = await client.post(
            f'/api/v1/admin/tariffs/{bid}/draft',
            json=tampered,
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
        )
        assert r_tamper.status == 422

        # API51, API59, API60, API61
        r_prev = await client.post(
            f'/api/v1/admin/tariffs/{bid}/preview',
            json={'draft_version': ver_id, 'expected_revision': '2'},
            headers=ADMIN,
        )
        assert r_prev.status == 200
        r_pub = await client.post(
            f'/api/v1/admin/tariffs/{bid}/publish',
            json={'preview_id': prev_id, 'fingerprint': 'f' * 64, 'expected_revision': '2', 'reason': 'publish'},
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
        )
        assert r_pub.status == 200
        r_rb = await client.post(
            f'/api/v1/admin/tariffs/{bid}/rollback',
            json={'source_version': ver_id, 'expected_revision': '3', 'reason': 'rollback'},
            headers={**ADMIN, 'Idempotency-Key': str(uuid4())},
        )
        assert r_rb.status == 200
        r_vers = await client.get(f'/api/v1/admin/tariffs/{bid}/versions', headers=ADMIN)
        assert r_vers.status == 200


# ---------------------------------------------------------------------------
# 4. Disposable PostgreSQL End-to-End Tests (Skipped Locally If No PG; Run in CI)
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r115_pg_mandatory_e2e_tariff_n_quote_a_publish_n1_quote_b_confirm_a_rollback_n2_library_price(env, confirmed_credit):
    """Full AC15 same-user same-binding E2E:
    Tariff N (11) -> Quote A (owner, 11) -> Publish N+1 (25, 0 ledger) -> Quote B (owner, same binding, 25)
    -> Quote A stays pending (11) -> Confirm A (owner, capture 11) -> duplicate Confirm A rejected
    -> explicit cancel Quote B -> confirm B rejected -> Rollback N+2 -> Quote C (11) -> expire Quote C
    -> library_work price == 11.
    """
    r115 = _require_r115()
    pool, cfg, svc, owner = env
    await confirmed_credit(pool, cfg, owner, 500)
    await pool.execute("INSERT INTO approved_models VALUES('fixture','fixture/r115-img','images.generate','R115 Img')")
    bid = await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='fixture' AND model_id='fixture/r115-img' AND operation='images.generate'"
    )
    now = datetime.now(timezone.utc)
    future = now + timedelta(hours=2)

    async def publish_new(expected_rev, *, source_cost, conv_num, conv_den, markup_kind, markup_bps=None, markup_fixed=None, reason='pub'):
        draft_body = {
            'source_cost': str(source_cost),
            'source_currency': 'USD',
            'source_unit': 'USD',
            'basis': 'request',
            'conversion_num': conv_num,
            'conversion_den': conv_den,
            'conversion_revision': f'fx-{expected_rev}',
            'fx_source': 'cbr:fixture',
            'fx_expires_at': future.isoformat(),
            'cost_observed_at': now.isoformat(),
            'markup_kind': markup_kind,
            'markup_bps': markup_bps,
            'markup_fixed': markup_fixed,
            'expected_revision': str(expected_rev),
            'reason': reason,
        }
        async with pool.acquire() as conn, conn.transaction():
            d = await r115.save_tariff_draft(conn, owner, bid, draft_body, uuid4())
            p = await r115.preview_tariff(conn, owner, bid, {'draft_version': d['draft_version'], 'expected_revision': d['revision']})
            pub = await r115.publish_tariff(conn, owner, bid, {
                'preview_id': p['preview_id'],
                'fingerprint': p['fingerprint'],
                'expected_revision': d['revision'],
                'reason': reason,
            }, uuid4())
            return pub

    # 1. Publish Tariff N: FE01 -> 0.125 * 80 + 500 bps = 11 tokens
    pub_n = await publish_new(0, source_cost='0.125', conv_num=80, conv_den=1, markup_kind='percent', markup_bps=500, reason='Tariff N')
    assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0

    posts = []

    def respond(req):
        posts.append(req.url.path)
        return httpx.Response(200, json={'answer': 'ok'})

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(respond)) as http:
        app = app_with_fixture(pool, cfg, Bot(), http)
        app.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        adapter = app.providers.launches['fixture']
        png_bytes = b'\x89PNG\r\n\x1a\nr115-e2e-work'

        async def img_prepare(conn, user, external, quote, update_id):
            return None

        async def img_run(user, quote, update_id, prepared, on_accepted):
            posts.append(f'/gen/{quote.id}')
            wid = uuid4()
            await pool.execute(
                "INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename,created_at) "
                "VALUES($1,$2,$3,$4,$5,$6,'result.png',now())",
                wid, update_id, user, quote.request.model, quote.request.prompt, png_bytes,
            )
            return wid

        adapter.prepare = img_prepare
        adapter.run = img_run

        req = Request('fixture', 'fixture/r115-img', 'images.generate', 'R115 Img', 'alpine lake')

        # 2. Quote A (owner, 11) under Tariff N, 0 reserve, all additive columns populated
        quote_a = await app.pricing.quote(owner, req)
        assert quote_a.price['total'] == '11'
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0
        q_row = await pool.fetchrow(
            'SELECT binding_id, tariff_version_id, retail_units, unit, input_hash, snapshot_schema_version, created_at, expires_at '
            'FROM task_price_quotes WHERE id=$1',
            quote_a.id,
        )
        assert q_row['binding_id'] == bid
        assert str(q_row['tariff_version_id']) == str(pub_n['published_version'])
        assert q_row['retail_units'] == 11 and q_row['unit'] == BOT_TOKEN
        assert q_row['input_hash'] and q_row['snapshot_schema_version'] == 1
        assert timedelta(minutes=9) <= (q_row['expires_at'] - q_row['created_at']) <= timedelta(minutes=11)

        # 3. Publish Tariff N+1 (25), 0 ledger mutation
        pub_n1 = await publish_new(
            int(pub_n['revision']), source_cost='0.125', conv_num=80, conv_den=1,
            markup_kind='fixed', markup_fixed=15, reason='Tariff N+1',
        )
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0

        # 4. Quote B (SAME owner, SAME binding_id) under Tariff N+1 -> 25 tokens
        quote_b = await app.pricing.quote(owner, req)
        assert quote_b.price['total'] == '25'

        # 5. Quote A MUST remain pending at immutable 11 (NOT superseded by Quote B!)
        qa_state = await pool.fetchrow('SELECT state, retail_units FROM task_price_quotes WHERE id=$1', quote_a.id)
        assert qa_state['state'] == 'pending' and qa_state['retail_units'] == 11

        # 6. Confirm unexpired Quote A (owner) -> captures exact immutable 11 (NOT 25)!
        accepted_a, ok_a, work_a = await app.launch.confirm(
            owner, 100, quote_a.id, 8801, progress=lambda _: nullcontext(), background=None,
        )
        assert ok_a is True and accepted_a.price['total'] == '11' and work_a is not None
        assert await pool.fetchval("SELECT -dr FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", quote_a.id) == 11

        # 7. Duplicate Confirm A rejected with 0 additional reserve/capture!
        with pytest.raises(Rejected):
            await app.launch.confirm(owner, 100, quote_a.id, 8809, progress=lambda _: nullcontext(), background=None)
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", quote_a.id) == 1
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", quote_a.id) == 1

        # 8. Explicit cancel of Quote B -> cancelled, confirm Quote B rejected with 0 reserve!
        async with pool.acquire() as conn, conn.transaction():
            cancelled_b = await r115.cancel_quote(conn, owner, quote_b.id)
        assert cancelled_b['state'] == 'cancelled'
        with pytest.raises(Rejected):
            await app.launch.confirm(owner, 100, quote_b.id, 8810, progress=lambda _: nullcontext(), background=None)
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1", quote_b.id) == 0

        # 9. Rollback N+2 to Tariff N -> new published revision referencing rollback_of=N!
        async with pool.acquire() as conn, conn.transaction():
            rb = await r115.rollback_tariff(conn, owner, bid, {
                'source_version': pub_n['published_version'],
                'expected_revision': pub_n1['revision'],
                'reason': 'Rollback to N',
            }, uuid4())
        assert rb['published_version'] not in (pub_n['published_version'], pub_n1['published_version'])

        # 10. Quote C (owner) after rollback uses restored Tariff N (11 tokens); expire Quote C -> replacement at 30
        quote_c = await app.pricing.quote(owner, req)
        assert quote_c.price['total'] == '11'
        await pool.execute("UPDATE task_price_quotes SET expires_at=now()-interval '1 second' WHERE id=$1", quote_c.id)
        await publish_new(
            int(rb['revision']), source_cost='0.125', conv_num=80, conv_den=1,
            markup_kind='fixed', markup_fixed=20, reason='Tariff N+3',
        )
        replaced, ok_c = await app.pricing.confirm(owner, quote_c.id, 8802, AsyncMock())
        assert ok_c is False and replaced.price['total'] == '30'

        # 11. Historical r106_library price for work_a remains exact 11 after later tariff changes/rollbacks!
        work_dto = await svc.library_work(owner, 'image', str(work_a))
        assert work_dto['price']['amount'] == '11'


@_SKIP_NO_PG
async def test_r115_pg_unit_mismatch_blocks_before_quote_and_reserve(env, confirmed_credit):
    """DW01-A01 PG: provider cost unit mismatch fails closed before quote insert or ledger reserve."""
    r115 = _require_r115()
    pool, cfg, svc, owner = env
    await confirmed_credit(pool, cfg, owner, 500)
    await pool.execute("INSERT INTO approved_models VALUES('fixture','fixture/r115-um','images.generate','R115 UM')")
    bid = await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='fixture' AND model_id='fixture/r115-um' AND operation='images.generate'"
    )
    now = datetime.now(timezone.utc)
    future = now + timedelta(hours=2)
    async with pool.acquire() as conn, conn.transaction():
        d = await r115.save_tariff_draft(conn, owner, bid, {
            'source_cost': '0.125', 'source_currency': 'USD', 'source_unit': 'USD',
            'basis': 'request', 'conversion_num': 80, 'conversion_den': 1, 'conversion_revision': 'fx-um',
            'fx_source': 'cbr:um', 'fx_expires_at': future.isoformat(), 'cost_observed_at': now.isoformat(),
            'markup_kind': 'percent', 'markup_bps': 500, 'markup_fixed': None,
            'expected_revision': '0', 'reason': 'USD tariff',
        }, uuid4())
        p = await r115.preview_tariff(conn, owner, bid, {'draft_version': d['draft_version'], 'expected_revision': d['revision']})
        await r115.publish_tariff(conn, owner, bid, {
            'preview_id': p['preview_id'], 'fingerprint': p['fingerprint'],
            'expected_revision': d['revision'], 'reason': 'USD tariff publish',
        }, uuid4())

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        app = app_with_fixture(pool, cfg, Bot(), http)
        app.pricing.adapters['fixture'].cost = AsyncMock(
            return_value=ProviderCost(Decimal('0.125'), 'EUR', True, 'fixture:live', '1 request'),
        )
        req = Request('fixture', 'fixture/r115-um', 'images.generate', 'R115 UM', 'hello')
        with pytest.raises(r115.PricingError) as exc:
            await app.pricing.quote(owner, req)
        assert exc.value.code == 'UNIT_MISMATCH'
        assert await pool.fetchval("SELECT count(*) FROM task_price_quotes WHERE model_id='fixture/r115-um'") == 0
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0


@_SKIP_NO_PG
async def test_r115_pg_binding_referential_integrity_triggers(env):
    """DW01-A03 PG: DB triggers enforce approved_models(binding_id) integrity on all 5 R1-15 tables."""
    r115 = _require_r115()
    pool, cfg, svc, owner = env
    ghost_bid = uuid4()

    # Nonexistent binding_id rejected with ForeignKeyViolationError (23503) on direct SQL INSERT
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await pool.execute('INSERT INTO r115_tariff_heads(binding_id, revision) VALUES($1, 0)', ghost_bid)
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await pool.execute(
            """INSERT INTO pricing_policy_versions(
                   id, binding_id, revision, state, source_cost, source_currency, source_unit,
                   conversion_num, conversion_den, conversion_revision, markup_kind, markup_fixed,
                   actor_id, reason, config_hash)
               VALUES($1,$2,1,'draft',1,'darkflow_token','darkflow_token',1,1,'1','fixed',0,$3,'ghost','h')""",
            uuid4(), ghost_bid, owner,
        )
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await pool.execute(
            """INSERT INTO r115_tariff_audit(id, binding_id, revision, actor_id, action, reason)
               VALUES($1,$2,1,$3,'tariff.draft_saved','ghost')""",
            uuid4(), ghost_bid, owner,
        )
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await pool.execute(
            """INSERT INTO task_price_quotes(id, user_id, provider, model_id, operation, request, price, binding_id)
               VALUES($1,$2,'fixture','ghost','images.generate','{}'::jsonb,'{}'::jsonb,$3)""",
            uuid4(), owner, ghost_bid,
        )

    # Create valid model + tariff head/version, then verify DELETE and UPDATE binding_id on approved_models raise 23503!
    await pool.execute("INSERT INTO approved_models VALUES('fixture','fixture/r115-fk','images.generate','R115 FK')")
    bid = await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='fixture' AND model_id='fixture/r115-fk' AND operation='images.generate'"
    )
    now = datetime.now(timezone.utc)
    async with pool.acquire() as conn, conn.transaction():
        d = await r115.save_tariff_draft(conn, owner, bid, {
            'source_cost': '1', 'source_currency': BOT_TOKEN, 'source_unit': BOT_TOKEN,
            'basis': 'request', 'conversion_num': 1, 'conversion_den': 1, 'conversion_revision': '1',
            'fx_source': '', 'fx_expires_at': None, 'cost_observed_at': now.isoformat(),
            'markup_kind': 'fixed', 'markup_bps': None, 'markup_fixed': 1,
            'expected_revision': '0', 'reason': 'FK guard seed',
        }, uuid4())
    assert await pool.fetchval('SELECT count(*) FROM r115_tariff_heads WHERE binding_id=$1', bid) == 1
    # Nonexistent binding_id in r115_tariff_previews also rejected with 23503
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await pool.execute(
            """INSERT INTO r115_tariff_previews(id, binding_id, version_id, head_revision, fingerprint, actor_id, result)
               VALUES($1,$2,$3,1,'fp',$4,'{}'::jsonb)""",
            uuid4(), ghost_bid, UUID(d['draft_version']), owner,
        )

    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await pool.execute("DELETE FROM approved_models WHERE binding_id=$1", bid)
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await pool.execute("UPDATE approved_models SET binding_id=$2 WHERE binding_id=$1", bid, uuid4())


@_SKIP_NO_PG
async def test_r115_pg_cas_role_revoke_disabled_route_concurrency_and_settlement(env, confirmed_credit):
    from elevenbot.admin_authority import mutate_admin
    r115 = _require_r115()
    pool, cfg, svc, owner = env
    second_admin = await svc.identity(101)
    await svc.accept(second_admin)
    await confirmed_credit(pool, cfg, owner, 500)

    await pool.execute("INSERT INTO approved_models VALUES('fixture','fixture/r115-guard','images.generate','R115 Guard')")
    bid = await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='fixture' AND model_id='fixture/r115-guard' AND operation='images.generate'"
    )
    now = datetime.now(timezone.utc)
    future = now + timedelta(hours=2)

    async with pool.acquire() as conn:
        await mutate_admin(conn, actor=owner, telegram_id=101, enabled=True, expected_revision=0, operation_id=uuid4(), reason='grant')

    # Save draft & preview as second_admin, then revoke role BEFORE publish -> FORBIDDEN!
    draft_payload = {
        'source_cost': '1', 'source_currency': BOT_TOKEN, 'source_unit': BOT_TOKEN,
        'basis': 'request', 'conversion_num': 1, 'conversion_den': 1, 'conversion_revision': '1',
        'fx_source': '', 'fx_expires_at': None, 'cost_observed_at': now.isoformat(),
        'markup_kind': 'fixed', 'markup_bps': None, 'markup_fixed': 9,
        'expected_revision': '0', 'reason': 'Draft by admin 101',
    }
    async with pool.acquire() as conn, conn.transaction():
        d = await r115.save_tariff_draft(conn, second_admin, bid, draft_payload, uuid4())
        p = await r115.preview_tariff(conn, second_admin, bid, {'draft_version': d['draft_version'], 'expected_revision': d['revision']})

    # Stale CAS revision -> REVISION_CONFLICT
    with pytest.raises(r115.PricingError) as exc_cas:
        async with pool.acquire() as conn, conn.transaction():
            await r115.publish_tariff(conn, second_admin, bid, {
                'preview_id': p['preview_id'], 'fingerprint': p['fingerprint'],
                'expected_revision': '0', 'reason': 'Stale CAS',
            }, uuid4())
    assert exc_cas.value.code == 'REVISION_CONFLICT'

    # Revoke admin 101 -> publish denied!
    async with pool.acquire() as conn:
        await mutate_admin(conn, actor=owner, telegram_id=101, enabled=False, expected_revision=1, operation_id=uuid4(), reason='revoke')
    with pytest.raises(r115.PricingError) as exc_revoked:
        async with pool.acquire() as conn, conn.transaction():
            await r115.publish_tariff(conn, second_admin, bid, {
                'preview_id': p['preview_id'], 'fingerprint': p['fingerprint'],
                'expected_revision': d['revision'], 'reason': 'After revoke',
            }, uuid4())
    assert exc_revoked.value.code == 'FORBIDDEN'

    # Owner publishes cleanly (retail = 10)
    async with pool.acquire() as conn, conn.transaction():
        p_owner = await r115.preview_tariff(conn, owner, bid, {'draft_version': d['draft_version'], 'expected_revision': d['revision']})
        await r115.publish_tariff(conn, owner, bid, {
            'preview_id': p_owner['preview_id'], 'fingerprint': p_owner['fingerprint'],
            'expected_revision': d['revision'], 'reason': 'Owner publish',
        }, uuid4())

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        app = app_with_fixture(pool, cfg, Bot(), http)
        app.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        adapter = app.providers.launches['fixture']
        adapter.prepare = AsyncMock(return_value=None)
        req = Request('fixture', 'fixture/r115-guard', 'images.generate', 'R115 Guard', 'prompt')

        # 1. Disabled studio BEFORE confirm -> rejected with 0 reserve!
        q_dis = await app.pricing.quote(owner, req)
        await pool.execute("UPDATE r114_studio_route_heads SET enabled=false WHERE category='image'")
        with pytest.raises(Rejected):
            await app.launch.confirm(owner, 100, q_dis.id, 9001, progress=lambda _: nullcontext(), background=None)
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1", q_dis.id) == 0
        await pool.execute("UPDATE r114_studio_route_heads SET enabled=true WHERE category='image'")

        # 2. Definite failure (ProviderRefused) -> rejected + task_release, full wallet conservation!
        q_ref = await app.pricing.quote(owner, req)
        adapter.run = AsyncMock(side_effect=ProviderRefused('provider rejected'))
        with pytest.raises(ProviderRefused):
            await app.launch.confirm(owner, 100, q_ref.id, 9002, progress=lambda _: nullcontext(), background=None)
        assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', q_ref.id) == 'rejected'
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q_ref.id) == 1
        assert (await app.svc.wallet(owner))['available'] == 500 and (await app.svc.wallet(owner))['reserved'] == 0

        # 3. UnknownOutcome -> uncertain, reserve HELD, zero paid retry/fallback!
        q_unk = await app.pricing.quote(owner, req)
        unk_calls = []

        async def run_unknown(*args, **kwargs):
            unk_calls.append(1)
            raise UnknownOutcome('timeout after dispatch')

        adapter.run = run_unknown
        with pytest.raises(UnknownOutcome):
            await app.launch.confirm(owner, 100, q_unk.id, 9003, progress=lambda _: nullcontext(), background=None)
        assert len(unk_calls) == 1
        assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', q_unk.id) == 'uncertain'
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind IN ('task_capture','task_release')", q_unk.id) == 0
        assert (await app.svc.wallet(owner))['available'] == 490 and (await app.svc.wallet(owner))['reserved'] == 10

        # 4. Concurrent duplicate confirm -> exactly 1 accepted, 1 reserve, 1 capture!
        q_dup = await app.pricing.quote(owner, req)
        dup_calls = []

        async def run_ok(*args, **kwargs):
            dup_calls.append(1)
            return 'done'

        adapter.run = run_ok
        results = await asyncio.gather(
            app.launch.confirm(owner, 100, q_dup.id, 9004, progress=lambda _: nullcontext(), background=None),
            app.launch.confirm(owner, 100, q_dup.id, 9005, progress=lambda _: nullcontext(), background=None),
            return_exceptions=True,
        )
        assert sum(isinstance(r, Exception) for r in results) == 1
        assert len(dup_calls) == 1
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q_dup.id) == 1
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", q_dup.id) == 1
        assert await svc.reconcile() == 0
