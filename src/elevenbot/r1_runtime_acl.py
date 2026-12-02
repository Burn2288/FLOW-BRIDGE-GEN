"""Migration-owner-only ACL setup for the actual runtime role, not an authority API.

The interactive local provisioner generates unique role names. Restrict their
own default grants directly; do not grant a global cross-database role group.
"""
READ_TABLES = ('r1_authority_state','r1_admin_members','r1_authority_audit',
               'r1_pilot_state','r1_pilot_members','r1_pilot_audit','r1_pilot_policy_audit')
FUNCTIONS = ('r1_lock_authority()', 'r1_lock_authority_write()',
    'r1_lock_admission()', 'r1_lock_identity()', 'r1_materialize_admin(bigint,uuid)',
    'r1_mutate_authority_member(uuid,bigint,boolean,bigint,uuid,text)',
    'r1_mutate_pilot_member(uuid,bigint,boolean,bigint,uuid,text)',
    'r1_set_admission_policy(uuid,text,bigint,uuid,text)',
    'r1_receipt_exists(text,uuid,uuid)')


async def apply_runtime_acl(conn, runtime):
    """Call as schema/migration owner after migration, never from the runtime."""
    if not isinstance(runtime,str) or not await conn.fetchval('SELECT to_regrole($1) IS NOT NULL',runtime):
        raise ValueError('existing runtime principal required')
    role=await conn.fetchval('SELECT quote_ident($1::text)',runtime)
    schema=await conn.fetchval('SELECT quote_ident(current_schema())')
    async with conn.transaction():
        tables=','.join(f'{schema}.{name}' for name in (*READ_TABLES,'r1_mutation_receipts','r1_authority_member_receipts','r1_pilot_member_receipts'))
        await conn.execute(f'REVOKE ALL ON {tables} FROM {role}')
        await conn.execute(f'GRANT SELECT ON '+','.join(f'{schema}.{name}' for name in READ_TABLES)+f' TO {role}')
        await conn.execute(f'REVOKE ALL ON {schema}.http_admin_role_events FROM {role}')
        await conn.execute(f'GRANT SELECT ON {schema}.http_admin_role_events TO {role}')
        await conn.execute(f'REVOKE ALL ON SEQUENCE {schema}.http_admin_role_events_revision_seq FROM {role}')
        await conn.execute(f'REVOKE TRUNCATE ON {schema}.audit_events FROM {role}')
        await conn.execute(f'REVOKE ALL ON FUNCTION {schema}.r1_mutate_authority(uuid,bigint,boolean,bigint,uuid,text) FROM {role}')
        await conn.execute(f'REVOKE ALL ON FUNCTION {schema}.r1_mutate_pilot(uuid,bigint,boolean,bigint,uuid,text) FROM {role}')
        for signature in FUNCTIONS:
            await conn.execute(f'GRANT EXECUTE ON FUNCTION {schema}.{signature} TO {role}')
