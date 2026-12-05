-- Additive R1-14 canonical model bindings, versioned capabilities, studio/route switches, and immutable job snapshots.
-- Preserves all existing approved_models, model_capability_versions, provider_registry_heads, and financial tables.

ALTER TABLE approved_models
    ADD COLUMN binding_id uuid NOT NULL DEFAULT gen_random_uuid(),
    ADD COLUMN category text NOT NULL DEFAULT 'image' CHECK (category IN ('image','video','audio','music','chat')),
    ADD COLUMN provider_config_version uuid REFERENCES provider_config_versions(id),
    ADD COLUMN capability_revision bigint NOT NULL DEFAULT 0 CHECK (capability_revision >= 0),
    ADD COLUMN capability_draft_id uuid;

UPDATE approved_models
SET binding_id = md5('r114-binding:' || provider || ':' || model_id || ':' || operation)::uuid,
    category = CASE operation
        WHEN 'images.generate' THEN 'image'
        WHEN 'video' THEN 'video'
        WHEN 'audio.speech' THEN 'audio'
        WHEN 'audio.generate' THEN 'music'
        WHEN 'chat' THEN 'chat'
        ELSE 'image'
    END;

ALTER TABLE approved_models
    ADD CONSTRAINT approved_models_binding_id_key UNIQUE (binding_id);

CREATE INDEX approved_models_category_binding_idx
    ON approved_models(category, binding_id);

CREATE FUNCTION r114_approved_models_defaults() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.category = 'image' AND NEW.operation <> 'images.generate' THEN
        NEW.category := CASE NEW.operation
            WHEN 'video' THEN 'video'
            WHEN 'audio.speech' THEN 'audio'
            WHEN 'audio.generate' THEN 'music'
            WHEN 'chat' THEN 'chat'
            ELSE 'image'
        END;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER approved_models_r114_defaults
    BEFORE INSERT ON approved_models
    FOR EACH ROW EXECUTE FUNCTION r114_approved_models_defaults();

-- Extend model_capability_versions additively while preserving published boolean and model_capability_one_published.
ALTER TABLE model_capability_versions
    ADD COLUMN revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    ADD COLUMN state text NOT NULL DEFAULT 'published' CHECK (state IN ('draft','published','superseded','discarded')),
    ADD COLUMN actor_id uuid REFERENCES users(id),
    ADD COLUMN reason text NOT NULL DEFAULT '',
    ADD COLUMN source_version uuid,
    ADD COLUMN schema_hash text;

UPDATE model_capability_versions
SET state = CASE WHEN published THEN 'published' ELSE 'draft' END;

ALTER TABLE model_capability_versions
    ADD CONSTRAINT model_capability_versions_version_key UNIQUE (version);

CREATE INDEX model_capability_versions_history_idx
    ON model_capability_versions(provider, model_id, operation, revision DESC, created_at DESC);

ALTER TABLE approved_models
    ADD CONSTRAINT approved_models_capability_draft_fk
    FOREIGN KEY (capability_draft_id) REFERENCES model_capability_versions(version);

CREATE FUNCTION r114_model_capability_versions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'model_capability_versions rows cannot be deleted';
    END IF;
    IF NEW.provider IS DISTINCT FROM OLD.provider
       OR NEW.model_id IS DISTINCT FROM OLD.model_id
       OR NEW.operation IS DISTINCT FROM OLD.operation
       OR NEW.version IS DISTINCT FROM OLD.version
       OR NEW.schema IS DISTINCT FROM OLD.schema
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.revision IS DISTINCT FROM OLD.revision
       OR NEW.actor_id IS DISTINCT FROM OLD.actor_id
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.source_version IS DISTINCT FROM OLD.source_version
       OR NEW.schema_hash IS DISTINCT FROM OLD.schema_hash THEN
        RAISE EXCEPTION 'model_capability_versions content columns are immutable';
    END IF;
    IF OLD.state IN ('published', 'superseded', 'discarded') THEN
        IF OLD.state = 'published' AND OLD.published = true
           AND NEW.state = 'superseded' AND NEW.published = false THEN
            RETURN NEW;
        END IF;
        RAISE EXCEPTION 'published or historical model_capability_versions rows are immutable';
    END IF;
    IF OLD.state = 'draft' AND NEW.state NOT IN ('published', 'discarded') THEN
        RAISE EXCEPTION 'invalid model_capability_versions state transition';
    END IF;
    IF NEW.state = 'published' AND NEW.published IS DISTINCT FROM true THEN
        RAISE EXCEPTION 'published capability version must set published=true';
    END IF;
    IF NEW.state <> 'published' AND NEW.published IS DISTINCT FROM false THEN
        RAISE EXCEPTION 'non-published capability version must set published=false';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER model_capability_versions_r114_guard
    BEFORE UPDATE OR DELETE ON model_capability_versions
    FOR EACH ROW EXECUTE FUNCTION r114_model_capability_versions_guard();

