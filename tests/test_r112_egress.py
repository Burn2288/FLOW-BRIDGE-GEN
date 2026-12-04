"""Synthetic HTTP transport only: no provider calls, credentials or paid jobs."""
import asyncio
import gzip
from copy import deepcopy
import json
import httpx
import pytest
from elevenbot.r112_templates import (KINDS,example_template,fixture_test,validate_template,
    preview_template,TemplateError,normalize_response)
from elevenbot.r112_egress import GuardedHTTP,EgressError,probe,download_result,exercise_fixture_transport


class Peer:
    def __init__(self,address='8.8.8.8'): self.address=address
    def get_extra_info(self,key): return (self.address,443) if key=='server_addr' else None


def reply(status=200,*,payload=None,body=None,headers=None,peer='8.8.8.8'):
    return httpx.Response(status,content=body if body is not None else json.dumps(payload or {'ok':True}).encode(),headers={'content-type':'application/json',**(headers or {})},extensions={'network_stream':Peer(peer)})


async def public(_): return ('8.8.8.8',)


def configured(kind='sync_json'):
    c=example_template(kind);c['base_url']='https://clodex.xyz';return c


@pytest.mark.parametrize('kind',KINDS)
async def test_three_templates_offline_and_real_request_shapes(kind):
    c=configured(kind);calls=[]
    def handle(req):
        calls.append(req)
        assert req.url.host=='8.8.8.8' and req.headers['Host']=='clodex.xyz'
        assert req.extensions['sni_hostname']=='clodex.xyz'
        if kind=='multipart' and req.method=='POST':
            assert 'multipart/form-data' in req.headers['content-type']
            assert b'owned-fixture-bytes' in req.content and b'name="attachment"' in req.content
        elif req.method=='POST': assert json.loads(req.content)=={'prompt':'Synthetic input'}
        return reply(payload={'id':'job1','status':'done','result':'safe synthetic output'})
    h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(handle))
    result=await exercise_fixture_transport(c,kind,{'prompt':'Synthetic input'},http=h,owned_file=b'owned-fixture-bytes')
    assert result['state']=='succeeded'
    assert [r.method for r in calls]==(['POST','GET'] if kind=='async_json' else ['POST'])
    offline=fixture_test(example_template(kind),kind,kind)
    assert offline['network_used'] is False and offline['paid_jobs_created']==0
    assert len(offline['fingerprint'])==64


def test_closed_finite_schema_and_no_secret_value_or_code_execution():
    c=configured()
    for changed in [c|{'code':'__import__("os")'},c|{'secret_value':'not-a-real-key'},c|{'secret_ref':'../../etc/passwd'},c|{'auth':{'scheme':'oauth'}},c|{'limits':{'timeout_seconds':61,'max_response_bytes':2}}]:
        with pytest.raises(TemplateError): validate_template(changed,'sync_json')
    for mapping in ({'input':'__import__("os")'},{'expression':'1+1'},{'constant':{'eval':'x'}}):
        bad=deepcopy(c);bad['operations']['generate']['fields']['prompt']=mapping
        with pytest.raises(TemplateError): validate_template(bad,'sync_json')
    for path in [['__class__'],['items','*','url'],['items',100],list('123456789')]:
        bad=deepcopy(c);bad['operations']['generate']['response']['output']=path
        with pytest.raises(TemplateError): validate_template(bad,'sync_json')
    with pytest.raises(TemplateError): normalize_response(c,'sync_json','balance',{'available':None,'currency':'USD'})
    assert normalize_response(c,'sync_json','balance',{'available':'0','currency':'USD'})['amount']=='0'
    nested=deepcopy(c);nested['operations']['generate']['response']['output']=['data',0,'url']
    assert fixture_test(nested,'sync_json','sync_json')['status']=='passed'


@pytest.mark.parametrize('url',['http://clodex.xyz/x','https://localhost/x','https://127.0.0.1/x','https://169.254.169.254/latest/meta-data','https://[::1]/','https://user:pass@clodex.xyz/','https://clodex.xyz:8443/','https://other.invalid/','https://clodex.xyz/#secret'])
async def test_unsafe_url_never_reaches_transport(url):
    def forbidden(_): raise AssertionError('unsafe URL sent')
    h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(forbidden))
    with pytest.raises(TemplateError): await h.request('GET',url)
    with pytest.raises(TemplateError): await download_result(configured(),'sync_json',url,http=h)


