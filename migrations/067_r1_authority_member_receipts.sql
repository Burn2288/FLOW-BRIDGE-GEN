-- R1 correction: preserve the original Member, not a later roster projection.
-- Existing pre-067 receipts are retained; their missing historical result is
-- not fabricated. A replay of such a key fails closed until reconciled.
CREATE TABLE r1_authority_member_receipts (
 operation_id uuid PRIMARY KEY,
 actor_id uuid NOT NULL REFERENCES users(id),
 telegram_id bigint NOT NULL CHECK(telegram_id>0 AND telegram_id<4503599627370496),
 enabled boolean NOT NULL,
 expected_revision bigint NOT NULL CHECK(expected_revision>=0),
 reason text NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 200),
 member jsonb NOT NULL CHECK(jsonb_typeof(member)='object'),
 recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER r1_authority_member_receipt_immutable BEFORE UPDATE OR DELETE
 ON r1_authority_member_receipts FOR EACH ROW EXECUTE FUNCTION immutable_row();
REVOKE ALL ON r1_authority_member_receipts FROM PUBLIC;

DO $install$
DECLARE s text:=current_schema(); runtime record; old_function oid; function_owner oid;
BEGIN
 EXECUTE format($fn$
 CREATE FUNCTION %I.r1_mutate_authority_member(p_actor uuid,p_subject bigint,p_enabled boolean,
     p_expected bigint,p_operation uuid,p_reason text)
 RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 DECLARE receipt record; result jsonb; v bigint;
 BEGIN
  IF p_subject IS NULL OR p_subject<=0 OR p_subject>=4503599627370496 OR p_enabled IS NULL
     OR p_expected IS NULL OR p_expected<0 OR p_operation IS NULL OR p_reason IS NULL
     OR length(trim(p_reason)) NOT BETWEEN 1 AND 200 THEN RAISE EXCEPTION 'INVALID_INPUT'; END IF;
  SELECT revision INTO v FROM r1_authority_state WHERE id=1 FOR UPDATE;
  IF v IS NULL THEN RAISE EXCEPTION 'AUTHORITY_UNAVAILABLE'; END IF;
  -- Authentication is current even for an exact historical replay.
  IF NOT EXISTS(SELECT 1 FROM identities i JOIN users u ON u.id=i.user_id
    JOIN r1_admin_members m ON m.telegram_id=i.external_id
    WHERE i.platform='telegram' AND i.user_id=p_actor AND NOT u.blocked AND m.active
    AND (SELECT e.role FROM http_admin_role_events e WHERE e.subject_id=u.id ORDER BY e.revision DESC LIMIT 1)='ADMIN')
   THEN RAISE EXCEPTION 'ADMIN_REQUIRED'; END IF;
  SELECT * INTO receipt FROM r1_authority_member_receipts WHERE operation_id=p_operation;
  IF FOUND THEN
   IF receipt.actor_id IS DISTINCT FROM p_actor OR receipt.telegram_id IS DISTINCT FROM p_subject
     OR receipt.enabled IS DISTINCT FROM p_enabled OR receipt.expected_revision IS DISTINCT FROM p_expected
     OR receipt.reason IS DISTINCT FROM trim(p_reason) THEN RAISE EXCEPTION 'OPERATION_CONFLICT'; END IF;
   RETURN receipt.member;
  END IF;
  IF EXISTS(SELECT 1 FROM r1_mutation_receipts WHERE domain='authority' AND operation_id=p_operation) THEN
   RAISE EXCEPTION 'LEGACY_MEMBER_RECEIPT_UNAVAILABLE';
  END IF;
  -- In particular, revoking an unknown numeric ID must not create a tombstone.
  IF NOT p_enabled AND NOT EXISTS(SELECT 1 FROM r1_admin_members WHERE telegram_id=p_subject) THEN
   RAISE EXCEPTION 'TARGET_NOT_FOUND'; END IF;
  v:=r1_mutate_authority(p_actor,p_subject,p_enabled,p_expected,p_operation,trim(p_reason));
  SELECT jsonb_build_object(
    'telegram_id',m.telegram_id::text,'user_id',i.user_id::text,'active',m.active,
    'revision',v::text,
    'updated_at',COALESCE((SELECT a.recorded_at FROM r1_authority_audit a
       WHERE a.telegram_id=m.telegram_id ORDER BY a.revision DESC LIMIT 1),m.created_at),
    'state',CASE WHEN NOT m.active THEN 'revoked' WHEN i.user_id IS NULL THEN 'pending' ELSE 'active' END,
    'protected_owner',m.telegram_id=state.global_admin)
  INTO result FROM r1_admin_members m CROSS JOIN r1_authority_state state
    LEFT JOIN identities i ON i.platform='telegram' AND i.external_id=m.telegram_id
    WHERE state.id=1 AND m.telegram_id=p_subject;
  IF result IS NULL THEN RAISE EXCEPTION 'AUTHORITY_UNAVAILABLE'; END IF;
  INSERT INTO r1_authority_member_receipts(operation_id,actor_id,telegram_id,enabled,expected_revision,reason,member)
   VALUES(p_operation,p_actor,p_subject,p_enabled,p_expected,trim(p_reason),result);
  RETURN result;
 END $body$;
 $fn$,s,s);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_mutate_authority_member(uuid,bigint,boolean,bigint,uuid,text) FROM PUBLIC',s);
 -- Replace direct EXECUTE grants on the old revision-only mutator for each
 -- actual runtime principal, including locally provisioned dynamic role names.
 old_function:=to_regprocedure(format('%I.r1_mutate_authority(uuid,bigint,boolean,bigint,uuid,text)',s));
 SELECT proowner INTO function_owner FROM pg_proc WHERE oid=old_function;
 FOR runtime IN SELECT DISTINCT r.rolname FROM pg_proc p
   CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a
   JOIN pg_roles r ON r.oid=a.grantee
   WHERE p.oid=old_function AND a.privilege_type='EXECUTE' AND a.grantee<>function_owner
 LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_mutate_authority(uuid,bigint,boolean,bigint,uuid,text) FROM %I',s,runtime.rolname);
  EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_mutate_authority_member(uuid,bigint,boolean,bigint,uuid,text) TO %I',s,runtime.rolname);
 END LOOP;
 -- Do not inherit a provisioner's broad default table grants on private receipts.
 FOR runtime IN SELECT DISTINCT r.rolname FROM pg_class c
   CROSS JOIN LATERAL aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a
   JOIN pg_roles r ON r.oid=a.grantee
   WHERE c.oid=format('%I.r1_authority_member_receipts',s)::regclass AND a.grantee<>c.relowner
 LOOP
  EXECUTE format('REVOKE ALL ON %I.r1_authority_member_receipts FROM %I',s,runtime.rolname);
 END LOOP;
