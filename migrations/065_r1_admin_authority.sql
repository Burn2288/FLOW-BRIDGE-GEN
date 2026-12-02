ALTER TABLE http_admin_role_events DROP CONSTRAINT http_admin_role_events_role_check;
ALTER TABLE http_admin_role_events ADD CONSTRAINT http_admin_role_events_role_check CHECK(role IN ('ADMIN','OWNER_ADMIN','READ_ONLY_ADMIN','SUPPORT_OPERATOR','SETTINGS_OPERATOR'));
-- Additive cutover: legacy role events and environment rosters confer no rights.
CREATE TABLE r1_authority_state (
 id integer PRIMARY KEY CHECK(id=1), revision bigint NOT NULL DEFAULT 0,
 global_admin bigint NOT NULL CHECK(global_admin>0 AND global_admin<4503599627370496),
 approval text NOT NULL CHECK(length(trim(approval)) BETWEEN 1 AND 200),
 roster_digest text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE r1_admin_members (
 telegram_id bigint PRIMARY KEY CHECK(telegram_id>0 AND telegram_id<4503599627370496),
 active boolean NOT NULL DEFAULT true, revision bigint NOT NULL DEFAULT 0,
 actor_id uuid REFERENCES users(id), reason text NOT NULL DEFAULT 'approved bootstrap',
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE r1_authority_audit (
 operation_id uuid PRIMARY KEY, revision bigint UNIQUE NOT NULL,
 actor_id uuid REFERENCES users(id), telegram_id bigint NOT NULL,
 enabled boolean NOT NULL, reason text NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE FUNCTION r1_protect_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_TABLE_NAME='r1_authority_state' THEN
  IF TG_OP='DELETE' OR NEW.global_admin<>OLD.global_admin OR NEW.roster_digest<>OLD.roster_digest THEN
   RAISE EXCEPTION 'PROTECTED_OWNER';
  END IF;
 ELSE
  IF OLD.telegram_id=(SELECT global_admin FROM r1_authority_state WHERE id=1) AND (TG_OP='DELETE' OR NEW.telegram_id<>OLD.telegram_id OR NOT NEW.active) THEN
   RAISE EXCEPTION 'PROTECTED_OWNER';
  END IF;
 END IF;
 RETURN COALESCE(NEW,OLD);
END $$;
CREATE TRIGGER r1_owner_state BEFORE UPDATE OR DELETE ON r1_authority_state FOR EACH ROW EXECUTE FUNCTION r1_protect_owner();
CREATE TRIGGER r1_owner_member BEFORE UPDATE OR DELETE ON r1_admin_members FOR EACH ROW EXECUTE FUNCTION r1_protect_owner();
CREATE TRIGGER r1_authority_audit_immutable BEFORE UPDATE OR DELETE ON r1_authority_audit FOR EACH ROW EXECUTE FUNCTION immutable_row();
REVOKE ALL ON r1_authority_state,r1_admin_members,r1_authority_audit FROM PUBLIC;
DO $$ BEGIN
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  REVOKE ALL ON r1_authority_state,r1_admin_members,r1_authority_audit FROM elevenbot_app;
  GRANT SELECT ON r1_authority_state,r1_admin_members,r1_authority_audit TO elevenbot_app;
 END IF;
END $$;

-- Identity rebinding and account blocking cannot remove the protected owner.
CREATE FUNCTION r1_protect_owner_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_TABLE_NAME='users' THEN
  IF EXISTS(SELECT 1 FROM identities i JOIN r1_authority_state s ON i.platform='telegram' AND i.external_id=s.global_admin WHERE i.user_id=OLD.id)
     AND (TG_OP='DELETE' OR NEW.blocked OR NEW.id<>OLD.id) THEN RAISE EXCEPTION 'PROTECTED_OWNER'; END IF;
 ELSE
  IF OLD.platform='telegram' AND OLD.external_id=(SELECT global_admin FROM r1_authority_state WHERE id=1)
     AND (TG_OP='DELETE' OR NEW.user_id<>OLD.user_id OR NEW.platform<>OLD.platform OR NEW.external_id<>OLD.external_id)
     THEN RAISE EXCEPTION 'PROTECTED_OWNER'; END IF;
 END IF;
 RETURN COALESCE(NEW,OLD);
END $$;
CREATE TRIGGER r1_owner_user BEFORE UPDATE OR DELETE ON users FOR EACH ROW EXECUTE FUNCTION r1_protect_owner_identity();
CREATE TRIGGER r1_owner_identity BEFORE UPDATE OR DELETE ON identities FOR EACH ROW EXECUTE FUNCTION r1_protect_owner_identity();
CREATE FUNCTION r1_protect_owner_role() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.subject_id IN (SELECT i.user_id FROM identities i JOIN r1_authority_state s
   ON i.platform='telegram' AND i.external_id=s.global_admin)
   AND NEW.role IS DISTINCT FROM 'ADMIN' THEN RAISE EXCEPTION 'PROTECTED_OWNER'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER r1_owner_role BEFORE INSERT ON http_admin_role_events FOR EACH ROW EXECUTE FUNCTION r1_protect_owner_role();
-- Triggers also run for ordinary runtime table DML. Do not let a caller's
-- temporary tables/search_path replace identities or protected-owner state.
DO $pin$
DECLARE s text:=current_schema(); f text;
BEGIN
 FOREACH f IN ARRAY ARRAY['r1_protect_owner','r1_protect_owner_identity','r1_protect_owner_role'] LOOP
  EXECUTE format('ALTER FUNCTION %I.%I() SET search_path=%I,pg_temp',s,f,s);
 END LOOP;
END $pin$;
