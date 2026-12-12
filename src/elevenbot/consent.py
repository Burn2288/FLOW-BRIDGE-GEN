"""Package bootstrap/demo documents. Runtime authority is PostgreSQL R1-21."""
from importlib.resources import files

# Change together with both documents, after coordinating all direct SQL readers.
CURRENT_VERSION = '1'
LEGACY_VERSION = '1'


def documents():
    legal = files('elevenbot').joinpath('legal')
    return {'version': CURRENT_VERSION,
            'terms': legal.joinpath('terms.md').read_text(encoding='utf-8'),
            'privacy': legal.joinpath('privacy.md').read_text(encoding='utf-8'),
            'test_only': True}


async def is_current(conn, user_id):
    return bool(await conn.fetchval('SELECT r121_consent_current($1)',user_id))
