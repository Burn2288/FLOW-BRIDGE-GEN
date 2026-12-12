"""Owned HTTP studio quote and job commands over existing pricing, dispatch, and wallet services."""
from uuid import UUID

from aiohttp import web

from .r117_studios import KEY_RE as KEY, make_studio_handlers


def parse_uuid(value):
    try:
        return UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise web.HTTPBadRequest() from None


def add_routes(app, *, pool, cfg, view, account, scheduler=None):
    handlers = make_studio_handlers(pool=pool, cfg=cfg, view=view, account=account, scheduler=scheduler)
    app.router.add_post('/api/v1/quotes', handlers['create_quote'])
    app.router.add_post('/api/v1/jobs', handlers['create_job'])
    app.router.add_get('/api/v1/jobs', handlers['list_jobs'])
    app.router.add_get('/api/v1/jobs/{id}', handlers['get_job'])
    app.router.add_post('/api/v1/jobs/{id}/cancel', handlers['cancel_job'])
    return handlers
