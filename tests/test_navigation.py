import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.methods import DeleteMessage, SendMessage

from elevenbot.aggregate import make_snapshot
from elevenbot.anymodel import model_store
from elevenbot.discovery import SnapshotStore
from elevenbot.tariff_admin import RUBLE_MENU
from elevenbot.telegram import MENU, TelegramApp
from test_admin_access import event
from test_ui import Bot


@pytest.fixture
def admin_already_signed_in():
    pass


class Transport(Bot):
    def __init__(self,pool):
        super().__init__()
        self.pool=pool
        self.next_id=1000
        self.messages={}
        self.events=[]
        self.fail_send=False
        self.fail_animation=False
        self.deny_delete=set()

    async def send(self,kind,text,markup):
        self.events.append(('send',kind))
        await asyncio.sleep(0)
        if (self.fail_send and kind=='text') or (self.fail_animation and kind=='gif'):
            self.events.append(('send_failed',kind))
            raise TelegramNetworkError(SendMessage(chat_id=100,text=text),'fixture timeout')
        self.next_id+=1
        self.messages[self.next_id]=(kind,text,markup)
        self.events.append(('new_id',self.next_id))
        return SimpleNamespace(message_id=self.next_id)

    async def send_message(self,chat,text,reply_markup=None):
        kind='keyboard' if hasattr(reply_markup,'remove_keyboard') else 'text'
        return await self.send(kind,text,reply_markup)

    async def send_photo(self,chat,photo,*,caption,reply_markup):
        return await self.send('welcome',caption,reply_markup)

    async def send_animation(self,chat,animation,*,caption,reply_markup):
        return await self.send('gif',caption,reply_markup)

    async def edit_message_text(self,text,*,chat_id,message_id,reply_markup=None):
        kind=self.messages[message_id][0]
        self.events.append(('edit',message_id))
        self.messages[message_id]=(kind,text,reply_markup)

    async def edit_message_caption(self,*,chat_id,message_id,caption,reply_markup=None):
        await self.edit_message_text(caption,chat_id=chat_id,message_id=message_id,reply_markup=reply_markup)

    async def delete_message(self,chat,message_id):
        active=await self.pool.fetchval('SELECT active_id FROM telegram_navigation WHERE chat_id=$1',chat)
        self.events.append(('delete',message_id,active))
        if message_id in self.deny_delete:
            raise TelegramBadRequest(DeleteMessage(chat_id=chat,message_id=message_id),"message can't be deleted")
        self.messages.pop(message_id,None)
        return True

    async def edit_message_reply_markup(self,*,chat_id,message_id,reply_markup):
        kind,text,_=self.messages[message_id]
        self.messages[message_id]=(kind,text,reply_markup)
        self.events.append(('strip',message_id))


