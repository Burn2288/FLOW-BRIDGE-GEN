"""Existing mock metadata API and its canonical durable R112 registry successor.

Both preserve legacy paid dispatch; publication does not enable generation.
"""
from copy import deepcopy
import hashlib
import json
import re
from uuid import UUID, uuid4

from .discovery import DiscoveryError
from .provider_manifest import validate_manifest


class MockManifestProbe:
    """Deterministic offline staging probe; not evidence of live provider health."""
    def __init__(self, *, succeeds=True):
        self.succeeds = succeeds

    def check(self, manifest):
        return self.succeeds and bool(manifest['models'])


class ManifestLifecycle:
    """Process-local metadata snapshots; never dispatches or changes paid jobs."""
    def __init__(self, registry):
        self.registry = registry
        self._versions = {}
        self._active = {}
        self._previous = {}
        self._availability = {}

    def stage(self, manifest, probe):
        if type(probe) is not MockManifestProbe:
            raise DiscoveryError('Offline mock probe required')
        provider = manifest.get('provider') if isinstance(manifest, dict) else None
        value = validate_manifest(manifest, registered=self.registry.adapters,
                                  executable=isinstance(provider, str) and provider in self.registry.launches)
        if value['status'] == 'NEEDS_ADAPTER':
            return {'status': 'NEEDS_ADAPTER', 'version': None}
        if not probe.check(deepcopy(value)):
            return {'status': 'MOCK_FAILED', 'version': None}
        content = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
        version = hashlib.sha256(content).hexdigest()
        self._versions[(provider, version)] = deepcopy(value)
        return {'status': 'MOCK_VALIDATED', 'version': version}

    def activate(self, provider, version):
        if (provider, version) not in self._versions:
            raise DiscoveryError('Staged version not found')
        current = self._active.get(provider)
        if current != version:
            if current is not None:
                self._previous[provider] = current
            self._active[provider] = version
        self._availability.setdefault(provider, 'UNKNOWN')
        return version

    def rollback(self, provider):
        previous = self._previous.get(provider)
        if previous is None:
            raise DiscoveryError('No previous version')
        current = self._active[provider]
        self._active[provider] = previous
        self._previous[provider] = current
        return previous

    def pin(self, provider, model_id):
        version = self._active.get(provider)
        if version is None:
            raise DiscoveryError('No active version')
        manifest = self._versions[(provider, version)]
        model = next((m for m in manifest['models'] if m['id'] == model_id), None)
        if model is None:
            raise DiscoveryError('Model not found')
        return deepcopy({'provider': provider, 'version': version, 'model': model,
                         'credential_ref': manifest['credential_ref']})

    def observe_error(self, provider, error, *, submission=False):
        if provider not in self.registry.adapters:
            raise DiscoveryError('Provider not registered')
        category = self.registry.classify_error(error, submission=submission)
        # An uncertain operation is not evidence of provider-wide health.
        if category in ('UNAVAILABLE', 'AUTH_ERROR', 'CONFIG_ERROR', 'NEEDS_ADAPTER'):
            self._availability[provider] = category
        return category

    def availability(self, provider):
        if provider not in self.registry.adapters:
            raise DiscoveryError('Provider not registered')
        return self._availability.get(provider, 'UNKNOWN')


# PostgreSQL registry used by ADMIN and reusable adapters. No process-local copy
# is a source of truth for these versions; no second model catalogue is created.
from .r112_templates import TemplateError, validate_template, fingerprint, preview_template, fixture_test as run_fixture


class RegistryError(TemplateError):
    def __init__(self,code,status=422):
        super().__init__(code);self.status=status


def _key(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-z][a-z0-9_.-]{0,63}',value): raise RegistryError('INVALID_PROVIDER')
    return value


def _revision(value):
    if not isinstance(value,str) or not re.fullmatch(r'0|[1-9][0-9]{0,17}',value): raise RegistryError('INVALID_REVISION')
    return int(value)


