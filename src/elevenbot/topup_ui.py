"""Top-up menus share navigation, identity and administrator session checks."""

from fractions import Fraction
import json
from uuid import uuid4

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from .core import Rejected, uid
from .platega import PaymentInvalid, PaymentUnknown
from .pricing import display
from .topups import ORDER, ORDER_LEGACY, ZERO_GATEWAYS_MESSAGE, _gateway_error, _import_r119, amount, rubles


def _gateway_id(gw):
    return gw.get('gateway_id') or gw.get('id')


def _presets_for_gateway(authority, gw):
    gid = _gateway_id(gw)
    nested = gw.get('presets')
    if isinstance(nested, list):
        return nested
    all_presets = authority.get('presets') or []
    return [p for p in all_presets if (p.get('gateway_id') or 'platega') == gid]

TOPUP_MENU='➕ Пополнить'
ADMIN_TITLE='Платежи и пополнение'
USER_ROUTES={'topups','tupick','tuown','tucreate','tucheck','tuhistory','tuorder'}
ADMIN_ROUTES={'tuadmin','tupresets','tuedit','tutoggle','tudelete','tumove','tuadd','tulimits','tucustom','tuaudit'}
ROUTES=USER_ROUTES|ADMIN_ROUTES
LABELS={'new':'Готов к оплате','creating':'Создание платежа','unknown':'Проверяем исход создания',
        'pending':'Ожидание оплаты','paid':'Оплачено','cancelled':'Отменён',
        'expired':'Срок оплаты истёк','error':'Ошибка','review':'Требуется сверка','refunded':'Возвращён'}


