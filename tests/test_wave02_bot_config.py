"""Configuration diagnostics must not publish credential-bearing destinations."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('inspect_miniapp_config',
    Path(__file__).resolve().parents[1] / 'scripts/test-vds/inspect_miniapp_config.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.mark.parametrize('url,state', [
    ('https://flowgen.jcmir.ru/', 'USER_PANEL'),
    ('https://admin.flowgen.jcmir.ru/', 'ADMIN_PANEL'),
    ('https://flowgen.jcmir.ru.evil.invalid/', 'OTHER_ORIGIN'),
    ('https://flowgen.jcmir.ru/?token=synthetic-secret', 'NOT_APPROVED_PANEL_ROOT'),
    ('https://user:synthetic-secret@flowgen.jcmir.ru/', 'NOT_APPROVED_PANEL_ROOT'),
    ('https://flowgen.jcmir.ru/#synthetic-proof', 'NOT_APPROVED_PANEL_ROOT'),
    ('https://flowgen.jcmir.ru/_native/launch', 'NOT_APPROVED_PANEL_ROOT'),
    ('https://flowgen.jcmir.ru:8443/', 'NOT_APPROVED_PANEL_ROOT'),
    ('http://flowgen.jcmir.ru/', 'NOT_APPROVED_PANEL_ROOT'),
])
def test_destination_classification_does_not_authorize_unapproved_urls(url, state):
    assert module.destination_state(url) == state


def test_snapshot_never_emits_bot_identity_credential_or_menu_url():
    cfg = SimpleNamespace(token='123:synthetic-secret', miniapp_url='https://flowgen.jcmir.ru/')
    result = module.safe_snapshot(
        {'id': 123, 'is_bot': True, 'username': 'private-fixture', 'has_main_web_app': False},
        {'type': 'web_app', 'text': 'private-label',
         'web_app': {'url': 'https://flowgen.jcmir.ru/?proof=synthetic-secret'}}, cfg)
    encoded = json.dumps(result)
    for private in ('synthetic-secret', 'private-fixture', 'private-label', '123', 'https://'):
        assert private not in encoded
    assert result['default_menu_destination'] == 'NOT_APPROVED_PANEL_ROOT'
    assert result['named_miniapps'] == 'NOT_ENUMERABLE_WITH_BOT_API_GETME'
    assert result['botfather_changes_performed'] is False


def test_wrong_bot_binding_is_rejected_before_snapshot():
    with pytest.raises(ValueError, match='binding'):
        module.safe_snapshot({'id': 456, 'is_bot': True}, {'type': 'commands'},
                             SimpleNamespace(token='123:synthetic-secret', miniapp_url=''))