def _reason(body):
    value=body.get('reason')
    if not isinstance(value,str) or not 1<=len(value.strip())<=200: raise RegistryError('REASON_REQUIRED')
    return value.strip()


def _json(value): return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,default=str)
def _decode(value): return json.loads(value) if isinstance(value,str) else value


async def _authority(conn,actor):
    from .admin_authority import current_capabilities
    if await current_capabilities(conn,actor) is None: raise RegistryError('ADMIN_REQUIRED',403)


async def _head(conn,key,expected=None):
    _key(key)
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,112))',key)
    row=await conn.fetchrow('SELECT * FROM provider_registry_heads WHERE provider_key=$1 FOR UPDATE',key)
    if not row: raise RegistryError('NOT_FOUND',404)
    if expected is not None and row['revision']!=_revision(expected): raise RegistryError('STALE_REVISION',409)
    return row


async def _operation(conn,actor,operation,command):
    await _authority(conn,actor)
    operation=UUID(str(operation));digest=hashlib.sha256(_json(command).encode()).hexdigest()
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,112))',str(actor)+str(operation))
    old=await conn.fetchrow('SELECT * FROM provider_registry_operations WHERE actor_id=$1 AND operation_id=$2',actor,operation)
    if old:
        if old['request_hash']!=digest: raise RegistryError('IDEMPOTENCY_CONFLICT',409)
        return digest,_decode(old['result'])
    return digest,None


async def _receipt(conn,actor,operation,digest,result):
    await conn.execute('INSERT INTO provider_registry_operations(actor_id,operation_id,request_hash,result) VALUES($1,$2,$3,$4::jsonb)',actor,UUID(str(operation)),digest,_json(result))
    return result


async def _audit(conn,actor,key,revision,version,action,reason):
    await conn.execute('INSERT INTO provider_registry_audit(id,provider_key,revision,version_id,actor_id,action,reason) VALUES($1,$2,$3,$4,$5,$6,$7)',uuid4(),key,revision,version,actor,action,reason)


def _version(row,head):
    if row is None: return None
    value={k:(str(row[k]) if k in ('id','actor_id','rollback_of') and row[k] is not None else row[k]) for k in ('id','provider_key','title','template_kind','content_hash','actor_id','reason','rollback_of')}
    value.update(revision=str(row['revision']),created_at=row['created_at'].isoformat(),config=_decode(row['config']))
    value['state']='draft' if row['id']==head['draft_id'] else ('disabled' if not head['enabled'] else 'published') if row['id']==head['published_id'] else 'superseded'
    return value


async def get_provider(conn,key):
    head=await conn.fetchrow('SELECT * FROM provider_registry_heads WHERE provider_key=$1',_key(key))
    if not head: raise RegistryError('NOT_FOUND',404)
    versions=await conn.fetch('SELECT * FROM provider_config_versions WHERE id=ANY($1::uuid[])',[v for v in (head['draft_id'],head['published_id']) if v])
    by_id={v['id']:v for v in versions};active=by_id.get(head['published_id']);draft=by_id.get(head['draft_id']);shown=draft or active
    updated=await conn.fetchval('SELECT max(created_at) FROM provider_registry_audit WHERE provider_key=$1',key) or head['created_at']
    from .r112_egress import secret_available
    cfg=_decode(shown['config']) if shown else {}
    ref=cfg.get('secret_ref')
    display_name=shown['title'] if shown else key
    return {'provider_key':key,'id':key,'binding_id':key,'title':display_name,'display_name':display_name,'revision':str(head['revision']),
        'state':'archived' if head['archived'] else 'published' if head['enabled'] else 'disabled' if active else 'draft',
        'enabled':head['enabled'],'archived':bool(head['archived']),'catalog_revision':str(head['catalog_revision']),
        'draft_version':str(head['draft_id']) if head['draft_id'] else None,'published_version':str(head['published_id']) if head['published_id'] else None,
        'draft':_version(draft,head),'published':_version(active,head),
        'executable':bool(head['enabled'] and not head['archived'] and active and secret_available(_decode(active['config']))),
        'live_verified':False,'generation_enabled':False,'created_at':head['created_at'].isoformat(),'updated_at':updated.isoformat(),
        'secret':{'ref':ref,'configured':ref is not None,'masked':'[server-side]' if ref else None,'available':secret_available(cfg) if ref else None}}


