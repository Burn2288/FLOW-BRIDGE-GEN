"""ADMIN adapter for segments and isolated communication test queues.

No send endpoint and no Telegram transport factory. R1-10/11 editors stay absent.
"""
import json
from uuid import UUID

from aiohttp import web
from .session_security import bearer

from elevenbot.admin_authority import current_capabilities
from elevenbot.r121_legal import bundle as legal_bundle
from elevenbot.r109_segments import SegmentConflict, SourceUnavailable, save_segment, preview, revision
from elevenbot import r109_campaigns


def register_communications(app,pool,cfg,account):
    def wrap(fn,*,user=False):
        async def handler(request):
            try:
                bearer(request)
                if request.method=='POST' and request.query:raise ValueError('Unsupported query')
                async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read' if request.method=='GET' or fn is audience else 'read_committed'):
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor=await account(request,conn)
                    if not user and await current_capabilities(conn,actor) is None:
                        raise web.HTTPForbidden()
                    value=await fn(request,conn,actor)
                return web.json_response({'data':value,'request_id':request.get('r1_request_id')},status=201 if request.method=='POST' and fn is save else 200)
            except SourceUnavailable as error:
                raise web.HTTPServiceUnavailable(text=str(error)) from None
            except SegmentConflict as error:
                raise web.HTTPConflict(text=str(error)) from None
            except (ValueError,TypeError,KeyError):
                raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
            except LookupError:
                raise web.HTTPNotFound() from None
        return handler

    async def body(request,allowed,required=None):
        from .web import session_json
        data=await request.json(loads=session_json)
        if not isinstance(data,dict) or set(data)-set(allowed) or not set(required or allowed)<=data.keys():
            raise ValueError('Invalid fields')
        return data

    def page(request):
        if set(request.query)-{'cursor','limit'} or any(len(request.query.getall(k))!=1 for k in request.query):
            raise ValueError('Invalid page')
        limit=int(request.query.get('limit','20'))
        if not 1<=limit<=50:raise ValueError('Invalid limit')
        return UUID(request.query['cursor']) if 'cursor' in request.query else None,limit

    async def sources(request,conn,actor):
        if request.query:raise ValueError('Unsupported filter')
        polls=bool(await conn.fetchval("SELECT to_regclass('campaign_polls') IS NOT NULL AND to_regclass('poll_current_answers') IS NOT NULL"))
        coverage=await conn.fetchval('SELECT started_at FROM r108_activity_coverage WHERE id=1')
        from elevenbot.r110_polls import source_polls
        catalog=await source_polls(conn,actor,limit=50)
        return {'poll_source_available':polls,'polls':catalog['items'],'polls_next_cursor':catalog['next_cursor'],'activity_coverage_start':coverage.isoformat() if coverage else None,
          'consent_version':(await legal_bundle(conn))['version'],
          'legal_dependency_status':'IMPLEMENTED_PENDING_AUDIT_R1_21_05','delivery_mode':'isolated_only',
          'notice':'Согласие проверяется по точной опубликованной паре документов в PostgreSQL. Реальная отправка отключена.'}

    async def segments(request,conn,actor):
        cursor,limit=page(request)
        rows=await conn.fetch('SELECT id,name,revision,predicate FROM audience_segments WHERE NOT archived AND ($1::uuid IS NULL OR id>$1) ORDER BY id LIMIT $2',cursor,limit+1)
        return {'items':[{'id':str(r['id']),'name':r['name'],'revision':str(r['revision']),'predicate':json.loads(r['predicate'])} for r in rows[:limit]],'next_cursor':str(rows[limit-1]['id']) if len(rows)>limit else None}

    async def save(request,conn,actor):
        data=await body(request,{'id','name','expected_revision','predicate'},{'name','expected_revision','predicate'})
        operation=UUID(request.headers['Idempotency-Key'])
        return await save_segment(conn,actor,data,operation)

    async def audience(request,conn,actor):
        data=await body(request,{'id','expected_revision'})
        # A stable saved version, not a free-text query or caller-provided list.
        return await preview(conn,cfg,actor,UUID(data['id']),revision(data['expected_revision']))

    async def campaigns(request,conn,actor):
        cursor,limit=page(request)
        rows=await conn.fetch('SELECT campaign_id FROM r109_communication_campaigns WHERE ($1::uuid IS NULL OR campaign_id>$1) ORDER BY campaign_id LIMIT $2',cursor,limit+1)
        return {'items':[await r109_campaigns.result(conn,r['campaign_id']) for r in rows[:limit]],'next_cursor':str(rows[limit-1]['campaign_id']) if len(rows)>limit else None}

    async def queue(request,conn,actor):
        data=await body(request,{'preview_id','fingerprint'})
        if not isinstance(data['fingerprint'],str) or len(data['fingerprint'])!=64:raise ValueError('Invalid fingerprint')
        return await r109_campaigns.materialize(conn,cfg,actor,UUID(data['preview_id']),data['fingerprint'])

    async def detail(request,conn,actor):
        if request.query:raise ValueError('Unsupported filter')
        return await r109_campaigns.result(conn,UUID(request.match_info['id']))

    async def stop(request,conn,actor):
        data=await body(request,{'reason'})
        if not isinstance(data['reason'],str) or not 1<=len(data['reason'].strip())<=200:raise ValueError('Reason required')
        return await r109_campaigns.stop(conn,UUID(request.match_info['id']),actor,data['reason'])

    async def click(request,conn,actor):
        data=await body(request,{'campaign_id','event_id'})
        return await r109_campaigns.record_click(conn,actor,UUID(data['campaign_id']),UUID(data['event_id']))

    app.router.add_get('/api/v1/admin/segments/sources',wrap(sources))
    app.router.add_get('/api/v1/admin/segments',wrap(segments))
    app.router.add_post('/api/v1/admin/segments',wrap(save))
    app.router.add_post('/api/v1/admin/segments/preview',wrap(audience))
    app.router.add_get('/api/v1/admin/communication-tests',wrap(campaigns))
    app.router.add_post('/api/v1/admin/communication-tests',wrap(queue))
    app.router.add_get('/api/v1/admin/communication-tests/{id}',wrap(detail))
    app.router.add_post('/api/v1/admin/communication-tests/{id}/stop',wrap(stop))
    app.router.add_post('/api/v1/communication-clicks',wrap(click,user=True))
