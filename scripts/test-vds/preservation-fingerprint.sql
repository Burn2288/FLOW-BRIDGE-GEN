-- Operator-only aggregate equality diagnostic; no rows or identifiers emitted.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '30s';
SET LOCAL work_mem = '4MB';
DO $body$
DECLARE r record; n bigint; h text;
BEGIN
 FOR r IN SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename LOOP
  IF pg_total_relation_size(format('public.%I',r.tablename)::regclass)>67108864 THEN
   RAISE EXCEPTION 'relation exceeds qualification resource budget';
  END IF;
  EXECUTE format('SELECT count(*),md5(coalesce(string_agg(h, '''' ORDER BY h),'''')) FROM (SELECT md5(to_jsonb(t)::text) h FROM public.%I t) x',r.tablename) INTO n,h;
  RAISE NOTICE 'ROWSET %',jsonb_build_object('table',r.tablename,'rows',n,'md5',h);
 END LOOP;
END $body$;
COMMIT;
