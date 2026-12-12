"""Registered synthetic DEMO adapter for all 4 studios (FUNCTIONAL_TEST only).

Reuses canonical approved_models, r114_routing, Pricing.quote, TaskLaunch.confirm,
task_wallet(mode='demo'), and r106_library / r116_studios / r117_studios without
creating a second generation engine or calling any external paid AI API.
"""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
from uuid import UUID, uuid5

from .core import Rejected
from .interaction import Result
from .model_capabilities import validate_r14_schema
from .pricing import BOT_TOKEN, ProviderCost
from .task_launch import Outcome

DEMO_PROVIDER = 'demo'
DEMO_GRANT_AMOUNT = 10_000
_DEMO_NS = UUID('6e2d6f12-8b77-4f6c-9c74-95b3c4610087')

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_PHOTO_PATH = _REPO_ROOT / 'assets' / 'demo-photo.png'
DEMO_VIDEO_PATH = Path(__file__).resolve().with_name('darkflow-energy-strip-1200x80-2x.mp4')
DEMO_SPEECH_PATH = _REPO_ROOT / 'assets' / 'demo-speech.mp3'
DEMO_MUSIC_PATH = _REPO_ROOT / 'assets' / 'demo-music.mp3'

DEMO_MODELS = (
    {
        'provider': DEMO_PROVIDER,
        'model_id': 'demo/photo-studio',
        'operation': 'images.generate',
        'category': 'image',
        'title': 'DEMO · Фото-студия (тест)',
        'schema': validate_r14_schema({
            'properties': {
                'n': {
                    'type': 'integer',
                    'label': 'Количество изображений',
                    'minimum': 1,
                    'maximum': 4,
                    'default': 1,
                },
                'aspect_ratio': {
                    'type': 'enum',
                    'label': 'Соотношение сторон',
                    'values': ['1:1', '16:9', '9:16'],
                    'default': '1:1',
                },
            },
            'required': [],
        }),
    },
    {
        'provider': DEMO_PROVIDER,
        'model_id': 'demo/video-studio',
        'operation': 'video',
        'category': 'video',
        'title': 'DEMO · Видео-студия (тест)',
        'schema': validate_r14_schema({
            'properties': {
                'duration': {
                    'type': 'enum',
                    'label': 'Длительность (с)',
                    'values': [4, 6, 8],
                    'default': 4,
                },
                'resolution': {
                    'type': 'enum',
                    'label': 'Разрешение',
                    'values': ['720p', '1080p'],
                    'default': '720p',
                },
                'aspect_ratio': {
                    'type': 'enum',
                    'label': 'Соотношение сторон',
                    'values': ['16:9', '9:16'],
                    'default': '16:9',
                },
            },
            'required': ['duration', 'resolution', 'aspect_ratio'],
        }),
    },
    {
        'provider': DEMO_PROVIDER,
        'model_id': 'demo/speech-studio',
        'operation': 'audio.speech',
        'category': 'audio',
        'title': 'DEMO · Озвучка текста (тест)',
        'schema': validate_r14_schema({
            'properties': {
                'voice': {
                    'type': 'enum',
                    'label': 'Демо-голос',
                    'values': ['demo-ru-female', 'demo-ru-male'],
                    'default': 'demo-ru-female',
                },
                'speed': {
                    'type': 'enum',
                    'label': 'Скорость',
                    'values': ['0.9', '1.0', '1.1'],
                    'default': '1.0',
                },
            },
            'required': ['voice'],
        }),
    },
    {
        'provider': DEMO_PROVIDER,
        'model_id': 'demo/music-studio',
        'operation': 'audio.generate',
        'category': 'music',
        'title': 'DEMO · Музыка-студия (тест)',
        'schema': validate_r14_schema({
            'properties': {
                'style': {
                    'type': 'enum',
                    'label': 'Жанр',
                    'values': ['ambient', 'pop', 'cinematic'],
                    'default': 'ambient',
                },
                'duration': {
                    'type': 'enum',
                    'label': 'Длительность (с)',
                    'values': [15, 30],
                    'default': 15,
                },
            },
            'required': [],
        }),
    },
)

_MODELS_BY_KEY = {
    (entry['provider'], entry['model_id'], entry['operation']): entry
    for entry in DEMO_MODELS
}


def demo_photo_bytes() -> bytes:
    return DEMO_PHOTO_PATH.read_bytes()