async def list_providers(conn,cursor=None,limit=20):
    if type(limit) is not int or not 1<=limit<=50: raise RegistryError('INVALID_LIMIT')
    if cursor is not None: _key(cursor)
    rows=await conn.fetch('SELECT provider_key FROM provider_registry_heads WHERE ($1::text IS NULL OR provider_key>$1) ORDER BY provider_key LIMIT $2',cursor,limit+1)
    items=[]
    for r in rows[:limit]:
        key=r['provider_key']
        dto=await get_provider(conn,key)
        dto['balance']=await read_observations(conn,key,'balance')
        dto['catalog']=await read_observations(conn,key,'catalog')
        items.append(dto)
    return {'items':items,'next_cursor':rows[limit-1]['provider_key'] if len(rows)>limit else None}


async def get_draft(conn,key):
    dto=await get_provider(conn,key)
    if not dto['draft']: raise RegistryError('NOT_FOUND',404)
    return dto


async def versions(conn,key,cursor=None,limit=20):
    head=await _head(conn,key)
    if type(limit) is not int or not 1<=limit<=50: raise RegistryError('INVALID_LIMIT')
    after=_revision(cursor) if cursor else 2**63-1
    rows=await conn.fetch('SELECT * FROM provider_config_versions WHERE provider_key=$1 AND revision<$2 ORDER BY revision DESC LIMIT $3',key,after,limit+1)
    audit=await conn.fetch('SELECT revision,action,reason,actor_id,created_at FROM provider_registry_audit WHERE provider_key=$1 ORDER BY revision DESC,created_at DESC LIMIT 100',key)
    return {'items':[_version(r,head) for r in rows[:limit]],'next_cursor':str(rows[limit-1]['revision']) if len(rows)>limit else None,
        'audit':[{**dict(r),'revision':str(r['revision']),'actor_id':str(r['actor_id']),'created_at':r['created_at'].isoformat()} for r in audit]}


async def save_draft(conn,actor,body,operation_id,provider_key=None):
    key=_key(provider_key or body.get('provider_key'));reason=_reason(body)
    allowed={'provider_key','title','template_kind','config','expected_revision','reason'} if provider_key is None else {'title','template_kind','config','expected_revision','reason'}
    if set(body)!=allowed or not isinstance(body['title'],str) or not 1<=len(body['title'].strip())<=100: raise RegistryError('INVALID_FIELDS')
    config=validate_template(body['config'],body['template_kind']);expected=_revision(body['expected_revision'])
    digest,replay=await _operation(conn,actor,operation_id,{'action':'save','key':key,'body':body})
    if replay is not None: return replay
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,112))',key)
    head=await conn.fetchrow('SELECT * FROM provider_registry_heads WHERE provider_key=$1 FOR UPDATE',key)
    if provider_key is None:
        if head or expected: raise RegistryError('STALE_REVISION',409)
        await conn.execute('INSERT INTO provider_registry_heads(provider_key,revision,created_by) VALUES($1,1,$2)',key,actor);revision=1
    else:
        if not head: raise RegistryError('NOT_FOUND',404)
        if head['revision']!=expected or head['archived']: raise RegistryError('STALE_REVISION',409)
        revision=expected+1
    version=uuid4()
    await conn.execute('INSERT INTO provider_config_versions(id,provider_key,revision,title,template_kind,config,content_hash,actor_id,reason) VALUES($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9)',version,key,revision,body['title'].strip(),body['template_kind'],_json(config),fingerprint(config,body['template_kind']),actor,reason)
    await conn.execute('UPDATE provider_registry_heads SET revision=$2,draft_id=$3 WHERE provider_key=$1',key,revision,version)
    await _audit(conn,actor,key,revision,version,'provider.draft_saved',reason)
    return await _receipt(conn,actor,operation_id,digest,await get_provider(conn,key))


