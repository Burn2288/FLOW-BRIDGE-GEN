-- Additive R1-18 Referral Top-Up V2 + Mixed Settlement schema.
-- Strictly additive: seeds rev-0 CAPTURE_V1 baseline and NEVER activates TOPUP_V2.
-- Preserves all existing V1 referral_rewards, referral_reversals, referral_debt_repayments,
-- referral_restoration_repayments, wallet_funding_lots, and ledger immutability invariants.

-- 1. Durable referral policy versions (immutable) & singleton policy head (rev-0 CAPTURE_V1).
CREATE TABLE referral_policy_versions (
    id uuid PRIMARY KEY,
    revision bigint NOT NULL UNIQUE CHECK (revision >= 0),
    trigger_mode text NOT NULL CHECK (trigger_mode IN ('CAPTURE_V1', 'TOPUP_V2')),
    rate_bps integer NOT NULL CHECK (rate_bps BETWEEN 0 AND 10000),
    min_eligible_units bigint NOT NULL DEFAULT 1 CHECK (min_eligible_units >= 1),
    approval_reference text,
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 200),
    actor_user_id uuid REFERENCES users(id),
    is_initial_v2_cutover boolean NOT NULL DEFAULT false,
    cutover_scope text CHECK (cutover_scope IS NULL OR cutover_scope IN ('isolated_synthetic_test', 'owner_production_cutover')),
    is_rollback boolean NOT NULL DEFAULT false,
    rollback_of_version_id uuid REFERENCES referral_policy_versions(id),
    effective_from timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((is_initial_v2_cutover = false AND cutover_scope IS NULL) OR (is_initial_v2_cutover = true AND cutover_scope IS NOT NULL))
);

CREATE INDEX referral_policy_versions_rev_idx
    ON referral_policy_versions(revision DESC, created_at DESC);