def demo_video_bytes() -> bytes:
    return DEMO_VIDEO_PATH.read_bytes()


def demo_speech_bytes() -> bytes:
    return DEMO_SPEECH_PATH.read_bytes()


def demo_music_bytes() -> bytes:
    return DEMO_MUSIC_PATH.read_bytes()


def is_demo_request(cfg, request) -> bool:
    return bool(getattr(cfg, 'demo_studios_enabled', False) and getattr(request, 'provider', None) == DEMO_PROVIDER)


def demo_wallet_mode(cfg, request) -> str:
    return 'demo' if is_demo_request(cfg, request) else 'live'


async def ensure_demo_wallet_grant(conn, cfg, user_id: UUID) -> bool:
    """Idempotently credit one-time 10 000 DEMO darkflow_token to wallets(mode='demo')."""
    if not getattr(cfg, 'demo_studios_enabled', False):
        return False
    inserted = await conn.fetchval(
        """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
           VALUES(gen_random_uuid(), $1, 'demo', $2, 'demo_grant', $3, 0)
           ON CONFLICT (event_key) DO NOTHING
           RETURNING id""",
        user_id,
        f'demo:{user_id}',
        DEMO_GRANT_AMOUNT,
    )
    return inserted is not None


async def ensure_demo_studios_seeded(pool, cfg) -> None:
    """Idempotently ensure the 4 DEMO models, schemas, and studio route heads exist in DB."""
    if not getattr(cfg, 'demo_studios_enabled', False):
        return
    async with pool.acquire() as conn, conn.transaction():
        for cat in ('image', 'video', 'audio', 'music'):
            await conn.execute(
                'UPDATE r114_studio_route_heads SET enabled=true WHERE category=$1 AND NOT enabled',
                cat,
            )
        for entry in DEMO_MODELS:
            exists = await conn.fetchval(
                'SELECT 1 FROM approved_models WHERE provider=$1 AND model_id=$2 AND operation=$3',
                entry['provider'],
                entry['model_id'],
                entry['operation'],
            )
            if not exists:
                await conn.execute(
                    """INSERT INTO approved_models(provider, model_id, operation, title, visibility)
                       VALUES($1, $2, $3, $4, 'VISIBLE')
                       ON CONFLICT DO NOTHING""",
                    entry['provider'],
                    entry['model_id'],
                    entry['operation'],
                    entry['title'],
                )
            has_pub = await conn.fetchval(
                """SELECT 1 FROM model_capability_versions
                   WHERE provider=$1 AND model_id=$2 AND operation=$3 AND published""",
                entry['provider'],
                entry['model_id'],
                entry['operation'],
            )
            if not has_pub:
                ver_id = uuid5(_DEMO_NS, f"{entry['provider']}:{entry['model_id']}:{entry['operation']}:v1")
                schema_json = json.dumps(entry['schema'], sort_keys=True, separators=(',', ':'), ensure_ascii=True)
                await conn.execute(
                    """INSERT INTO model_capability_versions(
                           provider, model_id, operation, version, schema, published,
                           revision, state, reason)
                       VALUES($1, $2, $3, $4, $5::jsonb, true, 1, 'published', 'DEMO functional test schema')
                       ON CONFLICT DO NOTHING""",
                    entry['provider'],
                    entry['model_id'],
                    entry['operation'],
                    ver_id,
                    schema_json,
                )


