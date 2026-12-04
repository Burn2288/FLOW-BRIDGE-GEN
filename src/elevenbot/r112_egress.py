"""One bounded HTTPS path for R112 probes and results; no paid dispatch entrypoint.

Uses the existing image downloader's checked-IP + original TLS SNI technique.
Redirects are disabled by default; opt-in read-only hops revalidate every URL.
"""
import asyncio
from ipaddress import ip_address
import json
import os
import socket
from urllib.parse import urljoin
import httpx
from .r112_templates import (TemplateError, safe_url, SECRET_HOSTS, validate_template,
                            preview_template, normalize_response)

# Actual read-only routes already used by installed discovery adapters. A draft
# cannot relabel an arbitrary GET endpoint as "balance" to authorize a paid job.
# Other real endpoint contracts require server review, not a client live switch.
READ_PATHS={('clodex.xyz','catalog'):frozenset({'/v1/models'}),
            ('anymodel.org','catalog'):frozenset({'/v1/models'}),
            ('api.fal.ai','catalog'):frozenset({'/v1/models'})}


class EgressError(TemplateError):
    pass


async def resolve_public(host):
    try:
        rows=await asyncio.get_running_loop().getaddrinfo(host,443,type=socket.SOCK_STREAM)
        addresses=tuple(dict.fromkeys(row[4][0] for row in rows))
        if not addresses or any(not ip_address(a).is_global or ip_address(a).is_multicast or ip_address(a).ipv4_mapped for a in addresses if ':' in a):
            raise EgressError('EGRESS_DENIED')
        if any(not ip_address(a).is_global or ip_address(a).is_multicast for a in addresses): raise EgressError('EGRESS_DENIED')
        return addresses
    except (OSError,ValueError): raise EgressError('EGRESS_DENIED') from None


def secret_available(config):
    ref=config.get('secret_ref')
    return ref is None or bool(os.environ.get(ref))


def auth_headers(config):
    ref=config['secret_ref']
    if not ref: return {}
    host=safe_url(config['base_url']).hostname
    if host not in SECRET_HOSTS.get(ref,()): raise EgressError('SECRET_ORIGIN_DENIED')
    value=os.environ.get(ref)
    if not value or len(value)>8192 or any(ord(c)<32 or ord(c)>126 for c in value): raise EgressError('SECRET_UNAVAILABLE')
    scheme=config['auth']['scheme']
    return {'Authorization':'Bearer '+value} if scheme=='bearer' else {config['auth']['header']:value}


class GuardedHTTP:
    def __init__(self, *, resolver=resolve_public, transport=None):
        # Injection is Python-only for disposable tests, never a request option.
        self.resolver,self.transport=resolver,transport

    async def request(self,method,url,*,headers=None,json_body=None,multipart=None,timeout_seconds=30,max_response_bytes=2097152,redirects=0):
        if method not in ('GET','POST') or type(timeout_seconds) is not int or not 1<=timeout_seconds<=60 or type(max_response_bytes) is not int or not 1<=max_response_bytes<=50*1024*1024 or redirects not in (0,1,2): raise EgressError('INVALID_REQUEST')
        try:
            async with asyncio.timeout(timeout_seconds),httpx.AsyncClient(trust_env=False,follow_redirects=False,timeout=httpx.Timeout(timeout_seconds,connect=min(5,timeout_seconds)),transport=self.transport) as client:
                original=safe_url(url)
                for hop in range(redirects+1):
                    parsed=safe_url(url);ips=await self.resolver(parsed.hostname)
                    if not ips or any(not ip_address(a).is_global or ip_address(a).is_multicast or (':' in a and ip_address(a).ipv4_mapped) for a in ips): raise EgressError('EGRESS_DENIED')
                    target=httpx.URL(url);pinned=ips[0]
                    safe_headers=dict(headers or {}) if parsed.hostname==original.hostname else {}
                    safe_headers.update({'Host':parsed.hostname,'Accept-Encoding':'identity'})
                    kwargs={'json':json_body} if json_body is not None else {}
                    if multipart is not None: kwargs={'data':multipart[0],'files':multipart[1]}
                    req=client.build_request(method,target.copy_with(host=pinned),headers=safe_headers,extensions={'sni_hostname':parsed.hostname},**kwargs)
                    response=await client.send(req,stream=True,auth=None,follow_redirects=False)
                    try:
                        stream=response.extensions.get('network_stream')
                        peer=stream.get_extra_info('server_addr') if stream else None
                        if not peer or ip_address(peer[0])!=ip_address(pinned): raise EgressError('EGRESS_PEER_DENIED')
                        if response.status_code in (301,302,303,307,308):
                            if method!='GET' or hop==redirects or not response.headers.get('location'): raise EgressError('REDIRECT_DENIED')
                            url=urljoin(url,response.headers['location']);safe_url(url)
                            continue
                        if response.status_code!=200: raise EgressError('PROBE_UNAVAILABLE')
                        # Do not accept compressed bodies that could expand before a bound.
                        if response.headers.get('content-encoding','identity').lower() not in ('','identity'): raise EgressError('RESPONSE_ENCODING_DENIED')
                        length=response.headers.get('content-length')
                        if length and (not length.isdecimal() or int(length)>max_response_bytes): raise EgressError('RESPONSE_TOO_LARGE')
                        data=bytearray()
                        async for chunk in response.aiter_bytes(65536):
                            if len(data)+len(chunk)>max_response_bytes: raise EgressError('RESPONSE_TOO_LARGE')
                            data.extend(chunk)
                        return bytes(data),response.headers.get('content-type','').partition(';')[0].lower()
                    finally: await response.aclose()
        except TemplateError: raise
        except (TimeoutError,httpx.TimeoutException): raise EgressError('PROBE_TIMEOUT') from None
        except (httpx.HTTPError,OSError,ValueError,TypeError): raise EgressError('PROBE_UNAVAILABLE') from None
        raise EgressError('REDIRECT_DENIED')

    async def json(self,method,url,**kwargs):
        raw,mime=await self.request(method,url,**kwargs)
        if mime!='application/json': raise EgressError('INVALID_RESPONSE')
        try:
            def no_constant(_): raise ValueError()
            value=json.loads(raw,parse_constant=no_constant)
            if not isinstance(value,dict): raise ValueError()
            return value
        except (ValueError,UnicodeError,RecursionError): raise EgressError('INVALID_RESPONSE') from None


