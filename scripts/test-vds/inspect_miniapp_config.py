"""Read-only test-bot preflight; emit configuration states, never credentials/URLs."""
import asyncio
import json
from urllib.parse import urlsplit


def destination_state(value):
    if not isinstance(value, str):
        return 'INVALID'
    try:
        url = urlsplit(value)
        if (url.scheme != 'https' or url.username is not None or url.password is not None
                or url.port not in (None, 443) or url.query or url.fragment
                or url.path not in ('', '/') or any(c.isspace() for c in value)):
            return 'NOT_APPROVED_PANEL_ROOT'
    except ValueError:
        return 'INVALID'
    return {'flowgen.jcmir.ru': 'USER_PANEL',
            'admin.flowgen.jcmir.ru': 'ADMIN_PANEL'}.get(url.hostname, 'OTHER_ORIGIN')


def safe_snapshot(me, menu, cfg):
    if (not isinstance(me, dict) or me.get('is_bot') is not True
            or str(me.get('id')) != cfg.token.partition(':')[0]):
        raise ValueError('Bot binding mismatch')
    if not isinstance(menu, dict):
        raise ValueError('Invalid menu response')
    kind = menu.get('type')
    if kind not in ('commands', 'default', 'web_app'):
        kind = 'UNKNOWN'
    return {
        'classification': 'READ_ONLY_BOT_CONFIGURATION_NOT_NATIVE_ACCEPTANCE',
        'bot_binding_verified': True,
        'configured_bot_username_verified': bool(getattr(cfg, 'bot_username', '')
            and getattr(cfg, 'bot_username').casefold() == str(me.get('username', '')).casefold()),
        'main_miniapp_configured': bool(me.get('has_main_web_app', False)),
        'default_menu_type': kind,
        'default_menu_destination': destination_state(
            (menu.get('web_app') or {}).get('url')) if kind == 'web_app' else 'NOT_APPLICABLE',
        'configured_user_destination': destination_state(cfg.miniapp_url),
        'named_miniapps': 'NOT_ENUMERABLE_WITH_BOT_API_GETME',
        'botfather_changes_performed': False,
    }


async def inspect():
    import aiohttp
    from elevenbot.config import Config

    cfg = Config.env()
    if (cfg.access_mode != 'private' or cfg.generation_enabled or cfg.payments_enabled
            or cfg.topup_mode != 'off' or cfg.telegram_api_base):
        raise ValueError('Dedicated unpaid private test profile required')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20), trust_env=False) as session:
        async def read(method):
            async with session.post('https://api.telegram.org/bot' + cfg.token + '/' + method,
                                    json={}) as response:
                result = await response.json()
                if response.status != 200 or result.get('ok') is not True:
                    raise ValueError('Read-only Bot API request failed')
                return result['result']
        return safe_snapshot(await read('getMe'), await read('getChatMenuButton'), cfg)


if __name__ == '__main__':
    try:
        print(json.dumps(asyncio.run(inspect())))
    except Exception as error:
        print(json.dumps({'status': 'BLOCKED', 'error_type': type(error).__name__,
                          'private_detail_suppressed': True}))
        raise SystemExit(1)