async def test_one_navigation_panel_across_modes_and_restart(env,tmp_path):
    pool,cfg,_,_=env
    cfg=replace(cfg,access_mode='private',admin_ids=(100,),admin_password='fixture-password',
                anymodel_test_enabled=True,catalogue_path=str(tmp_path/'catalogue.json'))
    SnapshotStore(cfg.catalogue_path).write(make_snapshot([],[],[{'provider':'clodex','scope':'key_available'}]))
    model_store(cfg).write(make_snapshot([],[],[{'provider':'anymodel','scope':'key_available'}]))
    bot=Transport(pool)
    app=TelegramApp(pool,cfg,bot)
    n=0

    async def send(text=None,callback=None):
        nonlocal n
        n+=1
        await app.handle(event(n,text,callback=callback))

    async def panel(*,admin=False):
        state=await app.navigation.read(100)
        panels={key for key,(_,_,markup) in bot.messages.items() if hasattr(markup,'inline_keyboard')}
        assert state.active_id in panels
        markup=bot.messages[state.active_id][2]
        labels=[button.text for row in markup.inline_keyboard for button in row]
        # Owner Option B: DB role controls the main inline entry only.
        assert state.keyboard_labels == ()  # owner Option B removes reply UI
        assert (await app.reply_menu(100)).remove_keyboard
        main = bot.messages[state.panel_ids['r1']][2]
        if 100 in app.read_navigation.retired:
            assert main is None  # restart retires unknown controls without publishing home
        else:
            assert sum(map(len, main.inline_keyboard)) == 7
            assert main.inline_keyboard[-1][0].web_app.url == 'https://admin.flowgen.jcmir.ru/'
        return state

    async def replace_panel(text=None,callback=None,*,admin=False):
        old=(await app.navigation.read(100)).active_id
        start=len(bot.events)
        await send(text,callback)
        state=await panel(admin=admin)
        assert state.active_id is not None
        actions=bot.events[start:]
        if ('delete',old,state.active_id) in actions:
            cleanup=actions.index(('delete',old,state.active_id))
            assert actions.index(('new_id',state.active_id))<cleanup
        print('NAV_REPLACEMENT',actions,flush=True)
        return state

    await send('/start')
    welcome=await app.svc.welcome_message(100)
    protected=[welcome]
    for text in ('Ответ провайдера','⏳ Статус задачи'):
        protected.append((await bot.send_message(100,text)).message_id)
    first=await replace_panel('/aggregators')
    await app.navigation_keyboard(100,'Главное меню',await app.reply_menu(100),force=True)
    old_keyboard=(await app.navigation.read(100)).keyboard_id
    await app.navigation_keyboard(100,'Выберите агрегатор ниже.',await app.reply_menu(100),force=True)

    bot.deny_delete.add(first.active_id)
    await replace_panel('/aggregators')
    # Reopening the same read screen may be a successful edit/no-op.
    assert ('edit',first.active_id) in bot.events or ('strip',first.active_id) in bot.events
    start=len(bot.events)
    await replace_panel(callback='agroot:clodex')
    assert old_keyboard not in bot.messages
    await replace_panel(callback='providers')
    await replace_panel(callback='am')
    await send('/admin')
    await replace_panel(cfg.admin_password,admin=True)
    password_id=n
    await replace_panel(callback='agroot:clodex',admin=True)
    logged_out=await replace_panel('/admin_logout')
    count=len(bot.events)
    await send(callback='agmanage:clodex')
    assert len(bot.events)>count  # DB owner remains ADMIN after legacy logout.
    count=len(bot.events)
    assert not app.has_admin_session(100)  # no request context leaks

    app=TelegramApp(pool,cfg,bot)
    assert len(bot.events)==count
    logged_out=await replace_panel('/aggregators')

    count=len(bot.events)
    bot.fail_send=True
    with pytest.raises(TelegramNetworkError):
        await send(callback='am')
    assert await panel()==logged_out
    assert bot.events[count:]==[('send','text'),('send_failed','text')]
    print('NAV_FAILED',bot.events[count:],flush=True)
    bot.fail_send=False

    count=len(bot.events)
    await asyncio.gather(send(callback='am'),send(callback='providers'),send(callback='agroot:clodex'))
    assert bot.messages[(await panel()).active_id][1].startswith('CLODEX')
    assert (await app.navigation.read(100)).panel_ids['chooser'] in bot.messages
    assert all(message_id in bot.messages for message_id in protected)
    assert [action[1] for action in bot.events if action[0]=='delete' and action[1]<1000]==[password_id]
    print('NAV_RAPID',bot.events[count:],flush=True)


@pytest.mark.parametrize('admin',[False,True])
async def test_aggregator_keyboard_sends_fresh_panel(env,tmp_path,admin):
    pool,cfg,_,_=env
    cfg=replace(cfg,access_mode='private',admin_ids=(100,),admin_password='fixture-password',
                anymodel_test_enabled=True,catalogue_path=str(tmp_path/'catalogue.json'))
    SnapshotStore(cfg.catalogue_path).write(make_snapshot([],[],[{'provider':'clodex','scope':'key_available'}]))
    model_store(cfg).write(make_snapshot([],[],[{'provider':'anymodel','scope':'key_available'}]))
    await exercise_fresh_aggregators(pool,cfg,admin)


