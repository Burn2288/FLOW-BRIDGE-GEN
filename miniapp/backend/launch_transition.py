"""Default-disabled public transition experiment; never authenticates a visitor.

No proof inputs, identity/authority lookup, session exchange, logging or DB access.
Only the chief may wire this helper and confirm actual operator-provided links.
"""
import os
from pathlib import Path
import re
import time

from aiohttp import web

from .session_security import ORIGINS, request_scope

PREFIX = '/_native/transition'
MAX_WINDOW_SECONDS = 86400
SECURITY_HEADERS = {
    'Cache-Control': 'no-store',
    'Referrer-Policy': 'no-referrer',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': (
        "default-src 'none'; script-src 'self' https://telegram.org; "
        "style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
}


def register_launch_transition(app, cfg, *, environ=None):
    """Return registration status; inactive/invalid configurations add zero routes.

    Explicit enabled/confirmed flags, both links, cfg.bot_username and an expiry
    within 24h are mandatory. Values are snapshotted; environment reload needs
    app recreation. Profile and expiry are also checked on every request.
    """
    env = dict(os.environ if environ is None else environ)
    enabled = env.get('R1_LAUNCH_TRANSITION_ENABLED') == 'true'
    confirmed = env.get('R1_LAUNCH_TRANSITION_LINKS_CONFIRMED') == 'true'
    try:
        until = int(env.get('R1_LAUNCH_TRANSITION_UNTIL', '0'))
    except (ValueError, TypeError):
        return False
    bot = getattr(cfg, 'bot_username', '')
    if not isinstance(bot, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}', bot):
        return False
    links = {scope: env.get('R1_LAUNCH_TRANSITION_' + scope.upper() + '_LINK', '')
             for scope in ORIGINS}
    pattern = r'https://t\.me/' + re.escape(bot) + r'/[A-Za-z][A-Za-z0-9_]{0,63}'
    if any(not isinstance(link, str) or not re.fullmatch(pattern, link) for link in links.values()):
        return False
    if links['user'].casefold() == links['admin'].casefold():
        return False
    started = time.time()
    if not enabled or not confirmed or not 0 < until - started <= MAX_WINDOW_SECONDS:
        return False
    # Monotonic bound prevents a backwards wall-clock change extending the window.
    deadline = time.monotonic() + until - started

    def active():
        return (time.time() < until and time.monotonic() < deadline
                and getattr(cfg, 'access_mode', None) == 'private'
                and getattr(cfg, 'generation_enabled', None) is False
                and getattr(cfg, 'payments_enabled', None) is False)

    if not active():
        return False
    root = Path(__file__).resolve().parents[1] / 'frontend'

    async def serve(request):
        try:
            if not active():
                raise web.HTTPNotFound(text='RESEARCH_WINDOW_CLOSED')
            scope = request_scope(request)
            # No query parameters or request bodies, including on GET/HEAD.
            if '?' in request.raw_path or request.can_read_body:
                raise web.HTTPBadRequest(text='RESEARCH_INPUT_REJECTED')
            requested = request.match_info.get('scope')
            if requested is not None and requested != scope:
                raise web.HTTPForbidden(text='SCOPE_DENIED')
            if request.path.endswith('/config'):
                remaining = min(until - time.time(), deadline - time.monotonic())
                if remaining <= 0:
                    raise web.HTTPNotFound(text='RESEARCH_WINDOW_CLOSED')
                response = web.json_response({
                    'scope': scope, 'origin': ORIGINS[scope],
                    'destination': links[scope], 'valid_for_ms': int(remaining * 1000),
                })
            else:
                script = request.path == PREFIX + '.js'
                response = web.Response(
                    body=(root / ('launch-transition.js' if script else 'launch-transition.html')).read_bytes(),
                    content_type='text/javascript' if script else 'text/html',
                )
        except web.HTTPException as error:
            response = web.Response(status=error.status, text=error.text)
        response.headers.update(SECURITY_HEADERS)
        return response

    app.router.add_get(PREFIX + '/{scope:user|admin}', serve)
    app.router.add_get(PREFIX + '/{scope:user|admin}/config', serve)
    app.router.add_get(PREFIX + '.js', serve)
    return True
