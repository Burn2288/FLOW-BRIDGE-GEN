-- Additive R1-20 Confirmed Manual Credit via Immutable Ledger, Previews, Receipts, and Promotional Funding.
-- Runs after 085_r123_domain_events_notifications.sql (depends on domain_events).
-- Preserves 100% of existing ledger kinds, 084 track_wallet_funding() V1/V2 referral invariants, and financial tables.

-- 1. Additive observed username tracking on identities & monotonic wallet_revision on users.
ALTER TABLE identities
    ADD COLUMN IF NOT EXISTS current_username text,
    ADD COLUMN IF NOT EXISTS username_observed_at timestamptz;

CREATE INDEX IF NOT EXISTS identities_username_lower_idx
    ON identities (lower(current_username))
    WHERE current_username IS NOT NULL;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS wallet_revision bigint NOT NULL DEFAULT 0 CHECK (wallet_revision >= 0);

DO $install$
DECLARE
    target_schema text := current_schema();
BEGIN
    EXECUTE replace($definition$
CREATE OR REPLACE FUNCTION @schema@.r120_bump_wallet_revision() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF TG_RELID <> '@schema@.ledger'::regclass OR TG_OP <> 'INSERT'
       OR TG_WHEN <> 'AFTER' OR TG_LEVEL <> 'ROW' THEN
        RAISE EXCEPTION 'wallet_revision tracker requires its ledger trigger';
    END IF;
    UPDATE @schema@.users
       SET wallet_revision = wallet_revision + 1
     WHERE id = NEW.user_id;
    RETURN NEW;
END $$;
$definition$, '@schema@', quote_ident(target_schema));
    EXECUTE format('REVOKE ALL ON FUNCTION %I.r120_bump_wallet_revision() FROM PUBLIC', target_schema);
END
$install$;

CREATE TRIGGER r120_ledger_wallet_revision
    AFTER INSERT ON ledger
    FOR EACH ROW EXECUTE FUNCTION r120_bump_wallet_revision();

-- 2. Ephemeral manual_credit_previews (5-minute TTL, one-time consumption only, immutable content).
CREATE TABLE manual_credit_previews (
    id uuid PRIMARY KEY,
    actor_id uuid NOT NULL REFERENCES users(id),
    target_user_id uuid NOT NULL REFERENCES users(id),
    target_telegram_id bigint NOT NULL CHECK (target_telegram_id > 0),
    selector_kind text NOT NULL CHECK (selector_kind IN ('telegram_id', 'username')),
    selector_value text NOT NULL CHECK (char_length(btrim(selector_value)) BETWEEN 1 AND 128),
    observed_username text,
    mode text NOT NULL CHECK (mode IN ('demo', 'live')),
    amount bigint NOT NULL CHECK (amount BETWEEN 1 AND 100000),
    unit text NOT NULL DEFAULT 'darkflow_token' CHECK (unit = 'darkflow_token'),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 5 AND 500),
    funding_origin text NOT NULL DEFAULT 'PROMOTIONAL' CHECK (funding_origin = 'PROMOTIONAL'),
    source_kind text NOT NULL DEFAULT 'MANUAL' CHECK (source_kind = 'MANUAL'),
    referral_eligibility text NOT NULL DEFAULT 'INELIGIBLE' CHECK (referral_eligibility = 'INELIGIBLE'),
    expected_revision bigint NOT NULL CHECK (expected_revision >= 0),
    before_available bigint NOT NULL CHECK (before_available >= 0),
    before_reserved bigint NOT NULL CHECK (before_reserved >= 0),
    projected_after_available bigint NOT NULL CHECK (projected_after_available = before_available + amount),
    projected_after_reserved bigint NOT NULL CHECK (projected_after_reserved = before_reserved),
    fingerprint text NOT NULL CHECK (char_length(fingerprint) = 64),
    consumed_operation_id uuid UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '5 minutes'
);

CREATE INDEX manual_credit_previews_actor_idx
    ON manual_credit_previews(actor_id, created_at DESC);

CREATE INDEX manual_credit_previews_target_idx
    ON manual_credit_previews(target_user_id, created_at DESC);