CREATE TABLE referral_policy_heads (
    id text PRIMARY KEY CHECK (id = 'default'),
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    active_version_id uuid NOT NULL REFERENCES referral_policy_versions(id),
    trigger_mode text NOT NULL DEFAULT 'CAPTURE_V1' CHECK (trigger_mode IN ('CAPTURE_V1', 'TOPUP_V2')),
    rate_bps integer NOT NULL DEFAULT 500 CHECK (rate_bps BETWEEN 0 AND 10000),
    min_eligible_units bigint NOT NULL DEFAULT 1 CHECK (min_eligible_units >= 1),
    cutoff_activated_at timestamptz,
    cutoff_approved_by uuid REFERENCES users(id),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Seed ONLY rev-0 CAPTURE_V1 (TOPUP_V2 is NOT activated).
INSERT INTO referral_policy_versions(
    id, revision, trigger_mode, rate_bps, min_eligible_units,
    approval_reference, reason, actor_user_id, is_initial_v2_cutover, is_rollback
) VALUES (
    md5('r118-referral-policy-seed:default:0')::uuid,
    0,
    'CAPTURE_V1',
    500,
    1,
    'C-011-v1-functional-test',
    'Initial seeded CAPTURE_V1 baseline policy (TOPUP_V2 not activated)',
    NULL,
    false,
    false
);

INSERT INTO referral_policy_heads(
    id, revision, active_version_id, trigger_mode, rate_bps, min_eligible_units,
    cutoff_activated_at, cutoff_approved_by
) VALUES (
    'default',
    0,
    md5('r118-referral-policy-seed:default:0')::uuid,
    'CAPTURE_V1',
    500,
    1,
    NULL,
    NULL
);

CREATE FUNCTION r118_is_active_protected_owner(actor_uid uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT EXISTS(
        SELECT 1
        FROM r1_authority_state s
        JOIN r1_admin_members m
          ON m.telegram_id = s.global_admin AND m.active
        JOIN identities i
          ON i.platform = 'telegram' AND i.external_id = s.global_admin
        JOIN users u
          ON u.id = i.user_id AND NOT u.blocked
        WHERE s.id = 1
          AND u.id = actor_uid
          AND (
              SELECT e.role
              FROM http_admin_role_events e
              WHERE e.subject_id = u.id
              ORDER BY e.revision DESC
              LIMIT 1
          ) = 'ADMIN'
    )
$$;

-- Durable owner authorization records for initial TOPUP_V2 cutover (T0).
-- Starts EMPTY: migration 084 NEVER seeds an authorization or activates TOPUP_V2.
CREATE TABLE referral_v2_owner_authorizations (
    id uuid PRIMARY KEY,
    approval_reference text NOT NULL UNIQUE CHECK (char_length(btrim(approval_reference)) BETWEEN 1 AND 200),
    authorized_by_user_id uuid NOT NULL REFERENCES users(id),
    target_trigger_mode text NOT NULL DEFAULT 'TOPUP_V2' CHECK (target_trigger_mode = 'TOPUP_V2'),
    approved_rate_bps integer CHECK (approved_rate_bps IS NULL OR approved_rate_bps BETWEEN 0 AND 10000),
    approved_min_eligible_units bigint CHECK (approved_min_eligible_units IS NULL OR approved_min_eligible_units >= 1),
    scope text NOT NULL CHECK (scope IN ('isolated_synthetic_test', 'owner_production_cutover')),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 200),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    revoked_by_user_id uuid REFERENCES users(id),
    consumed_version_id uuid UNIQUE REFERENCES referral_policy_versions(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((revoked_at IS NULL) = (revoked_by_user_id IS NULL)),
    CHECK (NOT (revoked_at IS NOT NULL AND consumed_version_id IS NOT NULL))
);

CREATE INDEX referral_v2_owner_auth_active_idx
    ON referral_v2_owner_authorizations(approval_reference)
    WHERE revoked_at IS NULL AND consumed_version_id IS NULL;

CREATE FUNCTION r118_is_isolated_synthetic_db() RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT current_database() IN ('elevenbot_test', 'flowbridge_dev')
$$;

CREATE FUNCTION r118_referral_v2_owner_auth_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'referral_v2_owner_authorizations cannot be deleted'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NOT r118_is_active_protected_owner(NEW.authorized_by_user_id) THEN
            RAISE EXCEPTION 'TOPUP_V2 owner authorization requires active protected_owner'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.scope = 'isolated_synthetic_test' AND NOT r118_is_isolated_synthetic_db() THEN
            RAISE EXCEPTION 'isolated_synthetic_test authorization is forbidden outside isolated synthetic database'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.expires_at <= now() THEN
            RAISE EXCEPTION 'TOPUP_V2 owner authorization expires_at must be in the future'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.revoked_at IS NOT NULL OR NEW.revoked_by_user_id IS NOT NULL OR NEW.consumed_version_id IS NOT NULL THEN
            RAISE EXCEPTION 'new TOPUP_V2 owner authorization cannot be pre-revoked or pre-consumed'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    -- UPDATE: content and identity columns are strictly immutable.
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.approval_reference IS DISTINCT FROM OLD.approval_reference
       OR NEW.authorized_by_user_id IS DISTINCT FROM OLD.authorized_by_user_id
       OR NEW.target_trigger_mode IS DISTINCT FROM OLD.target_trigger_mode
       OR NEW.approved_rate_bps IS DISTINCT FROM OLD.approved_rate_bps
       OR NEW.approved_min_eligible_units IS DISTINCT FROM OLD.approved_min_eligible_units
       OR NEW.scope IS DISTINCT FROM OLD.scope
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.expires_at IS DISTINCT FROM OLD.expires_at
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'referral_v2_owner_authorizations content columns are immutable'
            USING ERRCODE = 'check_violation';
    END IF;
    -- Allowed transition 1: one-time revocation by active protected_owner before consumption.
    IF NEW.revoked_at IS DISTINCT FROM OLD.revoked_at
       OR NEW.revoked_by_user_id IS DISTINCT FROM OLD.revoked_by_user_id THEN
        IF OLD.revoked_at IS NOT NULL
           OR OLD.consumed_version_id IS NOT NULL
           OR NEW.consumed_version_id IS NOT NULL
           OR NEW.revoked_at IS NULL
           OR NEW.revoked_by_user_id IS NULL
           OR NOT r118_is_active_protected_owner(NEW.revoked_by_user_id) THEN
            RAISE EXCEPTION 'invalid revocation on referral_v2_owner_authorizations'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    -- Allowed transition 2: one-time consumption by an initial TOPUP_V2 policy version.
    IF NEW.consumed_version_id IS DISTINCT FROM OLD.consumed_version_id THEN
        IF OLD.consumed_version_id IS NOT NULL
           OR OLD.revoked_at IS NOT NULL
           OR NEW.revoked_at IS NOT NULL
           OR OLD.expires_at <= now()
           OR NEW.consumed_version_id IS NULL THEN
            RAISE EXCEPTION 'invalid consumption on referral_v2_owner_authorizations'
                USING ERRCODE = 'check_violation';
        END IF;
        IF OLD.scope = 'isolated_synthetic_test' AND NOT r118_is_isolated_synthetic_db() THEN
            RAISE EXCEPTION 'isolated_synthetic_test authorization cannot be consumed outside isolated synthetic database'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM referral_policy_versions v
            WHERE v.id = NEW.consumed_version_id
              AND v.is_initial_v2_cutover = true
              AND v.trigger_mode = 'TOPUP_V2'
              AND v.approval_reference = OLD.approval_reference
              AND v.cutover_scope = OLD.scope
        ) THEN
            RAISE EXCEPTION 'consumed_version_id must reference matching initial TOPUP_V2 cutover version and scope'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'no-op or unsupported update on referral_v2_owner_authorizations'
        USING ERRCODE = 'check_violation';
END
$$;

CREATE TRIGGER referral_v2_owner_authorizations_r118_guard
    BEFORE INSERT OR UPDATE OR DELETE ON referral_v2_owner_authorizations
    FOR EACH ROW EXECUTE FUNCTION r118_referral_v2_owner_auth_guard();

CREATE FUNCTION r118_referral_policy_version_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.is_initial_v2_cutover THEN
        IF NEW.trigger_mode <> 'TOPUP_V2' THEN
            RAISE EXCEPTION 'initial V2 cutover requires TOPUP_V2 trigger_mode'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.cutover_scope IS NULL THEN
            RAISE EXCEPTION 'initial V2 cutover requires explicit cutover_scope'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.cutover_scope = 'isolated_synthetic_test' AND NOT r118_is_isolated_synthetic_db() THEN
            RAISE EXCEPTION 'isolated_synthetic_test cutover is forbidden outside isolated synthetic database'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.actor_user_id IS NULL OR NOT r118_is_active_protected_owner(NEW.actor_user_id) THEN
            RAISE EXCEPTION 'initial TOPUP_V2 cutover requires active protected_owner actor'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.approval_reference IS NULL OR NOT EXISTS (
            SELECT 1
            FROM referral_v2_owner_authorizations a
            WHERE a.approval_reference = NEW.approval_reference
              AND a.target_trigger_mode = 'TOPUP_V2'
              AND a.scope = NEW.cutover_scope
              AND (a.scope = 'owner_production_cutover' OR r118_is_isolated_synthetic_db())
              AND a.revoked_at IS NULL
              AND a.consumed_version_id IS NULL
              AND a.expires_at > now()
              AND r118_is_active_protected_owner(a.authorized_by_user_id)
              AND (a.approved_rate_bps IS NULL OR a.approved_rate_bps = NEW.rate_bps)
              AND (a.approved_min_eligible_units IS NULL OR a.approved_min_eligible_units = NEW.min_eligible_units)
        ) THEN
            RAISE EXCEPTION 'initial TOPUP_V2 cutover requires active unconsumed owner authorization matching scope'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.trigger_mode = 'TOPUP_V2' THEN
        IF NOT EXISTS (
            SELECT 1 FROM referral_policy_heads h
            WHERE h.id = 'default' AND h.cutoff_activated_at IS NOT NULL
        ) THEN
            RAISE EXCEPTION 'TOPUP_V2 cannot be activated without initial owner-authorized cutover'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER referral_policy_versions_owner_auth_guard
    BEFORE INSERT ON referral_policy_versions
    FOR EACH ROW EXECUTE FUNCTION r118_referral_policy_version_guard();

CREATE FUNCTION r118_referral_policy_heads_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    ver referral_policy_versions%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'referral_policy_heads cannot be deleted';
    END IF;
    SELECT * INTO ver FROM referral_policy_versions WHERE id = NEW.active_version_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'referral policy version missing' USING ERRCODE = 'foreign_key_violation';
    END IF;
    IF NEW.revision <> ver.revision
       OR NEW.trigger_mode <> ver.trigger_mode
       OR NEW.rate_bps <> ver.rate_bps
       OR NEW.min_eligible_units <> ver.min_eligible_units THEN
        RAISE EXCEPTION 'referral_policy_heads must match active_version_id' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.revision < OLD.revision THEN
        RAISE EXCEPTION 'referral policy revision cannot decrease' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.cutoff_activated_at IS NOT NULL
       AND NEW.cutoff_activated_at IS DISTINCT FROM OLD.cutoff_activated_at THEN
        RAISE EXCEPTION 'initial V2 cutoff timestamp is immutable once activated' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER referral_policy_heads_r118_guard
    BEFORE INSERT OR UPDATE OR DELETE ON referral_policy_heads
    FOR EACH ROW EXECUTE FUNCTION r118_referral_policy_heads_guard();

-- Ephemeral synthetic preview snapshots & admin idempotency receipts (immutable).
CREATE TABLE referral_policy_previews (
    id uuid PRIMARY KEY,
    actor_user_id uuid NOT NULL REFERENCES users(id),
    head_revision bigint NOT NULL CHECK (head_revision >= 0),
    fingerprint text NOT NULL,
    is_synthetic boolean NOT NULL DEFAULT true CHECK (is_synthetic = true),
    proposed_trigger_mode text NOT NULL CHECK (proposed_trigger_mode IN ('CAPTURE_V1', 'TOPUP_V2')),
    proposed_rate_bps integer NOT NULL CHECK (proposed_rate_bps BETWEEN 0 AND 10000),
    proposed_min_eligible_units bigint NOT NULL DEFAULT 1 CHECK (proposed_min_eligible_units >= 1),
    requires_initial_cutover_approval boolean NOT NULL DEFAULT false,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '10 minutes'
);

CREATE TABLE referral_admin_operations (
    actor_id uuid NOT NULL REFERENCES users(id),
    operation_id uuid NOT NULL,
    request_hash text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (actor_id, operation_id)
);

-- 2. Additive referral policy lineage columns on wallet_funding_lots.
ALTER TABLE wallet_funding_lots
    ADD COLUMN referral_policy_marker text NOT NULL DEFAULT 'UNKNOWN_LEGACY'
        CHECK (referral_policy_marker IN ('CAPTURE_V1', 'TOPUP_V2', 'UNKNOWN_LEGACY')),
    ADD COLUMN referral_policy_version_id uuid REFERENCES referral_policy_versions(id),
    ADD COLUMN referral_policy_revision bigint CHECK (referral_policy_revision IS NULL OR referral_policy_revision >= 0),
    ADD COLUMN referral_basis_units bigint CHECK (referral_basis_units IS NULL OR referral_basis_units > 0);

CREATE INDEX wallet_funding_lots_policy_marker_idx
    ON wallet_funding_lots(user_id, mode, origin, referral_policy_marker, id)
    WHERE available > 0;

-- Conservative backfill: ONLY proven PAID lots with verified payment+ledger lineage get CAPTURE_V1 rev-0.
-- All unproven / promotional / referral / legacy lots remain UNKNOWN_LEGACY.
UPDATE wallet_funding_lots f
SET referral_policy_marker = 'CAPTURE_V1',
    referral_policy_version_id = md5('r118-referral-policy-seed:default:0')::uuid,
    referral_policy_revision = 0,
    referral_basis_units = l.da
FROM ledger l, payments p
WHERE f.origin = 'PAID'
  AND f.mode = 'live'
  AND f.credit_ledger_id = l.id
  AND f.payment_id = p.id
  AND l.payment_id = f.payment_id
  AND p.user_id = f.user_id
  AND l.user_id = f.user_id
  AND l.mode = f.mode
  AND l.kind IN ('payment', 'topup')
  AND l.da > 0;

-- Update track_wallet_funding() (SECURITY DEFINER): stamps policy lineage atomically on new PAID live lots,
-- preserves exact 052 spend priority (PROMOTIONAL -> REFERRAL -> PAID -> UNKNOWN_LEGACY, id),
-- and preserves original origin + referral_policy_marker on restoration.
DO $install$
DECLARE
    target_schema text := current_schema();
BEGIN
    EXECUTE replace($definition$
CREATE OR REPLACE FUNCTION @schema@.track_wallet_funding() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    source_debit uuid;
    item record;
    remaining bigint := abs(NEW.da);
    portion bigint;
    category text;
    pol_marker text := 'UNKNOWN_LEGACY';
    pol_ver_id uuid := NULL;
    pol_rev bigint := NULL;
    pol_basis bigint := NULL;
BEGIN
    IF TG_RELID <> '@schema@.ledger'::regclass OR TG_OP <> 'INSERT'
       OR TG_WHEN <> 'AFTER' OR TG_LEVEL <> 'ROW' THEN
        RAISE EXCEPTION 'funding tracker requires its ledger trigger';
    END IF;
    -- The earlier movement trigger holds the wallet row lock until commit.
    IF NEW.da<0 THEN
        FOR item IN SELECT id,available FROM @schema@.wallet_funding_lots
            WHERE user_id=NEW.user_id AND mode=NEW.mode AND available>0
              AND (NEW.kind NOT IN ('referral_reversal','referral_debt_repay') OR origin='REFERRAL')
            ORDER BY CASE WHEN NEW.kind IN ('refund_hold','topup_reversal','topup_debt_repay')
                          AND payment_id=NEW.payment_id THEN 0 ELSE 1 END,
                     CASE WHEN NEW.kind IN ('refund_hold','topup_reversal','topup_debt_repay')
                          AND origin='UNKNOWN_LEGACY' THEN 0 ELSE 1 END,
                     CASE origin WHEN 'PROMOTIONAL' THEN 1 WHEN 'REFERRAL' THEN 2
                WHEN 'PAID' THEN 3 ELSE 4 END,id
            FOR UPDATE
        LOOP
            portion := least(item.available,remaining);
            UPDATE @schema@.wallet_funding_lots SET available=available-portion WHERE id=item.id;
            INSERT INTO @schema@.wallet_funding_allocations VALUES(NEW.id,item.id,portion);
            remaining := remaining-portion;
            EXIT WHEN remaining=0;
        END LOOP;
        IF remaining<>0 THEN RAISE EXCEPTION 'wallet funding allocation mismatch'; END IF;
    ELSIF NEW.da>0 THEN
        SELECT id INTO source_debit FROM @schema@.ledger
        WHERE user_id=NEW.user_id AND mode=NEW.mode AND (
            (NEW.kind IN ('task_release','task_refund') AND kind='task_reserve' AND task_quote_id=NEW.task_quote_id)
            OR (NEW.kind='release' AND kind='reserve' AND job_id=NEW.job_id)
            OR (NEW.kind='refund_release' AND kind='refund_hold' AND payment_id=NEW.payment_id)
        )
        ORDER BY created_at DESC,id DESC LIMIT 1;
        IF source_debit IS NOT NULL THEN
            FOR item IN SELECT lot_id,amount FROM @schema@.wallet_funding_allocations
                WHERE debit_ledger_id=source_debit ORDER BY lot_id
            LOOP
                UPDATE @schema@.wallet_funding_lots SET available=available+item.amount WHERE id=item.lot_id;
                remaining := remaining-item.amount;
            END LOOP;
        END IF;
        IF remaining<0 THEN RAISE EXCEPTION 'wallet funding restoration exceeds credit'; END IF;
        IF remaining>0 THEN
            category := CASE
                WHEN NEW.kind IN ('payment','topup') AND NEW.payment_id IS NOT NULL THEN 'PAID'
                WHEN NEW.kind IN ('demo_grant','pilot_grant') THEN 'PROMOTIONAL'
                ELSE 'UNKNOWN_LEGACY'
            END;
            IF category='PAID' AND NEW.mode='live' AND EXISTS (
                SELECT 1 FROM @schema@.payments p WHERE p.id=NEW.payment_id AND p.user_id=NEW.user_id
            ) THEN
                SELECT h.trigger_mode, h.active_version_id, h.revision
                  INTO pol_marker, pol_ver_id, pol_rev
                  FROM @schema@.referral_policy_heads h
                 WHERE h.id='default';
                IF pol_marker IS NULL THEN
                    pol_marker := 'UNKNOWN_LEGACY';
                ELSE
                    pol_basis := remaining;
                END IF;
            END IF;
            INSERT INTO @schema@.wallet_funding_lots(
                user_id,mode,origin,credit_ledger_id,payment_id,available,
                referral_policy_marker,referral_policy_version_id,referral_policy_revision,referral_basis_units
            )
            VALUES(
                NEW.user_id,NEW.mode,category,NEW.id,
                CASE WHEN category='PAID' THEN NEW.payment_id END,remaining,
                pol_marker,pol_ver_id,pol_rev,pol_basis
            );
        END IF;
    END IF;
    RETURN NEW;
END $$;
$definition$, '@schema@', quote_ident(target_schema));
    EXECUTE format('REVOKE ALL ON FUNCTION %I.track_wallet_funding() FROM PUBLIC', target_schema);
END
$install$;

-- 3. Dedicated immutable V2 referral tables (V1 referral_rewards.capture_id FK/guards untouched).
CREATE TABLE referral_topup_rewards (
    id uuid PRIMARY KEY,
    credit_ledger_id uuid NOT NULL UNIQUE REFERENCES ledger(id),
    payment_id uuid NOT NULL UNIQUE REFERENCES payments(id),
    payer_user_id uuid NOT NULL REFERENCES users(id),
    referrer_id uuid NOT NULL REFERENCES users(id) CHECK (referrer_id <> payer_user_id),
    policy_version_id uuid NOT NULL REFERENCES referral_policy_versions(id),
    policy_revision bigint NOT NULL CHECK (policy_revision >= 0),
    rate_bps integer NOT NULL CHECK (rate_bps BETWEEN 0 AND 10000),
    basis_units bigint NOT NULL CHECK (basis_units > 0),
    source_kind text NOT NULL DEFAULT 'paid_topup' CHECK (source_kind IN ('paid_topup', 'stars_topup', 'gateway_topup')),
    wallet_mode text NOT NULL DEFAULT 'live' CHECK (wallet_mode = 'live'),
    amount bigint NOT NULL CHECK (amount > 0),
    reward_ledger_id uuid NOT NULL UNIQUE REFERENCES ledger(id) DEFERRABLE INITIALLY DEFERRED,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX referral_topup_rewards_referrer_idx
    ON referral_topup_rewards(referrer_id, created_at DESC, id DESC);

CREATE TABLE referral_topup_reversals (
    id uuid PRIMARY KEY,
    topup_reward_id uuid NOT NULL REFERENCES referral_topup_rewards(id),
    refund_event_key text NOT NULL UNIQUE,
    payment_id uuid NOT NULL REFERENCES payments(id),
    cumulative_returned_minor bigint NOT NULL CHECK (cumulative_returned_minor > 0),
    original_minor bigint NOT NULL CHECK (original_minor > 0 AND cumulative_returned_minor <= original_minor),
    currency text NOT NULL DEFAULT 'RUB',
    approved_mapping boolean NOT NULL DEFAULT false,
    cumulative_returned_units bigint NOT NULL CHECK (cumulative_returned_units > 0),
    permitted_remaining_reward bigint NOT NULL CHECK (permitted_remaining_reward >= 0),
    cumulative_reversed bigint NOT NULL CHECK (cumulative_reversed >= 0),
    delta_reversed bigint NOT NULL CHECK (delta_reversed >= 0),
    debited bigint NOT NULL CHECK (debited >= 0),
    debt_added bigint NOT NULL CHECK (debt_added >= 0 AND delta_reversed = debited + debt_added),
    ledger_id uuid UNIQUE REFERENCES ledger(id) DEFERRABLE INITIALLY DEFERRED,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((debited > 0) = (ledger_id IS NOT NULL))
);

CREATE INDEX referral_topup_reversals_reward_idx
    ON referral_topup_reversals(topup_reward_id, created_at DESC, id DESC);

CREATE TABLE referral_topup_debt_repayments (
    topup_reward_id uuid PRIMARY KEY REFERENCES referral_topup_rewards(id),
    amount bigint NOT NULL CHECK (amount > 0),
    ledger_id uuid NOT NULL UNIQUE REFERENCES ledger(id) DEFERRABLE INITIALLY DEFERRED,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- 4. Extend referral_debt_balances view to unify V1 and V2 referral debt (preserving 054 restoration repay).
CREATE OR REPLACE VIEW referral_debt_balances AS
WITH movements AS (
    SELECT r.referrer_id AS user_id, v.debt_added AS delta
    FROM referral_reversals v JOIN referral_rewards r USING(capture_id)
    UNION ALL
    SELECT r.referrer_id, -p.amount
    FROM referral_debt_repayments p JOIN referral_rewards r USING(capture_id)
    UNION ALL
    SELECT user_id, -amount
    FROM referral_restoration_repayments
    UNION ALL
    SELECT tr.referrer_id AS user_id, tv.debt_added AS delta
    FROM referral_topup_reversals tv JOIN referral_topup_rewards tr ON tr.id = tv.topup_reward_id
    UNION ALL
    SELECT tr.referrer_id, -tp.amount
    FROM referral_topup_debt_repayments tp JOIN referral_topup_rewards tr ON tr.id = tp.topup_reward_id
)
SELECT user_id, sum(delta)::bigint AS outstanding
FROM movements GROUP BY user_id;

-- 5. DB BEFORE INSERT & DEFERRED ledger guards for V2 rewards, reversals, and debt repayments.
CREATE FUNCTION verify_referral_topup_reward() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    expected_amount bigint;
BEGIN
    expected_amount := div(NEW.basis_units::numeric * NEW.rate_bps::numeric, 10000)::bigint;
    IF NEW.amount <> expected_amount THEN
        RAISE EXCEPTION 'referral topup reward amount mismatch (expected %, got %)', expected_amount, NEW.amount
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1
        FROM ledger l
        JOIN payments p ON p.id = l.payment_id
        JOIN wallet_funding_lots f ON f.credit_ledger_id = l.id
        WHERE l.id = NEW.credit_ledger_id
          AND l.payment_id = NEW.payment_id
          AND l.user_id = NEW.payer_user_id
          AND p.user_id = NEW.payer_user_id
          AND l.mode = 'live'
          AND l.kind IN ('payment', 'topup')
          AND l.da = NEW.basis_units
          AND f.origin = 'PAID'
          AND f.referral_policy_marker = 'TOPUP_V2'
          AND f.referral_policy_version_id = NEW.policy_version_id
          AND f.referral_policy_revision = NEW.policy_revision
    ) THEN
        RAISE EXCEPTION 'referral topup reward source credit or TOPUP_V2 lot lineage mismatch'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1
        FROM referral_policy_versions v
        WHERE v.id = NEW.policy_version_id
          AND v.trigger_mode = 'TOPUP_V2'
          AND v.revision = NEW.policy_revision
          AND v.rate_bps = NEW.rate_bps
          AND NEW.basis_units >= v.min_eligible_units
    ) THEN
        RAISE EXCEPTION 'referral topup reward requires matching TOPUP_V2 policy version'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1
        FROM referral_attributions a
        WHERE a.user_id = NEW.payer_user_id
          AND a.referrer_id = NEW.referrer_id
    ) THEN
        RAISE EXCEPTION 'referral attribution missing or mismatched'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER referral_topup_reward_guard
    BEFORE INSERT ON referral_topup_rewards
    FOR EACH ROW EXECUTE FUNCTION verify_referral_topup_reward();