-- Immutable capability previews and append-only audit log.
CREATE TABLE r114_capability_previews (
    id uuid PRIMARY KEY,
    binding_id uuid NOT NULL,
    provider text NOT NULL,
    model_id text NOT NULL,
    operation text NOT NULL,
    version_id uuid NOT NULL REFERENCES model_capability_versions(version),
    head_revision bigint NOT NULL CHECK (head_revision >= 0),
    fingerprint text NOT NULL,
    actor_id uuid NOT NULL REFERENCES users(id),
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '10 minutes'
);

CREATE TABLE r114_capability_audit (
    id uuid PRIMARY KEY,
    binding_id uuid NOT NULL,
    provider text NOT NULL,
    model_id text NOT NULL,
    operation text NOT NULL,
    revision bigint NOT NULL CHECK (revision >= 0),
    version_id uuid REFERENCES model_capability_versions(version),
    actor_id uuid NOT NULL REFERENCES users(id),
    action text NOT NULL,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX r114_capability_audit_history_idx
    ON r114_capability_audit(binding_id, revision DESC, created_at DESC);

-- Canonical studio switches and versioned category routing.
CREATE TABLE r114_studio_route_heads (
    category text PRIMARY KEY CHECK (category IN ('image','video','audio','music')),
    enabled boolean NOT NULL DEFAULT true,
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    published_id uuid,
    draft_id uuid,
    updated_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO r114_studio_route_heads(category) VALUES
    ('image'),
    ('video'),
    ('audio'),
    ('music');

CREATE TABLE generation_route_versions (
    id uuid PRIMARY KEY,
    category text NOT NULL REFERENCES r114_studio_route_heads(category) CHECK (category IN ('image','video','audio','music')),
    revision bigint NOT NULL CHECK (revision >= 0),
    state text NOT NULL CHECK (state IN ('draft','published','superseded','discarded')),
    enabled boolean NOT NULL DEFAULT true,
    selection_policy text NOT NULL DEFAULT 'deterministic_priority' CHECK (selection_policy IN ('deterministic_priority','explicit_user_choice')),
    bindings jsonb NOT NULL DEFAULT '[]'::jsonb,
    allow_paid_fallback_after_unknown boolean NOT NULL DEFAULT false CHECK (allow_paid_fallback_after_unknown = false),
    actor_id uuid NOT NULL REFERENCES users(id),
    reason text NOT NULL DEFAULT '',
    source_version uuid REFERENCES generation_route_versions(id),
    config_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX generation_route_one_published
    ON generation_route_versions(category) WHERE state = 'published';

CREATE INDEX generation_route_versions_history_idx
    ON generation_route_versions(category, revision DESC, created_at DESC);

ALTER TABLE r114_studio_route_heads
    ADD CONSTRAINT r114_studio_route_heads_published_fk FOREIGN KEY (published_id) REFERENCES generation_route_versions(id),
    ADD CONSTRAINT r114_studio_route_heads_draft_fk FOREIGN KEY (draft_id) REFERENCES generation_route_versions(id);

CREATE FUNCTION r114_generation_route_versions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'generation_route_versions rows cannot be deleted';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.category IS DISTINCT FROM OLD.category
       OR NEW.revision IS DISTINCT FROM OLD.revision
       OR NEW.enabled IS DISTINCT FROM OLD.enabled
       OR NEW.selection_policy IS DISTINCT FROM OLD.selection_policy
       OR NEW.bindings IS DISTINCT FROM OLD.bindings
       OR NEW.allow_paid_fallback_after_unknown IS DISTINCT FROM OLD.allow_paid_fallback_after_unknown
       OR NEW.actor_id IS DISTINCT FROM OLD.actor_id
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.source_version IS DISTINCT FROM OLD.source_version
       OR NEW.config_hash IS DISTINCT FROM OLD.config_hash
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'generation_route_versions content columns are immutable';
    END IF;
    IF OLD.state IN ('published', 'superseded', 'discarded') THEN
        IF OLD.state = 'published' AND NEW.state = 'superseded' THEN
            RETURN NEW;
        END IF;
        RAISE EXCEPTION 'published or historical generation_route_versions rows are immutable';
    END IF;
    IF OLD.state = 'draft' AND NEW.state NOT IN ('published', 'discarded') THEN
        RAISE EXCEPTION 'invalid generation_route_versions state transition';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER generation_route_versions_r114_guard
    BEFORE UPDATE OR DELETE ON generation_route_versions
    FOR EACH ROW EXECUTE FUNCTION r114_generation_route_versions_guard();

-- Immutable route previews, route audit log, admin idempotency receipts, and pinned job snapshots.
CREATE TABLE r114_route_previews (
    id uuid PRIMARY KEY,
    category text NOT NULL REFERENCES r114_studio_route_heads(category),
    version_id uuid NOT NULL REFERENCES generation_route_versions(id),
    head_revision bigint NOT NULL CHECK (head_revision >= 0),
    fingerprint text NOT NULL,
    actor_id uuid NOT NULL REFERENCES users(id),
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '10 minutes'
);

CREATE TABLE r114_route_audit (
    id uuid PRIMARY KEY,
    category text NOT NULL REFERENCES r114_studio_route_heads(category),
    revision bigint NOT NULL CHECK (revision >= 0),
    version_id uuid REFERENCES generation_route_versions(id),
    actor_id uuid NOT NULL REFERENCES users(id),
    action text NOT NULL,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX r114_route_audit_history_idx
    ON r114_route_audit(category, revision DESC, created_at DESC);

CREATE TABLE r114_admin_operations (
    actor_id uuid NOT NULL REFERENCES users(id),
    operation_id uuid NOT NULL,
    request_hash text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (actor_id, operation_id)
);

CREATE TABLE r114_job_snapshots (
    quote_id uuid PRIMARY KEY REFERENCES task_price_quotes(id),
    binding_id uuid,
    provider text NOT NULL,
    model_id text NOT NULL,
    operation text NOT NULL,
    category text,
    route_id uuid REFERENCES generation_route_versions(id),
    route_revision bigint,
    provider_config_version uuid REFERENCES provider_config_versions(id),
    capability_version uuid REFERENCES model_capability_versions(version),
    capability_schema jsonb,
    normalized_inputs jsonb NOT NULL,
    selection_reason text,
    pinned_at timestamptz NOT NULL DEFAULT now()
);

DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY[
        'r114_capability_previews',
        'r114_capability_audit',
        'r114_route_previews',
        'r114_route_audit',
        'r114_admin_operations',
        'r114_job_snapshots'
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

    FOREACH t IN ARRAY ARRAY['r114_studio_route_heads', 'generation_route_versions'] LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC', t);
        IF to_regrole('elevenbot_app') IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app', t);
        END IF;
    END LOOP;

    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        GRANT SELECT ON r114_studio_route_heads TO elevenbot_app;
        GRANT UPDATE(enabled, revision, published_id, draft_id, updated_at) ON r114_studio_route_heads TO elevenbot_app;
        GRANT SELECT, INSERT ON generation_route_versions TO elevenbot_app;
        GRANT UPDATE(state) ON generation_route_versions TO elevenbot_app;
        REVOKE ALL ON model_capability_versions FROM elevenbot_app;
        GRANT SELECT, INSERT ON model_capability_versions TO elevenbot_app;
        GRANT UPDATE(published, state) ON model_capability_versions TO elevenbot_app;
        GRANT UPDATE(capability_revision, capability_draft_id, provider_config_version) ON approved_models TO elevenbot_app;
    END IF;
END $$;
