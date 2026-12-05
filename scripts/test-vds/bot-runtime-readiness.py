"""Read-only test-bot binding and queue gate; never logs tokens or actor IDs."""
import asyncio, hashlib, json, os, sys
from pathlib import Path
import aiohttp, asyncpg
from elevenbot.config import Config
from elevenbot.admin_authority import current_capabilities

async def main():
    approved=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    if approved.get('ready_for_bootstrap') is not True or approved.get('configured_bot_is_dedicated_test_bot') is not True:
        raise ValueError('test bot confirmation required')
    cfg=Config.env()
    assert cfg.Global_admin==approved['global_admin_telegram_id']
    assert not cfg.generation_enabled and not cfg.payments_enabled and cfg.topup_mode=='off'
    assert not cfg.clodex_music_live and not cfg.fal_music_live
    assert not cfg.video_pilot and not cfg.anymodel_test_enabled and not cfg.catalogue_enabled
    assert not cfg.telegram_api_base, 'custom Telegram transport is not approved'
    c=await asyncpg.connect(cfg.dsn)
    try:
        # Authority helpers take row locks; PostgreSQL forbids those inside a
        # READ ONLY transaction. This transaction runs only the approved reads.
        async with c.transaction():
            actor=await c.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1",cfg.Global_admin)
            caps=await current_capabilities(c,actor)
            assert caps['protected_owner'] and len(caps['capabilities'])==5
        async with c.transaction(isolation='repeatable_read',readonly=True):
            queues={
                'unsettled_jobs':await c.fetchval('SELECT count(*) FROM jobs WHERE settlement IS NULL'),
                'progress_messages':await c.fetchval('SELECT count(*) FROM task_progress'),
                'broadcasts_or_reports':await c.fetchval("SELECT count(*) FROM telegram_broadcasts WHERE state='running' OR report_id IS NOT NULL"),
                'pending_broadcast_deliveries':await c.fetchval("SELECT count(*) FROM telegram_broadcast_deliveries WHERE status IN ('pending','sending')"),
                'music_pending':await c.fetchval("SELECT count(*) FROM clodex_music_jobs WHERE status IN ('queued','submitting','polling','ready','delivering')")
            }
            print(json.dumps({'classification':'VDS_RUNTIME','owner_runtime_authority':'PASS','background_queue_counts':queues}))
            if any(queues.values()):
                raise ValueError('unapproved pending background work; do not start writers')
    finally:
        await c.close()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20),trust_env=False) as session:
        data=[]
        for method in ('getMe','getWebhookInfo'):
            async with session.get('https://api.telegram.org/bot'+cfg.token+'/'+method) as response:
                if response.status!=200:
                    raise ValueError('Telegram binding endpoint did not return 200')
                body=await response.json()
                if body.get('ok') is not True: raise ValueError('Telegram binding rejected')
                data.append(body['result'])
        bot,webhook=data
    assert str(bot['id'])==cfg.token.partition(':')[0] and bot['is_bot'] is True
    assert not cfg.bot_username or cfg.bot_username.lstrip('@').casefold()==bot['username'].casefold()
    assert not webhook.get('url'), 'existing webhook must be reconciled before polling'
    digest=hashlib.sha256(json.dumps({'id':bot['id'],'username':bot['username']},sort_keys=True).encode()).hexdigest()
    print(json.dumps({'classification':'VDS_RUNTIME','telegram_getme':'PASS','configured_token_binding':'PASS','configured_username_matches':True,'bot_identity_sha256':digest,'webhook_active':False,'pending_update_count':webhook.get('pending_update_count',0),'native_experiment':'NOT_RUN'}))

try:
    asyncio.run(main())
except Exception as error:
    # External exception strings can contain credential-bearing request URLs.
    print(json.dumps({'status':'BLOCKED','error_type':type(error).__name__,'private_detail_suppressed':True}))
    sys.exit(1)
