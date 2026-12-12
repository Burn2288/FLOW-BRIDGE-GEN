"""Saved opaque destinations and verified-subject click capture, no open redirect."""
from uuid import UUID,uuid4
from html import escape
from aiohttp import web
from elevenbot import r111_broadcasts as broadcasts
from .session_security import bearer


def register_clicks(app,pool,cfg,account):
    async def resolve(request):
        if request.query:raise web.HTTPUnprocessableEntity(text='INVALID_QUERY')
        try:
            async with pool.acquire() as conn,conn.transaction():
                url=await broadcasts.resolve_click(conn,request.match_info['token'])
                if request.method!='HEAD':await broadcasts.record_click(conn,request.match_info['token'],uuid4())
            # A redirect is a successful response; raising it sends it through
            # the R1 error envelope and discards Location for R1 clients.
            redirect=web.HTTPFound(location=url)
            return web.Response(status=redirect.status,headers=redirect.headers,body=redirect.body)
        except broadcasts.BroadcastError as error:
            raise web.HTTPNotFound() from error

    async def landing(request):
        if request.query:raise web.HTTPUnprocessableEntity(text='INVALID_QUERY')
        try:
            async with pool.acquire() as conn,conn.transaction(readonly=True):
                target=await broadcasts.resolve_click(conn,request.match_info['token'])
        except broadcasts.BroadcastError as error:raise web.HTTPNotFound() from error
        return web.Response(text='<!doctype html><html lang="ru" data-theme="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>FLOW BRIDGE — Переход</title><link rel="stylesheet" href="/assets/style.css"><script src="/assets/campaign-click.js" defer></script></head><body><main><section class="card"><h1>Переход по ссылке</h1><p>Откроется адрес, сохранённый в сообщении FLOW BRIDGE.</p><p id="campaign-target">__SAVED_TARGET__</p><p class="muted">При действующей пользовательской сессии переход учитывается с привязкой к получателю. Без подтверждённой сессии это только неподтверждённое посещение.</p><button id="campaign-continue" type="button">Перейти</button><p id="campaign-click-status" role="status" aria-live="polite"></p></section></main></body></html>'.replace('__SAVED_TARGET__',escape(target)),content_type='text/html')

    async def capture(request):
        bearer(request)
        if request.query:raise web.HTTPUnprocessableEntity(text='INVALID_QUERY')
        from .web import session_json
        data=await request.json(loads=session_json)
        if not isinstance(data,dict) or set(data)!={'event_id'}:raise web.HTTPUnprocessableEntity(text='INVALID_INPUT')
        try:
            event=UUID(data['event_id'])
            async with pool.acquire() as conn,conn.transaction():
                actor=await account(request,conn)
                result=await broadcasts.record_click(conn,request.match_info['token'],event,actor=actor,verified_subject=True)
            return web.json_response({'data':result,'request_id':request.get('r1_request_id')})
        except broadcasts.BroadcastError as error:
            return web.json_response({'error':{'code':error.code}},status=error.status)
        except (ValueError,TypeError):raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None

    app.router.add_get('/r111/c/{token}',landing)
    app.router.add_get('/api/v1/campaign-clicks/{token}',resolve)
    app.router.add_post('/api/v1/campaign-clicks/{token}',capture)
