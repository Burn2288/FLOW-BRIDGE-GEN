"""Transport guards for the existing signed-Telegram login, not a launch mode.

Scope is bound into the stored hash, so existing unscoped sessions cannot gain
admin access. Reverse proxy headers are deliberately not identity inputs.
"""
import hashlib
import re

from aiohttp import web

ORIGINS = {
    'user': 'https://flowgen.jcmir.ru',
    'admin': 'https://admin.flowgen.jcmir.ru',
}
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}\Z')


def request_scope(request):
    # Host is forwarded by the explicitly configured ingress. Never infer the
    # public authority from Forwarded/X-Forwarded-Host supplied by a client.
    scopes = {origin.removeprefix('https://'): scope for scope, origin in ORIGINS.items()}
    scope = scopes.get(request.headers.get('Host', ''))
    if scope is None:
        raise web.HTTPForbidden(text='ORIGIN_DENIED')
    origin = request.headers.get('Origin')
    if origin is not None and origin != ORIGINS[scope]:
        raise web.HTTPForbidden(text='ORIGIN_DENIED')
    if request.method not in ('GET', 'HEAD', 'OPTIONS') and origin != ORIGINS[scope]:
        raise web.HTTPForbidden(text='ORIGIN_DENIED')
    if request.headers.get('Sec-Fetch-Site') == 'cross-site':
        raise web.HTTPForbidden(text='ORIGIN_DENIED')
    if request.path.startswith('/api/v1/admin/') and scope != 'admin':
        raise web.HTTPForbidden(text='SCOPE_DENIED')
    return scope


def bearer(request):
    scheme, _, token = request.headers.get('Authorization', '').partition(' ')
    if scheme != 'Bearer' or TOKEN.fullmatch(token) is None:
        raise web.HTTPUnauthorized()
    return token


def scoped_hash(token, scope):
    return hashlib.sha256(('miniapp-session-v1\0' + scope + '\0' + token).encode()).digest()
