"""Durable external top-ups using the shared wallets and immutable ledger."""

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from math import ceil
from uuid import UUID, uuid4

from aiogram.exceptions import TelegramRetryAfter

from .core import Rejected, Service, uid
from .platega import PlategaClient, PlategaConfig, PaymentInvalid, PaymentUnknown, kopecks
from .pricing import display

LOG = logging.getLogger(__name__)
STATES = {'PENDING','CONFIRMED','CANCELED','DISPUTED','PARTIALLY_REFUNDED','CHARGEBACKED'}
ZERO_GATEWAYS_MESSAGE = 'На данный момент пополнения не принимаются'
ORDER_LEGACY = """SELECT p.*,t.chat_id,t.mode,t.state,t.rate_tokens,t.rate_rubles,t.expires_at,t.merchant_id,
 t.returned_minor,t.returned_tokens,t.notice_state,t.last_error,t.next_check_at
 FROM payments p JOIN topup_orders t ON t.payment_id=p.id"""
ORDER = """SELECT p.*,t.chat_id,t.mode,t.state,t.rate_tokens,t.rate_rubles,t.expires_at,t.merchant_id,
 t.returned_minor,t.returned_tokens,t.notice_state,t.last_error,t.next_check_at,
 t.gateway_id,t.gateway_version_id,t.preset_id,t.preset_revision,t.selector_kind
 FROM payments p JOIN topup_orders t ON t.payment_id=p.id"""


def _import_r119():
    try:
        from . import r119_gateways
        return r119_gateways
    except ImportError:
        return None


def _import_r123():
    try:
        from . import r123_notifications
        return r123_notifications
    except ImportError:
        return None


def _import_r118():
    try:
        from . import r118_referrals
        return r118_referrals
    except ImportError:
        return None


async def _lock_topup_settlement_order(conn, payer_user_id, mode):
    """Canonical FINANCE_CONTRACT lock order:
    1) referral_policy_heads FOR SHARE
    2) referral_settlement advisory lock (921181, 52)
    3) wallets in ascending (user_id, mode) order (payer + referrer if attributed)
    Call BEFORE locking payments/topup_orders to guarantee zero deadlocks.
    """
    r118 = _import_r118()
    if r118 is not None and hasattr(r118, 'lock_credit_settlement_boundary'):
        try:
            async with conn.transaction():
                info = await r118.lock_credit_settlement_boundary(conn, payer_user_id, mode=mode)
                return r118, info.get('referrer_id') if isinstance(info, dict) else None
        except Exception as exc:
            if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
                raise

    if r118 is not None and hasattr(r118, 'lock_referral_policy_for_credit'):
        try:
            async with conn.transaction():
                await r118.lock_referral_policy_for_credit(conn)
        except Exception as exc:
            if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
                raise
    else:
        try:
            async with conn.transaction():
                await conn.fetchval("SELECT revision FROM referral_policy_heads WHERE id='default' FOR SHARE")
        except Exception as exc:
            if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
                raise

    from .referral_rewards import lock_referral_settlement
    await lock_referral_settlement(conn)

    referrer_id = await conn.fetchval(
        'SELECT referrer_id FROM referral_attributions WHERE user_id=$1',
        payer_user_id,
    )
    wallet_keys = [(payer_user_id, mode)]
    if mode == 'live' and referrer_id is not None and referrer_id != payer_user_id:
        wallet_keys.append((referrer_id, 'live'))
    for w_user, w_mode in sorted(wallet_keys, key=lambda pair: (str(pair[0]), pair[1])):
        await conn.fetchrow(
            'SELECT * FROM wallets WHERE user_id=$1 AND mode=$2 FOR UPDATE',
            w_user, w_mode,
        )
    return r118, referrer_id


def _row_get(row, key, default=None):
    if row is None:
        return default
    if hasattr(row, 'get'):
        return row.get(key, default)
    try:
        return row[key] if key in row else default
    except (KeyError, TypeError):
        return default


def _gateway_error(r119, code, message, status=409):
    if r119 is not None and hasattr(r119, 'GatewayError'):
        try:
            err = r119.GatewayError(code, message, status)
            if getattr(err, 'code', None) == code:
                return err
        except TypeError:
            pass
        try:
            return r119.GatewayError(message, code=code, status=status)
        except TypeError:
            return r119.GatewayError(message)
    return Rejected(message)


def amount(text):
    if not isinstance(text,str) or not re.fullmatch(r'[0-9]{1,8}(?:[.,][0-9]{1,2})?',text.strip()):
        raise Rejected('Введите положительную сумму в рублях, до двух знаков после запятой.')
    try:
        return kopecks(text.strip().replace(',','.'))
    except PaymentInvalid:
        raise Rejected('Некорректная сумма.') from None


def rubles(minor):
    return format(Decimal(minor)/100,'.2f').rstrip('0').rstrip('.')