CREATE FUNCTION r120_manual_credit_previews_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'manual_credit_previews rows cannot be deleted'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.actor_id IS DISTINCT FROM OLD.actor_id
       OR NEW.target_user_id IS DISTINCT FROM OLD.target_user_id
       OR NEW.target_telegram_id IS DISTINCT FROM OLD.target_telegram_id
       OR NEW.selector_kind IS DISTINCT FROM OLD.selector_kind
       OR NEW.selector_value IS DISTINCT FROM OLD.selector_value
       OR NEW.observed_username IS DISTINCT FROM OLD.observed_username
       OR NEW.mode IS DISTINCT FROM OLD.mode
       OR NEW.amount IS DISTINCT FROM OLD.amount
       OR NEW.unit IS DISTINCT FROM OLD.unit
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.funding_origin IS DISTINCT FROM OLD.funding_origin
       OR NEW.source_kind IS DISTINCT FROM OLD.source_kind
       OR NEW.referral_eligibility IS DISTINCT FROM OLD.referral_eligibility
       OR NEW.expected_revision IS DISTINCT FROM OLD.expected_revision
       OR NEW.before_available IS DISTINCT FROM OLD.before_available
       OR NEW.before_reserved IS DISTINCT FROM OLD.before_reserved
       OR NEW.projected_after_available IS DISTINCT FROM OLD.projected_after_available
       OR NEW.projected_after_reserved IS DISTINCT FROM OLD.projected_after_reserved
       OR NEW.fingerprint IS DISTINCT FROM OLD.fingerprint
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.expires_at IS DISTINCT FROM OLD.expires_at THEN
        RAISE EXCEPTION 'manual_credit_previews content columns are immutable'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.consumed_operation_id IS NOT NULL OR NEW.consumed_operation_id IS NULL THEN
        RAISE EXCEPTION 'manual_credit_previews consumed_operation_id allows only one-time NULL -> NOT NULL transition'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER manual_credit_previews_r120_guard
    BEFORE UPDATE OR DELETE ON manual_credit_previews
    FOR EACH ROW EXECUTE FUNCTION r120_manual_credit_previews_guard();

-- 3. Immutable manual_credit_receipts paired with ledger(kind='manual_credit') and domain_events.
CREATE TABLE manual_credit_receipts (
    operation_id uuid PRIMARY KEY,
    actor_id uuid NOT NULL REFERENCES users(id),
    target_user_id uuid NOT NULL REFERENCES users(id),
    target_telegram_id bigint NOT NULL CHECK (target_telegram_id > 0),
    mode text NOT NULL CHECK (mode IN ('demo', 'live')),
    amount bigint NOT NULL CHECK (amount BETWEEN 1 AND 100000),
    unit text NOT NULL DEFAULT 'darkflow_token' CHECK (unit = 'darkflow_token'),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 5 AND 500),
    preview_id uuid NOT NULL UNIQUE REFERENCES manual_credit_previews(id),
    preview_hash text NOT NULL CHECK (char_length(preview_hash) = 64),
    expected_revision bigint NOT NULL CHECK (expected_revision >= 0),
    before_available bigint NOT NULL CHECK (before_available >= 0),
    before_reserved bigint NOT NULL CHECK (before_reserved >= 0),
    after_available bigint NOT NULL CHECK (after_available = before_available + amount),
    after_reserved bigint NOT NULL CHECK (after_reserved = before_reserved),
    ledger_id uuid NOT NULL UNIQUE REFERENCES ledger(id) DEFERRABLE INITIALLY DEFERRED,
    funding_origin text NOT NULL DEFAULT 'PROMOTIONAL' CHECK (funding_origin = 'PROMOTIONAL'),
    source_kind text NOT NULL DEFAULT 'MANUAL' CHECK (source_kind = 'MANUAL'),
    referral_eligibility text NOT NULL DEFAULT 'INELIGIBLE' CHECK (referral_eligibility = 'INELIGIBLE'),
    request_id uuid NOT NULL,
    domain_event_id uuid NOT NULL REFERENCES domain_events(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (actor_id, request_id)
);

CREATE INDEX manual_credit_receipts_history_idx
    ON manual_credit_receipts(created_at DESC, operation_id DESC);

CREATE INDEX manual_credit_receipts_target_idx
    ON manual_credit_receipts(target_user_id, created_at DESC);