CREATE FUNCTION verify_referral_topup_reward_ledger_present() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM ledger l
        WHERE l.id = NEW.reward_ledger_id
          AND l.user_id = NEW.referrer_id
          AND l.mode = 'live'
          AND l.kind = 'referral_reward'
          AND l.da = NEW.amount
          AND l.dr = 0
          AND l.event_key = 'referral-topup-reward:' || NEW.credit_ledger_id
    ) THEN
        RAISE EXCEPTION 'referral topup reward missing its matching ledger credit';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER referral_topup_reward_ledger_check
    AFTER INSERT ON referral_topup_rewards
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION verify_referral_topup_reward_ledger_present();

CREATE FUNCTION verify_referral_topup_reversal() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    rw referral_topup_rewards%ROWTYPE;
    prev_minor bigint;
    prev_reversed bigint;
    expected_units bigint;
    expected_permitted bigint;
    expected_cum_rev bigint;
    expected_delta bigint;
    available_ref bigint;
BEGIN
    SELECT * INTO rw FROM referral_topup_rewards WHERE id = NEW.topup_reward_id;
    IF NOT FOUND OR rw.payment_id <> NEW.payment_id THEN
        RAISE EXCEPTION 'referral topup reversal reward/payment mismatch'
            USING ERRCODE = 'foreign_key_violation';
    END IF;

    SELECT coalesce(max(cumulative_returned_minor), 0), coalesce(max(cumulative_reversed), 0)
      INTO prev_minor, prev_reversed
      FROM referral_topup_reversals
     WHERE topup_reward_id = NEW.topup_reward_id;

    IF NEW.cumulative_returned_minor <= prev_minor THEN
        RAISE EXCEPTION 'referral topup reversal cumulative_returned_minor must increase monotonically'
            USING ERRCODE = 'check_violation';
    END IF;

    expected_units := div(
        rw.basis_units::numeric * NEW.cumulative_returned_minor::numeric + NEW.original_minor::numeric - 1,
        NEW.original_minor::numeric
    )::bigint;
    IF expected_units > rw.basis_units THEN
        expected_units := rw.basis_units;
    END IF;
    expected_permitted := div((rw.basis_units - expected_units)::numeric * rw.rate_bps::numeric, 10000)::bigint;
    expected_cum_rev := least(rw.amount, greatest(0::bigint, rw.amount - expected_permitted));
    expected_delta := expected_cum_rev - prev_reversed;

    IF NEW.cumulative_returned_units <> expected_units
       OR NEW.permitted_remaining_reward <> expected_permitted
       OR NEW.cumulative_reversed <> expected_cum_rev
       OR NEW.cumulative_reversed > rw.amount
       OR NEW.delta_reversed <> expected_delta
       OR expected_delta < 0 THEN
        RAISE EXCEPTION 'referral topup reversal math mismatch'
            USING ERRCODE = 'check_violation';
    END IF;

    PERFORM 1 FROM wallets WHERE user_id = rw.referrer_id AND mode = 'live' FOR UPDATE;
    SELECT coalesce(sum(l.available), 0)::bigint
      INTO available_ref
      FROM wallet_funding_lots l
     WHERE l.user_id = rw.referrer_id AND l.mode = 'live' AND l.origin = 'REFERRAL';

    IF NEW.debited <> least(NEW.delta_reversed, available_ref) THEN
        RAISE EXCEPTION 'referral topup reversal debited does not match available REFERRAL lots'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER referral_topup_reversal_guard
    BEFORE INSERT ON referral_topup_reversals
    FOR EACH ROW EXECUTE FUNCTION verify_referral_topup_reversal();