async def validate_preview(conn,actor,key,body,operation_id=None):
    await _authority(conn,actor);head=await _head(conn,key,body['expected_revision'])
    source=UUID(str(body.get('source_version') or body['draft_version']))
    row=await conn.fetchrow('SELECT * FROM provider_config_versions WHERE id=$1 AND provider_key=$2',source,key)
    if not row or (not body.get('source_version') and source!=head['draft_id']): raise RegistryError('STALE_PREVIEW',409)
    config=_decode(row['config']);preview=preview_template(config,row['template_kind']);id=uuid4()
    await conn.execute("INSERT INTO provider_validation_evidence(id,provider_key,version_id,fingerprint,actor_id,kind,result,head_revision) VALUES($1,$2,$3,$4,$5,'preview',$6::jsonb,$7)",id,key,source,row['content_hash'],actor,_json(preview),head['revision'])
    return {'valid':True,'findings':[],'preview':{'id':str(id),'preview_id':str(id),'fingerprint':row['content_hash'],'revision':str(head['revision']),'version_id':str(source)},'request':preview,'published':(await get_provider(conn,key))['published']}


async def fixture_test(conn,actor,key,body,operation_id):
    digest,replay=await _operation(conn,actor,operation_id,{'action':'test','key':key,'body':body})
    if replay is not None: return replay
    head=await _head(conn,key,body['expected_revision']);source=UUID(str(body['draft_version']))
    if source!=head['draft_id']: raise RegistryError('STALE_PREVIEW',409)
    row=await conn.fetchrow('SELECT * FROM provider_config_versions WHERE id=$1',source)
    result=run_fixture(_decode(row['config']),row['template_kind'],body['fixture_id'])
    await conn.execute("INSERT INTO provider_validation_evidence(id,provider_key,version_id,fingerprint,actor_id,kind,result,head_revision) VALUES($1,$2,$3,$4,$5,'fixture',$6::jsonb,$7)",uuid4(),key,source,row['content_hash'],actor,_json(result),head['revision'])
    await _audit(conn,actor,key,head['revision'],source,'provider.fixture_tested','Offline synthetic fixture')
    return await _receipt(conn,actor,operation_id,digest,{**result,'version_id':str(source),'revision':str(head['revision'])})