CREATE TRIGGER manual_credit_receipts_immutable
    BEFORE UPDATE OR DELETE ON manual_credit_receipts
    FOR EACH ROW EXECUTE FUNCTION immutable_row();

-- 4. Safely extend ledger_kind_check & ledger_movement_shape preserving ALL existing branches.
DO $install$
DECLARE
    definition text;
BEGIN
    SELECT pg_get_constraintdef(oid) INTO STRICT definition
    FROM pg_constraint
    WHERE conrelid = 'ledger'::regclass AND conname = 'ledger_kind_check';
    EXECUTE 'ALTER TABLE ledger DROP CONSTRAINT ledger_kind_check';
    EXECUTE 'ALTER TABLE ledger ADD CONSTRAINT ledger_kind_check CHECK (kind = ''manual_credit'' OR '
        || substring(definition FROM 7) || ')';

    SELECT pg_get_constraintdef(oid) INTO STRICT definition
    FROM pg_constraint
    WHERE conrelid = 'ledger'::regclass AND conname = 'ledger_movement_shape';
    EXECUTE 'ALTER TABLE ledger DROP CONSTRAINT ledger_movement_shape';
    EXECUTE 'ALTER TABLE ledger ADD CONSTRAINT ledger_movement_shape CHECK ('
        || '(kind = ''manual_credit'' AND da BETWEEN 1 AND 100000 AND dr = 0 '
        || 'AND job_id IS NULL AND payment_id IS NULL AND task_quote_id IS NULL) OR '
        || substring(definition FROM 7) || ')';
END
$install$;

-- 5. Paired DEFERRABLE INITIALLY DEFERRED constraint triggers enforcing 1:1 manual_credit ledger <-> receipt.
CREATE FUNCTION verify_manual_credit_ledger_has_receipt() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM manual_credit_receipts r
        WHERE r.ledger_id = NEW.id
          AND r.target_user_id = NEW.user_id
          AND r.mode = NEW.mode
          AND r.amount = NEW.da
          AND NEW.dr = 0
          AND NEW.event_key = 'manual-credit:' || r.operation_id
    ) THEN
        RAISE EXCEPTION 'manual_credit ledger movement requires a matching manual_credit_receipts row'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER manual_credit_ledger_receipt_check
    AFTER INSERT ON ledger
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    WHEN (NEW.kind = 'manual_credit')
    EXECUTE FUNCTION verify_manual_credit_ledger_has_receipt();

CREATE FUNCTION verify_manual_credit_receipt_has_ledger() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM ledger l
        WHERE l.id = NEW.ledger_id
          AND l.kind = 'manual_credit'
          AND l.user_id = NEW.target_user_id
          AND l.mode = NEW.mode
          AND l.da = NEW.amount
          AND l.dr = 0
          AND l.event_key = 'manual-credit:' || NEW.operation_id
    ) THEN
        RAISE EXCEPTION 'manual_credit_receipts row requires a matching manual_credit ledger movement'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER manual_credit_receipt_ledger_check
    AFTER INSERT ON manual_credit_receipts
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    EXECUTE FUNCTION verify_manual_credit_receipt_has_ledger();

-- 6. Update track_wallet_funding() preserving 100% of 084 logic and classifying manual_credit as PROMOTIONAL.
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
                WHEN NEW.kind IN ('demo_grant','pilot_grant','manual_credit') THEN 'PROMOTIONAL'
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

-- 7. Least-privilege grants for elevenbot_app (Coordinator mirrors into r1_runtime_acl.py).
DO $$ BEGIN
    REVOKE ALL ON manual_credit_previews FROM PUBLIC;
    REVOKE ALL ON manual_credit_receipts FROM PUBLIC;
    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        REVOKE ALL ON manual_credit_previews FROM elevenbot_app;
        GRANT SELECT, INSERT ON manual_credit_previews TO elevenbot_app;
        GRANT UPDATE(consumed_operation_id) ON manual_credit_previews TO elevenbot_app;

        REVOKE ALL ON manual_credit_receipts FROM elevenbot_app;
        GRANT SELECT, INSERT ON manual_credit_receipts TO elevenbot_app;
    END IF;
END $$;
