"""Explicit owner-only bootstrap from private JSON; never creates identities."""
import asyncio, json, os, sys
from pathlib import Path
import asyncpg
from elevenbot.admin_authority import bootstrap_authority, current_capabilities, telegram_id
from elevenbot.admission_store import import_pilots, current_admission

async def main():
    values=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    if values.get('ready_for_bootstrap') is not True or values.get('configured_bot_is_dedicated_test_bot') is not True:
        raise ValueError('owner approval incomplete')
    owner=telegram_id(values['global_admin_telegram_id'])
    if values['admins'] or values['pilots']:
        raise ValueError('current approval permits only a single Global_admin')
    approval=values['approval']
    if not isinstance(approval,str) or not 1<=len(approval.strip())<=200:
        raise ValueError('approval reference invalid')
    c=await asyncpg.connect(os.environ['DATABASE_URL'],server_settings={'search_path':'public'})
    try:
        async with c.transaction():
            found=await c.fetchval("SELECT EXISTS(SELECT 1 FROM identities i JOIN users u ON u.id=i.user_id WHERE i.platform='telegram' AND i.external_id=$1 AND NOT u.blocked)",owner)
            if not found:
                print('BOOTSTRAP=BLOCKED_EXISTING_VERIFIED_OWNER_IDENTITY_REQUIRED; NO_IDENTITY_CREATED')
                return
            counts=await c.fetchrow('SELECT (SELECT count(*) FROM users) users,(SELECT count(*) FROM wallets) wallets')
            await bootstrap_authority(c,owner,[],approval)
            actor=await c.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1",owner)
            await import_pilots(c,actor=actor,telegram_ids=[],approval=approval,mode='private')
            # Repeated approved initialization must remain a no-op.
            await bootstrap_authority(c,owner,[],approval)
            await import_pilots(c,actor=actor,telegram_ids=[],approval=approval,mode='private')
            capabilities=await current_capabilities(c,actor)
            assert capabilities['protected_owner'] and len(capabilities['capabilities'])==5
            assert await current_admission(c,owner)
            assert await c.fetchval('SELECT count(*) FROM r1_admin_members WHERE active')==1
            assert await c.fetchval('SELECT count(*) FROM r1_pilot_members')==0
            assert counts==await c.fetchrow('SELECT (SELECT count(*) FROM users) users,(SELECT count(*) FROM wallets) wallets')
        print('BOOTSTRAP=PASS; PROTECTED_OWNER=True; ADMIN_COUNT=1; PILOT_COUNT=0; REPEAT_NOOP=PASS; USERS_WALLETS_PRESERVED=True')
    finally:
        await c.close()

asyncio.run(main())