END $install$;

-- The same concrete replay defect also affected the dependent pilot DTO.
CREATE TABLE r1_pilot_member_receipts (
 operation_id uuid PRIMARY KEY,
 actor_id uuid NOT NULL REFERENCES users(id),
 telegram_id bigint NOT NULL CHECK(telegram_id>0 AND telegram_id<4503599627370496),
 enabled boolean NOT NULL,
 expected_revision bigint NOT NULL CHECK(expected_revision>=0),
 reason text NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 200),
 member jsonb NOT NULL CHECK(jsonb_typeof(member)='object'),
 recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER r1_pilot_member_receipt_immutable BEFORE UPDATE OR DELETE
 ON r1_pilot_member_receipts FOR EACH ROW EXECUTE FUNCTION immutable_row();
REVOKE ALL ON r1_pilot_member_receipts FROM PUBLIC;

DO $install$
DECLARE s text:=current_schema(); runtime record; old_function oid; function_owner oid;
BEGIN
 EXECUTE format($fn$
 CREATE FUNCTION %I.r1_mutate_pilot_member(p_actor uuid,p_subject bigint,p_enabled boolean,
     p_expected bigint,p_operation uuid,p_reason text)
 RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=%I,pg_temp AS $body$
 DECLARE receipt record; result jsonb; v bigint;
 BEGIN
  IF p_subject IS NULL OR p_subject<=0 OR p_subject>=4503599627370496 OR p_enabled IS NULL
     OR p_expected IS NULL OR p_expected<0 OR p_operation IS NULL OR p_reason IS NULL
     OR length(trim(p_reason)) NOT BETWEEN 1 AND 200 THEN RAISE EXCEPTION 'INVALID_INPUT'; END IF;
  SELECT revision INTO v FROM r1_authority_state WHERE id=1 FOR UPDATE;
  IF v IS NULL THEN RAISE EXCEPTION 'AUTHORITY_UNAVAILABLE'; END IF;
  -- Authentication is current even for an exact historical replay.
  IF NOT EXISTS(SELECT 1 FROM identities i JOIN users u ON u.id=i.user_id
    JOIN r1_admin_members m ON m.telegram_id=i.external_id
    WHERE i.platform='telegram' AND i.user_id=p_actor AND NOT u.blocked AND m.active
    AND (SELECT e.role FROM http_admin_role_events e WHERE e.subject_id=u.id ORDER BY e.revision DESC LIMIT 1)='ADMIN')
   THEN RAISE EXCEPTION 'ADMIN_REQUIRED'; END IF;
  SELECT * INTO receipt FROM r1_pilot_member_receipts WHERE operation_id=p_operation;
  IF FOUND THEN
   IF receipt.actor_id IS DISTINCT FROM p_actor OR receipt.telegram_id IS DISTINCT FROM p_subject
     OR receipt.enabled IS DISTINCT FROM p_enabled OR receipt.expected_revision IS DISTINCT FROM p_expected
     OR receipt.reason IS DISTINCT FROM trim(p_reason) THEN RAISE EXCEPTION 'OPERATION_CONFLICT'; END IF;
   RETURN receipt.member;
  END IF;
  IF EXISTS(SELECT 1 FROM r1_mutation_receipts WHERE domain='pilot' AND operation_id=p_operation) THEN
   RAISE EXCEPTION 'LEGACY_MEMBER_RECEIPT_UNAVAILABLE';
  END IF;
  -- In particular, revoking an unknown numeric ID must not create a tombstone.
  IF NOT p_enabled AND NOT EXISTS(SELECT 1 FROM r1_pilot_members WHERE telegram_id=p_subject) THEN
   RAISE EXCEPTION 'TARGET_NOT_FOUND'; END IF;
  v:=r1_mutate_pilot(p_actor,p_subject,p_enabled,p_expected,p_operation,trim(p_reason));
  SELECT jsonb_build_object(
    'telegram_id',m.telegram_id::text,'user_id',i.user_id::text,'active',m.active,
    'revision',v::text,
    'updated_at',COALESCE((SELECT a.recorded_at FROM r1_pilot_audit a
       WHERE a.telegram_id=m.telegram_id ORDER BY a.revision DESC LIMIT 1),m.created_at))
  INTO result FROM r1_pilot_members m CROSS JOIN r1_pilot_state state
    LEFT JOIN identities i ON i.platform='telegram' AND i.external_id=m.telegram_id
    WHERE state.id=1 AND m.telegram_id=p_subject;
  IF result IS NULL THEN RAISE EXCEPTION 'AUTHORITY_UNAVAILABLE'; END IF;
  INSERT INTO r1_pilot_member_receipts(operation_id,actor_id,telegram_id,enabled,expected_revision,reason,member)
   VALUES(p_operation,p_actor,p_subject,p_enabled,p_expected,trim(p_reason),result);
  RETURN result;
 END $body$;
 $fn$,s,s);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_mutate_pilot_member(uuid,bigint,boolean,bigint,uuid,text) FROM PUBLIC',s);
 -- Replace direct EXECUTE grants on the old revision-only mutator for each
 -- actual runtime principal, including locally provisioned dynamic role names.
 old_function:=to_regprocedure(format('%I.r1_mutate_pilot(uuid,bigint,boolean,bigint,uuid,text)',s));
 SELECT proowner INTO function_owner FROM pg_proc WHERE oid=old_function;
 FOR runtime IN SELECT DISTINCT r.rolname FROM pg_proc p
   CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a
   JOIN pg_roles r ON r.oid=a.grantee
   WHERE p.oid=old_function AND a.privilege_type='EXECUTE' AND a.grantee<>function_owner
 LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %I.r1_mutate_pilot(uuid,bigint,boolean,bigint,uuid,text) FROM %I',s,runtime.rolname);
  EXECUTE format('GRANT EXECUTE ON FUNCTION %I.r1_mutate_pilot_member(uuid,bigint,boolean,bigint,uuid,text) TO %I',s,runtime.rolname);
 END LOOP;
 -- Do not inherit a provisioner's broad default table grants on private receipts.
 FOR runtime IN SELECT DISTINCT r.rolname FROM pg_class c
   CROSS JOIN LATERAL aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a
   JOIN pg_roles r ON r.oid=a.grantee
   WHERE c.oid=format('%I.r1_pilot_member_receipts',s)::regclass AND a.grantee<>c.relowner
 LOOP
  EXECUTE format('REVOKE ALL ON %I.r1_pilot_member_receipts FROM %I',s,runtime.rolname);
 END LOOP;
END $install$;
