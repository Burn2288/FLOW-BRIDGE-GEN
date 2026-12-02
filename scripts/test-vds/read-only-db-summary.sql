-- Operator only, against the independently verified FLOW-BRIDGE sandbox DB.
-- Run as its migration/backup principal; never publish raw rows or credentials.
-- Output contains only counts, relation-presence flags and aggregate fingerprints.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '30s';
SET LOCAL lock_timeout = '2s';
SET LOCAL work_mem = '4MB';
SELECT jsonb_build_object('kind','database_metadata',
    'server_version_num',current_setting('server_version_num')::integer,
    'database_bytes',pg_database_size(current_database()),
    'in_recovery',pg_is_in_recovery(),
    'read_only',current_setting('transaction_read_only')) AS summary;
DO $summary$
DECLARE s text:=current_schema(); name text; n bigint; fingerprint text;
        domain_name text; snapshot_name text; missing_count bigint; relation_bytes bigint;
BEGIN
 IF s IS NULL THEN RAISE EXCEPTION 'Verified application schema is required'; END IF;
 -- Sorted row hashes include every column, without returning rows/IDs/media.
 -- This is an equality diagnostic, not a cryptographic backup authentication proof.
 FOREACH name IN ARRAY ARRAY[
   'schema_migrations','http_admin_role_events','users','identities','wallets','ledger','payments',
   'quotes','jobs','files','image_works','task_price_quotes','task_chat_works',
   'task_speech_works','video_jobs','anymodel_image_jobs','task_dispatch','task_media_delivery',
   'clodex_music_jobs','clodex_music_ledger','task_financial_receipts',
   'wallet_funding_lots','wallet_funding_allocations','referral_rewards',
   'referral_reversals','referral_debt_repayments','referral_restoration_repayments',
   'r1_mutation_receipts','r1_authority_member_receipts','r1_pilot_member_receipts'
 ] LOOP
  IF to_regclass(format('%I.%I',s,name)) IS NULL THEN
   RAISE NOTICE '%',jsonb_build_object('kind','table_summary','table',name,'present',false);
  ELSE
   relation_bytes:=pg_total_relation_size(format('%I.%I',s,name)::regclass);
   IF relation_bytes>67108864 THEN
    RAISE NOTICE '%',jsonb_build_object('kind','table_summary','table',name,'present',true,
      'relation_bytes',relation_bytes,'rowset_fingerprint','NOT_RUN_RESOURCE_BUDGET');
    CONTINUE;
   END IF;
   EXECUTE format($rows$SELECT count(*),md5(coalesce(string_agg(digest,'' ORDER BY digest),'')) FROM (SELECT md5(to_jsonb(r)::text) AS digest FROM %I.%I r) hashes$rows$,s,name)
     INTO n,fingerprint;
   RAISE NOTICE '%',jsonb_build_object('kind','table_summary','table',name,
       'present',true,'rows',n,'rowset_md5',fingerprint);
  END IF;
 END LOOP;
 IF to_regclass(format('%I.r1_mutation_receipts',s)) IS NOT NULL THEN
  FOREACH domain_name IN ARRAY ARRAY['authority','pilot'] LOOP
   snapshot_name:=CASE domain_name WHEN 'authority' THEN 'r1_authority_member_receipts' ELSE 'r1_pilot_member_receipts' END;
   IF to_regclass(format('%I.%I',s,snapshot_name)) IS NULL THEN
    EXECUTE format('SELECT count(*) FROM %I.r1_mutation_receipts WHERE domain=$1',s)
      INTO missing_count USING domain_name;
   ELSE
    EXECUTE format('SELECT count(*) FROM %I.r1_mutation_receipts old LEFT JOIN %I.%I snapshot USING(operation_id) WHERE old.domain=$1 AND snapshot.operation_id IS NULL',s,s,snapshot_name)
      INTO missing_count USING domain_name;
   END IF;
   RAISE NOTICE '%',jsonb_build_object('kind','legacy_snapshot_unavailable',
       'domain',domain_name,'rows',missing_count);
  END LOOP;
 END IF;
END $summary$;
COMMIT;