async def exercise_fresh_aggregators(pool,cfg,admin):
    bot=Transport(pool)
    app=TelegramApp(pool,cfg,bot)

    async def send(number,text):
        return await app.handle(event(number,text))

    async def active():
        state=await app.navigation.read(100)
        assert [i for i,(_,text,markup) in bot.messages.items()
                if hasattr(markup,'inline_keyboard') and 'Выберите агрегатор.' in text]==[state.active_id]
        markup=bot.messages[state.active_id][2]
        labels=[button.text for row in markup.inline_keyboard for button in row]
        assert 'Тарифы моделей' in labels
        assert 'CLODEX' in labels
        assert 'AnyModel' in labels
        return state.active_id

    async def open_and_check(number,text,previous=None):
        start=len(bot.events)
        await send(number, MENU[0] if text=='/aggregators' else text)
        state=await app.navigation.read(100)
        card=await active()
        hint=state.panel_ids['main_hint']
        assert bot.messages[hint][1]=='Выберите агрегатор ниже.'
        assert hint<card
        if previous:
            actions=bot.events[start:]
            deleted={item[1] for item in actions if item[0]=='delete'}
            assert hint==previous[1]
            assert ('send','keyboard') not in actions
            assert deleted=={previous[0], number}
            assert actions.index(('new_id',card))<actions.index(('delete',previous[0],card))
        return card,hint

    await send(1,'/start')
    if admin:
        await send(2,'/admin')
        await send(3,cfg.admin_password)
        assert not app.has_admin_session(100)
    start=len(bot.events)
    await send(5,'/start')
    state=await app.navigation.read(100)
    assert bot.events[start:].count(('send','keyboard'))==0  # removal already delivered
    assert bot.messages[state.keyboard_id][1]=='Главное меню'
    assert bot.messages[await app.svc.welcome_message(100)][2] is None
    await app.navigation.save(100,replace(state,keyboard_revision=0))
    previous=await open_and_check(4,'/aggregators')
    keyboard=bot.messages[(await app.navigation.read(100)).keyboard_id][2]
    assert keyboard.remove_keyboard is True
    welcome=await app.svc.welcome_message(100)
    previous=await open_and_check(6,'/aggregators',previous)
    assert previous[0]>welcome
    previous=await open_and_check(7,MENU[0],previous)
    await app.handle(event(8,callback='am'))
    provider=(await app.navigation.read(100)).active_id
    assert provider!=previous[0]
    assert all(message_id in bot.messages for message_id in previous)
    await send(9,MENU[1])
    works=(await app.navigation.read(100)).active_id
    previous=await open_and_check(10,'/aggregators',previous)
    assert works in bot.messages

    start=len(bot.events)
    bot.fail_animation=True
    with pytest.raises(TelegramNetworkError):
        await send(11,MENU[0])
    failed=bot.events[start:]
    assert failed==[('send','gif'),('send_failed','gif')]
    assert await active()==previous[0]
    assert all(message_id in bot.messages for message_id in (*previous,works,welcome))
    assert (await app.navigation.read(100)).panel_ids['main_hint']==previous[1]
    bot.fail_animation=False
    await asyncio.gather(send(12,MENU[0]),send(13,'/aggregators'))
    latest=await app.navigation.read(100)
    assert await active()==latest.panel_ids['chooser']
    assert [i for i,(_,text,_) in bot.messages.items()
            if text=='Выберите агрегатор ниже.']==[latest.panel_ids['main_hint']]
    assert previous[0] not in bot.messages and previous[1] in bot.messages
    print('CHOOSER_REPLACEMENT',{'admin':admin,'card':previous[0],'hint':previous[1],
                                 'works':works,'failed':failed},flush=True)


@pytest.mark.parametrize('admin',[False,True])
@pytest.mark.parametrize('populated',[False,True])
async def test_reply_keyboard_and_history_home(env,tmp_path,admin,populated):
    pool,cfg,_,user=env
    cfg=replace(cfg,access_mode='private',admin_ids=(100,),admin_password='fixture-password',
                anymodel_test_enabled=True,catalogue_path=str(tmp_path/'catalogue.json'))
    SnapshotStore(cfg.catalogue_path).write(make_snapshot([],[],[{'provider':'clodex','scope':'key_available'}]))
    model_store(cfg).write(make_snapshot([],[],[{'provider':'anymodel','scope':'key_available'}]))
    await exercise_reply_keyboard(pool,cfg,user,admin,populated)


