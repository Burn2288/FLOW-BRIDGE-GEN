"""Thin BC15 HTTP adapter; PostgreSQL is the only published authority."""
from uuid import UUID, uuid4
from aiohttp import web
from .session_security import bearer


def register_legal(app,pool,cfg,account):
    def wrap(fn,*,public=False,admin=False):
        async def handler(request):
            from elevenbot import r121_legal as legal
            from elevenbot.admin_authority import current_capabilities
            try:
                if not public:bearer(request)
                if request.method in ('POST','DELETE') and request.query:raise ValueError('Unsupported query')
                async with pool.acquire() as conn,conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor=None if public else await account(request,conn)
                    if admin and await current_capabilities(conn,actor) is None:raise web.HTTPForbidden()
                    result=await fn(request,conn,actor,legal)
                return web.json_response({'data':result,'request_id':request.get('r1_request_id',str(uuid4()))})
            except legal.LegalError as error:
                status=getattr(error,'status',422);code=getattr(error,'code','LEGAL_INVALID_INPUT')
                exc={403:web.HTTPForbidden,404:web.HTTPNotFound,409:web.HTTPConflict,422:web.HTTPUnprocessableEntity,503:web.HTTPServiceUnavailable}.get(status,web.HTTPUnprocessableEntity)
                raise exc(text=code) from None
            except (ValueError,TypeError,KeyError):raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
        return handler

    def kind(request):
        value=request.match_info['kind']
        if value not in ('terms','privacy'):raise web.HTTPNotFound()
        return value

    async def body(request,allowed):
        from .web import session_json
        # Legal Markdown alone has a larger finite budget; other APIs retain12KiB.
        # JSON escaping can expand an otherwise valid100KiB UTF-8 document.
        reader=request.clone(client_max_size=768*1024) if request.method=='POST' and request.path.endswith('/draft') else request
        data=await reader.json(loads=session_json)
        if not isinstance(data,dict) or set(data)!=set(allowed):raise ValueError('Invalid fields')
        return data

    async def document(request,conn,actor,legal):
        if request.query:raise ValueError('Unsupported query')
        return await legal.current(conn,kind(request))

    async def bundle(request,conn,actor,legal):
        if request.query:raise ValueError('Unsupported query')
        return await legal.bundle(conn)

    async def draft(request,conn,actor,legal):
        return await legal.save_draft(conn,actor,kind(request),await body(request,{'markdown','expected_revision','reason'}))

    async def preview(request,conn,actor,legal):
        return await legal.preview(conn,actor,kind(request),await body(request,{'draft_version','expected_revision'}))

    async def discard(request,conn,actor,legal):
        await legal.delete_draft(conn,actor,kind(request),await body(request,{'expected_revision','reason'}))
        return await legal.current(conn,kind(request))

    async def publish(request,conn,actor,legal):
        return await legal.publish(conn,actor,kind(request),await body(request,{'expected_revision','preview_id','fingerprint','reason'}))

    async def rollback(request,conn,actor,legal):
        return await legal.rollback(conn,actor,kind(request),await body(request,{'expected_revision','source_version','preview_id','fingerprint','reason'}))

    async def history(request,conn,actor,legal):
        if set(request.query)-{'cursor','limit'} or any(len(request.query.getall(k))!=1 for k in request.query):raise ValueError('Invalid page')
        limit=int(request.query.get('limit','20'))
        if not 1<=limit<=50:raise ValueError('Invalid limit')
        cursor=request.query.get('cursor')
        if cursor is not None and len(cursor)>200:raise ValueError('Invalid cursor')
        return await legal.versions(conn,kind(request),cursor,limit)

    async def accept(request,conn,actor,legal):
        from .r1_access import request_id
        data=await body(request,{'documents'})
        from elevenbot.core import Service
        receipt=await legal.accept(conn,actor,data['documents'],'user_app',UUID(request_id(request,required=True)))
        await Service(pool,cfg).project_consent(conn,actor)
        return receipt

    async def revoke(request,conn,actor,legal):
        from .r1_access import request_id
        await body(request,set())
        return await legal.revoke(conn,actor,'user_app',UUID(request_id(request,required=True)))

    async def export(request,conn,actor,legal):
        if request.query:raise ValueError('Unsupported query')
        result=await legal.export(conn,actor)
        result['legacy_legal_consents']=[{k:str(v) for k,v in dict(row).items()} for row in await conn.fetch('SELECT * FROM legacy_legal_consents WHERE user_id=$1 ORDER BY platform,external_id',actor)]
        result['current_documents']=[await legal.current(conn,k) for k in ('terms','privacy')]
        return result

    async def admin_export(request,conn,actor,legal):
        if request.query:raise ValueError('Unsupported query')
        result=await legal.export(conn)
        result['legacy_legal_consents']=[{k:str(v) for k,v in dict(row).items()} for row in await conn.fetch('SELECT * FROM legacy_legal_consents ORDER BY user_id,platform,external_id')]
        return result

    app.router.add_get('/api/v1/legal',wrap(bundle,public=True))
    app.router.add_get('/api/v1/legal/export',wrap(export))
    app.router.add_get('/api/v1/admin/legal/export',wrap(admin_export,admin=True))
    app.router.add_get('/api/v1/legal/{kind}',wrap(document,public=True))
    app.router.add_post('/api/v1/consents',wrap(accept))
    app.router.add_post('/api/v1/consents/revoke',wrap(revoke))
    app.router.add_get('/api/v1/admin/legal/{kind}/versions',wrap(history,admin=True))
    app.router.add_delete('/api/v1/admin/legal/{kind}/draft',wrap(discard,admin=True))
    for action,fn in [('draft',draft),('preview',preview),('publish',publish),('rollback',rollback)]:
        app.router.add_post('/api/v1/admin/legal/{kind}/'+action,wrap(fn,admin=True))
