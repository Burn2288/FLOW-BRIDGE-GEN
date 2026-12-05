CREATE TABLE r1_pilot_state (
 id integer PRIMARY KEY CHECK(id=1), revision bigint NOT NULL DEFAULT 0,
 mode text NOT NULL DEFAULT 'private' CHECK(mode IN ('private','public')),
 import_digest text NOT NULL, approval text NOT NULL CHECK(length(trim(approval)) BETWEEN 1 AND 200)
);
CREATE TABLE r1_pilot_members (
 telegram_id bigint PRIMARY KEY CHECK(telegram_id>0 AND telegram_id<4503599627370496),
 active boolean NOT NULL DEFAULT true, revision bigint NOT NULL DEFAULT 0,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE r1_pilot_audit (
 operation_id uuid PRIMARY KEY, revision bigint UNIQUE NOT NULL,
 actor_id uuid NOT NULL REFERENCES users(id), telegram_id bigint NOT NULL,
 enabled boolean NOT NULL, reason text NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER r1_pilot_audit_immutable BEFORE UPDATE OR DELETE ON r1_pilot_audit FOR EACH ROW EXECUTE FUNCTION immutable_row();
CREATE TABLE r1_mutation_receipts (
 domain text NOT NULL, operation_id uuid NOT NULL, revision bigint NOT NULL,
 actor_id uuid NOT NULL REFERENCES users(id), telegram_id bigint NOT NULL, enabled boolean NOT NULL,
 reason text NOT NULL, PRIMARY KEY(domain,operation_id)
);
CREATE TRIGGER r1_receipts_immutable BEFORE UPDATE OR DELETE ON r1_mutation_receipts FOR EACH ROW EXECUTE FUNCTION immutable_row();
REVOKE ALL ON r1_mutation_receipts FROM PUBLIC;
DO $$ BEGIN IF to_regrole('elevenbot_app') IS NOT NULL THEN REVOKE ALL ON r1_mutation_receipts FROM elevenbot_app; END IF; END $$;
-- Fixed schema-qualified function names are installed by migration in current_schema.
-- search_path is pinned to the installation schema, never caller-controlled.
DO $install$
DECLARE s text:=current_schema(); domain text;
BEGIN
 FOREACH domain IN ARRAY ARRAY['authority','pilot'] LOOP
 EXECUTE format($fn$
 CREATE FUNCTION %I.r1_mutate_%s(p_actor uuid,p_subject bigint,p_enabled boolean,p_expected bigint,p_operation uuid,p_reason text)
 RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 DECLARE v bigint; previous record;
 BEGIN
  IF p_subject<=0 OR p_subject>=4503599627370496 OR p_subject IS NULL OR p_enabled IS NULL
     OR length(trim(p_reason)) NOT BETWEEN 1 AND 200 OR p_reason IS NULL THEN RAISE EXCEPTION 'INVALID_INPUT'; END IF;
  SELECT revision INTO v FROM r1_authority_state WHERE id=1 FOR UPDATE;
  IF v IS NULL THEN RAISE EXCEPTION 'AUTHORITY_UNAVAILABLE'; END IF;
  IF NOT EXISTS(SELECT 1 FROM identities i JOIN users u ON u.id=i.user_id
    JOIN r1_admin_members m ON m.telegram_id=i.external_id
    WHERE i.platform='telegram' AND i.user_id=p_actor AND NOT u.blocked AND m.active
    AND (SELECT e.role FROM http_admin_role_events e WHERE e.subject_id=u.id ORDER BY e.revision DESC LIMIT 1)='ADMIN')
   THEN RAISE EXCEPTION 'ADMIN_REQUIRED'; END IF;
  %s
  SELECT * INTO previous FROM r1_mutation_receipts WHERE domain=%L AND operation_id=p_operation;
  IF FOUND THEN
   IF previous.actor_id<>p_actor OR previous.telegram_id<>p_subject OR previous.enabled<>p_enabled OR previous.reason<>p_reason
    THEN RAISE EXCEPTION 'OPERATION_CONFLICT'; END IF;
   RETURN previous.revision;
  END IF;
  IF v<>p_expected THEN RAISE EXCEPTION 'REVISION_CONFLICT'; END IF;
  IF NOT p_enabled AND p_subject=(SELECT global_admin FROM r1_authority_state WHERE id=1) AND %L='authority'
   THEN RAISE EXCEPTION 'PROTECTED_OWNER'; END IF;
  IF COALESCE((SELECT active FROM %I WHERE telegram_id=p_subject),false)=p_enabled THEN
   INSERT INTO r1_mutation_receipts VALUES(%L,p_operation,v,p_actor,p_subject,p_enabled,p_reason);
   RETURN v;
  END IF;
  v:=v+1;
  INSERT INTO %I(telegram_id,active,revision) VALUES(p_subject,p_enabled,v)
   ON CONFLICT(telegram_id) DO UPDATE SET active=excluded.active,revision=excluded.revision;
  %s
  INSERT INTO r1_mutation_receipts VALUES(%L,p_operation,v,p_actor,p_subject,p_enabled,p_reason);
  UPDATE %I SET revision=v WHERE id=1;
  INSERT INTO %I(operation_id,revision,actor_id,telegram_id,enabled,reason)
   VALUES(p_operation,v,p_actor,p_subject,p_enabled,p_reason);
  RETURN v;
 END $body$;
 $fn$,s,domain,s,
 CASE WHEN domain='pilot' THEN 'SELECT revision INTO v FROM r1_pilot_state WHERE id=1 FOR UPDATE; IF v IS NULL THEN RAISE EXCEPTION ''ADMISSION_UNAVAILABLE''; END IF;' ELSE '' END,
 domain,domain,
 CASE WHEN domain='authority' THEN 'r1_admin_members' ELSE 'r1_pilot_members' END,domain,
 CASE WHEN domain='authority' THEN 'r1_admin_members' ELSE 'r1_pilot_members' END,
 CASE WHEN domain='authority' THEN 'UPDATE r1_admin_members SET actor_id=p_actor,reason=p_reason WHERE telegram_id=p_subject; INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason) SELECT i.user_id,p_actor,CASE WHEN p_enabled THEN ''ADMIN'' ELSE NULL END,p_reason FROM identities i WHERE i.platform=''telegram'' AND i.external_id=p_subject;' ELSE '' END,domain,
 CASE WHEN domain='authority' THEN 'r1_authority_state' ELSE 'r1_pilot_state' END,
 CASE WHEN domain='authority' THEN 'r1_authority_audit' ELSE 'r1_pilot_audit' END);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_mutate_%s(uuid,bigint,boolean,bigint,uuid,text) FROM PUBLIC',s,domain);
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
 EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_mutate_%s(uuid,bigint,boolean,bigint,uuid,text) TO elevenbot_app',s,domain);
 END IF;
 END LOOP;
END $install$;
REVOKE ALL ON r1_pilot_state,r1_pilot_members,r1_pilot_audit FROM PUBLIC;
DO $$ BEGIN
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  REVOKE ALL ON r1_pilot_state,r1_pilot_members,r1_pilot_audit FROM elevenbot_app;
  GRANT SELECT ON r1_pilot_state,r1_pilot_members,r1_pilot_audit TO elevenbot_app;
 END IF;
END $$;
-- Protected actions and policy mutations share these row locks. No direct state
-- UPDATE grant is needed by the restricted runtime principal.
DO $install$
DECLARE s text:=current_schema();
BEGIN
 EXECUTE format($fn$CREATE FUNCTION %I.r1_lock_authority() RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 BEGIN
  PERFORM 1 FROM r1_authority_state WHERE id=1 FOR SHARE;
 END $body$ $fn$,s,s);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_lock_authority() FROM PUBLIC',s);
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_lock_authority() TO elevenbot_app',s);
 END IF;
END $install$;

DO $install$
DECLARE s text:=current_schema();
BEGIN
 EXECUTE format($fn$CREATE FUNCTION %I.r1_materialize_admin(p_external bigint,p_user uuid) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 DECLARE a record;
 BEGIN
  PERFORM 1 FROM r1_authority_state WHERE id=1 FOR UPDATE;
  SELECT * INTO a FROM r1_admin_members WHERE telegram_id=p_external AND active;
  IF NOT FOUND THEN RETURN; END IF;
  IF NOT EXISTS(SELECT 1 FROM identities WHERE platform='telegram' AND external_id=p_external AND user_id=p_user)
   THEN RAISE EXCEPTION 'IDENTITY_MISMATCH'; END IF;
  IF (SELECT role FROM http_admin_role_events WHERE subject_id=p_user ORDER BY revision DESC LIMIT 1) IS DISTINCT FROM 'ADMIN' THEN
   INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason) VALUES(p_user,a.actor_id,'ADMIN',a.reason);
  END IF;
 END $body$ $fn$,s,s);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_materialize_admin(bigint,uuid) FROM PUBLIC',s);
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_materialize_admin(bigint,uuid) TO elevenbot_app',s);
 END IF;
END $install$;
DO $install$
DECLARE s text:=current_schema();
BEGIN
 EXECUTE format($fn$CREATE FUNCTION %I.r1_lock_admission() RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 BEGIN
  PERFORM 1 FROM r1_authority_state WHERE id=1 FOR SHARE;
  PERFORM 1 FROM r1_pilot_state WHERE id=1 FOR SHARE;
 END $body$ $fn$,s,s);
 EXECUTE format($fn$CREATE FUNCTION %I.r1_lock_identity() RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 BEGIN
  PERFORM 1 FROM r1_authority_state WHERE id=1 FOR UPDATE;
 END $body$ $fn$,s,s);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_lock_admission(),%I.r1_lock_identity() FROM PUBLIC',s,s);
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_lock_admission(),%I.r1_lock_identity() TO elevenbot_app',s,s);
 END IF;
END $install$;
CREATE TABLE r1_pilot_policy_audit (
 operation_id uuid PRIMARY KEY, revision bigint UNIQUE NOT NULL,
 actor_id uuid NOT NULL REFERENCES users(id), before_mode text NOT NULL,
 after_mode text NOT NULL, reason text NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER r1_pilot_policy_audit_immutable BEFORE UPDATE OR DELETE ON r1_pilot_policy_audit FOR EACH ROW EXECUTE FUNCTION immutable_row();
REVOKE ALL ON r1_pilot_policy_audit FROM PUBLIC;
DO $install$
DECLARE s text:=current_schema();
BEGIN
 EXECUTE format($fn$CREATE FUNCTION %I.r1_set_admission_policy(p_actor uuid,p_mode text,p_expected bigint,p_operation uuid,p_reason text)
 RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 DECLARE v bigint; old_mode text; previous record;
 BEGIN
  IF p_mode IS NULL OR p_mode NOT IN ('private','public') OR p_reason IS NULL OR length(trim(p_reason)) NOT BETWEEN 1 AND 200 THEN
   RAISE EXCEPTION 'INVALID_INPUT'; END IF;
  PERFORM 1 FROM r1_authority_state WHERE id=1 FOR UPDATE;
  IF NOT EXISTS(SELECT 1 FROM identities i JOIN users u ON u.id=i.user_id
    JOIN r1_admin_members m ON m.telegram_id=i.external_id
    WHERE i.platform='telegram' AND i.user_id=p_actor AND NOT u.blocked AND m.active
    AND (SELECT e.role FROM http_admin_role_events e WHERE e.subject_id=u.id ORDER BY e.revision DESC LIMIT 1)='ADMIN')
   THEN RAISE EXCEPTION 'ADMIN_REQUIRED'; END IF;
  SELECT revision,mode INTO v,old_mode FROM r1_pilot_state WHERE id=1 FOR UPDATE;
  IF v IS NULL THEN RAISE EXCEPTION 'ADMISSION_UNAVAILABLE'; END IF;
  SELECT * INTO previous FROM r1_mutation_receipts WHERE domain='policy' AND operation_id=p_operation;
  IF FOUND THEN
   IF previous.actor_id<>p_actor OR previous.reason<>p_reason OR previous.enabled<>(p_mode='public') THEN RAISE EXCEPTION 'OPERATION_CONFLICT'; END IF;
   RETURN previous.revision;
  END IF;
  IF v<>p_expected THEN RAISE EXCEPTION 'REVISION_CONFLICT'; END IF;
  IF old_mode<>p_mode THEN
   v:=v+1;
   UPDATE r1_pilot_state SET revision=v,mode=p_mode WHERE id=1;
   INSERT INTO r1_pilot_policy_audit(operation_id,revision,actor_id,before_mode,after_mode,reason)
    VALUES(p_operation,v,p_actor,old_mode,p_mode,p_reason);
  END IF;
  INSERT INTO r1_mutation_receipts VALUES('policy',p_operation,v,p_actor,0,p_mode='public',p_reason);
  RETURN v;
 END $body$ $fn$,s,s);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_set_admission_policy(uuid,text,bigint,uuid,text) FROM PUBLIC',s);
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  REVOKE ALL ON r1_pilot_policy_audit FROM elevenbot_app;
  GRANT SELECT ON r1_pilot_policy_audit TO elevenbot_app;
  EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_set_admission_policy(uuid,text,bigint,uuid,text) TO elevenbot_app',s);
 END IF;
END $install$;
DO $install$
DECLARE s text:=current_schema();
BEGIN
 EXECUTE format($fn$CREATE FUNCTION %I.r1_lock_authority_write() RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 BEGIN PERFORM 1 FROM r1_authority_state WHERE id=1 FOR UPDATE; END $body$ $fn$,s,s);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_lock_authority_write() FROM PUBLIC',s);
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_lock_authority_write() TO elevenbot_app',s);
 END IF;
END $install$;
DO $install$
DECLARE s text:=current_schema();
BEGIN
 EXECUTE format($fn$CREATE FUNCTION %I.r1_receipt_exists(p_domain text,p_operation uuid,p_actor uuid) RETURNS boolean
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 BEGIN
  IF p_domain NOT IN ('authority','pilot','policy') THEN RAISE EXCEPTION 'INVALID_INPUT'; END IF;
  IF NOT EXISTS(SELECT 1 FROM identities i JOIN users u ON u.id=i.user_id
    JOIN r1_admin_members m ON m.telegram_id=i.external_id
    WHERE i.platform='telegram' AND i.user_id=p_actor AND NOT u.blocked AND m.active
    AND (SELECT e.role FROM http_admin_role_events e WHERE e.subject_id=u.id ORDER BY e.revision DESC LIMIT 1)='ADMIN')
   THEN RAISE EXCEPTION 'ADMIN_REQUIRED'; END IF;
  RETURN EXISTS(SELECT 1 FROM r1_mutation_receipts WHERE domain=p_domain AND operation_id=p_operation AND actor_id=p_actor);
 END $body$ $fn$,s,s);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_receipt_exists(text,uuid,uuid) FROM PUBLIC',s);
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_receipt_exists(text,uuid,uuid) TO elevenbot_app',s);
 END IF;
END $install$;
-- This marker replaces only the old protected-owner financial account block.
-- It must remain sticky even when a later trusted provider status changes.
CREATE UNIQUE INDEX r1_protected_admin_economic_hold ON audit_events(target)
 WHERE action='financial_review_protected_admin_retained';
CREATE FUNCTION r1_immutable_economic_hold() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.action='financial_review_protected_admin_retained' THEN
  RAISE EXCEPTION 'IMMUTABLE_ECONOMIC_HOLD';
 END IF;
 RETURN COALESCE(NEW,OLD);
END $$;
CREATE TRIGGER r1_economic_hold_immutable BEFORE UPDATE OR DELETE ON audit_events
 FOR EACH ROW EXECUTE FUNCTION r1_immutable_economic_hold();
DO $$ BEGIN
 IF to_regrole('elevenbot_app') IS NOT NULL THEN REVOKE TRUNCATE ON audit_events FROM elevenbot_app; END IF;
END $$;

DO $pin$ BEGIN
 EXECUTE format('ALTER FUNCTION %I.r1_immutable_economic_hold() SET search_path=%I,pg_temp',current_schema(),current_schema());
END $pin$;
