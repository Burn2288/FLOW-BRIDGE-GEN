"""Shared scoped campaign adapter; isolated delivery only for polls/broadcasts."""
from uuid import UUID
from aiohttp import web
from elevenbot.admin_authority import current_capabilities
from elevenbot import r110_polls as polls
from elevenbot import r111_broadcasts as broadcasts
from elevenbot.r109_segments import SegmentConflict, SourceUnavailable, revision
from .session_security import bearer


def register_polls(app,pool,cfg,account):
    async def campaign_core(conn,id):
        if await conn.fetchval('SELECT EXISTS(SELECT 1 FROM r111_broadcasts WHERE id=$1)',UUID(str(id))):return broadcasts
        return polls

    async def body(request,allowed,required=None):
        from .web import session_json
        # Only versioned campaign draft envelopes may exceed the old12KiB
        # budget. Session/other mutation budgets remain unchanged.
        if (request.method=='POST' and request.path=='/api/v1/admin/campaigns') or (request.method=='PUT' and request.path.endswith('/draft')):
            request=request.clone(client_max_size=128*1024)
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
                if fn in (test_send,retry):
                    # No bot token/factory: this path cannot contact Telegram.
                    if data['kind']=='broadcast':
                        from elevenbot.r111_transport import run_isolated
                        await run_isolated(pool,cfg,UUID(data['queue_campaign_id']))
                    else:
                        from elevenbot.r110_transport import run_isolated
                        await run_isolated(pool,cfg,UUID(data['queue_campaign_id']))
                    async with pool.acquire() as conn,conn.transaction(isolation='repeatable_read'):
                        await account(request,conn)
                        if await current_capabilities(conn,actor) is None:raise web.HTTPForbidden()
                        data=await result_data(conn,actor,UUID(request.match_info['id']),isolated=True)
                return web.json_response({'data':data,'request_id':request.get('r1_request_id')},status=201 if fn is create else 200)
            except (polls.PollError,broadcasts.BroadcastError) as error:
                return web.json_response({'error':{'code':error.code,'message':error.message},'request_id':request.get('r1_request_id')},status=error.status)
            except SourceUnavailable as error:raise web.HTTPServiceUnavailable(text=str(error)) from None
            except SegmentConflict as error:raise web.HTTPConflict(text=str(error)) from None
            except (ValueError,TypeError,KeyError):raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
            except LookupError:raise web.HTTPNotFound() from None
        return handler

    async def result_data(conn,actor,id,*,isolated):
        if await campaign_core(conn,id) is broadcasts:
            if not isolated:raise ValueError('ISOLATED_ONLY')
            return await broadcasts.results(conn,actor,id)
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
        kind=request.query.get('kind','poll')
        if kind not in ('poll','broadcast'):raise ValueError('INVALID_KIND')
        return await (broadcasts if kind=='broadcast' else polls).history(conn,actor,cursor,limit)

    async def create(request,conn,actor):
        data=await body(request,{'kind','title','expected_revision','segment_id','segment_revision','content','reason'})
        operation=UUID(request.headers['Idempotency-Key'])
        if data['kind']=='broadcast':return await broadcasts.save_draft(conn,cfg,actor,data,operation)
        if data['kind']!='poll':raise ValueError('INVALID_KIND')
        return await polls.save_draft(conn,actor,data,operation)

    async def edit(request,conn,actor):
        data=await body(request,{'kind','title','expected_revision','segment_id','segment_revision','content','reason'})
        core=await campaign_core(conn,request.match_info['id'])
        if data['kind']=='broadcast' and core is broadcasts:return await broadcasts.save_draft(conn,cfg,actor,data,UUID(request.headers['Idempotency-Key']),broadcast_id=UUID(request.match_info['id']))
        if data['kind']!='poll' or core is not polls:raise ValueError('INVALID_KIND')
        return await polls.save_draft(conn,actor,data,UUID(request.headers['Idempotency-Key']),poll_id=UUID(request.match_info['id']))

    async def preview(request,conn,actor):
        data=await body(request,{'expected_revision'})
        core=await campaign_core(conn,request.match_info['id'])
        return await core.preview(conn,cfg,actor,UUID(request.match_info['id']),data)

    async def test_send(request,conn,actor):
        data=await body(request,{'preview_id','fingerprint','expected_revision','reason','isolated'})
        if data['isolated'] is not True:raise web.HTTPForbidden(text='REAL_SEND_ALLOWLIST_NOT_APPROVED')
        core=await campaign_core(conn,request.match_info['id'])
        return await core.confirm(conn,cfg,actor,UUID(request.match_info['id']),{k:v for k,v in data.items() if k!='isolated'})

    async def detail(request,conn,actor):
        if request.query:raise ValueError('INVALID_QUERY')
        core=await campaign_core(conn,request.match_info['id'])
        return await core.get(conn,UUID(request.match_info['id']))

    async def results(request,conn,actor):
        if set(request.query)-{'source'} or len(request.query.getall('source',[]))>1:raise ValueError('INVALID_QUERY')
        source=request.query.get('source','isolated')
        if source not in ('isolated','telegram'):raise ValueError('INVALID_SOURCE')
        return await result_data(conn,actor,UUID(request.match_info['id']),isolated=source=='isolated')

    async def answers(request,conn,actor):
        cursor,limit=paging(request,{'respondent_user_id','option_id'})
        return await polls.answer_history(conn,actor,UUID(request.match_info['id']),cursor=cursor,limit=limit,
            respondent_user_id=request.query.get('respondent_user_id'),option_id=request.query.get('option_id'))

    async def stop(request,conn,actor):
        data=await body(request,{'expected_revision','reason'})
        id=UUID(request.match_info['id']);core=await campaign_core(conn,id)
        dto=await core.get(conn,id)
        if dto['revision']!=data['expected_revision']:raise SegmentConflict('STALE_REVISION')
        await core.stop(conn,actor,id,data['reason'])
        return await result_data(conn,actor,id,isolated=True)

    async def retry(request,conn,actor):
        data=await body(request,{'expected_revision','reason'})
        id=UUID(request.match_info['id']);core=await campaign_core(conn,id)
        if core is not broadcasts:raise ValueError('BROADCAST_ONLY')
        dto=await core.get(conn,id)
        if dto['revision']!=data['expected_revision']:raise SegmentConflict('STALE_REVISION')
        if not isinstance(data['reason'],str) or not 1<=len(data['reason'].strip())<=200:raise ValueError('REASON_REQUIRED')
        if dto['state']!='r109_queued' or not dto['queue_campaign_id']:raise SegmentConflict('INVALID_STATE')
        # Never reset unknown/error/sent or retry_at/budget. Drive only existing
        # due pending deliveries through the same bounded isolated queue.
        await conn.execute("INSERT INTO audit_events(action,target) VALUES('r111_test_continue',$1)",id)
        return dto

    async def deliveries(request,conn,actor):
        cursor,limit=paging(request,{'status'})
        id=UUID(request.match_info['id']);core=await campaign_core(conn,id)
        if core is not broadcasts:raise ValueError('BROADCAST_ONLY')
        dto=await core.get(conn,id);offset=int(cursor or '0')
        if not 0<=offset<=10000:raise ValueError('INVALID_CURSOR')
        rows=await broadcasts.stage_rows(conn,UUID(dto['queue_campaign_id'])) if dto['queue_campaign_id'] else []
        status=request.query.get('status')
        if status and status not in ('pending','sending','sent','error','unknown','stopped'):raise ValueError('INVALID_STATUS')
        rows=sorted((r for r in rows if not status or r['effective_status']==status),key=lambda r:(r['chat_id'],r['position']))
        subjects={r['telegram_id']:str(r['user_id']) for r in await conn.fetch('SELECT user_id,telegram_id FROM campaign_recipients WHERE campaign_id=$1',UUID(dto['queue_campaign_id']))} if dto['queue_campaign_id'] else {}
        return {'items':[{'user_id':subjects[r['chat_id']],'stage':r['stage'],'status':r['effective_status'],
            'attempts':str(r['attempts']),'message_ids':[str(i) for i in r['message_ids']],
            'safe_error':r['safe_error']} for r in rows[offset:offset+limit]],
            'next_cursor':str(offset+limit) if len(rows)>offset+limit else None,
            'as_of':(await conn.fetchval('SELECT transaction_timestamp()')).isoformat()}

    app.router.add_post('/api/v1/admin/campaigns/{id}/retry',wrap(retry))
    app.router.add_get('/api/v1/admin/campaigns/{id}/deliveries',wrap(deliveries))
    app.router.add_post('/api/v1/admin/campaigns/{id}/stop',wrap(stop))
    app.router.add_get('/api/v1/admin/campaigns',wrap(history))
    app.router.add_post('/api/v1/admin/campaigns',wrap(create))
    app.router.add_put('/api/v1/admin/campaigns/{id}/draft',wrap(edit))
    app.router.add_post('/api/v1/admin/campaigns/{id}/preview',wrap(preview))
    app.router.add_post('/api/v1/admin/campaigns/{id}/test-send',wrap(test_send))
    app.router.add_get('/api/v1/admin/campaigns/{id}',wrap(detail))
    app.router.add_get('/api/v1/admin/campaigns/{id}/results',wrap(results))
    app.router.add_get('/api/v1/admin/campaigns/{id}/answers',wrap(answers))