async def exercise_reply_keyboard(pool,cfg,user,admin,populated):
    from aiogram.types import Document, MessageEntity

    from elevenbot.interaction import MOCK_IMAGE
    from elevenbot.telegram import WELCOME_TEXT

    class NoWelcome(Transport):
        # Legacy home now returns the approved main tree, preserving its asset.
        pass

    bot=NoWelcome(pool)
    app=TelegramApp(pool,cfg,bot)
    if populated:
        await app.svc.save_image_work(user,-6001,'fixture/image','fixture',
                                      SimpleNamespace(image=MOCK_IMAGE,filename='test.png'))
    n=0

    async def text(value,*,button=False):
        nonlocal n
        n+=1
        start=len(bot.events)
        await app.handle(event(n,value))
        actions=bot.events[start:]
        deletions=[item for item in actions if item[0]=='delete' and item[1]==n]
        assert bool(deletions)==button
        if button:
            assert actions[-1]==deletions[0]
            assert any(item[0] in ('edit','new_id') for item in actions[:-1])
        return actions

    async def click(route):
        nonlocal n
        n+=1
        await app.handle(event(n,callback=route))

    async def panel():
        state=await app.navigation.read(100)
        assert {i for i,(_,_,markup) in bot.messages.items() if hasattr(markup,'inline_keyboard')}=={message_id for key,message_id in state.panel_ids.items() if key!='main_hint'}
        assert state.keyboard_id in bot.messages or any(hasattr(markup,'remove_keyboard') for _,_,markup in bot.messages.values())
        screen=bot.messages[state.active_id]
        return screen[1],{button.text:button.callback_data for row in screen[2].inline_keyboard for button in row}

    if admin:
        await text('/admin')
        n+=1
        await app.handle(event(n,cfg.admin_password))
        assert not app.has_admin_session(100)

    aggregates=await text(MENU[0],button=True)
    chooser=await panel()
    assert 'Выберите агрегатор.' in chooser[0]
    assert 'Тарифы моделей' in chooser[1]
    assert 'CLODEX' in chooser[1]
    assert 'AnyModel' in chooser[1]
    assert (await app.navigation.read(100)).keyboard_labels == ()
    assert RUBLE_MENU not in (await app.navigation.read(100)).keyboard_labels

    old_panel=(await app.navigation.read(100)).active_id
    bot.fail_send=True
    n+=1
    with pytest.raises(TelegramNetworkError):
        await app.handle(event(n,MENU[1]))
    assert not any(action[0]=='delete' and action[1]==n for action in bot.events)
    assert (await app.navigation.read(100)).active_id==old_panel
    bot.fail_send=False

    works=await text(MENU[1],button=True)
    history,routes=await panel()
    assert ('Работ пока нет.' in history)==(not populated)
    assert ('Открыть работу №1' in routes)==populated
    route=routes['Главное меню']
    await click(route)
    assert await panel()==chooser
    await click('home')  # Existing legacy history buttons remain functional.
    assert await panel()==chooser
    balance=await text('💳 0 токенов',button=True)
    assert 'Зарезервировано: 0' in (await panel())[0]
    help_screen=await text(MENU[3],button=True)
    ruble_screen=await text(RUBLE_MENU,button=True)
    if True:  # synthetic owner100 has DB ADMIN independently of password attempt
        assert RUBLE_MENU in (await panel())[0]
        await click('home')
    from elevenbot.topup_ui import TOPUP_MENU

    await text(TOPUP_MENU,button=True)
    topup_text, topup_routes = await panel()
    assert 'Пополнение баланса' in topup_text
    await click(topup_routes['✏️ Своя сумма'])
    assert 'topup_amount' in await app.svc.aggregate_context(user)
    await text('/menu@DarkFlowGen_Bot')
    assert (await panel())[0] == 'Добро пожаловать!\nВыберите раздел.'
    n+=1
    command=event(n,'/aggregators')
    command=command.model_copy(update={'message':command.message.model_copy(update={
        'entities':[MessageEntity(type='bot_command',offset=0,length=5)],
    })})
    await app.handle(command)
    assert await panel()==chooser
    assert not await app.svc.aggregate_context(user)

    await text(TOPUP_MENU,button=True)
    await click((await panel())[1]['✏️ Своя сумма'])
    previous=(await app.navigation.read(100)).panel_ids
    await text(MENU[1],button=True)
    current=await app.navigation.read(100)
    assert current.panel_ids['works']!=previous['works']
    assert previous['works'] not in bot.messages
    assert all(bot.messages.get(message_id) for slot,message_id in previous.items() if slot!='works')
    assert not await app.svc.aggregate_context(user)

    await text('/aggregators')
    assert await app.svc.welcome_message(100) is not None
    await app.svc.save_welcome_message(100,999)
    await text('Обычное сообщение')
    n+=1
    document=event(n)
    document=document.model_copy(update={'message':document.message.model_copy(update={
        'document':Document(file_id='fixture',file_unique_id='fixture'), 'caption':MENU[1],
    })})
    await app.handle(document)
    assert not any(action[0]=='delete' and action[1]==n for action in bot.events)
    assert await app.svc.welcome_message(100)==999
    print('MENU_ACTIONS',{'admin':admin,'populated':populated,'history_route':route,'one_panel_per_section':True,
                          'aggregators':aggregates,'works':works,'balance':balance,'help':help_screen,
                          'ruble':ruble_screen,'failed_input_retained':True},
          flush=True)


