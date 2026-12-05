import pytest
from elevenbot import consent
from elevenbot.core import ConsentRequired


def test_documents_are_versioned_and_marked_as_test():
    docs = consent.documents()
    assert docs['version'] == consent.CURRENT_VERSION == '1'
    assert docs['test_only'] is True
    assert 'тестовый текст' in docs['terms'] and 'тестовый текст' in docs['privacy']


async def publish_fixture(pool, actor, markdown):
    from elevenbot import r121_legal as legal
    async with pool.acquire() as conn,conn.transaction():
        current=await legal.current(conn,'terms')
        draft=await legal.save_draft(conn,actor,'terms',{'markdown':markdown,'expected_revision':current['revision'],'reason':'Synthetic test publication'})
        shown=await legal.preview(conn,actor,'terms',{'draft_version':draft['id'],'expected_revision':draft['revision']})
        await legal.publish(conn,actor,'terms',{'expected_revision':draft['revision'],'preview_id':shown['preview']['id'],'fingerprint':shown['preview']['fingerprint'],'reason':'Synthetic test publication'})
        return await legal.bundle(conn)


async def test_accept_presented_version_and_check_updates(env):
    pool, _, service, user = env
    docs = await service.consent_documents()
    async with pool.acquire() as conn:
        assert await service.has_current_consent(conn,user)
    await service.accept(user,docs['documents'])
    updated=await publish_fixture(pool,user,docs['terms']+'\n\nSynthetic new test edition.\n')
    async with pool.acquire() as conn:
        assert not await service.has_current_consent(conn,user)
        with pytest.raises(ConsentRequired):await service.authorize(conn,user)
    for old in [None,'1',docs['version'],docs['documents']]:
        with pytest.raises(ConsentRequired):await service.accept(user,old)
    await service.accept(user,updated['documents'])
    async with pool.acquire() as conn:
        assert await service.has_current_consent(conn,user)
        await service.authorize(conn,user)
    assert await pool.fetchval('SELECT terms_version FROM identities WHERE user_id=$1',user)==updated['version']