CREATE FUNCTION verify_referral_topup_reversal_ledger_present() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    recipient uuid;
BEGIN
    IF NEW.debited > 0 THEN
        SELECT referrer_id INTO STRICT recipient FROM referral_topup_rewards WHERE id = NEW.topup_reward_id;
        IF NOT EXISTS (
            SELECT 1 FROM ledger l
            WHERE l.id = NEW.ledger_id
              AND l.user_id = recipient
              AND l.mode = 'live'
              AND l.kind = 'referral_reversal'
              AND l.da = -NEW.debited
              AND l.dr = 0
              AND l.event_key = 'referral-topup-reversal:' || NEW.id
        ) THEN
            RAISE EXCEPTION 'referral topup reversal missing its matching ledger debit';
        END IF;
    ELSIF NEW.ledger_id IS NOT NULL THEN
        RAISE EXCEPTION 'zero-debit referral topup reversal must not reference a ledger row';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER referral_topup_reversal_ledger_check
    AFTER INSERT ON referral_topup_reversals
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION verify_referral_topup_reversal_ledger_present();

CREATE FUNCTION verify_referral_topup_debt_repayment() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    recipient uuid;
    earned bigint;
    debt bigint;
BEGIN
    SELECT r.referrer_id, r.amount
      INTO STRICT recipient, earned
      FROM referral_topup_rewards r
      JOIN ledger l ON l.id = r.reward_ledger_id AND l.kind = 'referral_reward'
           AND l.user_id = r.referrer_id AND l.da = r.amount
     WHERE r.id = NEW.topup_reward_id;
    PERFORM 1 FROM wallets WHERE user_id = recipient AND mode = 'live' FOR UPDATE;
    SELECT coalesce((SELECT outstanding FROM referral_debt_balances WHERE user_id = recipient), 0)
      INTO debt;
    IF NEW.amount <> least(earned, debt) OR EXISTS (
        SELECT 1 FROM referral_topup_reversals WHERE topup_reward_id = NEW.topup_reward_id
    ) THEN
        RAISE EXCEPTION 'invalid referral topup debt repayment'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER referral_topup_debt_repayment_guard
    BEFORE INSERT ON referral_topup_debt_repayments
    FOR EACH ROW EXECUTE FUNCTION verify_referral_topup_debt_repayment();