async def probe(config,kind,operation,*,http=None):
    """Only configured read-only catalogue/balance operations; never generate."""
    config=validate_template(config,kind)
    if operation not in ('catalog','balance'): raise EgressError('PROBE_UNSUPPORTED')
    if operation not in config['operations']: return {'state':'unsupported','amount':None,'currency':None,'models':None}
    preview=preview_template(config,kind,operation=operation)
    offline=http is not None and isinstance(http.transport,httpx.MockTransport)
    host=safe_url(config['base_url'],fixture=True).hostname
    if not offline and config['operations'][operation]['path'] not in READ_PATHS.get((host,operation),()):
        return {'state':'unavailable','amount':None,'currency':None,'models':None,'error_code':'PROBE_ENDPOINT_NOT_APPROVED'}
    response=await (http or GuardedHTTP()).json('GET',preview['url'],headers=auth_headers(config),**config['limits'])
    result=normalize_response(config,kind,operation,response)
    secret=os.environ.get(config['secret_ref']) if config['secret_ref'] else None
    if secret and secret in json.dumps(result): raise EgressError('SECRET_RESPONSE_DENIED')
    return result


async def download_result(config,kind,url,*,http=None):
    validate_template(config,kind)
    # Result URLs get no provider auth and no inherited trust. Same host allowlist,
    # DNS, peer, TLS, redirects, time and size checks as a catalogue request.
    return await (http or GuardedHTTP()).request('GET',url,timeout_seconds=config['limits']['timeout_seconds'],max_response_bytes=min(50*1024*1024,config['limits']['max_response_bytes']))


async def exercise_fixture_transport(config,kind,inputs,*,http,owned_file=None):
    """Injected isolated transport only; no runtime/UI endpoint calls this helper."""
    if type(http) is not GuardedHTTP or not isinstance(http.transport,httpx.MockTransport): raise EgressError('OFFLINE_TRANSPORT_REQUIRED')
    p=preview_template(config,kind,inputs);limits=config['limits']
    kwargs={'json_body':p['fields']}
    if kind=='multipart':
        if not isinstance(owned_file,bytes) or not 1<=len(owned_file)<=5*1024*1024: raise EgressError('OWNED_MEDIA_REQUIRED')
        kwargs={'multipart':({k:str(v) for k,v in p['fields'].items()},{p['file_field']:('fixture.bin',owned_file,'application/octet-stream')})}
    result=normalize_response(config,kind,'generate',await http.json('POST',p['url'],**kwargs,**limits))
    if kind=='async_json':
        for _ in range(3):
            p=preview_template(config,kind,operation='poll',provider_request_id=result['provider_request_id'])
            polled=normalize_response(config,kind,'poll',await http.json('GET',p['url'],**limits))
            if polled['state'] in ('succeeded','failed'): return polled
        return {'state':'pending','provider_request_id':result['provider_request_id'],'output':None}
    return result
