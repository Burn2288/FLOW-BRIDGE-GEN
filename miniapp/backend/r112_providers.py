"""Scoped ADMIN registry adapter. Fixture tests are always offline.

Read-only catalogue/balance I/O runs outside PostgreSQL transactions. There is
no generation, secret-value write/read, or client-selected transport endpoint.
"""
from uuid import UUID,uuid4
from aiohttp import web
from elevenbot import provider_lifecycle as core
from elevenbot.r112_templates import TemplateError,KINDS,example_template,HOSTS,SECRET_HOSTS
from elevenbot.r112_egress import probe,EgressError
from .session_security import bearer


def register_providers(app,pool,cfg,account,registry):
    if registry is None:
        from elevenbot.aggregate import ProviderRegistry
        registry=ProviderRegistry()
    async def body(request,allowed,required=None):
        from .web import session_json
        if request.method in ('POST','PUT') and (request.path=='/api/v1/admin/providers' or request.path.endswith('/draft')):
            request=request.clone(client_max_size=64*1024)
        data=await request.json(loads=session_json)
        if not isinstance(data,dict) or set(data)-set(allowed) or not set(required if required is not None else allowed)<=data.keys(): raise ValueError()
        return data

    def paging(request):
        if set(request.query)-{'cursor','limit'} or any(len(request.query.getall(k))!=1 for k in request.query): raise ValueError()
        limit=int(request.query.get('limit','20'))
        if not 1<=limit<=50: raise ValueError()
        return request.query.get('cursor'),limit

    def wrap(fn):
        async def handler(request):
            try:
                bearer(request)
                if request.method!='GET' and request.query: raise ValueError()
                async with pool.acquire() as conn,conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor=await account(request,conn);await core._authority(conn,actor)
                    result=await fn(request,conn,actor)
                return web.json_response({'data':result,'request_id':request.get('r1_request_id')},status=201 if fn is create else 200)
            except core.RegistryError as error:
                return web.json_response({'error':{'code':error.code,'message':error.code,'retryable':False},'request_id':request.get('r1_request_id')},status=error.status)
            except TemplateError as error: raise web.HTTPUnprocessableEntity(text=error.code) from None
            except (ValueError,TypeError,KeyError,AttributeError): raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
        return handler

    async def listing(request,conn,actor):
        cursor,limit=paging(request)
        result=await core.list_providers(conn,cursor,limit)
        return {**result,'templates':{k:example_template(k) for k in KINDS},'allowed_hosts':sorted(HOSTS),'secret_references':[{'ref':k,'hosts':sorted(v),'value':'[server-side]'} for k,v in SECRET_HOSTS.items()]}

    async def detail(request,conn,actor):
        if request.query: raise ValueError()
        return await core.get_provider(conn,request.match_info['id'])

    async def create(request,conn,actor):
        data=await body(request,{'provider_key','title','template_kind','config','expected_revision','reason'})
        return await core.save_draft(conn,actor,data,UUID(request.headers['Idempotency-Key']))

    async def draft(request,conn,actor):
        if request.method=='GET':
            if request.query: raise ValueError()
            return await core.get_draft(conn,request.match_info['id'])
        if request.method=='DELETE':
            data=await body(request,{'expected_revision','reason'})
            return await core.command(conn,actor,request.match_info['id'],'discard',data,UUID(request.headers['Idempotency-Key']))
        data=await body(request,{'title','template_kind','config','expected_revision','reason'})
        return await core.save_draft(conn,actor,data,UUID(request.headers['Idempotency-Key']),request.match_info['id'])

    async def history(request,conn,actor):
        cursor,limit=paging(request)
        return await core.versions(conn,request.match_info['id'],cursor,limit)

    async def validation(request,conn,actor):
        data=await body(request,{'draft_version','expected_revision','source_version'},{'draft_version','expected_revision'})
        return await core.validate_preview(conn,actor,request.match_info['id'],data)

    async def fixture(request,conn,actor):
        data=await body(request,{'draft_version','expected_revision','fixture_id'})
        return await core.fixture_test(conn,actor,request.match_info['id'],data,UUID(request.headers['Idempotency-Key']))

    def mutation(action):
        async def apply(request,conn,actor):
            fields={'expected_revision','reason'}
            if action in ('publish','rollback'): fields|={'preview_id','fingerprint'}
            if action=='rollback': fields.add('source_version')
            data=await body(request,fields)
            return await core.command(conn,actor,request.match_info['id'],action,data,UUID(request.headers['Idempotency-Key']))
        return apply

    async def status(request,conn,actor):
        if request.query: raise ValueError()
        key=request.match_info['id'];dto=await core.get_provider(conn,key)
        return {'provider':dto,'catalog':await core.read_observations(conn,key,'catalog'),'balance':await core.read_observations(conn,key,'balance')}

    async def balance(request,conn,actor):
        if request.query: raise ValueError()
        return await core.read_observations(conn,request.match_info['id'],'balance')

    async def refresh(request):
        try:
            bearer(request)
            if request.query: raise ValueError()
            data=await body(request,{'expected_revision'});op=UUID(request.headers['Idempotency-Key'])
            key=request.match_info['id'];kind='balance' if request.path.endswith('/balance/refresh') else 'catalog'
            command={'action':'refresh','kind':kind,'key':key,'body':data}
            async with pool.acquire() as conn,conn.transaction():
                actor=await account(request,conn);digest,replay=await core._operation(conn,actor,op,command)
                if replay is not None: return web.json_response({'data':replay,'request_id':request.get('r1_request_id')},status=202)
                await core._head(conn,key,data['expected_revision']);binding=await registry.configured_binding(conn,key)
            try: result=await probe(binding['config'],binding['template_kind'],kind)
            except TemplateError as error: result={'state':'unavailable','amount':None,'currency':None,'models':None,'error_code':error.code}
            async with pool.acquire() as conn,conn.transaction():
                if await account(request,conn)!=actor: raise web.HTTPForbidden()
                digest,replay=await core._operation(conn,actor,op,command)
                if replay is not None: return web.json_response({'data':replay,'request_id':request.get('r1_request_id')},status=202)
                await core._head(conn,key,data['expected_revision']);current=await registry.configured_binding(conn,key)
                if current['id']!=binding['id']: raise core.RegistryError('STALE_REVISION',409)
                id=uuid4()
                await conn.execute('INSERT INTO provider_status_observations(id,provider_key,version_id,kind,result) VALUES($1,$2,$3,$4,$5::jsonb)',id,key,UUID(binding['id']),kind,core._json(result))
                receipt={**result,'observation_id':str(id),'version_id':binding['id']}
                await core._receipt(conn,actor,op,digest,receipt)
            return web.json_response({'data':receipt,'request_id':request.get('r1_request_id')},status=202)
        except core.RegistryError as error: raise {403:web.HTTPForbidden,404:web.HTTPNotFound,409:web.HTTPConflict}.get(error.status,web.HTTPUnprocessableEntity)(text=error.code) from None
        except TemplateError as error: raise web.HTTPUnprocessableEntity(text=error.code) from None
        except (ValueError,TypeError,KeyError,AttributeError): raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None

    root='/api/v1/admin/providers'
    app.router.add_get(root,wrap(listing));app.router.add_post(root,wrap(create))
    app.router.add_get(root+'/{id}',wrap(detail))
    for method in ('GET','PUT','DELETE'): app.router.add_route(method,root+'/{id}/draft',wrap(draft))
    app.router.add_get(root+'/{id}/versions',wrap(history))
    app.router.add_get(root+'/{id}/status',wrap(status));app.router.add_get(root+'/{id}/balance',wrap(balance))
    for name,fn in [('validate',validation),('preview',validation),('test',fixture),*[(x,mutation(x)) for x in ('publish','disable','enable','archive','rollback')]]: app.router.add_post(root+'/{id}/'+name,wrap(fn))
    app.router.add_post(root+'/{id}/balance/refresh',refresh);app.router.add_post(root+'/{id}/catalogue/refresh',refresh)