@pytest.mark.parametrize('route', ['studio', 'account', 'information', 'model_history'])
async def test_main_menu_client_views(env, tmp_path, monkeypatch, route):
    from unittest.mock import AsyncMock
    from aiogram.methods import EditMessageText

    pool, cfg, _, _ = env
    cfg = replace(cfg, catalogue_path=str(tmp_path / 'catalogue.json'))
    title = 'Очень длинное название модели ' * 5
    models = [dict(provider='clodex', id=f'model-{i:02}', title=title + str(i), operations=['images.generate'])
              for i in range(11)]
    snapshot = make_snapshot(models, [], [dict(provider='clodex', scope='key_available')])
    SnapshotStore(cfg.catalogue_path).write(snapshot)
    bot = Transport(pool)
    app = TelegramApp(pool, cfg, bot)
    monkeypatch.setattr(app, 'store_models', AsyncMock(return_value=list(range(11))))
    sequence = 1

    async def view():
        state = await app.navigation.read(100)
        _, text, markup = bot.messages[state.active_id]
        keys = {b.callback_data: b.text for row in markup.inline_keyboard for b in row}
        return state.active_id, text, keys

    async def press(client_view, prefix):
        nonlocal sequence
        action, = [key for key in client_view[2] if key.startswith(prefix)]
        sequence += 1
        await app.handle(event(sequence, callback=action, source_message_id=client_view[0]))
        return await view()

    await app.handle(event(sequence, '/aggregators'))
    main = await view()
    if route in ('account', 'information'):
        action = 'section:2' if route == 'account' else 'section:3'
        detail = await press(main, action)
        assert ('Зарезервировано' if route == 'account' else '/support') in detail[1]
        # TG-03 adds this button to the same account entry point.
        if 'walletlog:0' in detail[2]:
            history = await press(detail, 'walletlog:0')
            assert 'История операций' in history[1]
            detail = await press(history, 'section:2')
        reply, duplicate = await asyncio.gather(press(detail, 'home'), press(detail, 'home'))
        assert reply == duplicate and reply[1:] == main[1:]
    else:
        studio = await press(main, 'provider:')
        if route == 'studio':
            assert (await press(studio, 'providers'))[1:] == main[1:]
        else:
            first = await press(studio, 'slist:current:image:')
            second = await press(first, f"slist:{snapshot['version']}:image:1")
            assert title in next(value for key, value in second[2].items() if key.startswith('smodel:'))
            assert all(len(key.encode()) <= 64 for key in second[2])
            card = await press(second, 'smodel:')
            assert title in card[1]
            works = await press(card, 'mwork:')
            back = await press(works, 'smodel:')
            assert back[1:] == card[1:]
            edit = bot.edit_message_text

            async def refuse_once(text, **kwargs):
                monkeypatch.setattr(bot, 'edit_message_text', edit)
                raise TelegramBadRequest(EditMessageText(text=text, **kwargs), "message can't be edited")

            monkeypatch.setattr(bot, 'edit_message_text', refuse_once)
            bot.deny_delete.add(back[0])
            restored = await press(back, 'slist:')
            assert restored[1:] == second[1:] and restored[0] != back[0]
            assert bot.messages[back[0]][2] is None
            # A second device has the old card cached; its callback arrives after fallback.
            start = len(bot.events)
            assert await press(back, 'mwork:') == restored
            assert len(bot.events) == start
            assert (await press(restored, 'smodel:'))[1:] == card[1:]
    live = [i for i, (_, _, kb) in bot.messages.items() if hasattr(kb, 'inline_keyboard')]
    assert live == [(await view())[0]]
    start = len(bot.events)
    current = await view()
    assert await press(main, 'provider:') == current
    assert len(bot.events) == start