class TopupUI:
    def __init__(self,app,keyboard):
        self.app,self.keyboard=app,keyboard
        self.payments=app.topups

    async def screen(self,chat,text,rows,*,panel=None):
        await self.app.catalogue_screen(chat,text,self.keyboard(rows),panel=panel)

    async def authorize(self,user,chat):
        await self.app.tariffs.authorize(user,chat)

    async def _r119_active(self, conn):
        if _import_r119() is None:
            return False
        try:
            return bool(await conn.fetchval('SELECT EXISTS(SELECT 1 FROM r119_gateway_heads WHERE revision > 0)'))
        except Exception as exc:
            if type(exc).__name__ == 'UndefinedTableError':
                return False
            raise

    async def panel(self,user,chat,page=0,*,fresh=False,gateway_id=None):
        await self.app.svc.conversation(user,'home')
        r119=_import_r119()
        r119_authority=None
        if r119 is not None:
            async with self.app.pool.acquire() as conn:
                if await self._r119_active(conn):
                    r119_authority=await r119.get_user_payment_gateways(conn,self.app.cfg)
        if r119_authority is not None:
            gateways=list(r119_authority.get('gateways') or [])
            if not gateways:
                msg=r119_authority.get('message') or getattr(r119,'ZERO_GATEWAYS_MESSAGE',ZERO_GATEWAYS_MESSAGE)
                rows=[[('Мои платежи','tuhistory:0')],[('← Назад','section:2')]]
                await self.screen(chat,msg,rows,panel='topup' if fresh else None)
                return
            selected_gw=None
            if gateway_id:
                selected_gw=next((g for g in gateways if _gateway_id(g)==gateway_id),None)
            elif len(gateways)==1:
                selected_gw=gateways[0]
            if selected_gw is None:
                rows=[[(g.get('display_name') or _gateway_id(g),f"topups:0:{_gateway_id(g)}")] for g in gateways]
                rows+=[[('Мои платежи','tuhistory:0')],[('← Назад','section:2')]]
                await self.screen(chat,'Пополнение баланса\nВыберите способ оплаты:',rows,
                                  panel='topup' if fresh else None)
                return
            gid=_gateway_id(selected_gw)
            currency=selected_gw.get('currency') or 'RUB'
            gw_presets=_presets_for_gateway(r119_authority,selected_gw)
            rate=await self.app.pool.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1')
            page=max(0,min(page,max(0,(len(gw_presets)-1)//8)))
            code=uuid4().hex[:12]
            preset_revs={
                str(p.get('id') or p.get('preset_id')):p.get('revision')
                for p in gw_presets
                if (p.get('id') or p.get('preset_id')) is not None and p.get('revision') is not None
            }
            await self.app.svc.aggregate_context(user,{
                'topup_pick':code,
                'topup_gateway_id':gid,
                'topup_config_revision':selected_gw.get('config_revision') if selected_gw.get('config_revision') is not None else selected_gw.get('revision'),
                'topup_preset_revs':preset_revs,
            })
            rows=[]
            for choice in gw_presets[page*8:(page+1)*8]:
                pid=choice.get('id') or choice.get('preset_id')
                minor=choice.get('amount_minor')
                if minor is None:
                    minor=choice['minor_amount'] if choice.get('minor_amount') is not None else choice['amount']
                p_cur=choice.get('currency') or currency
                label=f"{minor} XTR" if p_cur=='XTR' else rubles(minor)+' ₽'
                if rate and p_cur=='RUB':
                    credits=int(Fraction(minor)*Fraction(rate['bot_amount'])/(100*Fraction(rate['rubles'])))
                    label+=' · '+display(credits)+' токенов'
                rows.append([(label,f"tupick:{pid}:{code}")])
            nav=[]
            if page:nav.append(('← Назад',f'topups:{page-1}:{gid}'))
            if (page+1)*8<len(gw_presets):nav.append(('Далее →',f'topups:{page+1}:{gid}'))
            if nav:rows.append(nav)
            if selected_gw.get('custom_enabled'):
                rows.append([('✏️ Своя сумма','tuown:'+code)])
            if len(gateways)>1:
                rows.append([('← Способы оплаты','topups:0')])
            rows+=[[('Мои платежи','tuhistory:0')],[('← Назад','section:2')]]
            title=selected_gw.get('display_name') or gid
            text=f'Пополнение баланса · {title}'
            if self.app.cfg.topup_mode=='test':
                text+='\nТестовый кошелёк. Зачисления отдельно от общего баланса.'
            if not rate and currency=='RUB':
                text+='\nСтоимость токенов бота пока не настроена.'
            await self.screen(chat,text,rows,panel='topup' if fresh else None)
            return
        if self.app.cfg.topup_mode=='live' or (self.app.cfg.payments_enabled and self.app.cfg.payment_backend=='stars'):
            rows=[]
            if self.app.cfg.payments_enabled and self.app.cfg.payment_backend=='stars' and self.app.cfg.mode!='mock':
                rows.append([('Пополнить через Telegram Stars','buy')])
            rows.extend([[('Мои платежи','tuhistory:0')],[('← Назад','section:2')]])
            await self.screen(chat,'Пополнение баланса. Покупки в Telegram оплачиваются в Stars.',rows,
                              panel='topup' if fresh else None)
            return
        settings=await self.payments.settings()
        rate=await self.app.pool.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1')
        choices=await self.app.pool.fetch("""SELECT * FROM topup_presets
            WHERE enabled AND NOT archived AND gateway_id='platega' AND amount BETWEEN $1 AND $2 ORDER BY position,id""",settings['minimum'],settings['maximum'])
        page=max(0,min(page,max(0,(len(choices)-1)//8)))
        code=uuid4().hex[:12]
        await self.app.svc.aggregate_context(user,{'topup_pick':code})
        rows=[]
        for choice in choices[page*8:(page+1)*8]:
            label=rubles(choice['amount'])+' ₽'
            if rate:
                credits=int(Fraction(choice['amount'])*Fraction(rate['bot_amount'])/(100*Fraction(rate['rubles'])))
                label+=' · '+display(credits)+' токенов'
            rows.append([(label,f"tupick:{choice['id']}:{code}")])
        nav=[]
        if page:nav.append(('← Назад',f'topups:{page-1}'))
        if (page+1)*8<len(choices):nav.append(('Далее →',f'topups:{page+1}'))
        if nav:rows.append(nav)
        if settings['custom_enabled']:
            rows.append([('✏️ Своя сумма','tuown:'+code)])
        rows += [[('Мои платежи','tuhistory:0')],[('← Назад','section:2')]]
        text='Пополнение баланса'
        if self.app.cfg.topup_mode=='test':
            text+='\nТестовый кошелёк. Зачисления отдельно от общего баланса.'
        if not rate:text+='\nСтоимость токенов бота пока не настроена.'
        if self.app.cfg.topup_mode=='off':text+='\nПодключение оплаты готовится.'
        await self.screen(chat,text,rows,panel='topup' if fresh else None)

    async def order(self,user,chat,order):
        row=await self.payments.owned(user,order)
        title='Тестовое пополнение' if row['mode']=='demo' else 'Пополнение баланса'
        value=f"{row['amount']} XTR" if row['currency']=='XTR' else f"{rubles(row['amount'])} ₽"
        text=(f"{title}\nК оплате {value}\n"
              f"Будет зачислено {display(row['credits'])} токенов\n{LABELS[row['state']]}")
        rows=[[InlineKeyboardButton(text='Проверить оплату',callback_data=f"tucheck:{row['id']}")],
              [InlineKeyboardButton(text='← Назад',callback_data='topups:0')]]
        await self.app.catalogue_screen(chat,text,InlineKeyboardMarkup(inline_keyboard=rows))

    async def callback(self,user,chat,route,arg):
        if route in ADMIN_ROUTES:
            await self.authorize(user,chat)
            await self.admin(user,chat,route,arg)
            return
        if route=='topups':
            parts=(arg or '0').split(':',1)
            page=int(parts[0] or 0)
            gw_arg=parts[1] if len(parts)>1 and parts[1] else None
            await self.panel(user,chat,page,gateway_id=gw_arg);return
        if route=='tuhistory':
            await self.history(user,chat,int(arg));return
        if route=='tucreate':
            raise Rejected('Покупки в Telegram оплачиваются в Stars.')
        if route in ('tucheck','tuorder'):
            try:
                if route=='tucheck':
                    await self.payments.check(user,uid(arg))
            except (PaymentInvalid,PaymentUnknown):
                raise Rejected('Платёж пока не подтверждён. Проверку можно повторить позже.') from None
            await self.order(user,chat,uid(arg));return
        r119=_import_r119()
        r119_active=False
        if r119 is not None:
            async with self.app.pool.acquire() as conn:
                r119_active=await self._r119_active(conn)
        if not r119_active and self.app.cfg.topup_mode=='live' and route in ('tupick','tuown'):
            raise Rejected('Покупки в Telegram оплачиваются в Stars.')
        context=await self.app.svc.aggregate_context(user) or {}
        code=arg.split(':')[-1]
        if context.get('topup_pick')!=code:
            raise Rejected('Панель устарела. Откройте пополнение заново.')
        if r119_active:
            gateway_id=context.get('topup_gateway_id') or 'platega'
            expected_rev=context.get('topup_config_revision')
            if route=='tuown':
                async with self.app.pool.acquire() as conn:
                    authority=await r119.get_user_payment_gateways(conn,self.app.cfg)
                gw=next((g for g in (authority.get('gateways') or []) if _gateway_id(g)==gateway_id),None)
                if gw is None:
                    msg=authority.get('message') or getattr(r119,'ZERO_GATEWAYS_MESSAGE',ZERO_GATEWAYS_MESSAGE)
                    raise _gateway_error(r119,'TOPUPS_DISABLED',msg,409)
                if not gw.get('custom_enabled'):
                    raise _gateway_error(r119,'CUSTOM_AMOUNT_DISABLED','Произвольная сумма отключена.',422)
                await self.app.svc.aggregate_context(user,{
                    'topup_amount':code,
                    'topup_gateway_id':gateway_id,
                    'topup_config_revision':gw.get('config_revision') if gw.get('config_revision') is not None else gw.get('revision'),
                })
                await self.screen(chat,
                    f"Введите сумму от {rubles(gw['minimum_minor'])} до {rubles(gw['maximum_minor'])} ₽.",
                    [[('← Назад','topups:0')]])
                return
            preset_uid=uid(arg.split(':')[0])
            async with self.app.pool.acquire() as conn:
                validated=await r119.validate_topup_request(
                    conn,self.app.cfg,gateway_id=gateway_id,preset_id=preset_uid,
                    amount_minor=None,expected_config_revision=expected_rev)
            preset_revs=context.get('topup_preset_revs') or {}
            expected_preset_rev=preset_revs.get(str(preset_uid))
            if (expected_preset_rev is not None and validated.get('preset_revision') is not None
                    and int(expected_preset_rev)!=int(validated['preset_revision'])):
                raise _gateway_error(r119,'PRESET_STALE','Выбранный вариант устарел. Откройте пополнение заново.',409)
            await self.quote(
                user,chat,validated['minor_amount'],code,
                gateway_id=validated['gateway_id'],
                preset_id=validated.get('preset_id'),
                selector_kind=validated.get('selector_kind','preset'),
                gateway_version_id=validated.get('gateway_version_id'),
                preset_revision=validated.get('preset_revision'),
                enforce_r119_gate=True,
                expected_config_revision=expected_rev,
            )
            return
        settings=await self.payments.settings()
        if route=='tuown':
            if not settings['custom_enabled']:
                raise Rejected('Произвольная сумма отключена.')
            await self.app.svc.aggregate_context(user,{'topup_amount':code})
            await self.screen(chat,
                f"Введите сумму от {rubles(settings['minimum'])} до {rubles(settings['maximum'])} ₽.",
                [[('← Назад','topups:0')]])
            return
        choice=await self.app.pool.fetchrow(
            "SELECT * FROM topup_presets WHERE id=$1 AND enabled AND NOT archived AND gateway_id='platega'",
            uid(arg.split(':')[0]),
        )
        if not choice:
            raise Rejected('Этот вариант больше недоступен.')
        await self.quote(user,chat,choice['amount'],code)

    async def quote(self,user,chat,minor,code,*,gateway_id='platega',preset_id=None,
                    selector_kind=None,gateway_version_id=None,preset_revision=None,
                    enforce_r119_gate=False,expected_config_revision=None):
        if not enforce_r119_gate and self.app.cfg.topup_mode=='live':
            raise Rejected('Покупки в Telegram оплачиваются в Stars.')
        row=await self.payments.quote(
            user,chat,minor,code,test_session=self.app.has_admin_session(chat),
            gateway_id=gateway_id,preset_id=preset_id,selector_kind=selector_kind,
            gateway_version_id=gateway_version_id,preset_revision=preset_revision,
            enforce_r119_gate=enforce_r119_gate,expected_config_revision=expected_config_revision)
        await self.order(user,chat,row['id'])

    async def _lock_gateway_for_preset(self, conn, gateway_id):
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1191))', gateway_id)
        gw = await conn.fetchrow(
            """SELECT h.gateway_id, h.revision AS head_revision, h.published_id AS version_id,
                      v.currency, v.minimum_minor, v.maximum_minor
               FROM r119_gateway_heads h
               JOIN payment_gateway_versions v ON v.id = h.published_id
               WHERE h.gateway_id = $1
               FOR UPDATE OF h""",
            gateway_id,
        )
        if not gw:
            raise Rejected('Платёжный шлюз не найден.')
        if gw['head_revision'] > 0:
            min_minor, max_minor = int(gw['minimum_minor']), int(gw['maximum_minor'])
        else:
            ts = await conn.fetchrow('SELECT minimum, maximum FROM topup_settings WHERE id=1')
            min_minor = int(ts['minimum']) if ts else int(gw['minimum_minor'])
            max_minor = int(ts['maximum']) if ts else int(gw['maximum_minor'])
        return gw, min_minor, max_minor

    async def _check_preset_invariants(
        self, conn, *, gateway_id, currency, amount_minor, min_minor, max_minor,
        exclude_id=None, will_be_active=True,
    ):
        if will_be_active and (gateway_id == 'telegram_stars' or currency == 'XTR'):
            raise Rejected('Создание и активация пресетов Telegram Stars (XTR) заблокированы политикой.')
        if not (min_minor <= amount_minor <= max_minor):
            raise Rejected(f'Допустимая сумма от {rubles(min_minor)} до {rubles(max_minor)} ₽.')
        if will_be_active:
            dup = await conn.fetchval(
                """SELECT id FROM topup_presets
                   WHERE gateway_id=$1 AND currency=$2 AND amount=$3
                     AND enabled AND NOT archived
                     AND ($4::uuid IS NULL OR id <> $4)""",
                gateway_id, currency, amount_minor, exclude_id,
            )
            if dup is not None:
                raise Rejected('Активный пресет с такой суммой уже существует.')
            active_cnt = await conn.fetchval(
                """SELECT count(*) FROM topup_presets
                   WHERE gateway_id=$1 AND currency=$2
                     AND enabled AND NOT archived
                     AND ($3::uuid IS NULL OR id <> $3)""",
                gateway_id, currency, exclude_id,
            )
            if active_cnt >= 12:
                raise Rejected('Достигнут лимит активных пресетов (12) для шлюза.')

    async def _ensure_preset_baseline(self, conn, existing, actor):
        await conn.execute(
            """INSERT INTO r119_preset_versions(
                   id, preset_id, gateway_id, revision, amount, currency,
                   enabled, archived, position, actor_id, action, reason)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,'preset.baseline_snapshot','Preserved pre-mutation preset revision snapshot')
               ON CONFLICT (preset_id, revision) DO NOTHING""",
            uuid4(), existing['id'], existing['gateway_id'], existing['revision'],
            existing['amount'], existing['currency'], existing['enabled'], existing['archived'],
            existing['position'], actor or existing.get('changed_by'),
        )

    async def _record_preset_history(self, conn, *, gw, saved, actor, action, reason):
        await conn.execute(
            """INSERT INTO r119_preset_versions(
                   id, preset_id, gateway_id, revision, amount, currency,
                   enabled, archived, position, actor_id, action, reason)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)""",
            uuid4(), saved['id'], saved['gateway_id'], saved['revision'],
            saved['amount'], saved['currency'], saved['enabled'], saved['archived'],
            saved['position'], actor, action, reason,
        )
        details = json.dumps({
            'preset_revision': int(saved['revision']),
            'amount_minor': int(saved['amount']),
            'currency': saved['currency'],
            'display_order': int(saved['position']),
            'enabled': bool(saved['enabled']),
            'archived': bool(saved['archived']),
        }, sort_keys=True, separators=(',', ':'))
        await conn.execute(
            """INSERT INTO r119_gateway_audit(
                   id, gateway_id, revision, version_id, preset_id, actor_id, action, reason, details)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb)""",
            uuid4(), gw['gateway_id'], gw['head_revision'], gw['version_id'],
            saved['id'], actor, action, reason, details,
        )

    async def input(self,user,chat,text,context):
        if 'topup_amount' in context:
            r119=_import_r119()
            r119_active=False
            if r119 is not None:
                async with self.app.pool.acquire() as conn:
                    r119_active=await self._r119_active(conn)
            if r119_active:
                gateway_id=context.get('topup_gateway_id') or 'platega'
                expected_rev=context.get('topup_config_revision')
                await self.quote(
                    user,chat,amount(text),context['topup_amount'],
                    gateway_id=gateway_id,selector_kind='custom',
                    enforce_r119_gate=True,expected_config_revision=expected_rev)
                return
            if not (await self.payments.settings())['custom_enabled']:
                raise Rejected('Произвольная сумма отключена.')
            await self.quote(user,chat,amount(text),context['topup_amount'])
            return
        await self.authorize(user,chat)
        form=context['topup_admin']
        fields=text.split()
        async with self.app.pool.acquire() as conn,conn.transaction():
            await conn.execute('SELECT id FROM topup_settings WHERE id=1 FOR UPDATE')
            if form['action']=='limits':
                if await self._r119_active(conn):
                    raise Rejected('Лимиты и произвольная сумма управляются в разделе платёжных шлюзов.')
                if len(fields)!=2:
                    raise Rejected('Введите минимальную и максимальную сумму через пробел.')
                minimum,maximum=map(amount,fields)
                if minimum>maximum:
                    raise Rejected('Минимальная сумма превышает максимальную.')
                await conn.execute('UPDATE topup_settings SET minimum=$1,maximum=$2,revision=revision+1 WHERE id=1',minimum,maximum)
            elif form['action']=='add':
                value=amount(text)
                gw,min_minor,max_minor=await self._lock_gateway_for_preset(conn,'platega')
                await self._check_preset_invariants(
                    conn,gateway_id='platega',currency=gw['currency'],
                    amount_minor=value,min_minor=min_minor,max_minor=max_minor,
                    will_be_active=True,
                )
                next_pos=await conn.fetchval(
                    "SELECT LEAST(9999, COALESCE(MAX(position),0)+1) FROM topup_presets WHERE gateway_id='platega' AND NOT archived"
                )
                saved=await conn.fetchrow(
                    """INSERT INTO topup_presets(
                           id,amount,enabled,position,gateway_id,currency,revision,archived,changed_by,changed_at)
                       VALUES($1,$2,true,$3,'platega',$4,1,false,$5,now())
                       RETURNING *""",
                    uuid4(),value,next_pos,gw['currency'],user,
                )
                await self._record_preset_history(
                    conn,gw=gw,saved=saved,actor=user,action='preset.created',reason='Telegram admin tuadd',
                )
            else:
                value=amount(text)
                ident=uid(form['id'])
                existing=await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1',ident)
                if not existing or existing['archived']:
                    raise Rejected('Сумма больше недоступна.')
                gw,min_minor,max_minor=await self._lock_gateway_for_preset(conn,existing['gateway_id'])
                existing=await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1 FOR UPDATE',ident)
                if not existing or existing['archived']:
                    raise Rejected('Сумма больше недоступна.')
                await self._check_preset_invariants(
                    conn,gateway_id=existing['gateway_id'],currency=existing['currency'],
                    amount_minor=value,min_minor=min_minor,max_minor=max_minor,
                    exclude_id=ident,will_be_active=bool(existing['enabled'] and not existing['archived']),
                )
                await self._ensure_preset_baseline(conn,existing,user)
                saved=await conn.fetchrow(
                    """UPDATE topup_presets
                       SET amount=$2,revision=revision+1,changed_by=$3,changed_at=now()
                       WHERE id=$1
                       RETURNING *""",
                    ident,value,user,
                )
                await self._record_preset_history(
                    conn,gw=gw,saved=saved,actor=user,action='preset.updated',reason='Telegram admin tuedit',
                )
            await conn.execute("INSERT INTO audit_events(action) VALUES('topup_settings_changed')")
        await self.app.svc.conversation(user,'home')
        await self.admin(user,chat,'tuadmin','')

    async def admin(self,user,chat,route,arg):
        pool=self.app.pool
        if route=='tuadmin':
            await self.app.svc.conversation(user,'home')
            settings=await self.payments.settings()
            text=(f"{ADMIN_TITLE}\nРежим: {self.app.cfg.topup_mode}\n"
                  f"Магазин: {'настроен' if self.app.cfg.platega_merchant else 'не настроен'}\n"
                  f"Ограничения: {rubles(settings['minimum'])}–{rubles(settings['maximum'])} ₽\n"
                  'Курс берётся из «Стоимость токенов бота».')
            await self.screen(chat,text,[
                [('Готовые суммы','tupresets:0')],[('Добавить сумму','tuadd')],
                [('Изменить ограничения','tulimits')],
                [('Своя сумма: '+('включена' if settings['custom_enabled'] else 'выключена'),'tucustom')],
                [('Предпросмотр','topups:0')],[('История платежей','tuaudit:0')],
                [('Стоимость токенов бота','rublerate')],[('← Назад','providers')]])
            return
        if route in ('tupresets','tuaudit'):
            await self.app.svc.conversation(user,'home')
            if route=='tuaudit':
                await self.history(user,chat,int(arg),admin=True);return
            items=await pool.fetch('SELECT * FROM topup_presets WHERE NOT archived ORDER BY position,id')
            page=max(0,min(int(arg),max(0,(len(items)-1)//8)))
            rows=[[(rubles(r['amount'])+' ₽ · '+('вкл' if r['enabled'] else 'выкл'),f"tuedit:{r['id']}")]
                  for r in items[page*8:(page+1)*8]]
            nav=[]
            if page:nav.append(('← Назад',f'tupresets:{page-1}'))
            if (page+1)*8<len(items):nav.append(('Далее →',f'tupresets:{page+1}'))
            if nav:rows.append(nav)
            rows.append([('← К настройкам','tuadmin')])
            await self.screen(chat,'Готовые суммы',rows);return
        if route in ('tuadd','tulimits'):
            if route=='tulimits':
                async with pool.acquire() as conn:
                    if await self._r119_active(conn):
                        raise Rejected('Лимиты и произвольная сумма управляются в разделе платёжных шлюзов.')
            await self.app.svc.aggregate_context(user,{'topup_admin':{
                'action':'add' if route=='tuadd' else 'limits'}})
            await self.screen(chat,'Введите сумму в рублях.' if route=='tuadd' else
                              'Введите минимальную и максимальную сумму через пробел.',
                              [[('← К настройкам','tuadmin')]])
            return
        if route=='tucustom':
            async with pool.acquire() as conn:
                if await self._r119_active(conn):
                    raise Rejected('Лимиты и произвольная сумма управляются в разделе платёжных шлюзов.')
            await pool.execute('UPDATE topup_settings SET custom_enabled=NOT custom_enabled,revision=revision+1 WHERE id=1')
            await self.admin(user,chat,'tuadmin','');return
        parts=arg.split(':')
        ident=uid(parts[0])
        row=await pool.fetchrow('SELECT * FROM topup_presets WHERE id=$1 AND NOT archived',ident)
        if not row:raise Rejected('Сумма больше недоступна.')
        if route=='tuedit':
            await self.app.svc.aggregate_context(user,{'topup_admin':{'action':'edit','id':str(ident)}})
            await self.screen(chat,f"{rubles(row['amount'])} ₽\nВведите новую сумму или выберите действие.",[
                [('Включить / выключить',f'tutoggle:{ident}')],
                [('Выше',f'tumove:{ident}:up'),('Ниже',f'tumove:{ident}:down')],
                [('Удалить',f'tudelete:{ident}')],[('← К суммам','tupresets:0')]])
            return
        async with pool.acquire() as conn,conn.transaction():
            await conn.execute('SELECT id FROM topup_settings WHERE id=1 FOR UPDATE')
            if route=='tutoggle':
                existing=await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1',ident)
                if not existing or existing['archived']:
                    raise Rejected('Сумма больше недоступна.')
                gw,min_minor,max_minor=await self._lock_gateway_for_preset(conn,existing['gateway_id'])
                existing=await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1 FOR UPDATE',ident)
                if not existing or existing['archived']:
                    raise Rejected('Сумма больше недоступна.')
                new_enabled=not existing['enabled']
                if new_enabled:
                    await self._check_preset_invariants(
                        conn,gateway_id=existing['gateway_id'],currency=existing['currency'],
                        amount_minor=int(existing['amount']),min_minor=min_minor,max_minor=max_minor,
                        exclude_id=ident,will_be_active=True,
                    )
                    await self._ensure_preset_baseline(conn,existing,user)
                    saved=await conn.fetchrow(
                        """UPDATE topup_presets
                           SET enabled=true,revision=revision+1,changed_by=$2,changed_at=now()
                           WHERE id=$1
                           RETURNING *""",
                        ident,user,
                    )
                    await self._record_preset_history(
                        conn,gw=gw,saved=saved,actor=user,action='preset.updated',reason='Telegram admin tutoggle enable',
                    )
                else:
                    managed=(
                        existing['changed_by'] is not None
                        or existing['revision']>1
                        or gw['head_revision']>0
                        or bool(await conn.fetchval('SELECT EXISTS(SELECT 1 FROM r119_preset_versions WHERE preset_id=$1)',ident))
                    )
                    if managed:
                        await self._ensure_preset_baseline(conn,existing,user)
                        saved=await conn.fetchrow(
                            """UPDATE topup_presets
                               SET enabled=false,revision=revision+1,changed_by=$2,changed_at=now()
                               WHERE id=$1
                               RETURNING *""",
                            ident,user,
                        )
                        await self._record_preset_history(
                            conn,gw=gw,saved=saved,actor=user,action='preset.updated',reason='Telegram admin tutoggle disable',
                        )
                    else:
                        await conn.execute('UPDATE topup_presets SET enabled=false WHERE id=$1',ident)
            elif route=='tudelete':
                existing=await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1',ident)
                if not existing or existing['archived']:
                    raise Rejected('Сумма больше недоступна.')
                gw,_,_=await self._lock_gateway_for_preset(conn,existing['gateway_id'])
                existing=await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1 FOR UPDATE',ident)
                if not existing or existing['archived']:
                    raise Rejected('Сумма больше недоступна.')
                referenced=bool(await conn.fetchval(
                    """SELECT EXISTS(SELECT 1 FROM topup_orders WHERE preset_id=$1)
                           OR EXISTS(SELECT 1 FROM r119_preset_versions WHERE preset_id=$1)""",
                    ident,
                ))
                if referenced:
                    await self._ensure_preset_baseline(conn,existing,user)
                    saved=await conn.fetchrow(
                        """UPDATE topup_presets
                           SET enabled=false,archived=true,revision=revision+1,changed_by=$2,changed_at=now()
                           WHERE id=$1
                           RETURNING *""",
                        ident,user,
                    )
                    await self._record_preset_history(
                        conn,gw=gw,saved=saved,actor=user,action='preset.archived',reason='Telegram admin tudelete archive',
                    )
                else:
                    await conn.execute('DELETE FROM topup_presets WHERE id=$1',ident)
            elif route=='tumove':
                ids=[r['id'] for r in await conn.fetch('SELECT id FROM topup_presets WHERE NOT archived ORDER BY position,id')]
                if ident not in ids:raise Rejected('Сумма больше недоступна.')
                index=ids.index(ident)
                other=index+(-1 if parts[1]=='up' else 1)
                if 0<=other<len(ids):
                    ids[index],ids[other]=ids[other],ids[index]
                await conn.executemany('UPDATE topup_presets SET position=$2 WHERE id=$1',[(v,min(9999,i)) for i,v in enumerate(ids)])
        await self.app.svc.conversation(user,'home')
        await self.admin(user,chat,'tupresets','0')

    async def history(self,user,chat,page,admin=False):
        offset=max(0,page)*10
        if admin:
            try:
                rows=await self.app.pool.fetch(ORDER+' ORDER BY p.created_at DESC,p.id DESC LIMIT 11 OFFSET $1',offset)
            except Exception as exc:
                if type(exc).__name__!='UndefinedColumnError':
                    raise
                rows=await self.app.pool.fetch(ORDER_LEGACY+' ORDER BY p.created_at DESC,p.id DESC LIMIT 11 OFFSET $1',offset)
        else:
            rows=await self.app.pool.fetch("""
                SELECT p.id,p.amount,p.currency,p.status,t.mode,t.state
                FROM payments p LEFT JOIN topup_orders t ON t.payment_id=p.id
                WHERE p.user_id=$1 ORDER BY p.created_at DESC,p.id DESC LIMIT 11 OFFSET $2
            """,user,offset)
        lines=['История платежей' if admin else 'Мои платежи']
        buttons=[]
        for row in rows[:10]:
            state=row['state'] or {'succeeded':'paid','refunding':'refunding'}.get(row['status'],row['status'])
            label='Возврат в обработке' if state=='refunding' else LABELS[state]
            value=f"{row['amount']} XTR" if row['currency']=='XTR' else rubles(row['amount'])+' ₽'
            lines.append(f"{str(row['id'])[:8]} · {value} · {label}"
                         +(' · тест' if row['mode']=='demo' else ''))
            if not admin and row['state'] is not None:
                buttons.append([(str(row['id'])[:8],f"tuorder:{row['id']}")])
        prefix='tuaudit' if admin else 'tuhistory'
        nav=[]
        if page:nav.append(('← Назад',f'{prefix}:{page-1}'))
        if len(rows)>10:nav.append(('Далее →',f'{prefix}:{page+1}'))
        if nav:buttons.append(nav)
        buttons.append([('← Назад','tuadmin' if admin else 'topups:0')])
        await self.screen(chat,'\n'.join(lines),buttons)

