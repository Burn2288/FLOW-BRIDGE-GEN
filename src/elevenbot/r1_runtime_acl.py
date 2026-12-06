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
    'r1_receipt_exists(text,uuid,uuid)', 'r121_consent_current(uuid)')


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
        # Fresh/provisioned principals do not inherit elevenbot_app. Replace
        # their broad table defaults with the same BC15 runtime privileges.
        legal_immutable=('legal_document_versions','legal_previews','legal_audit','legal_consents','legal_consent_events')
        legal_read=('legal_document_heads','legal_publication_state','legacy_legal_consents')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in (*legal_immutable,*legal_read))+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in legal_immutable)+f' TO {role}')
        await conn.execute('GRANT SELECT ON '+','.join(f'{schema}.{name}' for name in legal_read)+f' TO {role}')
        await conn.execute(f'GRANT UPDATE(revision,published_id,draft_id) ON {schema}.legal_document_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(revision) ON {schema}.legal_publication_state TO {role}')
        await conn.execute(f'GRANT USAGE,SELECT ON SEQUENCE {schema}.legal_audit_id_seq,{schema}.legal_consent_events_id_seq TO {role}')

        poll_immutable=('r110_poll_versions','r110_poll_operations','r110_poll_previews','campaign_polls',
            'r110_isolated_polls','poll_answer_events','r110_isolated_poll_answer_events','r110_poll_update_receipts')
        poll_mutable=('r110_polls','poll_current_answers','r110_isolated_poll_current_answers')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in (*poll_immutable,*poll_mutable))+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in (*poll_immutable,*poll_mutable))+f' TO {role}')
        await conn.execute(f'GRANT UPDATE(revision,version_id,queue_campaign_id) ON {schema}.r110_polls TO {role}')
        await conn.execute(f'GRANT UPDATE ON {schema}.poll_current_answers,{schema}.r110_isolated_poll_current_answers TO {role}')

        broadcast_immutable=('r111_broadcast_versions','r111_broadcast_operations','r111_broadcast_previews',
            'r111_stage_events','r111_button_tokens','r111_click_events')
        broadcast_mutable=('r111_broadcasts','r111_delivery_stages')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in (*broadcast_immutable,*broadcast_mutable))+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in (*broadcast_immutable,*broadcast_mutable))+f' TO {role}')
        await conn.execute(f'GRANT UPDATE(revision,version_id,queue_campaign_id) ON {schema}.r111_broadcasts TO {role}')
        await conn.execute(f'GRANT UPDATE(status,dispatch_fence,attempts,message_ids,safe_error,changed_at) ON {schema}.r111_delivery_stages TO {role}')

        provider_tables=('provider_registry_heads','provider_config_versions','provider_validation_evidence',
            'provider_registry_audit','provider_registry_operations','provider_status_observations',
            'provider_catalog_models')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in provider_tables)+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in provider_tables)+f' TO {role}')
        await conn.execute(f'GRANT UPDATE(revision,draft_id,published_id,enabled,archived,catalog_revision) ON {schema}.provider_registry_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(display_name,last_seen_revision,present_in_latest,last_seen_at) ON {schema}.provider_catalog_models TO {role}')

        r114_immutable=('r114_capability_previews','r114_capability_audit','r114_route_previews',
            'r114_route_audit','r114_admin_operations','r114_job_snapshots')
        r114_all=(*r114_immutable,'r114_studio_route_heads','generation_route_versions','model_capability_versions')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in r114_all)+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in (*r114_immutable,'generation_route_versions','model_capability_versions'))+f' TO {role}')
        await conn.execute(f'GRANT SELECT ON {schema}.r114_studio_route_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(enabled,revision,published_id,draft_id,updated_at) ON {schema}.r114_studio_route_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(state) ON {schema}.generation_route_versions TO {role}')
        await conn.execute(f'GRANT UPDATE(published,state) ON {schema}.model_capability_versions TO {role}')
        await conn.execute(f'GRANT UPDATE(capability_revision,capability_draft_id,provider_config_version) ON {schema}.approved_models TO {role}')

        r115_immutable=('r115_tariff_previews','r115_tariff_audit','r115_admin_operations')
        r115_all=(*r115_immutable,'r115_tariff_heads','pricing_policy_versions')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in r115_all)+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in (*r115_immutable,'pricing_policy_versions','r115_tariff_heads'))+f' TO {role}')
        await conn.execute(f'GRANT UPDATE(revision,published_id,draft_id,updated_at) ON {schema}.r115_tariff_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(state) ON {schema}.pricing_policy_versions TO {role}')

        r119_immutable=('r119_preset_versions','r119_gateway_previews','r119_gateway_audit','r119_admin_operations')
        r119_all=(*r119_immutable,'r119_gateway_heads','payment_gateway_versions')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in r119_all)+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in (*r119_immutable,'payment_gateway_versions'))+f' TO {role}')
        await conn.execute(f'GRANT SELECT ON {schema}.r119_gateway_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(revision,published_id,draft_id,updated_at) ON {schema}.r119_gateway_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(state) ON {schema}.payment_gateway_versions TO {role}')
        await conn.execute(f'GRANT UPDATE(gateway_id,currency,revision,archived,changed_by,changed_at) ON {schema}.topup_presets TO {role}')
        await conn.execute(f'GRANT UPDATE(gateway_id,gateway_version_id,preset_id,preset_revision,selector_kind) ON {schema}.topup_orders TO {role}')

        r116_immutable=('r116_confirm_receipts','r116_job_cancellations')
        r116_all=(*r116_immutable,'owned_uploads','r116_studio_drafts','r116_studio_uploads','r116_callback_handles')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in r116_all)+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in r116_immutable)+f' TO {role}')
        await conn.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON {schema}.r116_studio_drafts TO {role}')
        await conn.execute(f'GRANT SELECT,INSERT,DELETE ON {schema}.owned_uploads,{schema}.r116_studio_uploads,{schema}.r116_callback_handles TO {role}')
        await conn.execute(f'GRANT UPDATE(state,deleted_at) ON {schema}.owned_uploads TO {role}')
        await conn.execute(f'GRANT UPDATE(consumed_at,result_ref) ON {schema}.r116_callback_handles TO {role}')
        await conn.execute(f'GRANT EXECUTE ON FUNCTION {schema}.r116_cleanup_expired(integer) TO {role}')

        r122_immutable=('support_report_ban_audit','support_ticket_status_events','support_attachments','support_admin_operations')
        r122_all=(*r122_immutable,'support_policy_heads','support_policy_versions','support_user_report_state','support_report_bans')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in r122_all)+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in (*r122_immutable,'support_policy_versions','support_user_report_state','support_report_bans'))+f' TO {role}')
        await conn.execute(f'GRANT SELECT ON {schema}.support_policy_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(revision,published_id,updated_at) ON {schema}.support_policy_heads TO {role}')
        await conn.execute(f'GRANT UPDATE(state) ON {schema}.support_policy_versions TO {role}')
        await conn.execute(f'GRANT UPDATE(last_create_at,last_ticket_id,updated_at) ON {schema}.support_user_report_state TO {role}')
        await conn.execute(f'GRANT UPDATE(banned,revision,actor_id,reason,changed_at) ON {schema}.support_report_bans TO {role}')
        await conn.execute(f'REVOKE UPDATE,DELETE,TRUNCATE ON {schema}.support_tickets FROM {role}')

        r118_immutable=('referral_policy_versions','referral_policy_previews','referral_admin_operations',
            'referral_topup_rewards','referral_topup_reversals','referral_topup_debt_repayments')
        r118_all=(*r118_immutable,'referral_policy_heads','referral_v2_owner_authorizations')
        await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in r118_all)+f' FROM {role}')
        await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in (*r118_immutable,'referral_v2_owner_authorizations'))+f' TO {role}')
        await conn.execute(f'GRANT UPDATE(revoked_at,revoked_by_user_id,consumed_version_id) ON {schema}.referral_v2_owner_authorizations TO {role}')
        await conn.execute(f'GRANT SELECT ON {schema}.referral_policy_heads,{schema}.referral_debt_balances TO {role}')
        await conn.execute(f'GRANT UPDATE(revision,active_version_id,trigger_mode,rate_bps,min_eligible_units,cutoff_activated_at,cutoff_approved_by,updated_at) ON {schema}.referral_policy_heads TO {role}')

        if await conn.fetchval('SELECT to_regclass($1) IS NOT NULL', f'{schema}.domain_events'):
            r123_immutable=('domain_events','notification_delivery_evidence','notification_admin_operations','notification_admin_audit')
            r123_all=(*r123_immutable,'notification_route_heads','notification_route_versions',
                'notification_approved_test_targets','notification_outbox','notification_delivery_attempts')
            await conn.execute('REVOKE ALL ON '+','.join(f'{schema}.{name}' for name in r123_all)+f' FROM {role}')
            await conn.execute('GRANT SELECT,INSERT ON '+','.join(f'{schema}.{name}' for name in (*r123_immutable,'notification_route_versions','notification_approved_test_targets','notification_outbox','notification_delivery_attempts'))+f' TO {role}')
            await conn.execute(f'GRANT SELECT ON {schema}.notification_route_heads TO {role}')
            await conn.execute(f'GRANT UPDATE(revision,reason,updated_by,updated_at) ON {schema}.notification_route_heads TO {role}')
            await conn.execute(f'GRANT UPDATE(state) ON {schema}.notification_route_versions TO {role}')
            await conn.execute(f'GRANT UPDATE(active) ON {schema}.notification_approved_test_targets TO {role}')
            await conn.execute(f'GRANT UPDATE(revision,state,suppressed_reason,attempts,next_at,fence,lease_until,message_ids,last_error,updated_at) ON {schema}.notification_outbox TO {role}')
            await conn.execute(f'GRANT UPDATE(outcome,error_code,retry_after_seconds,message_ids,evidence_ref,actor_id,finished_at) ON {schema}.notification_delivery_attempts TO {role}')

        if await conn.fetchval('SELECT to_regclass($1) IS NOT NULL', f'{schema}.manual_credit_previews'):
            await conn.execute(f'REVOKE ALL ON {schema}.r120_observed_usernames,{schema}.manual_credit_previews,{schema}.manual_credit_receipts FROM {role}')
            await conn.execute(f'GRANT SELECT,INSERT,UPDATE ON {schema}.r120_observed_usernames TO {role}')
            await conn.execute(f'GRANT SELECT,INSERT ON {schema}.manual_credit_previews,{schema}.manual_credit_receipts TO {role}')
            await conn.execute(f'GRANT UPDATE(consumed_operation_id) ON {schema}.manual_credit_previews TO {role}')