CREATE FUNCTION verify_referral_topup_debt_repayment_ledger_present() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    recipient uuid;
BEGIN
    SELECT referrer_id INTO STRICT recipient FROM referral_topup_rewards WHERE id = NEW.topup_reward_id;
    IF NOT EXISTS (
        SELECT 1 FROM ledger l
        WHERE l.id = NEW.ledger_id
          AND l.user_id = recipient
          AND l.mode = 'live'
          AND l.kind = 'referral_debt_repay'
          AND l.da = -NEW.amount
          AND l.dr = 0
          AND l.event_key = 'referral-topup-debt-repay:' || NEW.topup_reward_id
    ) THEN
        RAISE EXCEPTION 'referral topup debt repayment missing its matching ledger debit';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER referral_topup_debt_repayment_ledger_check
    AFTER INSERT ON referral_topup_debt_repayments
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION verify_referral_topup_debt_repayment_ledger_present();

-- 6. Extend ledger origin checks to accept BOTH V1 and V2 referral movements.
CREATE OR REPLACE FUNCTION verify_referral_reward_ledger() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM referral_rewards r
        WHERE r.reward_ledger_id = NEW.id
          AND r.referrer_id = NEW.user_id
          AND r.amount = NEW.da
          AND NEW.event_key = 'referral-reward:' || r.capture_id
    ) THEN
        RETURN NEW;
    END IF;
    IF EXISTS (
        SELECT 1 FROM referral_topup_rewards r
        WHERE r.reward_ledger_id = NEW.id
          AND r.referrer_id = NEW.user_id
          AND r.amount = NEW.da
          AND NEW.event_key = 'referral-topup-reward:' || r.credit_ledger_id
    ) THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'referral reward origin missing';