async def command(conn,actor,key,action,body,operation_id):
    if action not in ('publish','rollback','disable','enable','archive','discard'): raise RegistryError('INVALID_ACTION')
    reason=_reason(body);digest,replay=await _operation(conn,actor,operation_id,{'action':action,'key':key,'body':body})
    if replay is not None: return replay
    head=await _head(conn,key,body['expected_revision']);rev=head['revision']+1;source=head['draft_id'] if action=='publish' else head['published_id']
    if head['archived']: raise RegistryError('PROVIDER_ARCHIVED',409)
    if action in ('publish','rollback'):
        source=UUID(str(body['source_version'])) if action=='rollback' else source
        row=await conn.fetchrow('SELECT * FROM provider_config_versions WHERE id=$1 AND provider_key=$2',source,key)
        if not row: raise RegistryError('NOT_FOUND',404)
        preview=await conn.fetchval("SELECT EXISTS(SELECT 1 FROM provider_validation_evidence WHERE id=$1 AND version_id=$2 AND provider_key=$3 AND actor_id=$4 AND kind='preview' AND fingerprint=$5 AND expires_at>now() AND head_revision=$6)",UUID(str(body['preview_id'])),source,key,actor,body['fingerprint'],head['revision'])
        tested=await conn.fetchval("SELECT EXISTS(SELECT 1 FROM provider_validation_evidence WHERE version_id=$1 AND kind='fixture' AND fingerprint=$2)",source,row['content_hash'])
        if not preview or not tested or row['content_hash']!=body['fingerprint']: raise RegistryError('STALE_PREVIEW',409)
        from .r112_egress import secret_available
        if not secret_available(_decode(row['config'])): raise RegistryError('SECRET_UNAVAILABLE',409)
        if action=='rollback':
            copy=uuid4()
            await conn.execute('INSERT INTO provider_config_versions(id,provider_key,revision,title,template_kind,config,content_hash,actor_id,reason,rollback_of) VALUES($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9,$10)',copy,key,rev,row['title'],row['template_kind'],row['config'],row['content_hash'],actor,reason,source)
            await conn.execute("INSERT INTO provider_validation_evidence(id,provider_key,version_id,fingerprint,actor_id,kind,result,head_revision) SELECT $1,$2,$3,fingerprint,$4,'fixture',result,$5 FROM provider_validation_evidence WHERE version_id=$6 AND kind='fixture' AND fingerprint=$7 ORDER BY created_at DESC LIMIT 1",uuid4(),key,copy,actor,rev,source,row['content_hash'])
            source=copy
        await conn.execute('UPDATE provider_registry_heads SET revision=$2,published_id=$3,draft_id=NULL,enabled=true WHERE provider_key=$1',key,rev,source)
    elif action=='discard':
        if not head['draft_id']: raise RegistryError('NOT_FOUND',404)
        await conn.execute('UPDATE provider_registry_heads SET revision=$2,draft_id=NULL WHERE provider_key=$1',key,rev)
    else:
        if action=='enable' and not head['published_id']: raise RegistryError('PUBLISHED_VERSION_REQUIRED',409)
        await conn.execute('UPDATE provider_registry_heads SET revision=$2,enabled=$3,archived=$4 WHERE provider_key=$1',key,rev,action=='enable',action=='archive')
    await _audit(conn,actor,key,rev,source,'provider.'+action,reason)
    return await _receipt(conn,actor,operation_id,digest,await get_provider(conn,key))


async def published_binding(conn,key):
    """Reusable adapter lookup; disabled or archived provider cannot start a new binding."""
    dto=await get_provider(conn,key)
    if dto['state']=='archived': raise RegistryError('PROVIDER_ARCHIVED',409)
    if not dto['executable'] or dto['state']!='published': raise RegistryError('PROVIDER_DISABLED',409)
    return dto['published']


async def historical_binding(conn,key,version_id=None):
    """Read-only lookup of immutable historical binding, even when disabled or archived."""
    head=await conn.fetchrow('SELECT * FROM provider_registry_heads WHERE provider_key=$1',_key(key))
    if not head: raise RegistryError('NOT_FOUND',404)
    if version_id is not None:
        try: target=UUID(str(version_id))
        except (ValueError,TypeError): raise RegistryError('NOT_FOUND',404) from None
    else:
        target=head['published_id']
    if target is None: raise RegistryError('NOT_FOUND',404)
    row=await conn.fetchrow('SELECT * FROM provider_config_versions WHERE id=$1 AND provider_key=$2',target,key)
    if not row: raise RegistryError('NOT_FOUND',404)
    value=_version(row,head)
    value['binding_id']=key
    return value


def _catalog_model(row):
    return {
        'stable_model_id':str(row['stable_model_id']),
        'external_model_id':row['external_model_id'],
        'display_name':row['display_name'],
        'first_seen_revision':str(row['first_seen_revision']),
        'last_seen_revision':str(row['last_seen_revision']),
        'present_in_latest':bool(row['present_in_latest']),
        'approved':False,
    }


