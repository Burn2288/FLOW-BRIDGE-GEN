"""Finite provider templates. Offline fixtures never open sockets or create jobs."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
from urllib.parse import urlsplit, quote

KINDS = ('sync_json', 'async_json', 'multipart')
HOSTS = frozenset({'clodex.xyz', 'anymodel.org', 'api.fal.ai', 'queue.fal.run'})
FIXTURE_HOSTS = frozenset({'sync.example.invalid', 'async.example.invalid', 'multipart.example.invalid'})
SECRET_HOSTS = {'CLODEX_API_KEY': frozenset({'clodex.xyz'}), 'ANYMODEL_API_KEY': frozenset({'anymodel.org'}), 'FAL_KEY': frozenset({'api.fal.ai', 'queue.fal.run'})}
INPUTS = frozenset({'prompt','model','count','duration','text','voice'})
NAME = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,63}\Z', re.ASCII)


class TemplateError(ValueError):
    def __init__(self, code='INVALID_TEMPLATE'):
        self.code = code
        super().__init__(code)


def fail(code='INVALID_TEMPLATE'):
    raise TemplateError(code)


def object_fields(value, allowed, required=()):
    if not isinstance(value,dict) or set(value)-set(allowed) or not set(required)<=value.keys(): fail()


def safe_url(url, *, fixture=False):
    if not isinstance(url,str) or not 1<=len(url)<=2048 or any(ord(c)<33 or ord(c)>126 for c in url) or '\\' in url: fail('EGRESS_DENIED')
    try:
        u=urlsplit(url)
        if u.scheme!='https' or u.username or u.password or u.fragment or u.query or '%' in u.netloc or u.port not in (None,443): fail('EGRESS_DENIED')
        if u.hostname not in HOSTS | (FIXTURE_HOSTS if fixture else frozenset()): fail('EGRESS_DENIED')
    except ValueError: fail('EGRESS_DENIED')
    return u


def field_path(value):
    if not isinstance(value,list) or not 1<=len(value)<=8: fail()
    if type(value[0]) is int: fail()
    for part in value:
        if type(part) is int:
            if not 0<=part<100: fail()
        elif not isinstance(part,str) or not NAME.fullmatch(part) or part.startswith('_'): fail()
    return value


def extract(value,path):
    field_path(path)
    try:
        for part in path:
            if type(part) is int and isinstance(value,list): value=value[part]
            elif isinstance(part,str) and isinstance(value,dict): value=value[part]
            else: fail('INVALID_RESPONSE')
    except (KeyError,IndexError): fail('INVALID_RESPONSE')
    return value


def validate_template(config, template_kind):
    if template_kind not in KINDS: fail('NEEDS_ADAPTER')
    object_fields(config,{'base_url','secret_ref','auth','operations','limits'}, {'base_url','secret_ref','auth','operations','limits'})
    try: raw=json.dumps(config,allow_nan=False).encode()
    except (TypeError,ValueError,RecursionError): fail()
    if len(raw)>32768: fail()
    u=safe_url(config['base_url'],fixture=True)
    if u.path not in ('','/') or u.query: fail('EGRESS_DENIED')
    secret=config['secret_ref'];auth=config['auth']
    if secret is not None and secret not in SECRET_HOSTS: fail('SECRET_REF_INVALID')
    object_fields(auth,{'scheme','header'},{'scheme'})
    if auth['scheme'] not in ('none','bearer','header'): fail('NEEDS_ADAPTER')
    if auth['scheme']=='none':
        if secret is not None or 'header' in auth: fail('SECRET_REF_INVALID')
    else:
        if not secret: fail('SECRET_REF_MISSING')
        if u.hostname not in SECRET_HOSTS[secret]: fail('SECRET_ORIGIN_DENIED')
        if auth['scheme']=='header' and auth.get('header') not in ('X-Api-Key','x-api-key','Authorization'): fail()
        if auth['scheme']=='bearer' and 'header' in auth: fail()
    limits=config['limits'];object_fields(limits,{'timeout_seconds','max_response_bytes'}, {'timeout_seconds','max_response_bytes'})
    if type(limits['timeout_seconds']) is not int or not 1<=limits['timeout_seconds']<=60: fail()
    if type(limits['max_response_bytes']) is not int or not 1<=limits['max_response_bytes']<=2097152: fail()
    ops=config['operations'];object_fields(ops,{'generate','poll','catalog','balance'},{'generate'})
    if (template_kind=='async_json') != ('poll' in ops): fail()
    for name,op in ops.items():
        object_fields(op,{'method','path','fields','response','state_map','file_field'}, {'method','path','response'})
        if op['method'] != ('POST' if name=='generate' else 'GET'): fail()
        path=op['path']
        if not isinstance(path,str) or not path.startswith('/') or path.startswith('//') or len(path)>512 or '\\' in path or '?' in path or '#' in path or '%' in path or any(ord(c)<33 or ord(c)>126 for c in path) or '..' in path.split('/'): fail('EGRESS_DENIED')
        if name=='poll':
            if path.count('{id}')!=1 or '{' in path.replace('{id}','') or '}' in path.replace('{id}',''): fail()
        elif '{' in path or '}' in path: fail()
        fields=op.get('fields',{})
        if not isinstance(fields,dict) or len(fields)>20 or (name!='generate' and fields): fail()
        for key,mapping in fields.items():
            if not isinstance(key,str) or not NAME.fullmatch(key) or key.lower() in ('authorization','api_key','apikey','access_token','token','secret','password'): fail('SECRET_REF_INVALID')
            if not isinstance(mapping,dict) or len(mapping)!=1: fail()
            if set(mapping)=={'input'}:
                if mapping['input'] not in INPUTS: fail()
            elif set(mapping)=={'constant'}:
                v=mapping['constant']
                if type(v) not in (str,int,bool,type(None)) or (isinstance(v,str) and len(v)>256) or (type(v) is int and abs(v)>1000000): fail()
            else: fail()
        response=op['response'];object_fields(response,{'id','state','output','items','item_id','item_name','amount','currency','unit'})
        for path in response.values(): field_path(path)
        required={'catalog':{'items','item_id','item_name'},'balance':{'amount','currency'},'poll':{'state','output'},'generate':{'id'} if template_kind=='async_json' else {'output'}}[name]
        if not required<=response.keys(): fail()
        if 'state_map' in op:
            sm=op['state_map']
            if 'state' not in response or not isinstance(sm,dict) or not 1<=len(sm)<=10 or any(not isinstance(k,str) or not NAME.fullmatch(k) or v not in ('pending','running','succeeded','failed') for k,v in sm.items()): fail()
            if name=='poll' and 'succeeded' not in sm.values(): fail()
        elif 'state' in response: fail()
        if 'file_field' in op and (name!='generate' or template_kind!='multipart' or not isinstance(op['file_field'],str) or not NAME.fullmatch(op['file_field']) or op['file_field'] in fields): fail()
        if name=='generate' and template_kind=='multipart' and 'file_field' not in op: fail()
    return deepcopy(config)


def fingerprint(config, template_kind):
    value=validate_template(config,template_kind)
    return hashlib.sha256(json.dumps({'kind':template_kind,'config':value},sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()


def preview_template(config,template_kind,inputs=None,*,operation='generate',provider_request_id=None):
    config=validate_template(config,template_kind);op=config['operations'].get(operation)
    if op is None: fail('PROBE_UNSUPPORTED')
    inputs=inputs or {'prompt':'Synthetic fixture','model':'fixture-model','text':'Synthetic fixture','count':1,'duration':2,'voice':'fixture'}
    if not isinstance(inputs,dict) or set(inputs)-INPUTS: fail('INVALID_INPUT')
    fields={}
    for key,m in op.get('fields',{}).items():
        if 'constant' in m: fields[key]=m['constant']
        elif m['input'] not in inputs: fail('INVALID_INPUT')
        else:
            v=inputs[m['input']]
            if type(v) not in (str,int,bool) or (isinstance(v,str) and len(v)>4096) or (type(v) is int and not 0<=v<=10000): fail('INVALID_INPUT')
            fields[key]=v
    path=op['path']
    if operation=='poll':
        if not isinstance(provider_request_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',provider_request_id): fail('INVALID_RESPONSE')
        path=path.replace('{id}',quote(provider_request_id,safe=''))
    return {'method':op['method'],'url':config['base_url'].rstrip('/')+path,'encoding':'multipart' if template_kind=='multipart' and operation=='generate' else 'json',
        'fields':fields,'file_field':op.get('file_field'),'auth':{'scheme':config['auth']['scheme'],'secret_ref':config['secret_ref'],'value':'[server-side]' if config['secret_ref'] else None},'limits':config['limits'],'fingerprint':fingerprint(config,template_kind),'network_used':False}


def normalize_response(config,template_kind,operation,payload):
    config=validate_template(config,template_kind);op=config['operations'].get(operation)
    if op is None: fail('PROBE_UNSUPPORTED')
    r=op['response']
    if operation=='catalog':
        items=extract(payload,r['items'])
        if not isinstance(items,list) or len(items)>100: fail('INVALID_RESPONSE')
        models=[]
        for item in items:
            id=extract(item,r['item_id']);name=extract(item,r['item_name'])
            if not isinstance(id,str) or not 1<=len(id)<=256 or not isinstance(name,str) or not 1<=len(name)<=200: fail('INVALID_RESPONSE')
            models.append({'external_model_id':id,'display_name':name})
        return {'state':'known','models':models,'complete':False,'page_budget':1}
    if operation=='balance':
        amount=extract(payload,r['amount']);currency=extract(payload,r['currency'])
        if not isinstance(amount,str) or not re.fullmatch(r'\d{1,20}(\.\d{1,12})?',amount) or not isinstance(currency,str) or not re.fullmatch('[A-Z]{3}',currency): fail('INVALID_RESPONSE')
        try:
            if not Decimal(amount).is_finite(): fail('INVALID_RESPONSE')
        except InvalidOperation: fail('INVALID_RESPONSE')
        if 'unit' in r:
            unit=extract(payload,r['unit'])
            if not isinstance(unit,str) or not 1<=len(unit.strip())<=32 or any(ord(c)<32 for c in unit): fail('INVALID_RESPONSE')
            unit=unit.strip()
        else:
            unit=currency
        return {'state':'known','amount':amount,'currency':currency,'unit':unit}
    result={'provider_request_id':None,'state':'pending' if template_kind=='async_json' and operation=='generate' else 'succeeded','output':None}
    if 'id' in r:
        id=extract(payload,r['id'])
        if not isinstance(id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',id): fail('INVALID_RESPONSE')
        result['provider_request_id']=id
    if 'state' in r:
        state=extract(payload,r['state'])
        if not isinstance(state,str) or state not in op['state_map']: fail('INVALID_RESPONSE')
        result['state']=op['state_map'][state]
    if result['state']=='succeeded':
        out=extract(payload,r['output'])
        if not isinstance(out,str) or not 1<=len(out)<=4096: fail('INVALID_RESPONSE')
        result['output']=out
    return result


def example_template(kind):
    if kind not in KINDS: fail()
    response={'output':['result'],'id':['id']}
    generate={'method':'POST','path':'/generate','fields':{'prompt':{'input':'prompt'}},'response':response}
    if kind=='async_json': generate['response']={'id':['id']}
    if kind=='multipart': generate['file_field']='attachment'
    ops={'generate':generate,'catalog':{'method':'GET','path':'/models','response':{'items':['items'],'item_id':['id'],'item_name':['name']}},'balance':{'method':'GET','path':'/balance','response':{'amount':['available'],'currency':['currency']}}}
    if kind=='async_json': ops['poll']={'method':'GET','path':'/jobs/{id}','response':{'state':['status'],'output':['result']},'state_map':{'waiting':'pending','processing':'running','done':'succeeded','error':'failed'}}
    return {'base_url':'https://'+{'sync_json':'sync','async_json':'async','multipart':'multipart'}[kind]+'.example.invalid','secret_ref':None,'auth':{'scheme':'none'},'operations':ops,'limits':{'timeout_seconds':30,'max_response_bytes':2097152}}


def fixture_test(config,template_kind,fixture_id):
    """Only server-owned response fixtures, exact caller template version hash."""
    if fixture_id != template_kind: fail('INVALID_FIXTURE')
    preview=preview_template(config,template_kind)
    # Construct bounded synthetic responses at the declared finite field paths.
    # This checks mappings, not compatibility with an uncontacted real provider.
    result=normalize_response(config,template_kind,'generate',fixture_response(config['operations']['generate']))
    stages=[preview]
    if template_kind=='async_json':
        stages.append(preview_template(config,template_kind,operation='poll',provider_request_id=result['provider_request_id']))
        result=normalize_response(config,template_kind,'poll',fixture_response(config['operations']['poll']))
    observations={}
    for op in ('catalog','balance'):
        observations[op]=normalize_response(config,template_kind,op,fixture_response(config['operations'][op])) if op in config['operations'] else {'state':'unsupported','amount':None,'models':None}
    return {'status':'passed','fingerprint':fingerprint(config,template_kind),'fixture_id':fixture_id,'synthetic':True,'network_used':False,'paid_jobs_created':0,'preview':preview,'stages':stages,'result':result,'observations':observations}


def fixture_response(op):
    payload={}
    def put(root,path,value):
        for i,part in enumerate(path):
            if isinstance(root,list):
                if type(part) is not int: fail('FIXTURE_MAPPING_CONFLICT')
                while len(root)<=part: root.append(None)
            elif not isinstance(root,dict) or not isinstance(part,str): fail('FIXTURE_MAPPING_CONFLICT')
            if i==len(path)-1:
                if (isinstance(root,dict) and part in root) or (isinstance(root,list) and root[part] is not None): fail('FIXTURE_MAPPING_CONFLICT')
                root[part]=value
            else:
                wanted=[] if type(path[i+1]) is int else {}
                if isinstance(root,dict): root.setdefault(part,wanted)
                elif root[part] is None: root[part]=wanted
                root=root[part]
    r=op['response']
    values={'id':'fixture-job','output':'https://sync.example.invalid/result.png','amount':'0.00','currency':'USD','unit':'USD'}
    if 'state' in r:
        values['state']=next((k for k,v in op['state_map'].items() if v=='succeeded'),next(iter(op['state_map'])))
    if 'items' in r:
        item={};put(item,r['item_id'],'fixture-model');put(item,r['item_name'],'Synthetic model');values['items']=[item]
    for name,value in values.items():
        if name in r: put(payload,r[name],value)
    if len(json.dumps(payload).encode())>2097152: fail('FIXTURE_TOO_LARGE')
    return payload
