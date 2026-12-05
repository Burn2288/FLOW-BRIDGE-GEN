"""One bounded research message to existing verified A, never grant authority."""
import asyncio
import json
import sys
from pathlib import Path

import aiohttp
import asyncpg
from elevenbot.admin_authority import current_capabilities
from elevenbot.config import Config

LINKS = {'user': 'https://t.me/FLOW_BRIDGE_GEN_BOT/GEN',
         'admin': 'https://t.me/FLOW_BRIDGE_GEN_BOT/ADMIN'}
ORIGINS = {'user': 'https://flowgen.jcmir.ru', 'admin': 'https://admin.flowgen.jcmir.ru'}


async def main():
    approved = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    mode = sys.argv[2]
    if mode not in ('named', 'transition'):
        raise ValueError('Unknown research mode')
    cfg = Config.env()
    assert approved['ready_for_bootstrap'] is True  # Existing approval file, no bootstrap call.
    assert approved['configured_bot_is_dedicated_test_bot'] is True
    assert cfg.Global_admin == approved['global_admin_telegram_id']
    assert cfg.access_mode == 'private' and not cfg.generation_enabled and not cfg.payments_enabled
    assert cfg.topup_mode == 'off' and not cfg.telegram_api_base
    assert cfg.bot_username.casefold() == 'flow_bridge_gen_bot'
    conn = await asyncpg.connect(cfg.dsn)
    try:
        async with conn.transaction():
            actor = await conn.fetchval(
                "SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1", cfg.Global_admin)
            caps = await current_capabilities(conn, actor)
            assert caps['protected_owner'] and len(caps['capabilities']) == 5
    finally:
        await conn.close()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20), trust_env=False) as session:
        if mode == 'transition':
            for scope, origin in ORIGINS.items():
                async with session.get(origin + '/_native/transition/' + scope + '/config',
                                       headers={'Origin': origin}, allow_redirects=False) as response:
                    config = await response.json()
                    assert response.status == 200 and config['scope'] == scope
                    assert config['origin'] == origin and config['destination'] == LINKS[scope]
                    assert config['valid_for_ms'] > 10000

        async def api(method, body):
            async with session.post('https://api.telegram.org/bot' + cfg.token + '/' + method,
                                    json=body) as response:
                result = await response.json()
                if response.status != 200 or result.get('ok') is not True:
                    raise ValueError('Research control request failed')
                return result['result']
        me = await api('getMe', {})
        assert str(me['id']) == cfg.token.partition(':')[0] and me['is_bot'] is True
        assert me['username'].casefold() == cfg.bot_username.casefold()
        chat = await api('getChat', {'chat_id': cfg.Global_admin})
        assert chat['type'] == 'private' and chat['id'] == cfg.Global_admin
        if mode == 'named':
            markup = {'inline_keyboard': [[{'text': 'W02 Named user GEN', 'url': LINKS['user']}],
                                           [{'text': 'W02 Named admin ADMIN', 'url': LINKS['admin']}]]}
            text = 'WAVE02: прямые named-контроли. Это не приёмка reply one-click; учитываются все подтверждения Telegram.'
        else:
            markup = {'keyboard': [[
                {'text': 'Приложение', 'web_app': {'url': ORIGINS['user'] + '/_native/transition/user'}},
                {'text': 'Админ панель', 'web_app': {'url': ORIGINS['admin'] + '/_native/transition/admin'}}]],
                'resize_keyboard': True, 'is_persistent': True, 'one_time_keyboard': False}
            text = 'WAVE02: временные reply-кнопки выполняют исследовательский named-переход. Вход и отсутствие второго действия проверяются отдельно.'
        await api('sendMessage', {'chat_id': cfg.Global_admin, 'text': text, 'reply_markup': markup})
    print(json.dumps({'classification': 'OWNER_ONLY_RESEARCH_CONTROLS', 'mode': mode,
                      'messages_sent': 1, 'recipients': 1, 'protected_owner_verified': True,
                      'native_actions': 'NOT_RUN_BY_THIS_SCRIPT'}))


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except Exception as error:
        # A transport failure may have an unknown send outcome: never auto-retry.
        print(json.dumps({'status': 'BLOCKED', 'error_type': type(error).__name__,
                          'private_detail_suppressed': True, 'automatic_retry_allowed': False}))
        raise SystemExit(1)