async def test_every_dns_address_checked_and_peer_pinned():
    calls=[]
    async def mixed(_): return ('8.8.8.8','10.0.0.1')
    h=GuardedHTTP(resolver=mixed,transport=httpx.MockTransport(lambda r:calls.append(r)))
    with pytest.raises(EgressError,match='EGRESS_DENIED'): await h.request('GET','https://clodex.xyz/models')
    assert not calls
    resolutions=[]
    async def rebind(host):
        resolutions.append(host);return ('8.8.8.8',) if len(resolutions)==1 else ('127.0.0.1',)
    h=GuardedHTTP(resolver=rebind,transport=httpx.MockTransport(lambda r:reply()))
    await h.request('GET','https://clodex.xyz/models')
    assert resolutions==['clodex.xyz']
    with pytest.raises(EgressError,match='EGRESS_DENIED'): await h.request('GET','https://clodex.xyz/models')
    h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(lambda r:reply(peer='10.0.0.1')))
    with pytest.raises(EgressError,match='PEER'): await h.request('GET','https://clodex.xyz/models')


async def test_redirects_rechecked_and_never_forward_auth_to_other_origin():
    calls=[]
    def redirect(req):
        calls.append(req)
        return reply(302,headers={'location':'https://169.254.169.254/latest'})
    h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(redirect))
    with pytest.raises(EgressError,match='REDIRECT_DENIED'): await h.request('GET','https://clodex.xyz/models')
    with pytest.raises(TemplateError,match='EGRESS_DENIED'): await h.request('GET','https://clodex.xyz/models',redirects=2)
    assert len(calls)==2
    calls=[]
    def crossing(req):
        calls.append(req)
        if len(calls)==1:return reply(302,headers={'location':'https://anymodel.org/models'})
        assert 'Authorization' not in req.headers
        return reply()
    h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(crossing))
    await h.request('GET','https://clodex.xyz/models',headers={'Authorization':'fixture-only-not-real'},redirects=2)
    assert len(calls)==2


async def test_timeout_size_compression_bounds_and_result_guard():
    async def slow(_): await asyncio.sleep(1.1);return reply()
    h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(slow))
    with pytest.raises(EgressError,match='PROBE_TIMEOUT'): await h.request('GET','https://clodex.xyz/models',timeout_seconds=1)
    for response in [reply(body=b'x'*11),reply(headers={'content-length':'100'}),reply(headers={'content-encoding':'gzip'},body=gzip.compress(b'no-compressed-body-is-read'))]:
        h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(lambda r:response))
        with pytest.raises(EgressError): await h.request('GET','https://clodex.xyz/result',max_response_bytes=10)
    h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(lambda r:reply(body=b'owned result',headers={'content-type':'image/png'})))
    raw,mime=await download_result(configured(),'sync_json','https://clodex.xyz/result',http=h)
    assert raw==b'owned result' and mime=='image/png'


async def test_server_ref_never_echoes_in_preview_api_or_exception(monkeypatch,caplog):
    caplog.set_level('INFO',logger='httpx')
    secret='synthetic-private-value-not-a-real-key';monkeypatch.setenv('CLODEX_API_KEY',secret)
    c=configured();c['secret_ref']='CLODEX_API_KEY';c['auth']={'scheme':'bearer'}
    assert secret not in json.dumps(preview_template(c,'sync_json'))
    requests=[]
    def handle(req):
        assert req.headers['Authorization']=='Bearer '+secret;requests.append(req)
        return reply(payload={'available':'0','currency':'USD'})
    h=GuardedHTTP(resolver=public,transport=httpx.MockTransport(handle))
    r=await probe(c,'sync_json','balance',http=h)
    assert r['amount']=='0' and secret not in json.dumps(r) and secret not in caplog.text
    reflected=GuardedHTTP(resolver=public,transport=httpx.MockTransport(lambda req:reply(payload={'items':[{'id':'fixture','name':secret}]})))
    with pytest.raises(EgressError,match='SECRET_RESPONSE_DENIED'): await probe(c,'sync_json','catalog',http=reflected)
    assert secret not in caplog.text
    c['base_url']='https://anymodel.org'
    with pytest.raises(TemplateError,match='SECRET_ORIGIN_DENIED'): validate_template(c,'sync_json')
    assert len(requests)==1
    with pytest.raises(EgressError,match='PROBE_UNSUPPORTED'): await probe(configured(),'sync_json','generate',http=h)
    # No injected mock => only established read-only discovery routes. A draft
    # cannot disguise an arbitrary generation GET as catalogue or balance.
    c=configured();c['operations']['catalog']['path']='/generate'
    assert (await probe(c,'sync_json','catalog'))['error_code']=='PROBE_ENDPOINT_NOT_APPROVED'
    assert (await probe(c,'sync_json','balance'))['amount'] is None