END
$$;

CREATE OR REPLACE FUNCTION verify_referral_debit() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.kind = 'referral_reversal' AND EXISTS (
        SELECT 1 FROM referral_reversals v JOIN referral_rewards r USING(capture_id)
        JOIN ledger f ON f.id = v.refund_id JOIN ledger c ON c.id = r.capture_id
        WHERE v.ledger_id = NEW.id AND r.referrer_id = NEW.user_id AND v.debited = -NEW.da
          AND v.amount = r.amount AND f.kind = 'task_refund' AND c.kind = 'task_capture'
          AND f.task_quote_id = c.task_quote_id AND f.user_id = c.user_id
          AND NEW.event_key = 'referral-reversal:' || v.capture_id
    ) THEN RETURN NEW; END IF;
    IF NEW.kind = 'referral_reversal' AND EXISTS (
        SELECT 1 FROM referral_topup_reversals tv
        JOIN referral_topup_rewards tr ON tr.id = tv.topup_reward_id
        WHERE tv.ledger_id = NEW.id AND tr.referrer_id = NEW.user_id AND tv.debited = -NEW.da
          AND NEW.event_key = 'referral-topup-reversal:' || tv.id
    ) THEN RETURN NEW; END IF;
    IF NEW.kind = 'referral_debt_repay' AND EXISTS (
        SELECT 1 FROM referral_debt_repayments p JOIN referral_rewards r USING(capture_id)
        WHERE p.ledger_id = NEW.id AND r.referrer_id = NEW.user_id AND p.amount = -NEW.da
          AND p.amount <= r.amount AND NEW.event_key = 'referral-debt-repay:' || p.capture_id
    ) THEN RETURN NEW; END IF;
    IF NEW.kind = 'referral_debt_repay' AND EXISTS (
        SELECT 1 FROM referral_topup_debt_repayments tp
        JOIN referral_topup_rewards tr ON tr.id = tp.topup_reward_id
        WHERE tp.ledger_id = NEW.id AND tr.referrer_id = NEW.user_id AND tp.amount = -NEW.da
          AND tp.amount <= tr.amount AND NEW.event_key = 'referral-topup-debt-repay:' || tp.topup_reward_id
    ) THEN RETURN NEW; END IF;
    IF NEW.kind = 'referral_debt_repay' AND EXISTS (
        SELECT 1 FROM referral_restoration_repayments p
        JOIN ledger l ON l.id = p.restoration_id
        WHERE p.ledger_id = NEW.id AND p.user_id = NEW.user_id AND p.amount = -NEW.da
          AND l.user_id = NEW.user_id AND l.mode = 'live'
          AND l.kind IN ('release', 'task_release', 'task_refund', 'refund_release')
          AND NEW.event_key = 'referral-restoration-repay:' || p.restoration_id
    ) THEN RETURN NEW; END IF;
    RAISE EXCEPTION 'referral debit origin missing';
