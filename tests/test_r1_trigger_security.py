"""Actual restricted principal cannot shadow protected-owner trigger tables."""
import pytest
import asyncpg
from elevenbot.admin_authority import bootstrap_authority

async def test_temp_tables_do_not_bypass_protected_owner(uninitialized_env):
    pool,_,_,owner=uninitialized_env
    async with pool.acquire() as conn:
        await bootstrap_authority(conn,100,[],approval='synthetic trigger boundary')
        schema=await conn.fetchval('SELECT current_schema()')
        await conn.execute(f'GRANT USAGE ON SCHEMA {schema} TO elevenbot_app')
        await conn.execute(f'GRANT SELECT,UPDATE ON {schema}.users TO elevenbot_app')
        await conn.execute(f'GRANT SELECT,UPDATE ON {schema}.identities TO elevenbot_app')
        await conn.execute('SET ROLE elevenbot_app')
        try:
            await conn.execute('CREATE TEMP TABLE r1_authority_state(id integer,global_admin bigint)')
            await conn.execute('CREATE TEMP TABLE identities(platform text,external_id bigint,user_id uuid)')
            # Deliberately put attacker-controlled pg_temp first at the caller.
            await conn.execute(f'SET search_path=pg_temp,{schema}')
            with pytest.raises(asyncpg.RaiseError,match='PROTECTED_OWNER'):
                await conn.execute(f'UPDATE {schema}.users SET blocked=true WHERE id=$1',owner)
            with pytest.raises(asyncpg.RaiseError,match='PROTECTED_OWNER'):
                await conn.execute(f'UPDATE {schema}.identities SET external_id=999 WHERE user_id=$1',owner)
        finally:
            await conn.execute('RESET ROLE')
            await conn.execute('DROP TABLE IF EXISTS pg_temp.identities,pg_temp.r1_authority_state')
            await conn.execute(f'SET search_path={schema}')
    assert not await pool.fetchval('SELECT blocked FROM users WHERE id=$1',owner)
