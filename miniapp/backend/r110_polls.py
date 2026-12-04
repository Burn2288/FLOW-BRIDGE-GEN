"""Poll-only campaign adapter; no broadcast editor or real send authorization."""
from uuid import UUID
from aiohttp import web
from elevenbot.admin_authority import current_capabilities
from elevenbot import r110_polls as polls
from elevenbot.r109_segments import SegmentConflict, SourceUnavailable, revision
from .session_security import bearer


def register_polls(app,pool,cfg,account):
    async def body(request,allowed,required=None):
        from .web import session_json
        data=await request.json(loads=session_json)
        if not isinstance(data,dict) or set(data)-set(allowed) or not set(required or allowed)<=data.keys():
            raise ValueError('INVALID_FIELDS')
        return data

    def paging(request,allowed=()):
        if set(request.query)-{'cursor','limit',*allowed} or any(len(request.query.getall(k))!=1 for k in request.query):
            raise ValueError('INVALID_QUERY')
        limit=int(request.query.get('limit','20'))
        if not 1<=limit<=50:raise ValueError('INVALID_LIMIT')
        return request.query.get('cursor'),limit

    def wrap(fn):
        async def handler(request):
            try:
                bearer(request)
                if request.method!='GET' and request.query:raise ValueError('INVALID_QUERY')
                async with pool.acquire() as conn,conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor=await account(request,conn)
                    if await current_capabilities(conn,actor) is None:raise web.HTTPForbidden()
                    data=await fn(request,conn,actor)
                if fn is test_send:
                    # No bot token/factory: this path cannot contact Telegram.
                    from elevenbot.r110_transport import run_isolated
                    await run_isolated(pool,cfg,UUID(data['queue_campaign_id']))
                    async with pool.acquire() as conn,conn.transaction(isolation='repeatable_read'):
                        await account(request,conn)
                        if await current_capabilities(conn,actor) is None:raise web.HTTPForbidden()
                        data=await result_data(conn,actor,UUID(request.match_info['id']),isolated=True)
                return web.json_response({'data':data,'request_id':request.get('r1_request_id')},status=201 if fn is create else 200)
            except polls.PollError as error:
                raise {403:web.HTTPForbidden,404:web.HTTPNotFound,409:web.HTTPConflict,422:web.HTTPUnprocessableEntity}[error.status](text=error.code) from None
            except SourceUnavailable as error:raise web.HTTPServiceUnavailable(text=str(error)) from None
            except SegmentConflict as error:raise web.HTTPConflict(text=str(error)) from None
            except (ValueError,TypeError,KeyError):raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
            except LookupError:raise web.HTTPNotFound() from None
        return handler

    async def result_data(conn,actor,id,*,isolated):
        data=await polls.results(conn,actor,id,isolated=isolated)
        dto=await polls.get(conn,id)
        delivered=int(data['recorded_deliveries']);answered=int(data['responses'])
        return {**data,'id':dto['id'],'title':dto['title'],'question':dto['content']['question'],'state':dto['state'],
            'platform_accepted':str(delivered) if not isolated and delivered else None,
            'test_transport_accepted':str(delivered) if isolated else None,
            'answered_users':str(answered) if delivered else None,
            'response_rate_percent':data['participation_percent'],
            'options':[{**o,'count':o['votes'] if delivered else None,
              'percent':str(round(int(o['votes'])*100/answered,2)) if answered else None} for o in data['options']],
            'definitions':'Актуальные сохранённые ответы; история до начала учёта недоступна. При нескольких вариантах сумма долей может превышать 100%. Принятие транспортом не означает прочтение. Время ответа Telegram неизвестно; показывается время получения.'}

    async def history(request,conn,actor):
        cursor,limit=paging(request,{'kind'})
        if request.query.get('kind','poll')!='poll':raise ValueError('POLL_ONLY')
        return await polls.history(conn,actor,cursor,limit)

    async def create(request,conn,actor):
        data=await body(request,{'kind','title','expected_revision','segment_id','segment_revision','content','reason'})
        if data['kind']!='poll':raise ValueError('POLL_ONLY')
        operation=UUID(request.headers['Idempotency-Key'])
        return await polls.save_draft(conn,actor,data,operation)

    async def edit(request,conn,actor):
        data=await body(request,{'kind','title','expected_revision','segment_id','segment_revision','content','reason'})
        if data['kind']!='poll':raise ValueError('POLL_ONLY')
        return await polls.save_draft(conn,actor,data,UUID(request.headers['Idempotency-Key']),poll_id=UUID(request.match_info['id']))

    async def preview(request,conn,actor):
        data=await body(request,{'expected_revision'})
        return await polls.preview(conn,cfg,actor,UUID(request.match_info['id']),data)

    async def test_send(request,conn,actor):
        data=await body(request,{'preview_id','fingerprint','expected_revision','reason','isolated'})
        if data['isolated'] is not True:raise web.HTTPForbidden(text='REAL_SEND_ALLOWLIST_NOT_APPROVED')
        return await polls.confirm(conn,cfg,actor,UUID(request.match_info['id']),{k:v for k,v in data.items() if k!='isolated'})

    async def detail(request,conn,actor):
        if request.query:raise ValueError('INVALID_QUERY')
        return await polls.get(conn,UUID(request.match_info['id']))

    async def results(request,conn,actor):
        if set(request.query)-{'source'} or len(request.query.getall('source',[]))>1:raise ValueError('INVALID_QUERY')
        source=request.query.get('source','isolated')
        if source not in ('isolated','telegram'):raise ValueError('INVALID_SOURCE')
        return await result_data(conn,actor,UUID(request.match_info['id']),isolated=source=='isolated')

    async def answers(request,conn,actor):
        cursor,limit=paging(request,{'respondent_user_id','option_id'})
        return await polls.answer_history(conn,actor,UUID(request.match_info['id']),cursor=cursor,limit=limit,
            respondent_user_id=request.query.get('respondent_user_id'),option_id=request.query.get('option_id'))

    app.router.add_get('/api/v1/admin/campaigns',wrap(history))
    app.router.add_post('/api/v1/admin/campaigns',wrap(create))
    app.router.add_put('/api/v1/admin/campaigns/{id}/draft',wrap(edit))
    app.router.add_post('/api/v1/admin/campaigns/{id}/preview',wrap(preview))
    app.router.add_post('/api/v1/admin/campaigns/{id}/test-send',wrap(test_send))
    app.router.add_get('/api/v1/admin/campaigns/{id}',wrap(detail))
    app.router.add_get('/api/v1/admin/campaigns/{id}/results',wrap(results))
    app.router.add_get('/api/v1/admin/campaigns/{id}/answers',wrap(answers))