async def read_observations(conn,key,kind):
    dto=await get_provider(conn,key)
    pub_id=UUID(dto['published_version']) if dto['published_version'] else None
    if kind=='balance':
        if not dto['published'] or 'balance' not in dto['published']['config']['operations']:
            return {'state':'unsupported','amount':None,'currency':None,'unit':None,'observed_at':None,'checked_at':None,'version_id':dto['published_version'],'error_code':None,'synthetic':False,'last_known':None}
        row=await conn.fetchrow("SELECT *,created_at<now()-interval '5 minutes' AS stale FROM provider_status_observations WHERE provider_key=$1 AND kind='balance' AND version_id=$2 ORDER BY created_at DESC,id DESC LIMIT 1",key,pub_id)
        last_known_row=await conn.fetchrow("SELECT * FROM provider_status_observations WHERE provider_key=$1 AND kind='balance' AND version_id=$2 AND result->>'state'='known' ORDER BY created_at DESC,id DESC LIMIT 1",key,pub_id)
        if not row:
            return {'state':'unavailable','amount':None,'currency':None,'unit':None,'observed_at':None,'checked_at':None,'version_id':dto['published_version'],'error_code':None,'synthetic':False,'last_known':None}
        result=_decode(row['result'])
        if result.get('state')=='known':
            return {**result,'state':'stale' if row['stale'] else 'known','unit':result.get('unit') or result.get('currency'),
                'observed_at':row['created_at'].isoformat(),'checked_at':row['created_at'].isoformat(),
                'version_id':str(row['version_id']),'error_code':None,'synthetic':False,'last_known':None}
        lk=None
        if last_known_row:
            lk_res=_decode(last_known_row['result'])
            lk={'amount':lk_res.get('amount'),'currency':lk_res.get('currency'),'unit':lk_res.get('unit') or lk_res.get('currency'),
                'observed_at':last_known_row['created_at'].isoformat(),'version_id':str(last_known_row['version_id'])}
        return {'state':'unavailable','amount':None,'currency':None,'unit':None,
            'observed_at':last_known_row['created_at'].isoformat() if last_known_row else None,
            'checked_at':row['created_at'].isoformat(),'version_id':str(row['version_id']),
            'error_code':result.get('error_code'),'synthetic':False,'last_known':lk}
    model_rows=await conn.fetch('SELECT stable_model_id,external_model_id,display_name,first_seen_revision,last_seen_revision,present_in_latest FROM provider_catalog_models WHERE provider_key=$1 ORDER BY present_in_latest DESC,external_model_id ASC',key)
    catalog_revision=dto['catalog_revision']
    if not dto['published'] or 'catalog' not in dto['published']['config']['operations']:
        return {'state':'unsupported','models':[],'catalog_revision':catalog_revision,'observed_at':None,'checked_at':None,'version_id':dto['published_version'],'error_code':None,'auto_approved':False,'complete':False,'last_known':None}
    row=await conn.fetchrow("SELECT *,created_at<now()-interval '5 minutes' AS stale FROM provider_status_observations WHERE provider_key=$1 AND kind='catalog' AND version_id=$2 ORDER BY created_at DESC,id DESC LIMIT 1",key,pub_id)
    last_known_row=await conn.fetchrow("SELECT * FROM provider_status_observations WHERE provider_key=$1 AND kind='catalog' AND version_id=$2 AND result->>'state'='known' ORDER BY created_at DESC,id DESC LIMIT 1",key,pub_id)
    persisted=[_catalog_model(r) for r in model_rows]
    if row:
        result=_decode(row['result'])
        if result.get('state')=='known':
            return {**result,'models':persisted,'catalog_revision':catalog_revision,'state':'stale' if row['stale'] else 'known',
                'observed_at':row['created_at'].isoformat(),'checked_at':row['created_at'].isoformat(),
                'version_id':str(row['version_id']),'error_code':None,'auto_approved':False,'complete':bool(result.get('complete',False)),'last_known':None}
        lk=None
        if last_known_row:
            lk_res=_decode(last_known_row['result'])
            lk={'catalog_revision':lk_res.get('catalog_revision') or catalog_revision,'observed_at':last_known_row['created_at'].isoformat(),
                'models':[m for m in persisted if m['present_in_latest']]}
        return {'state':'unavailable','models':[],'catalog_revision':catalog_revision,
            'observed_at':last_known_row['created_at'].isoformat() if last_known_row else None,
            'checked_at':row['created_at'].isoformat(),'version_id':str(row['version_id']),
            'error_code':result.get('error_code'),'auto_approved':False,'complete':False,'last_known':lk}
    return {'state':'unavailable','models':[],'catalog_revision':catalog_revision,'observed_at':None,'checked_at':None,'version_id':dto['published_version'],'error_code':None,'auto_approved':False,'complete':False,'last_known':None}


