"""Pilot admission. Live callers must use the async PostgreSQL decision."""

def admitted(config, external, platform='telegram'):
    """Compatibility fence: environment allowlists cannot grant private access."""
    return config.access_mode == 'public'


async def is_admitted(conn, config, external, platform='telegram'):
    await conn.execute('SELECT r1_lock_admission()')
    mode = await conn.fetchval('SELECT mode FROM r1_pilot_state WHERE id=1')
    # Before explicit import only ordinary public access is compatible. No env
    # membership grants private admission, and database errors always propagate.
    if mode is None:
        mode = config.access_mode
    if mode == 'public':
        return True
    if platform != 'telegram':
        return False
    from .admission_store import current_admission
    return await current_admission(conn, external)