class DemoPricing:
    """Authoritative server pricing adapter for synthetic DEMO models (demo_wallet only)."""

    async def cost(self, request) -> ProviderCost:
        entry = _MODELS_BY_KEY.get((request.provider, request.model, request.operation))
        if entry is None:
            raise Rejected('Демо-модель недоступна.')
        prompt = (request.prompt or '').strip()
        if not prompt or len(prompt) > 5000 or '\x00' in prompt:
            raise Rejected('Заполните корректный текст запроса.')
        params = request.params or {}
        if request.operation == 'images.generate':
            n = int(params.get('n', 1))
            amount = 10 * max(1, min(4, n))
            ratio = params.get('aspect_ratio', '1:1')
            detail = f'Изображений: {n} · {ratio}'
        elif request.operation == 'video':
            duration = int(params.get('duration', 4))
            amount = 5 * max(4, min(12, duration))
            res = params.get('resolution', '720p')
            ratio = params.get('aspect_ratio', '16:9')
            detail = f'{duration} с · {res} · {ratio}'
        elif request.operation == 'audio.speech':
            chars = len(prompt)
            amount = max(5, min(100, ((chars + 19) // 20) * 5))
            voice = params.get('voice', 'demo-ru-female')
            speed = params.get('speed', '1.0')
            detail = f'Голос: {voice} · x{speed} · {chars} симв.'
        elif request.operation == 'audio.generate':
            duration = int(params.get('duration', 15))
            amount = 20 if duration <= 15 else 30
            style = params.get('style', 'ambient')
            detail = f'Жанр: {style} · {duration} с'
        else:
            raise Rejected('Операция недоступна в демо-режиме.')
        return ProviderCost(
            Decimal(amount),
            BOT_TOKEN,
            False,
            'demo:synthetic-tariff',
            f'DEMO (синтетический тестовый расчёт, внешний AI не вызывается) · {detail}',
        )


class DemoExecution:
    """Synchronous synthetic DEMO adapter sharing TaskLaunch.confirm() and canonical library tables."""

    def __init__(self, app):
        self.app = app

    def background(self, operation):
        return None

    async def prepare(self, conn, user, external, quote, update_id):
        req = quote.request
        if not is_demo_request(self.app.cfg, req):
            raise Rejected('Демо-режим отключён.')
        if (req.provider, req.model, req.operation) not in _MODELS_BY_KEY:
            raise Rejected('Демо-модель недоступна.')
        if req.operation == 'video':
            await conn.execute(
                """INSERT INTO video_jobs(
                       id, user_id, model_id, prompt, cost_usd, status, provider, expires_at)
                   VALUES($1, $2, $3, $4, 0, 'submitting', $5, now() + interval '7 days')
                   ON CONFLICT (id) DO NOTHING""",
                quote.id, user, req.model, req.prompt, DEMO_PROVIDER,
            )
        elif req.operation == 'audio.speech':
            await conn.execute(
                """INSERT INTO task_speech_works(
                       id, user_id, model_id, title, input, cost_tokens, claimed, expires_at, provider)
                   VALUES($1, $2, $3, $4, $5, $6, true, now() + interval '7 days', $7)
                   ON CONFLICT (id) DO NOTHING""",
                quote.id, user, req.model, req.title, req.prompt, Decimal(quote.price['total']), DEMO_PROVIDER,
            )
        elif req.operation == 'audio.generate':
            chat_id = int(external or 0)
            await conn.execute(
                """INSERT INTO clodex_music_jobs(
                       id, user_id, chat_id, status, provider, expires_at)
                   VALUES($1, $2, $3, 'submitting', $4, now() + interval '7 days')
                   ON CONFLICT (id) DO NOTHING""",
                quote.id, user, chat_id, DEMO_PROVIDER,
            )
        return deepcopy(req)

    async def run(self, user, quote, update_id, prepared, on_accepted):
        req = quote.request
        if req.operation == 'images.generate':
            work_id = await self.app.svc.save_image_work(
                user, update_id, req.model, req.prompt, Result(image=demo_photo_bytes(), filename='demo.png'),
            )
            return Outcome('image', work_id)
        if req.operation == 'video':
            data = demo_video_bytes()
            await self.app.pool.execute(
                """UPDATE video_jobs
                   SET status='succeeded', video=$2, expires_at=now() + interval '7 days'
                   WHERE id=$1 AND user_id=$3""",
                quote.id, data, user,
            )
            return Outcome('video', quote.id)
        if req.operation == 'audio.speech':
            data = demo_speech_bytes()
            await self.app.pool.execute(
                """UPDATE task_speech_works
                   SET audio=$2, expires_at=now() + interval '7 days'
                   WHERE id=$1 AND user_id=$3""",
                quote.id, data, user,
            )
            return Outcome('audio', quote.id)
        if req.operation == 'audio.generate':
            data = demo_music_bytes()
            await self.app.pool.execute(
                """UPDATE clodex_music_jobs
                   SET status='ready', mp3=$2, expires_at=now() + interval '7 days'
                   WHERE id=$1 AND user_id=$3 AND provider=$4""",
                quote.id, data, user, DEMO_PROVIDER,
            )
            return Outcome('music', quote.id)
        raise Rejected('Неизвестная демо-операция.')
