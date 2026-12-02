"""One-time, explicitly owner-authorized native controls to approved A only.

Run inside the test worker with the private approved JSON mounted read-only.
No proof/identity/token is printed. Bot API exceptions are suppressed.
"""
import asyncio
import json
import sys
from pathlib import Path

import aiohttp
import asyncpg
from elevenbot.config import Config
from elevenbot.admin_authority import current_capabilities


async def main():
    approved = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    cfg = Config.env()
    assert approved['ready_for_bootstrap'] is True
    assert approved['configured_bot_is_dedicated_test_bot'] is True
    assert cfg.Global_admin == approved['global_admin_telegram_id']
    assert cfg.access_mode == 'private' and not cfg.generation_enabled and not cfg.payments_enabled
    assert cfg.topup_mode == 'off' and not cfg.telegram_api_base
    conn = await asyncpg.connect(cfg.dsn)
    try:
        async with conn.transaction():
            actor = await conn.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1", cfg.Global_admin)
            caps = await current_capabilities(conn, actor)
            assert caps['protected_owner'] and len(caps['capabilities']) == 5
    finally:
        await conn.close()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20), trust_env=False) as session:
        async def api(method, body):
            async with session.post('https://api.telegram.org/bot'+cfg.token+'/'+method, json=body) as response:
                result = await response.json()
                if response.status != 200 or result.get('ok') is not True:
                    raise ValueError('Bot API control request failed')
                return result['result']
        me = await api('getMe', {})
        assert str(me['id']) == cfg.token.partition(':')[0] and me['is_bot'] is True
        chat = await api('getChat', {'chat_id': cfg.Global_admin})
        assert chat['type'] == 'private' and chat['id'] == cfg.Global_admin
        reply = {'keyboard': [[
            {'text': 'Приложение', 'web_app': {'url': 'https://flowgen.jcmir.ru/_native/launch?case=reply-user'}},
            {'text': 'Админ панель', 'web_app': {'url': 'https://admin.flowgen.jcmir.ru/_native/launch?case=reply-admin'}},
        ]], 'resize_keyboard': True, 'is_persistent': True}
        first = await api('sendMessage', {'chat_id': cfg.Global_admin,
            'text': 'R1 native-исследование: нижние кнопки «Приложение» и «Админ панель» временно открывают наблюдатель SDK. Он не выполняет вход. Не отправляйте initData или персональные данные.',
            'reply_markup': reply})
        buttons = []
        for label, scope, origin in (
            ('user', 'user', 'https://flowgen.jcmir.ru'),
            ('admin', 'admin', 'https://admin.flowgen.jcmir.ru'),
        ):
            buttons.append([
                {'text': 'Proof '+label, 'web_app': {'url': origin+'/_native/launch?case=inline-'+scope}},
                {'text': 'Панель '+label+' (контроль)', 'web_app': {'url': origin+'/'}}
            ])
        second = await api('sendMessage', {'chat_id': cfg.Global_admin,
            'text': 'Контрольные inline-кнопки для сравнения подписанного запуска. Их успешность не означает выполнения требования reply one-click.',
            'reply_markup': {'inline_keyboard': buttons}})
        # Caller captures this file privately inside the container, not in GitHub evidence.
        Path('/tmp/r1-native-controls-private.json').write_text(json.dumps({
            'message_ids': [first['message_id'], second['message_id']],
            'owner_only': True,
        }))
    print(json.dumps({'classification': 'VDS_RUNTIME', 'approved_owner_authority': 'PASS',
        'private_chat_verified': True, 'messages_sent': 2, 'recipients': 1,
        'reply_controls': 2, 'inline_controls': 4, 'native_actions': 'NOT_RUN'}))


try:
    asyncio.run(main())
except Exception as error:
    print(json.dumps({'status': 'BLOCKED', 'error_type': type(error).__name__, 'private_detail_suppressed': True}))
    sys.exit(1)
