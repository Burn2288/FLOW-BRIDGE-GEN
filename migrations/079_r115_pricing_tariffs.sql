-- Additive R1-15 versioned pricing/tariff policies, guarded previews/audit, and immutable quote snapshot columns.
-- Preserves all legacy task_price_quotes, task_price_rules, task_markup_modes, and financial ledger rows without backfill.

CREATE TABLE r115_tariff_heads (
    binding_id uuid PRIMARY KEY,
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    published_id uuid,
    draft_id uuid,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE pricing_policy_versions (
    id uuid PRIMARY KEY,
    binding_id uuid NOT NULL,
    revision bigint NOT NULL CHECK (revision >= 0),
    state text NOT NULL CHECK (state IN ('draft','published','superseded','discarded')),
    source_cost numeric(38,12) CHECK (source_cost IS NULL OR source_cost >= 0),
    source_currency text NOT NULL,
    source_unit text NOT NULL,
    basis text NOT NULL DEFAULT 'request' CHECK (basis IN ('request','utf16','image','second','started_minute','token')),
    conversion_num numeric(38,0) NOT NULL CHECK (conversion_num > 0),
    conversion_den numeric(38,0) NOT NULL CHECK (conversion_den > 0),
    conversion_revision text NOT NULL,
    fx_source text NOT NULL DEFAULT '',
    fx_expires_at timestamptz,
    cost_observed_at timestamptz,
    cost_valid_until timestamptz,
    markup_kind text NOT NULL CHECK (markup_kind IN ('percent','fixed')),
    markup_bps integer CHECK (markup_bps IS NULL OR markup_bps BETWEEN 0 AND 100000),
    markup_fixed bigint CHECK (markup_fixed IS NULL OR markup_fixed BETWEEN 0 AND 1000000),
    retail_unit text NOT NULL DEFAULT 'darkflow_token' CHECK (retail_unit = 'darkflow_token'),
    rounding text NOT NULL DEFAULT 'CEILING' CHECK (rounding = 'CEILING'),
    free_route_approved boolean NOT NULL DEFAULT false,
    actor_id uuid NOT NULL REFERENCES users(id),
    reason text NOT NULL DEFAULT '',
    rollback_of uuid REFERENCES pricing_policy_versions(id),
    config_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pricing_policy_versions_markup_xor CHECK (
        (markup_kind = 'percent' AND markup_bps IS NOT NULL AND markup_fixed IS NULL)
        OR (markup_kind = 'fixed' AND markup_fixed IS NOT NULL AND markup_bps IS NULL)
    ),
    UNIQUE (binding_id, revision)
);

CREATE UNIQUE INDEX pricing_policy_one_published
    ON pricing_policy_versions(binding_id) WHERE state = 'published';

CREATE INDEX pricing_policy_versions_history_idx
    ON pricing_policy_versions(binding_id, revision DESC, created_at DESC);

ALTER TABLE r115_tariff_heads
    ADD CONSTRAINT r115_tariff_heads_published_fk FOREIGN KEY (published_id) REFERENCES pricing_policy_versions(id),
    ADD CONSTRAINT r115_tariff_heads_draft_fk FOREIGN KEY (draft_id) REFERENCES pricing_policy_versions(id);

CREATE FUNCTION r115_pricing_policy_versions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'pricing_policy_versions rows cannot be deleted';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.binding_id IS DISTINCT FROM OLD.binding_id
       OR NEW.revision IS DISTINCT FROM OLD.revision
       OR NEW.source_cost IS DISTINCT FROM OLD.source_cost
       OR NEW.source_currency IS DISTINCT FROM OLD.source_currency
       OR NEW.source_unit IS DISTINCT FROM OLD.source_unit
       OR NEW.basis IS DISTINCT FROM OLD.basis
       OR NEW.conversion_num IS DISTINCT FROM OLD.conversion_num
       OR NEW.conversion_den IS DISTINCT FROM OLD.conversion_den
       OR NEW.conversion_revision IS DISTINCT FROM OLD.conversion_revision
       OR NEW.fx_source IS DISTINCT FROM OLD.fx_source
       OR NEW.fx_expires_at IS DISTINCT FROM OLD.fx_expires_at
       OR NEW.cost_observed_at IS DISTINCT FROM OLD.cost_observed_at
       OR NEW.cost_valid_until IS DISTINCT FROM OLD.cost_valid_until
       OR NEW.markup_kind IS DISTINCT FROM OLD.markup_kind
       OR NEW.markup_bps IS DISTINCT FROM OLD.markup_bps
       OR NEW.markup_fixed IS DISTINCT FROM OLD.markup_fixed
       OR NEW.retail_unit IS DISTINCT FROM OLD.retail_unit
       OR NEW.rounding IS DISTINCT FROM OLD.rounding
       OR NEW.free_route_approved IS DISTINCT FROM OLD.free_route_approved
       OR NEW.actor_id IS DISTINCT FROM OLD.actor_id
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.rollback_of IS DISTINCT FROM OLD.rollback_of
       OR NEW.config_hash IS DISTINCT FROM OLD.config_hash
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'pricing_policy_versions content columns are immutable';
    END IF;
    IF OLD.state IN ('published', 'superseded', 'discarded') THEN
        IF OLD.state = 'published' AND NEW.state = 'superseded' THEN
            RETURN NEW;
        END IF;
        RAISE EXCEPTION 'published or historical pricing_policy_versions rows are immutable';
    END IF;
    IF OLD.state = 'draft' AND NEW.state NOT IN ('published', 'discarded') THEN
        RAISE EXCEPTION 'invalid pricing_policy_versions state transition';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER pricing_policy_versions_r115_guard
    BEFORE UPDATE OR DELETE ON pricing_policy_versions
    FOR EACH ROW EXECUTE FUNCTION r115_pricing_policy_versions_guard();

CREATE TABLE r115_tariff_previews (
    id uuid PRIMARY KEY,
    binding_id uuid NOT NULL,
    version_id uuid NOT NULL REFERENCES pricing_policy_versions(id),
    head_revision bigint NOT NULL CHECK (head_revision >= 0),
    fingerprint text NOT NULL,
    actor_id uuid NOT NULL REFERENCES users(id),
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '10 minutes'
);

CREATE INDEX r115_tariff_previews_lookup_idx
    ON r115_tariff_previews(binding_id, version_id, created_at DESC);

CREATE TABLE r115_tariff_audit (
    id uuid PRIMARY KEY,
    binding_id uuid NOT NULL,
    revision bigint NOT NULL CHECK (revision >= 0),
    version_id uuid REFERENCES pricing_policy_versions(id),
    actor_id uuid NOT NULL REFERENCES users(id),
    action text NOT NULL,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX r115_tariff_audit_history_idx
    ON r115_tariff_audit(binding_id, revision DESC, created_at DESC);

CREATE TABLE r115_admin_operations (
    actor_id uuid NOT NULL REFERENCES users(id),
    operation_id uuid NOT NULL,
    request_hash text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (actor_id, operation_id)
);

-- Additive nullable snapshot columns on task_price_quotes (NO backfill of legacy rows).
ALTER TABLE task_price_quotes
    ADD COLUMN created_at timestamptz,
    ADD COLUMN binding_id uuid,
    ADD COLUMN provider_version_id uuid REFERENCES provider_config_versions(id),
    ADD COLUMN route_version_id uuid REFERENCES generation_route_versions(id),
    ADD COLUMN capability_version uuid REFERENCES model_capability_versions(version),
    ADD COLUMN tariff_version_id uuid REFERENCES pricing_policy_versions(id),
    ADD COLUMN input_hash text,
    ADD COLUMN retail_units bigint CHECK (retail_units IS NULL OR (retail_units >= 0 AND retail_units <= 1000000)),
    ADD COLUMN unit text CHECK (unit IS NULL OR unit = 'darkflow_token'),
    ADD COLUMN source_cost numeric(38,12),
    ADD COLUMN source_currency text,
    ADD COLUMN source_unit text,
    ADD COLUMN snapshot_schema_version integer;

CREATE INDEX task_price_quotes_user_created_idx
    ON task_price_quotes(user_id, created_at DESC, id);

-- DB-level referential integrity for approved_models(binding_id) preserving legacy DROP TABLE approved_models compatibility.
CREATE FUNCTION r115_require_approved_binding() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.binding_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM approved_models WHERE binding_id = NEW.binding_id
    ) THEN
        RAISE EXCEPTION 'binding_id % does not exist in approved_models', NEW.binding_id
            USING ERRCODE = '23503';
    END IF;
    RETURN NEW;
END
$$;

CREATE FUNCTION r115_protect_approved_binding() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' OR NEW.binding_id IS DISTINCT FROM OLD.binding_id THEN
        IF EXISTS (SELECT 1 FROM r115_tariff_heads WHERE binding_id = OLD.binding_id)
           OR EXISTS (SELECT 1 FROM pricing_policy_versions WHERE binding_id = OLD.binding_id)
           OR EXISTS (SELECT 1 FROM r115_tariff_previews WHERE binding_id = OLD.binding_id)
           OR EXISTS (SELECT 1 FROM r115_tariff_audit WHERE binding_id = OLD.binding_id)
           OR EXISTS (SELECT 1 FROM task_price_quotes WHERE binding_id = OLD.binding_id) THEN
            RAISE EXCEPTION 'approved_models binding_id % is referenced by R1-15 pricing records', OLD.binding_id
                USING ERRCODE = '23503';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER approved_models_r115_binding_protect
    BEFORE DELETE OR UPDATE OF binding_id ON approved_models
    FOR EACH ROW EXECUTE FUNCTION r115_protect_approved_binding();

DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY[
        'r115_tariff_heads',
        'pricing_policy_versions',
        'r115_tariff_previews',
        'r115_tariff_audit',
        'task_price_quotes'
    ] LOOP
        EXECUTE format(
            'CREATE TRIGGER %I BEFORE INSERT OR UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION r115_require_approved_binding()',
            t || '_r115_binding_fk', t
        );
    END LOOP;

    FOREACH t IN ARRAY ARRAY[
        'r115_tariff_previews',
        'r115_tariff_audit',
        'r115_admin_operations'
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

    FOREACH t IN ARRAY ARRAY['r115_tariff_heads', 'pricing_policy_versions'] LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC', t);
        IF to_regrole('elevenbot_app') IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app', t);
        END IF;
    END LOOP;

    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        GRANT SELECT, INSERT ON r115_tariff_heads TO elevenbot_app;
        GRANT UPDATE(revision, published_id, draft_id, updated_at) ON r115_tariff_heads TO elevenbot_app;
        GRANT SELECT, INSERT ON pricing_policy_versions TO elevenbot_app;
        GRANT UPDATE(state) ON pricing_policy_versions TO elevenbot_app;
    END IF;
END $$;
