"""R1-06 functional evidence: disposable PG, synthetic actors/media, no live provider."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
import regex

from elevenbot.core import Service
from elevenbot.r106_library import LibraryError, grapheme_excerpt, price_label


async def seed_work(pool,user,kind,index,stamp=None):
    ident=uuid4();stamp=stamp or datetime.now(timezone.utc)-timedelta(minutes=1)
    prompt='Тест 👩🏽‍💻 '+str(index)+' полный промпт'
    if kind=='image':
        await pool.execute("INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename,created_at) VALUES($1,$2,$3,'fixture-image',$4,$5,'test.png',$6)",ident,-(ident.int%10**15),user,prompt,b'\x89PNG\r\n\x1a\nfixture',stamp)
    elif kind=='video':
        await pool.execute("INSERT INTO video_jobs(id,user_id,model_id,prompt,cost_usd,status,video,expires_at,created_at) VALUES($1,$2,'fixture-video',$3,0,'succeeded',$4,now()+interval '1 day',$5)",ident,user,prompt,b'\x00\x00\x00\x18ftypisom-fixture',stamp)
    elif kind=='audio':
        await pool.execute("INSERT INTO task_speech_works(id,user_id,model_id,title,input,cost_tokens,claimed,audio,created_at) VALUES($1,$2,'fixture-speech','Fixture',$3,0,true,$4,$5)",ident,user,prompt,b'ID3'+b'x'*128,stamp)
    else:
        provider='fixture'+str(index)
        request={'provider':provider,'model':'fixture-music','operation':'audio.generate','prompt':prompt,'params':{'duration':5}}
        await pool.execute("INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,accepted_at) VALUES($1,$2,$3,'fixture-music','audio.generate',$4::jsonb,$5::jsonb,'accepted',now())",ident,user,provider,json.dumps(request),json.dumps({'total':'999999','bot_unit':'tokens'}))
        await pool.execute("INSERT INTO clodex_music_jobs(id,user_id,provider,chat_id,status,mp3,created_at) VALUES($1,$2,$3,100,'ready',$4,$5)",ident,user,provider,b'ID3'+b'x'*128,stamp)
    return str(ident)


@pytest.mark.parametrize('kind',['image','video','audio','music'])
async def test_four_category_boundaries_snapshot_cursor_and_owned_card(env,kind):
    pool,cfg,svc,user=env
    stamp=datetime.now(timezone.utc)-timedelta(minutes=2);ids=[]
    for count in (0,1,5,6,10,11):
        for i in range(len(ids),count):ids.append(await seed_work(pool,user,kind,i,stamp))
        cursor=None;seen=[];pages=[]
        while True:
            data=await svc.library_page(user,kind,cursor)
            assert len(data['items'])<=5
            pages.append(len(data['items']));seen.extend(w['id'] for w in data['items'])
            assert all(w['kind']==kind and w['price']['amount'] is None for w in data['items'])
            cursor=data['next_cursor']
            if not cursor:break
        assert seen==sorted(ids,reverse=True)
        assert len(pages)==max(1,(count+4)//5)
    first=await svc.library_page(user,kind)
    old_next=first['next_cursor']
    await seed_work(pool,user,kind,99,datetime.now(timezone.utc)+timedelta(seconds=1))
    second=await svc.library_page(user,kind,old_next)
    assert [w['id'] for w in second['items']]==sorted(ids,reverse=True)[5:10]
    other=await svc.identity(101);await svc.accept(other)
    with pytest.raises(LibraryError):await svc.library_page(other,kind,old_next)
    with pytest.raises(LibraryError):await svc.library_page(user,kind,old_next[:-1]+('0' if old_next[-1]!='0' else '1'))
    for limit in (0,6,True):
        with pytest.raises(LibraryError):await svc.library_page(user,kind,limit=limit)
    item=first['items'][0];before=await pool.fetchval('SELECT count(*) FROM ledger')
    card=await svc.library_work(user,kind,item['id'])
    draft=await svc.library_repeat(user,kind,item['id'])
    assert draft['draft']['inputs']['prompt']==card['prompt']
    assert 'price' not in draft['draft'] and draft['draft']['mode']=='live'
    assert (await svc.library_media(user,kind,item['id']))['data']
    for method in (svc.library_work,svc.library_repeat,svc.library_media):
        with pytest.raises(LibraryError):await method(other,kind,item['id'])
    assert await pool.fetchval('SELECT count(*) FROM ledger')==before
    assert await pool.fetchval('SELECT count(*) FROM task_dispatch')==0
    assert await pool.fetchval('SELECT count(*) FROM jobs')==0


@pytest.mark.parametrize('cluster',['👩🏽‍💻','🇺🇦','e\u0301','👨‍👩‍👧‍👦','क्\u200dष'])
def test_excerpt_exact_32_extended_graphemes(cluster):
    text=cluster*33
    assert grapheme_excerpt(text)==cluster*32+'…'
    assert len(regex.findall(r'\X',grapheme_excerpt(text)[:-1]))==32
    assert grapheme_excerpt(cluster*32)==cluster*32
    assert price_label({'amount':None,'funding':'unknown'})=='Цена неизвестна'
    assert price_label({'amount':'0','funding':'free'})=='Бесплатно'
    assert price_label({'amount':'7','funding':'grant'}).startswith('Грант')


async def test_actual_settlement_funding_and_old_tariff_independence(env,confirmed_credit):
    from elevenbot.task_wallet import reserve_task_tokens,settle_task_tokens
    pool,cfg,svc,owner=env
    for index,funding in enumerate(('paid','grant','mixed')):
        user=owner if index==0 else await svc.identity(110+index)
        if index:await svc.accept(user)
        if funding in ('paid','mixed'):await confirmed_credit(pool,cfg,user,100,'r106-fixture-'+funding)
        if funding in ('grant','mixed'):
            async with pool.acquire() as c,c.transaction():
                await svc.movement(c,user,'live','r106-grant-'+funding,'pilot_grant',10 if funding=='mixed' else 100,0)
        ident=uuid4();update=-(ident.int%10**15)
        request={'provider':'fixture','model':'fixture-image','operation':'images.generate','prompt':'Original','params':{'seed':17}}
        async with pool.acquire() as c,c.transaction():
            await c.execute("INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,accepted_at,update_id) VALUES($1,$2,'fixture','fixture-image','images.generate',$3::jsonb,$4::jsonb,'accepted',now(),$5)",ident,user,json.dumps(request),json.dumps({'total':'17'}),update)
            await c.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'completed')",ident)
            await reserve_task_tokens(c,user,ident,17)
            await settle_task_tokens(c,ident)
            work=uuid4()
            await c.execute("INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename) VALUES($1,$2,$3,'fixture-image','Original',$4,'test.png')",work,update,user,b'fixture')
        card=await svc.library_work(user,'image',str(work))
        assert card['price']=={'amount':'17','unit':'токенов DarkFlow | Gen','funding':funding,'source':'ledger'}
        assert (await svc.library_repeat(user,'image',str(work)))['draft']['inputs']=={'seed':17,'prompt':'Original'}
        # A newly edited pricing rule must never reprice an old captured work.
        await pool.execute("INSERT INTO task_price_rules(provider,model_id,kind,amount) VALUES('fixture',$1,'fixed',900) ON CONFLICT(provider,model_id) DO UPDATE SET amount=excluded.amount",'fixture-image')
        assert (await svc.library_work(user,'image',str(work)))['price']==card['price']
    # Confirmed zero accounting is free; an accepted quote without accounting is unknown.
    music=await seed_work(pool,owner,'music',50)
    assert (await svc.library_work(owner,'music',music))['price']['amount'] is None
    await pool.execute("INSERT INTO task_price_accounting(quote_id,user_debit,user_refund,reference) VALUES($1,0,0,'synthetic confirmed free settlement')",__import__('uuid').UUID(music))
    assert (await svc.library_work(owner,'music',music))['price']['funding']=='free'


async def test_expired_bytes_keep_metadata_and_prompts_after_cleanup(env):
    from elevenbot.worker import Worker
    from elevenbot.providers import MockProvider
    pool,cfg,svc,user=env
    image=await seed_work(pool,user,'image',0)
    video=await seed_work(pool,user,'video',0)
    audio=await seed_work(pool,user,'audio',0)
    for table,ident in [('image_works',image),('video_jobs',video),('task_speech_works',audio)]:
        await pool.execute(f'UPDATE {table} SET expires_at=now()-interval \'1 minute\' WHERE id=$1',__import__('uuid').UUID(ident))
    await Worker(pool,cfg,MockProvider()).cleanup()
    for kind,ident in [('image',image),('video',video),('audio',audio)]:
        card=await svc.library_work(user,kind,ident)
        assert card['prompt'] and card['media']['state']=='expired'
        with pytest.raises(LibraryError) as error:await svc.library_media(user,kind,ident)
        assert error.value.status==410


async def test_real_http_card_repeat_download_foreign_and_quote_adapter(env,monkeypatch):
    from aiohttp.test_utils import TestClient,TestServer
    from miniapp.backend.web import create_app
    from miniapp.tests.test_miniapp import signed
    from unittest.mock import AsyncMock
    pool,cfg,svc,user=env;cfg=replace(cfg,token='fixture')
    other=await svc.identity(101);await svc.accept(other)
    ident=await seed_work(pool,user,'image',0)
    estimate=SimpleNamespace(id=uuid4(),price={'total':'99','bot_unit':'fixture unit'})
    requote=AsyncMock(return_value=estimate)
    monkeypatch.setattr('elevenbot.r106_telegram_library.requote_library_draft',requote)
    headers={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru'}
    async with TestClient(TestServer(create_app(pool,cfg)),headers=headers) as client:
        tokens=[]
        for actor in (100,101):
            r=await client.post('/api/v1/session',json={'initData':signed('fixture',actor)})
            assert r.status==200;tokens.append({'Authorization':'Bearer '+(await r.json())['token']})
        own,foreign=tokens
        page=await client.get('/api/v1/works?kind=image&limit=5',headers=own)
        assert page.status==200 and len((await page.json())['items'])==1
        path=f'/api/v1/works/image/{ident}'
        assert (await client.get(path+'/metadata',headers=foreign)).status==404
        assert (await client.get(path,headers=foreign)).status==404
        assert (await client.post(path+'/repeat',headers=foreign)).status==404
        before=await pool.fetchval('SELECT count(*) FROM ledger')
        response=await client.get(path,headers=own)
        assert response.status==200 and response.content_type=='image/png'
        repeated=await (await client.post(path+'/repeat',headers=own)).json()
        new=await client.post(path+'/repeat/quote',headers=own,json=repeated['draft'])
        assert new.status==201 and (await new.json())['quote_id']==str(estimate.id)
        assert requote.call_count==1 and requote.call_args.args[-1]==repeated['draft']
        bad=dict(repeated['draft'],binding_id='foreign:other:images.generate')
        assert (await client.post(path+'/repeat/quote',headers=own,json=bad)).status==422
        assert await pool.fetchval('SELECT count(*) FROM ledger')==before
        assert await pool.fetchval('SELECT count(*) FROM jobs')==0