def client_config(cfg):
    return PlategaConfig(merchant=cfg.platega_merchant,secret=cfg.platega_secret,
                         enabled=cfg.topup_mode=='live' and cfg.platega_enabled,return_url=cfg.platega_return,
                         failed_url=cfg.platega_failed,method=cfg.platega_method)


class CheckoutClient(PlategaClient):
    async def checkout(self,order,chat,minor):
        # The shared adapter owns the create payload and validates the payment URL.
        remote,url,expiry=await self.create_details(order,chat,minor)
        if not isinstance(expiry,str) or not re.fullmatch(r'[0-9]{2}:[0-9]{2}:[0-9]{2}',expiry):
            raise PaymentUnknown('Creation expiry missing')
        hours,minutes,seconds=map(int,expiry.split(':'))
        duration=hours*3600+minutes*60+seconds
        if not 0<duration<=86400 or minutes>59 or seconds>59:
            raise PaymentUnknown('Creation expiry invalid')
        return remote,url,datetime.now(timezone.utc)+timedelta(seconds=duration)


class Topups:
    def __init__(self,pool,cfg,client=None):
        self.pool,self.cfg=pool,cfg
        self.svc=Service(pool,cfg)
        self.client=client or CheckoutClient(client_config(cfg))

    def enabled(self):
        return bool(self.cfg.topup_mode=='live' and self.cfg.payments_enabled
                    and self.cfg.payment_backend=='platega' and self.cfg.platega_merchant
                    and self.cfg.platega_secret and self.client.cfg.enabled)

    async def settings(self):
        return await self.pool.fetchrow('SELECT * FROM topup_settings WHERE id=1')

    async def _fetch_order(self, conn_or_pool, suffix, *args):
        try:
            return await conn_or_pool.fetchrow(ORDER + suffix, *args)
        except Exception as exc:
            if type(exc).__name__ != 'UndefinedColumnError':
                raise
            return await conn_or_pool.fetchrow(ORDER_LEGACY + suffix, *args)

    async def _fetch_order_tx(self, conn, suffix, *args):
        try:
            async with conn.transaction():
                return await conn.fetchrow(ORDER + suffix, *args)
        except Exception as exc:
            if type(exc).__name__ != 'UndefinedColumnError':
                raise
            return await conn.fetchrow(ORDER_LEGACY + suffix, *args)

    async def _insert_topup_order(
        self, conn, order, user, chat, key, mode, merchant, rate_tokens, rate_rubles,
        gateway_id, gateway_version_id, preset_id, preset_revision, selector_kind,
    ):
        try:
            async with conn.transaction():
                await conn.execute(
                    """INSERT INTO topup_orders(
                        payment_id,user_id,chat_id,request_key,mode,merchant_id,rate_tokens,rate_rubles,
                        gateway_id,gateway_version_id,preset_id,preset_revision,selector_kind
                    ) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)""",
                    order, user, chat, key, mode, merchant, rate_tokens, rate_rubles,
                    gateway_id, gateway_version_id, preset_id, preset_revision, selector_kind,
                )
        except Exception as exc:
            if type(exc).__name__ != 'UndefinedColumnError':
                raise
            await conn.execute(
                """INSERT INTO topup_orders(payment_id,user_id,chat_id,request_key,mode,merchant_id,rate_tokens,rate_rubles)
                VALUES($1,$2,$3,$4,$5,$6,$7,$8)""",
                order, user, chat, key, mode, merchant, rate_tokens, rate_rubles,
            )

    async def _require_r119_gateway_enabled(self, conn, gateway_id, *, mode='live'):
        r119 = _import_r119()
        msg = getattr(r119, 'ZERO_GATEWAYS_MESSAGE', ZERO_GATEWAYS_MESSAGE) if r119 is not None else ZERO_GATEWAYS_MESSAGE
        try:
            async with conn.transaction():
                gw = await conn.fetchrow(
                    """SELECT v.*
                       FROM r119_gateway_heads h
                       JOIN payment_gateway_versions v ON v.id = h.published_id
                       WHERE h.gateway_id = $1 AND v.state = 'published'
                       FOR SHARE OF h""",
                    gateway_id,
                )
        except Exception as exc:
            if type(exc).__name__ == 'UndefinedTableError':
                return None
            raise
        if not gw or not gw['enabled']:
            raise _gateway_error(r119, 'TOPUPS_DISABLED', msg, 409)
        if mode != 'demo' and r119 is not None and hasattr(r119, 'evaluate_gateway_availability'):
            info = r119.evaluate_gateway_availability(self.cfg, dict(gw))
            if info.get('availability') != 'ready':
                raise _gateway_error(r119, 'GATEWAY_UNAVAILABLE', msg, 409)
        return gw

    async def _validate_explicit_snapshot(
        self, conn, gateway_id, gateway_version_id, preset_id, preset_revision, selector_kind,
    ):
        if selector_kind not in ('preset', 'custom'):
            raise Rejected('Некорректный снимок способа пополнения.')
        if not isinstance(gateway_id, str) or not gateway_id:
            raise Rejected('Не указан платёжный шлюз.')
        if gateway_version_id is None:
            raise Rejected('Не указана версия платёжного шлюза.')
        gw_ver_uid = uid(gateway_version_id)
        if selector_kind == 'preset':
            if preset_id is None:
                raise Rejected('Для пресета требуется preset_id.')
            preset_uid = uid(preset_id)
            if type(preset_revision) is not int or preset_revision < 1:
                raise Rejected('Некорректная ревизия пресета.')
            preset_rev = preset_revision
        else:
            if preset_id is not None or preset_revision is not None:
                raise Rejected('Для произвольной суммы preset_id и preset_revision недопустимы.')
            preset_uid = None
            preset_rev = None
        try:
            async with conn.transaction():
                gw_ok = await conn.fetchval(
                    'SELECT EXISTS(SELECT 1 FROM payment_gateway_versions WHERE id=$1 AND gateway_id=$2)',
                    gw_ver_uid, gateway_id,
                )
                if not gw_ok:
                    raise Rejected('Версия платёжного шлюза не соответствует шлюзу.')
                if selector_kind == 'preset':
                    preset_ok = await conn.fetchval(
                        'SELECT EXISTS(SELECT 1 FROM topup_presets WHERE id=$1 AND gateway_id=$2)',
                        preset_uid, gateway_id,
                    )
                    if not preset_ok:
                        raise Rejected('Пресет не принадлежит выбранному шлюзу.')
                    rev_ok = await conn.fetchval(
                        """SELECT EXISTS(
                               SELECT 1 FROM r119_preset_versions
                               WHERE preset_id=$1 AND gateway_id=$2 AND revision=$3
                           ) OR (
                               $3 = 1 AND EXISTS(
                                   SELECT 1 FROM topup_presets
                                   WHERE id=$1 AND gateway_id=$2
                               )
                           )""",
                        preset_uid, gateway_id, preset_rev,
                    )
                    if not rev_ok:
                        raise Rejected('Указанная ревизия пресета не найдена.')
        except Exception as exc:
            if type(exc).__name__ == 'UndefinedTableError':
                return gateway_id, gw_ver_uid, preset_uid, preset_rev, selector_kind
            raise
        return gateway_id, gw_ver_uid, preset_uid, preset_rev, selector_kind

    async def quote(self,user,chat,minor,key,*,test_session=False,
                    gateway_id='platega',preset_id=None,selector_kind=None,
                    gateway_version_id=None,preset_revision=None,
                    enforce_r119_gate=False,expected_config_revision=None,
                    currency=None):
        if self.cfg.topup_mode=='test' and not test_session:
            raise Rejected('Тестовое пополнение доступно администратору.')
        key_pattern=r'[A-Za-z0-9_-]{12,64}' if enforce_r119_gate else r'[a-f0-9]{12}'
        if not isinstance(key,str) or not re.fullmatch(key_pattern,key):
            raise Rejected('Откройте панель пополнения заново.')
        if not enforce_r119_gate and type(minor) is not int:
            raise Rejected('Некорректная сумма.')
        mode='demo' if self.cfg.topup_mode=='test' else 'live'
        merchant=uid(self.client.cfg.merchant) if self.client.cfg.merchant else UUID(int=0)
        currency='RUB'
        has_explicit_snapshot=any(
            val is not None for val in (gateway_version_id,preset_id,preset_revision,selector_kind)
        )
        async with self.pool.acquire() as conn,conn.transaction():
            await self.svc.authorize(conn,user)
            from .financial_review import require_economic_admission
            await require_economic_admission(conn,user)
            if self.cfg.topup_mode=='test':
                from .admin_authority import current_capabilities
                if await current_capabilities(conn,user) is None:
                    raise Rejected('Тестовое пополнение доступно администратору.')
            identity=await conn.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1",chat)
            if chat<=0 or identity!=user:
                raise Rejected('Владелец платежа не совпадает.')
            if enforce_r119_gate:
                r119=_import_r119()
                if r119 is None:
                    raise Rejected(ZERO_GATEWAYS_MESSAGE)
                if preset_id is not None and selector_kind!='custom':
                    validated=await r119.validate_topup_request(
                        conn,self.cfg,gateway_id=gateway_id,preset_id=preset_id,
                        amount_minor=None,currency=currency,expected_config_revision=expected_config_revision)
                    if minor is not None and (type(minor) is not int or minor!=validated['minor_amount']):
                        raise _gateway_error(r119,'PRESET_STALE','Выбранный пресет устарел. Обновите панель.',409)
                else:
                    validated=await r119.validate_topup_request(
                        conn,self.cfg,gateway_id=gateway_id,preset_id=None,
                        amount_minor=minor,currency=currency,expected_config_revision=expected_config_revision)
                minor=validated['minor_amount']
                gateway_id=validated['gateway_id']
                currency=validated.get('currency','RUB')
                gateway_version_id=validated.get('gateway_version_id')
                preset_id=validated.get('preset_id')
                preset_revision=validated.get('preset_revision')
                selector_kind=validated.get('selector_kind')
                snapshot_gateway_id=gateway_id
                gw_ver_uid=uid(gateway_version_id) if gateway_version_id is not None else None
                preset_uid=uid(preset_id) if preset_id is not None else None
                preset_rev=int(preset_revision) if preset_revision is not None else None
            elif has_explicit_snapshot:
                snapshot_gateway_id,gw_ver_uid,preset_uid,preset_rev,selector_kind=await self._validate_explicit_snapshot(
                    conn,gateway_id,gateway_version_id,preset_id,preset_revision,selector_kind,
                )
            else:
                snapshot_gateway_id=None
                gw_ver_uid=None
                preset_uid=None
                preset_rev=None
                selector_kind=None
            if type(minor) is not int or minor<=0:
                raise Rejected('Некорректная сумма.')
            await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','topup-quote:'+str(user)+':'+key)
            old=await self._fetch_order_tx(conn,' WHERE p.user_id=$1 AND t.request_key=$2',user,key)
            if old:
                if old['amount']!=minor:
                    raise Rejected('Сумма уже выбрана. Откройте пополнение заново.')
                return old
            if not enforce_r119_gate:
                limits=await conn.fetchrow('SELECT * FROM topup_settings WHERE id=1')
                if not limits['minimum']<=minor<=limits['maximum']:
                    raise Rejected(f"Допустимая сумма от {rubles(limits['minimum'])} до {rubles(limits['maximum'])} ₽.")
            rate=await conn.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1 FOR SHARE')
            if not rate:
                raise Rejected('Стоимость токенов бота пока не настроена.')
            tokens=int(Fraction(minor)*Fraction(rate['bot_amount'])/(100*Fraction(rate['rubles'])))
            if not 1<=tokens<=10**12:
                raise Rejected('Для этой суммы нельзя рассчитать зачисление.')
            order=uuid4()
            provider='telegram' if gateway_id=='telegram_stars' else (gateway_id or 'platega')
            await conn.execute("""INSERT INTO payments(id,user_id,amount,credits,currency,tariff,status,provider,creation_state)
                VALUES($1,$2,$3,$4,$5,'topup-v1','pending',$6,'new')""",order,user,minor,tokens,currency,provider)
            if enforce_r119_gate and selector_kind=='preset' and preset_uid is not None and preset_rev is not None:
                p_row=await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1',preset_uid)
                if p_row is not None and int(p_row['revision'])==preset_rev:
                    await conn.execute(
                        """INSERT INTO r119_preset_versions(
                               id,preset_id,gateway_id,revision,amount,currency,
                               enabled,archived,position,actor_id,action,reason)
                           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,'preset.baseline_snapshot','Snapshot at preset invoice creation')
                           ON CONFLICT (preset_id, revision) DO NOTHING""",
                        uuid4(),p_row['id'],p_row['gateway_id'],preset_rev,p_row['amount'],
                        p_row['currency'],p_row['enabled'],p_row['archived'],p_row['position'],
                        p_row['changed_by'] if 'changed_by' in p_row else None,
                    )
            await self._insert_topup_order(
                conn,order,user,chat,key,mode,merchant,rate['bot_amount'],rate['rubles'],
                snapshot_gateway_id,gw_ver_uid,preset_uid,preset_rev,selector_kind)
            return await self._fetch_order_tx(conn,' WHERE p.id=$1',order)

    async def owned(self,user,order):
        row=await self._fetch_order(self.pool,' WHERE p.id=$1 AND p.user_id=$2',uid(order),user)
        if not row:
            raise Rejected('Платёж не найден.')
        return row

    async def create(self,user,order,*,test_session=False,enforce_r119_gate=False):
        row=await self.owned(user,order)
        if row['mode']=='demo':
            from .admin_authority import current_capabilities
            async with self.pool.acquire() as conn:
                if await current_capabilities(conn,user) is None:
                    raise Rejected('Тестовый запуск недоступен.')
            if not (self.cfg.topup_mode=='test' and user==row['user_id']
                    and test_session):
                raise Rejected('Тестовый запуск недоступен.')
            if not self.client.cfg.enabled:
                raise Rejected('Тестовый платёжный транспорт не подключён.')
        elif not self.enabled():
            raise Rejected('Пополнение пока не подключено.')
        if str(row['merchant_id'])!=str(uid(self.client.cfg.merchant)):
            raise Rejected('Заказ выставлен для другого магазина.')
        if row['state']=='new' and row['expires_at']<=datetime.now(timezone.utc):
            await self.pool.execute("UPDATE topup_orders SET state='expired' WHERE payment_id=$1 AND state='new'",row['id'])
            return await self.owned(user,row['id'])
        if row['state']!='new':
            return row  # Already submitted: observation/reconciliation, never redispatch.
        async with self.pool.acquire() as conn,conn.transaction():
            await self.svc.authorize(conn,user)
            from .financial_review import require_economic_admission
            await require_economic_admission(conn,user)
            row_gateway_version_id=_row_get(row,'gateway_version_id')
            row_gateway_id=_row_get(row,'gateway_id') or 'platega'
            if enforce_r119_gate or row_gateway_version_id is not None:
                await self._require_r119_gateway_enabled(conn,row_gateway_id,mode=row['mode'])
            claimed=await conn.fetchval("""UPDATE topup_orders SET state='creating',next_check_at=now()+interval '1 minute'
                WHERE payment_id=$1 AND state='new' AND expires_at>now() RETURNING payment_id""",row['id'])
        if claimed:
            try:
                remote,url,expires=await self.client.checkout(row['id'],row['chat_id'],row['amount'])
                async with self.pool.acquire() as conn,conn.transaction():
                    await conn.execute("""UPDATE payments SET remote_id=$2,checkout_url=$3,creation_state='created'
                        WHERE id=$1""",row['id'],remote,url)
                    await conn.execute("""UPDATE topup_orders SET state=CASE WHEN state='creating' THEN 'pending' ELSE state END,
                        expires_at=$2,next_check_at=now() WHERE payment_id=$1""",row['id'],expires)
            except Exception as error:
                rejected=isinstance(error,PaymentInvalid) or getattr(error,'http_status',None) in (400,401,403,422)
                await self.pool.execute("""UPDATE topup_orders SET state=$2,last_error=$3
                    WHERE payment_id=$1 AND state='creating'""",row['id'],
                    'error' if rejected else 'unknown','create_rejected' if rejected else 'create_outcome_unknown')
                await self.pool.execute("UPDATE payments SET creation_state='uncertain' WHERE id=$1 AND remote_id IS NULL",row['id'])
                if rejected:
                    raise Rejected('Платёж отклонён. Обратитесь в поддержку.') from None
                raise Rejected('Исход создания платежа неизвестен. Проверяем состояние, повторного платежа не создаём.') from None
        return await self.owned(user,row['id'])

    async def check(self,user,order):
        row=await self.owned(user,order)
        if row['remote_id']:
            await self.sync(row['remote_id'],expected_order=row['id'])
        elif row['state'] in ('creating','unknown'):
            await self.recover(row)
        return await self.owned(user,row['id'])

    async def recover(self,row):
        remote=await self.client.find(row['id'],row['created_at'])
        if remote:
            await self.sync(remote,expected_order=row['id'])
        # An empty or delayed export is not evidence that creation never happened.

    async def sync(self,remote,event=None,*,expected_order=None):
        remote=uid(remote)
        async with self.pool.acquire() as conn:
            lock='topup-sync:'+str(remote)
            await conn.execute('SELECT pg_advisory_lock(hashtextextended($1,0))',lock)
            try:
                status=await self.client.status(remote)
                try:
                    order=uid(status['payload'])
                    if uid(status['id'])!=remote or (expected_order is not None and order!=expected_order):
                        raise PaymentInvalid('Transaction identity mismatch')
                    merchant=uid(status.get('merchantId',status.get('mechantId')))
                    minor=kopecks(status['paymentDetails']['amount'])
                    currency=status['paymentDetails']['currency']
                    state=status['status']
                    if state not in STATES:
                        raise PaymentInvalid('Unknown payment state')
                except (KeyError,TypeError,Rejected):
                    raise PaymentInvalid('Malformed canonical status') from None
                row=await self._fetch_order(conn,' WHERE p.id=$1',order)
                if not row or merchant!=row['merchant_id'] or str(merchant)!=str(uid(self.client.cfg.merchant)):
                    raise PaymentInvalid('Merchant/order mismatch')
                if row['amount']!=minor or currency!='RUB' or row['remote_id'] not in (None,remote):
                    raise PaymentInvalid('Amount/currency/transaction mismatch')
                if event is not None and (uid(event['id'])!=remote or uid(event['payload'])!=order
                        or kopecks(event['amount'])!=minor or event['currency']!='RUB'):
                    raise PaymentInvalid('Callback mismatch')
                returned=None
                if state=='PARTIALLY_REFUNDED':
                    # Only authenticated callback/canonical refund totals are eligible.
                    value=status.get('refundedAmount')
                    if value is None and event and event.get('status')=='PARTIALLY_REFUNDED':
                        value=event.get('refundedAmount')
                    if value is not None:
                        returned=0 if Decimal(str(value))==0 else kopecks(value)
                        if returned>minor:
                            raise PaymentInvalid('Refund exceeds payment')
                elif state=='CHARGEBACKED':
                    returned=minor
                async with conn.transaction():
                    r118, _ = await _lock_topup_settlement_order(conn, row['user_id'], row['mode'])
                    row=await self._fetch_order_tx(conn,' WHERE p.id=$1 FOR UPDATE OF p,t',order)
                    await conn.execute("UPDATE payments SET remote_id=$2,remote_status=$3,creation_state='created' WHERE id=$1",order,remote,state)
                    credited=await conn.fetchval("SELECT EXISTS(SELECT 1 FROM ledger WHERE payment_id=$1 AND kind='topup')",order)
                    credit_ledger_id=None
                    if state in ('CONFIRMED','PARTIALLY_REFUNDED') and row['returned_minor']<row['amount'] and not credited:
                        basis_units=int(row['credits'])
                        await self.svc.movement(conn,row['user_id'],row['mode'],'topup:'+str(remote),'topup',basis_units,0,payment=order)
                        credit_ledger_id=await conn.fetchval("SELECT id FROM ledger WHERE payment_id=$1 AND kind='topup'",order)
                        await self.repay(conn,row)
                        if row['mode']=='live' and r118 is not None and credit_ledger_id is not None:
                            row_currency=row['currency'] if 'currency' in row else 'RUB'
                            source_kind='stars_topup' if row_currency=='XTR' else 'paid_topup'
                            await r118.grant_topup_v2_reward(
                                conn,
                                credit_ledger_id=credit_ledger_id,
                                payment_id=order,
                                payer_user_id=row['user_id'],
                                basis_units=basis_units,
                                source_kind=source_kind,
                                wallet_mode=row['mode'],
                            )
                        await conn.execute("UPDATE topup_orders SET notice_state='pending' WHERE payment_id=$1",order)
                        credited=True
                    target={'PENDING':'pending','CANCELED':'cancelled','CONFIRMED':'paid',
                            'PARTIALLY_REFUNDED':'paid','CHARGEBACKED':'refunded','DISPUTED':'review'}[state]
                    if state=='PENDING' and row['expires_at']<=datetime.now(timezone.utc):
                        target='expired'
                    if state=='PARTIALLY_REFUNDED' and returned is None:
                        target='review'
                    effective_returned=row['returned_minor']
                    v2_reconcile_required=False
                    if returned is not None and returned>row['returned_minor']:
                        v2_reconcile_required=bool(await self.reverse(conn,row,returned,credited))
                        effective_returned=returned
                    if effective_returned==row['amount']:
                        target='refunded'
                    if v2_reconcile_required:
                        target='review'
                    if state in ('PENDING','CANCELED') and credited:
                        target=row['state'] if row['state']!='paid' else 'review'
                    last_err='RECONCILIATION_REQUIRED' if v2_reconcile_required else None
                    await conn.execute("""UPDATE topup_orders SET state=$2,last_error=$3 WHERE payment_id=$1""",order,target,last_err)
                    await conn.execute("""UPDATE payments SET status=$2,charge_id=$3 WHERE id=$1""",
                                       order,'succeeded' if target=='paid' else 'refunded' if target=='refunded' else
                                       'review' if target=='review' else row['status'],'platega:'+str(remote) if credited else row['charge_id'])
                    if event is not None:
                        await conn.execute("""INSERT INTO payment_callback_events(provider,remote_id,status)
                            VALUES('platega',$1,$2)""",remote,event['status'])
                    r123=_import_r123()
                    if r123 is not None and hasattr(r123,'try_record_domain_event'):
                        if credited and target=='paid':
                            await r123.try_record_domain_event(
                                conn,
                                event_type='finance.topup.credited',
                                aggregate_type='topup_order',
                                aggregate_id=str(order),
                                source_key=f'topup-credited:{order}',
                                user_id=row['user_id'],
                                financial_ledger_id=credit_ledger_id,
                                raw_payload={
                                    'payment_id': str(order),
                                    'credits': int(row['credits']),
                                    'amount_minor': int(row['amount']),
                                    'currency': row['currency'] if 'currency' in row else 'RUB',
                                },
                            )
                        elif v2_reconcile_required or target=='review':
                            await r123.try_record_domain_event(
                                conn,
                                event_type='payment.reconciliation_required',
                                aggregate_type='topup_order',
                                aggregate_id=str(order),
                                source_key=f'payment-reconcile:{order}:{target}',
                                user_id=row['user_id'],
                                raw_payload={'payment_id': str(order), 'state': target},
                            )
                        elif target in ('cancelled','expired') and not credited:
                            await r123.try_record_domain_event(
                                conn,
                                event_type='payment.failed',
                                aggregate_type='topup_order',
                                aggregate_id=str(order),
                                source_key=f'payment-failed:{order}:{target}',
                                user_id=row['user_id'],
                                raw_payload={'payment_id': str(order), 'status': target},
                            )
                return target
            finally:
                await conn.execute('SELECT pg_advisory_unlock(hashtextextended($1,0))',lock)

    async def repay(self,conn,row):
        debt=await conn.fetchval('SELECT amount FROM wallet_debts WHERE user_id=$1 AND mode=$2 FOR UPDATE',row['user_id'],row['mode'])
        paid=min(debt or 0,row['credits'])
        if paid:
            await self.svc.movement(conn,row['user_id'],row['mode'],'topup-debt:'+str(row['id']),
                                    'topup_debt_repay',-paid,0,payment=row['id'])
            await conn.execute('UPDATE wallet_debts SET amount=amount-$3 WHERE user_id=$1 AND mode=$2',row['user_id'],row['mode'],paid)

    async def reverse(self,conn,row,returned,credited):
        tokens=ceil(Fraction(row['credits'])*returned/row['amount'])
        delta=tokens-row['returned_tokens']
        available=await conn.fetchval('SELECT available FROM wallets WHERE user_id=$1 AND mode=$2',row['user_id'],row['mode'])
        debit=min(delta,available) if credited else 0
        debt=delta-debit if credited else 0
        if debit:
            await self.svc.movement(conn,row['user_id'],row['mode'],f"topup-reverse:{row['id']}:{returned}",
                                    'topup_reversal',-debit,0,payment=row['id'])
        if debt:
            await conn.execute("""INSERT INTO wallet_debts VALUES($1,$2,$3)
                ON CONFLICT(user_id,mode) DO UPDATE SET amount=wallet_debts.amount+excluded.amount""",row['user_id'],row['mode'],debt)
        await conn.execute('INSERT INTO topup_adjustments(payment_id,returned_minor,tokens,debited,debt) VALUES($1,$2,$3,$4,$5)',
                           row['id'],returned,delta,debit,debt)
        await conn.execute('UPDATE topup_orders SET returned_minor=$2,returned_tokens=$3 WHERE payment_id=$1',row['id'],returned,tokens)
        if row['mode']=='live':
            r118=_import_r118()
            if r118 is not None and hasattr(r118,'reverse_topup_v2_on_refund'):
                rec_err=getattr(r118,'ReconciliationRequiredError',())
                try:
                    await r118.reverse_topup_v2_on_refund(
                        conn,
                        payment_id=row['id'],
                        cumulative_returned_minor=int(returned),
                        original_minor=int(row['amount']),
                        refund_event_key=f"topup-refund:{row['id']}:{returned}",
                        currency=(row['currency'] if 'currency' in row else 'RUB'),
                        approved_mapping=False,
                    )
                except rec_err:
                    return True
        return False

    async def reconcile_generic_payment_refund(
        self, conn, *, payment_id, cumulative_returned_minor,
        original_minor=None, currency=None, refund_event_key=None,
    ):
        """Hook for Stripe/Stars/generic confirmed payment refunds -> V2 referral reversal.

        Flags RECONCILIATION_REQUIRED without fabricating XTR conversion rates when
        currency or original_minor mapping is missing or unmapped XTR.
        """
        pay_uid=uid(payment_id)
        pay=await conn.fetchrow('SELECT id,user_id,amount,credits,currency,provider,status FROM payments WHERE id=$1',pay_uid)
        if not pay:
            raise Rejected('Платёж не найден.')
        r118, _ = await _lock_topup_settlement_order(conn, pay['user_id'], 'live')
        pay=await conn.fetchrow('SELECT id,user_id,amount,credits,currency,provider,status FROM payments WHERE id=$1 FOR UPDATE',pay_uid)
        eff_currency=currency if currency is not None else pay['currency']
        eff_original=original_minor if original_minor is not None else pay['amount']
        if r118 is None or not hasattr(r118,'reverse_topup_v2_on_refund'):
            return {'status':'OK','reversed':False}
        rec_err=getattr(r118,'ReconciliationRequiredError',())
        try:
            if not eff_currency or eff_original is None or int(eff_original)<=0:
                raise rec_err('Missing original_minor or currency mapping for payment refund')
            if eff_currency=='XTR':
                raise rec_err('Unmapped XTR partial/full refund requires manual reconciliation')
            res=await r118.reverse_topup_v2_on_refund(
                conn,
                payment_id=pay_uid,
                cumulative_returned_minor=int(cumulative_returned_minor),
                original_minor=int(eff_original),
                refund_event_key=refund_event_key or f"payment-refund:{pay_uid}:{cumulative_returned_minor}",
                currency=eff_currency,
                approved_mapping=False,
            )
            return {'status':'OK','reversed':bool(res),'detail':res}
        except rec_err as exc:
            await conn.execute("UPDATE payments SET status='review' WHERE id=$1 AND status<>'refunded'",pay_uid)
            await conn.execute(
                "UPDATE topup_orders SET state='review',last_error='RECONCILIATION_REQUIRED' WHERE payment_id=$1",
                pay_uid,
            )
            r123=_import_r123()
            if r123 is not None and hasattr(r123,'try_record_domain_event'):
                await r123.try_record_domain_event(
                    conn,
                    event_type='payment.reconciliation_required',
                    aggregate_type='topup_order',
                    aggregate_id=str(pay_uid),
                    source_key=f'payment-reconcile:{pay_uid}:refund',
                    user_id=pay['user_id'],
                    raw_payload={'payment_id': str(pay_uid), 'state': 'review'},
                )
            return {'status':'RECONCILIATION_REQUIRED','reason':str(exc)}

    async def callback(self,headers,body):
        if not self.client.authenticated(headers):
            raise PermissionError('Unauthorized')
        try:
            event=json.loads(body,parse_float=Decimal)
            if not isinstance(event,dict) or event.get('status') not in STATES-{'PENDING'}:
                raise PaymentInvalid('Unsupported callback')
            uid(event['payload'])
            kopecks(event['amount'])
            if event['currency']!='RUB':
                raise PaymentInvalid('Wrong callback currency')
            return await self.sync(uid(event['id']),event)
        except (KeyError,ValueError,TypeError,Rejected):
            raise PaymentInvalid('Malformed callback') from None

    async def tick(self):
        if self.cfg.topup_mode=='off' or not self.client.cfg.enabled:
            return
        row=await self.pool.fetchrow("""UPDATE topup_orders t SET next_check_at=now()+interval '60 seconds'
            FROM (SELECT payment_id FROM topup_orders WHERE next_check_at<=now() AND state<>'new'
                  ORDER BY next_check_at FOR UPDATE SKIP LOCKED LIMIT 1) due
            WHERE t.payment_id=due.payment_id RETURNING t.payment_id""")
        if not row:
            return
        order=await self._fetch_order(self.pool,' WHERE p.id=$1',row['payment_id'])
        try:
            if order['remote_id']:
                await self.sync(order['remote_id'],expected_order=order['id'])
            elif order['state'] in ('creating','unknown'):
                await self.recover(order)
        except (PaymentInvalid,PaymentUnknown,Rejected):
            await self.pool.execute("UPDATE topup_orders SET last_error='reconcile_unavailable' WHERE payment_id=$1",order['id'])

    async def notify(self,bot,keyboard=None):
        # Claim before send. A lost Telegram response is never silently replayed.
        row=await self.pool.fetchrow("""UPDATE topup_orders t SET notice_state='sending',notice_at=now()+interval '60 seconds'
            FROM (SELECT payment_id FROM topup_orders WHERE notice_state='pending' AND state='paid' AND notice_at<=now()
                  ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1) due
            WHERE t.payment_id=due.payment_id RETURNING t.payment_id""")
        if not row:
            return
        order=await self._fetch_order(self.pool,' WHERE p.id=$1',row['payment_id'])
        wallet=await self.pool.fetchrow('SELECT available,reserved FROM wallets WHERE user_id=$1 AND mode=$2',order['user_id'],order['mode'])
        rate=await self.pool.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1')
        balance=display(wallet['available'])+' токенов'
        if rate:
            rub=Decimal(wallet['available'])*rate['rubles']/rate['bot_amount']
            balance+=' ≈ '+format(rub.quantize(Decimal('.01')),'f')+' ₽'
        text=('Тестовый кошелёк\n' if order['mode']=='demo' else '')+(
            f"✅ Баланс пополнен\nЗачислено {display(order['credits'])} токенов\nБаланс {balance}")
        try:
            markup=await keyboard(order['chat_id']) if keyboard and order['mode']=='live' else None
            await bot.send_message(order['chat_id'],text,reply_markup=markup)
        except TelegramRetryAfter as error:
            await self.pool.execute("UPDATE topup_orders SET notice_state='pending',notice_at=now()+$2*interval '1 second' WHERE payment_id=$1",
                                    order['id'],int(error.retry_after))
            return
        except Exception:
            await self.pool.execute("UPDATE topup_orders SET notice_state='unknown' WHERE payment_id=$1",order['id'])
            raise
        await self.pool.execute("UPDATE topup_orders SET notice_state='sent' WHERE payment_id=$1",order['id'])

    async def loop(self,bot,keyboard):
        while True:
            try:
                await self.pool.execute("""UPDATE topup_orders SET notice_state='unknown'
                    WHERE notice_state='sending' AND notice_at<=now()""")
                await self.tick()
                await self.notify(bot,keyboard)
            except Exception as error:
                LOG.warning('topup worker error: %s',type(error).__name__)
            await asyncio.sleep(2)