async def record_observation(conn,key,version_id,kind,result):
    payload=dict(result)
    if kind=='catalog' and payload.get('state')=='known':
        rev=await conn.fetchval('UPDATE provider_registry_heads SET catalog_revision=catalog_revision+1 WHERE provider_key=$1 RETURNING catalog_revision',key)
        if rev is None: raise RegistryError('NOT_FOUND',404)
        dedup={}
        for item in payload.get('models') or []:
            ext_id=item['external_model_id']
            dedup[ext_id]=item['display_name']
        ext_ids=sorted(dedup.keys())
        for ext_id in ext_ids:
            await conn.execute(
                'INSERT INTO provider_catalog_models(stable_model_id,provider_key,external_model_id,display_name,first_seen_revision,last_seen_revision,present_in_latest) VALUES($1,$2,$3,$4,$5,$5,true) '
                'ON CONFLICT(provider_key,external_model_id) DO UPDATE SET display_name=EXCLUDED.display_name,last_seen_revision=EXCLUDED.last_seen_revision,present_in_latest=true,last_seen_at=now()',
                uuid4(),key,ext_id,dedup[ext_id],rev
            )
        if ext_ids:
            await conn.execute('UPDATE provider_catalog_models SET present_in_latest=false WHERE provider_key=$1 AND present_in_latest=true AND NOT (external_model_id=ANY($2::text[]))',key,ext_ids)
        else:
            await conn.execute('UPDATE provider_catalog_models SET present_in_latest=false WHERE provider_key=$1 AND present_in_latest=true',key)
        active_rows=await conn.fetch('SELECT stable_model_id,external_model_id,display_name,first_seen_revision,last_seen_revision,present_in_latest FROM provider_catalog_models WHERE provider_key=$1 AND present_in_latest=true ORDER BY external_model_id ASC',key)
        models=[_catalog_model(r) for r in active_rows]
        fp=hashlib.sha256(_json([{'stable_model_id':m['stable_model_id'],'external_model_id':m['external_model_id'],'display_name':m['display_name']} for m in models]).encode()).hexdigest()
        payload.update({'models':models,'catalog_revision':str(rev),'catalog_fingerprint':fp,'auto_approved':False,'complete':bool(payload.get('complete',False))})
    elif kind=='catalog':
        payload.setdefault('auto_approved',False)
        if payload.get('models') is None: payload['models']=[]
    elif kind=='balance' and payload.get('state')=='known':
        payload['unit']=payload.get('unit') or payload.get('currency')
        payload.setdefault('synthetic',False)
    obs_id=uuid4();vid=UUID(str(version_id))
    await conn.execute('INSERT INTO provider_status_observations(id,provider_key,version_id,kind,result) VALUES($1,$2,$3,$4,$5::jsonb)',obs_id,key,vid,kind,_json(payload))
    return {**payload,'observation_id':str(obs_id),'version_id':str(vid)}