END
$$;

-- 7. Immutability triggers and least-privilege grants.
DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY[
        'referral_policy_versions',
        'referral_policy_previews',
        'referral_admin_operations',
        'referral_topup_rewards',
        'referral_topup_reversals',
        'referral_topup_debt_repayments'
    ] LOOP
        EXECUTE format(
            'CREATE TRIGGER %I BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_row()',
            t || '_immutable', t
        );
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC', t);
        IF to_regrole('elevenbot_app') IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app', t);
            EXECUTE format('GRANT SELECT, INSERT ON %I TO elevenbot_app', t);
        END IF;
    END LOOP;

    REVOKE ALL ON referral_v2_owner_authorizations FROM PUBLIC;
    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        REVOKE ALL ON referral_v2_owner_authorizations FROM elevenbot_app;
        GRANT SELECT, INSERT ON referral_v2_owner_authorizations TO elevenbot_app;
        GRANT UPDATE(revoked_at, revoked_by_user_id, consumed_version_id) ON referral_v2_owner_authorizations TO elevenbot_app;
    END IF;

    REVOKE ALL ON referral_policy_heads FROM PUBLIC;
    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        REVOKE ALL ON referral_policy_heads FROM elevenbot_app;
        GRANT SELECT ON referral_policy_heads TO elevenbot_app;
        GRANT UPDATE(
            revision, active_version_id, trigger_mode, rate_bps,
            min_eligible_units, cutoff_activated_at, cutoff_approved_by, updated_at
        ) ON referral_policy_heads TO elevenbot_app;
        GRANT SELECT ON referral_debt_balances TO elevenbot_app;
    END IF;
END $$;
