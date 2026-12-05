-- Additive R1-19 payment gateways, versioned gateway settings, preset governance,
-- immutable audit/previews/idempotency receipts, and topup order snapshot references.
-- Never enables live payments and never inserts demo presets.

CREATE TABLE r119_gateway_heads (
    gateway_id text PRIMARY KEY,
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    published_id uuid,
    draft_id uuid,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE payment_gateway_versions (
    id uuid PRIMARY KEY,
    gateway_id text NOT NULL REFERENCES r119_gateway_heads(gateway_id),
    revision bigint NOT NULL CHECK (revision >= 0),
    state text NOT NULL CHECK (state IN ('draft','published','superseded','discarded')),
    display_name text NOT NULL,
    enabled boolean NOT NULL DEFAULT false,
    currency text NOT NULL CHECK (currency IN ('RUB','XTR')),
    minimum_minor bigint NOT NULL CHECK (minimum_minor > 0),
    maximum_minor bigint NOT NULL CHECK (maximum_minor >= minimum_minor),
    custom_enabled boolean NOT NULL DEFAULT true,
    display_order integer NOT NULL DEFAULT 0 CHECK (display_order BETWEEN 0 AND 9999),
    deployment_capability text NOT NULL DEFAULT 'disabled' CHECK (deployment_capability IN (
        'ready','disabled','unconfigured','unavailable','deployment_prohibited'
    )),
    actor_id uuid REFERENCES users(id),
    reason text NOT NULL DEFAULT '',
    rollback_of uuid REFERENCES payment_gateway_versions(id),
    config_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (gateway_id, revision)
);

CREATE UNIQUE INDEX payment_gateway_versions_one_published
    ON payment_gateway_versions(gateway_id) WHERE state = 'published';

CREATE INDEX payment_gateway_versions_history_idx
    ON payment_gateway_versions(gateway_id, revision DESC, created_at DESC);

ALTER TABLE r119_gateway_heads
    ADD CONSTRAINT r119_gateway_heads_published_fk
        FOREIGN KEY (published_id) REFERENCES payment_gateway_versions(id),
    ADD CONSTRAINT r119_gateway_heads_draft_fk
        FOREIGN KEY (draft_id) REFERENCES payment_gateway_versions(id);

CREATE FUNCTION r119_payment_gateway_versions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'payment_gateway_versions rows cannot be deleted';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.gateway_id IS DISTINCT FROM OLD.gateway_id
       OR NEW.revision IS DISTINCT FROM OLD.revision
       OR NEW.display_name IS DISTINCT FROM OLD.display_name
       OR NEW.enabled IS DISTINCT FROM OLD.enabled
       OR NEW.currency IS DISTINCT FROM OLD.currency
       OR NEW.minimum_minor IS DISTINCT FROM OLD.minimum_minor
       OR NEW.maximum_minor IS DISTINCT FROM OLD.maximum_minor
       OR NEW.custom_enabled IS DISTINCT FROM OLD.custom_enabled
       OR NEW.display_order IS DISTINCT FROM OLD.display_order
       OR NEW.deployment_capability IS DISTINCT FROM OLD.deployment_capability
       OR NEW.actor_id IS DISTINCT FROM OLD.actor_id
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.rollback_of IS DISTINCT FROM OLD.rollback_of
       OR NEW.config_hash IS DISTINCT FROM OLD.config_hash
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'payment_gateway_versions content columns are immutable';
    END IF;
    IF OLD.state IN ('published', 'superseded', 'discarded') THEN
        IF OLD.state = 'published' AND NEW.state = 'superseded' THEN
            RETURN NEW;
        END IF;
        RAISE EXCEPTION 'published or historical payment_gateway_versions rows are immutable';
    END IF;
    IF OLD.state = 'draft' AND NEW.state NOT IN ('published', 'discarded') THEN
        RAISE EXCEPTION 'invalid payment_gateway_versions state transition';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER payment_gateway_versions_r119_guard
    BEFORE UPDATE OR DELETE ON payment_gateway_versions
    FOR EACH ROW EXECUTE FUNCTION r119_payment_gateway_versions_guard();

-- Seed initial heads and rev 0 ONLY for existing adapters (disabled by default).
INSERT INTO r119_gateway_heads(gateway_id, revision) VALUES
    ('platega', 0),
    ('telegram_stars', 0);

INSERT INTO payment_gateway_versions(
    id, gateway_id, revision, state, display_name, enabled, currency,
    minimum_minor, maximum_minor, custom_enabled, display_order,
    deployment_capability, actor_id, reason, rollback_of, config_hash
)
SELECT
    md5('r119-gateway-seed:platega:0')::uuid,
    'platega',
    0,
    'published',
    'Platega',
    false,
    'RUB',
    COALESCE((SELECT minimum FROM topup_settings WHERE id = 1), 5000),
    COALESCE((SELECT maximum FROM topup_settings WHERE id = 1), 10000000),
    COALESCE((SELECT custom_enabled FROM topup_settings WHERE id = 1), true),
    10,
    'disabled',
    NULL,
    'Initial seeded Platega version from topup_settings',
    NULL,
    encode(sha256(convert_to(
        'platega:RUB:' ||
        COALESCE((SELECT minimum FROM topup_settings WHERE id = 1), 5000)::text || ':' ||
        COALESCE((SELECT maximum FROM topup_settings WHERE id = 1), 10000000)::text || ':' ||
        COALESCE((SELECT custom_enabled FROM topup_settings WHERE id = 1), true)::text || ':10:false',
        'UTF8'
    )), 'hex');

INSERT INTO payment_gateway_versions(
    id, gateway_id, revision, state, display_name, enabled, currency,
    minimum_minor, maximum_minor, custom_enabled, display_order,
    deployment_capability, actor_id, reason, rollback_of, config_hash
) VALUES (
    md5('r119-gateway-seed:telegram_stars:0')::uuid,
    'telegram_stars',
    0,
    'published',
    'Telegram Stars',
    false,
    'XTR',
    1,
    100000,
    false,
    20,
    'deployment_prohibited',
    NULL,
    'Initial seeded Telegram Stars version (deployment prohibited)',
    NULL,
    encode(sha256(convert_to('telegram_stars:XTR:1:100000:false:20:false', 'UTF8')), 'hex')
);

UPDATE r119_gateway_heads
SET published_id = md5('r119-gateway-seed:platega:0')::uuid
WHERE gateway_id = 'platega';

UPDATE r119_gateway_heads
SET published_id = md5('r119-gateway-seed:telegram_stars:0')::uuid
WHERE gateway_id = 'telegram_stars';

-- Additive extension of topup_presets: normalize position before adding range check.
UPDATE topup_presets
SET position = LEAST(9999, GREATEST(0, position));

ALTER TABLE topup_presets
    ADD COLUMN gateway_id text NOT NULL DEFAULT 'platega' REFERENCES r119_gateway_heads(gateway_id),
    ADD COLUMN currency text NOT NULL DEFAULT 'RUB' CHECK (currency IN ('RUB','XTR')),
    ADD COLUMN revision bigint NOT NULL DEFAULT 1 CHECK (revision >= 1),
    ADD COLUMN archived boolean NOT NULL DEFAULT false,
    ADD COLUMN changed_by uuid REFERENCES users(id),
    ADD COLUMN changed_at timestamptz NOT NULL DEFAULT now();

ALTER TABLE topup_presets
    ADD CONSTRAINT topup_presets_order_check CHECK (position BETWEEN 0 AND 9999);

CREATE INDEX topup_presets_gateway_order_idx
    ON topup_presets(gateway_id, enabled, position, id);

CREATE FUNCTION r119_enforce_preset_invariants() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    active_cnt integer;
BEGIN
    IF NEW.enabled AND NOT NEW.archived AND (
        NEW.changed_by IS NOT NULL
        OR NEW.revision > 1
        OR EXISTS (SELECT 1 FROM r119_gateway_heads WHERE gateway_id = NEW.gateway_id AND revision > 0)
        OR EXISTS (SELECT 1 FROM r119_preset_versions WHERE gateway_id = NEW.gateway_id)
    ) THEN
        PERFORM pg_advisory_xact_lock(hashtextextended('r119-presets:' || NEW.gateway_id || ':' || NEW.currency, 0));

        IF NEW.gateway_id = 'telegram_stars' OR NEW.currency = 'XTR' THEN
            RAISE EXCEPTION 'XTR active topup presets are prohibited without owner policy'
                USING ERRCODE = 'check_violation';
        END IF;

        IF EXISTS (
            SELECT 1 FROM topup_presets
            WHERE gateway_id = NEW.gateway_id
              AND currency = NEW.currency
              AND amount = NEW.amount
              AND enabled
              AND NOT archived
              AND (NEW.id IS NULL OR id <> NEW.id)
        ) THEN
            RAISE EXCEPTION 'duplicate active topup preset amount for gateway and currency'
                USING ERRCODE = 'unique_violation';
        END IF;

        SELECT count(*) INTO active_cnt
        FROM topup_presets
        WHERE gateway_id = NEW.gateway_id
          AND currency = NEW.currency
          AND enabled
          AND NOT archived
          AND (NEW.id IS NULL OR id <> NEW.id);

        IF active_cnt >= 12 THEN
            RAISE EXCEPTION 'active topup presets limit (12) exceeded for gateway and currency'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER topup_presets_r119_invariants
    BEFORE INSERT OR UPDATE ON topup_presets
    FOR EACH ROW EXECUTE FUNCTION r119_enforce_preset_invariants();

-- Immutable preset versions, gateway previews, gateway audit log, and admin idempotency receipts.
CREATE TABLE r119_preset_versions (
    id uuid PRIMARY KEY,
    preset_id uuid NOT NULL REFERENCES topup_presets(id),
    gateway_id text NOT NULL REFERENCES r119_gateway_heads(gateway_id),
    revision bigint NOT NULL CHECK (revision >= 1),
    amount bigint NOT NULL CHECK (amount > 0 AND amount <= 1000000000),
    currency text NOT NULL CHECK (currency IN ('RUB','XTR')),
    enabled boolean NOT NULL,
    archived boolean NOT NULL,
    position integer NOT NULL CHECK (position BETWEEN 0 AND 9999),
    actor_id uuid REFERENCES users(id),
    action text NOT NULL,
    reason text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (preset_id, revision)
);

CREATE INDEX r119_preset_versions_history_idx
    ON r119_preset_versions(gateway_id, created_at DESC, id DESC);

CREATE TABLE r119_gateway_previews (
    id uuid PRIMARY KEY,
    gateway_id text NOT NULL REFERENCES r119_gateway_heads(gateway_id),
    head_revision bigint NOT NULL CHECK (head_revision >= 0),
    fingerprint text NOT NULL,
    actor_id uuid NOT NULL REFERENCES users(id),
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '10 minutes'
);

CREATE TABLE r119_gateway_audit (
    id uuid PRIMARY KEY,
    gateway_id text NOT NULL REFERENCES r119_gateway_heads(gateway_id),
    revision bigint NOT NULL CHECK (revision >= 0),
    version_id uuid REFERENCES payment_gateway_versions(id),
    preset_id uuid REFERENCES topup_presets(id),
    actor_id uuid NOT NULL REFERENCES users(id),
    action text NOT NULL,
    reason text NOT NULL,
    details jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX r119_gateway_audit_history_idx
    ON r119_gateway_audit(gateway_id, revision DESC, created_at DESC);

CREATE TABLE r119_admin_operations (
    actor_id uuid NOT NULL REFERENCES users(id),
    operation_id uuid NOT NULL,
    request_hash text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (actor_id, operation_id)
);

-- Additive nullable snapshot references on topup_orders.
ALTER TABLE topup_orders
    ADD COLUMN gateway_id text REFERENCES r119_gateway_heads(gateway_id),
    ADD COLUMN gateway_version_id uuid REFERENCES payment_gateway_versions(id),
    ADD COLUMN preset_id uuid REFERENCES topup_presets(id),
    ADD COLUMN preset_revision bigint CHECK (preset_revision IS NULL OR preset_revision >= 1),
    ADD COLUMN selector_kind text CHECK (selector_kind IS NULL OR selector_kind IN ('preset','custom'));

ALTER TABLE topup_orders
    ADD CONSTRAINT topup_orders_r119_snapshot_shape CHECK (
        (
            selector_kind IS NULL
            AND gateway_id IS NULL
            AND gateway_version_id IS NULL
            AND preset_id IS NULL
            AND preset_revision IS NULL
        )
        OR (
            selector_kind = 'preset'
            AND gateway_id IS NOT NULL
            AND gateway_version_id IS NOT NULL
            AND preset_id IS NOT NULL
            AND preset_revision IS NOT NULL
        )
        OR (
            selector_kind = 'custom'
            AND gateway_id IS NOT NULL
            AND gateway_version_id IS NOT NULL
            AND preset_id IS NULL
            AND preset_revision IS NULL
        )
    );

CREATE INDEX topup_orders_preset_id_idx
    ON topup_orders(preset_id) WHERE preset_id IS NOT NULL;

CREATE FUNCTION r119_preserve_topup_snapshot() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (OLD.gateway_id IS NOT NULL AND NEW.gateway_id IS DISTINCT FROM OLD.gateway_id)
           OR (OLD.gateway_version_id IS NOT NULL AND NEW.gateway_version_id IS DISTINCT FROM OLD.gateway_version_id)
           OR (OLD.preset_id IS NOT NULL AND NEW.preset_id IS DISTINCT FROM OLD.preset_id)
           OR (OLD.preset_revision IS NOT NULL AND NEW.preset_revision IS DISTINCT FROM OLD.preset_revision)
           OR (OLD.selector_kind IS NOT NULL AND (
                NEW.gateway_id, NEW.gateway_version_id, NEW.preset_id, NEW.preset_revision, NEW.selector_kind
              ) IS DISTINCT FROM (
                OLD.gateway_id, OLD.gateway_version_id, OLD.preset_id, OLD.preset_revision, OLD.selector_kind
              )) THEN
            RAISE EXCEPTION 'topup gateway snapshot immutable';
        END IF;
    END IF;

    IF NEW.selector_kind IS NOT NULL AND (TG_OP = 'INSERT' OR OLD.selector_kind IS NULL) THEN
        IF NEW.gateway_id IS NOT NULL AND NEW.gateway_version_id IS NOT NULL THEN
            IF NOT EXISTS (
                SELECT 1 FROM payment_gateway_versions v
                WHERE v.id = NEW.gateway_version_id
                  AND v.gateway_id = NEW.gateway_id
            ) THEN
                RAISE EXCEPTION 'topup gateway_version_id does not belong to gateway_id'
                    USING ERRCODE = 'foreign_key_violation';
            END IF;
        END IF;

        IF NEW.selector_kind = 'preset'
           AND NEW.gateway_id IS NOT NULL
           AND NEW.preset_id IS NOT NULL
           AND NEW.preset_revision IS NOT NULL THEN
            IF NOT EXISTS (
                SELECT 1 FROM topup_presets p
                WHERE p.id = NEW.preset_id
                  AND p.gateway_id = NEW.gateway_id
            ) THEN
                RAISE EXCEPTION 'topup preset_id does not belong to gateway_id'
                    USING ERRCODE = 'foreign_key_violation';
            END IF;

            IF NOT (
                EXISTS (
                    SELECT 1 FROM r119_preset_versions pv
                    WHERE pv.preset_id = NEW.preset_id
                      AND pv.gateway_id = NEW.gateway_id
                      AND pv.revision = NEW.preset_revision
                )
                OR (
                    NEW.preset_revision = 1
                    AND EXISTS (
                        SELECT 1 FROM topup_presets p
                        WHERE p.id = NEW.preset_id
                          AND p.gateway_id = NEW.gateway_id
                    )
                )
            ) THEN
                RAISE EXCEPTION 'topup preset_revision does not exist for preset_id and gateway_id'
                    USING ERRCODE = 'foreign_key_violation';
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END
$$;

CREATE TRIGGER topup_orders_r119_snapshot_immutable
    BEFORE INSERT OR UPDATE ON topup_orders
    FOR EACH ROW EXECUTE FUNCTION r119_preserve_topup_snapshot();

DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY[
        'r119_preset_versions',
        'r119_gateway_previews',
        'r119_gateway_audit',
        'r119_admin_operations'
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

    FOREACH t IN ARRAY ARRAY['r119_gateway_heads', 'payment_gateway_versions'] LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC', t);
        IF to_regrole('elevenbot_app') IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app', t);
        END IF;
    END LOOP;

    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        GRANT SELECT ON r119_gateway_heads TO elevenbot_app;
        GRANT UPDATE(revision, published_id, draft_id, updated_at) ON r119_gateway_heads TO elevenbot_app;
        GRANT SELECT, INSERT ON payment_gateway_versions TO elevenbot_app;
        GRANT UPDATE(state) ON payment_gateway_versions TO elevenbot_app;
        GRANT UPDATE(gateway_id, currency, revision, archived, changed_by, changed_at) ON topup_presets TO elevenbot_app;
        GRANT UPDATE(gateway_id, gateway_version_id, preset_id, preset_revision, selector_kind) ON topup_orders TO elevenbot_app;
    END IF;
END $$;
