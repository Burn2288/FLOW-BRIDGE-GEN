-- R1-16 + DW02-A03: Unified owned_uploads authority (DATA_MODEL.md:297), durable Telegram
-- 4-studio drafts, thin staging-link r116_studio_uploads, opaque callback handles,
-- idempotent confirmation receipts, and safe cancellation records.

CREATE TABLE owned_uploads (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES users(id),
    purpose text NOT NULL CHECK (purpose IN ('generation', 'support', 'campaign')),
    storage_key text NOT NULL UNIQUE,
    mime text NOT NULL,
    size bigint NOT NULL CHECK (size BETWEEN 1 AND 52428800),
    sha256 text NOT NULL,
    width integer CHECK (width IS NULL OR width > 0),
    height integer CHECK (height IS NULL OR height > 0),
    filename text NOT NULL DEFAULT 'upload',
    payload bytea NOT NULL CHECK (octet_length(payload) = size),
    state text NOT NULL DEFAULT 'staged' CHECK (state IN ('staged', 'attached', 'expired')),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '1 hour',
    deleted_at timestamptz,
    CHECK (
        (purpose <> 'support')
        OR (
            mime IN ('image/jpeg', 'image/png', 'image/webp')
            AND size <= 5242880
            AND width IS NOT NULL AND height IS NOT NULL
            AND (width::bigint * height::bigint) <= 20000000
        )
    )
);

CREATE INDEX owned_uploads_owner_state_idx
    ON owned_uploads(owner_id, state, created_at DESC);

CREATE INDEX owned_uploads_staged_expires_idx
    ON owned_uploads(expires_at) WHERE state = 'staged';

CREATE FUNCTION owned_uploads_r1_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.purpose = 'generation' AND OLD.state = 'staged' AND OLD.expires_at <= now() THEN
            RETURN OLD;
        END IF;
        RAISE EXCEPTION 'owned_uploads row cannot be deleted (purpose=%, state=%)', OLD.purpose, OLD.state;
    END IF;

    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.owner_id IS DISTINCT FROM OLD.owner_id
       OR NEW.purpose IS DISTINCT FROM OLD.purpose
       OR NEW.storage_key IS DISTINCT FROM OLD.storage_key
       OR NEW.mime IS DISTINCT FROM OLD.mime
       OR NEW.size IS DISTINCT FROM OLD.size
       OR NEW.sha256 IS DISTINCT FROM OLD.sha256
       OR NEW.width IS DISTINCT FROM OLD.width
       OR NEW.height IS DISTINCT FROM OLD.height
       OR NEW.filename IS DISTINCT FROM OLD.filename
       OR NEW.payload IS DISTINCT FROM OLD.payload
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.expires_at IS DISTINCT FROM OLD.expires_at THEN
        RAISE EXCEPTION 'owned_uploads content and identity columns are immutable';
    END IF;

    IF OLD.state <> 'staged' THEN
        RAISE EXCEPTION 'owned_uploads row is terminal once attached or expired (state=%)', OLD.state;
    END IF;

    IF NEW.state NOT IN ('attached', 'expired') THEN
        RAISE EXCEPTION 'invalid owned_uploads state transition: % -> %', OLD.state, NEW.state;
    END IF;

    IF NEW.state = 'attached' AND NEW.deleted_at IS NOT NULL THEN
        RAISE EXCEPTION 'attached owned_uploads cannot set deleted_at';
    END IF;

    RETURN NEW;
END
$$;

CREATE TRIGGER owned_uploads_r1_guard
    BEFORE UPDATE OR DELETE ON owned_uploads
    FOR EACH ROW EXECUTE FUNCTION owned_uploads_r1_guard();

CREATE TABLE r116_studio_drafts (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id),
    category text NOT NULL CHECK (category IN ('image', 'video', 'audio', 'music')),
    binding_id uuid,
    capability_version uuid,
    prompt text NOT NULL DEFAULT '',
    params jsonb NOT NULL DEFAULT '{}'::jsonb,
    uploads jsonb NOT NULL DEFAULT '[]'::jsonb,
    active_field text,
    active_quote_id uuid REFERENCES task_price_quotes(id),
    revision bigint NOT NULL DEFAULT 1 CHECK (revision >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours',
    UNIQUE (user_id, category)
);

CREATE INDEX r116_studio_drafts_active_idx
    ON r116_studio_drafts(user_id, updated_at DESC);

CREATE INDEX r116_studio_drafts_expires_idx
    ON r116_studio_drafts(expires_at);

CREATE TABLE r116_studio_uploads (
    upload_id uuid PRIMARY KEY REFERENCES owned_uploads(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users(id),
    draft_id uuid REFERENCES r116_studio_drafts(id) ON DELETE SET NULL,
    field_name text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX r116_studio_uploads_user_idx
    ON r116_studio_uploads(user_id, created_at DESC);

CREATE FUNCTION r116_studio_uploads_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_owner uuid;
    v_purpose text;
BEGIN
    SELECT owner_id, purpose INTO v_owner, v_purpose
    FROM owned_uploads
    WHERE id = NEW.upload_id;

    IF v_owner IS NULL OR v_owner <> NEW.user_id OR v_purpose <> 'generation' THEN
        RAISE EXCEPTION 'r116_studio_uploads requires owned_uploads with matching owner_id and purpose=generation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER r116_studio_uploads_guard
    BEFORE INSERT OR UPDATE ON r116_studio_uploads
    FOR EACH ROW EXECUTE FUNCTION r116_studio_uploads_guard();

CREATE TABLE r116_callback_handles (
    token text PRIMARY KEY CHECK (length(token) BETWEEN 16 AND 60),
    user_id uuid NOT NULL REFERENCES users(id),
    chat_id bigint NOT NULL,
    screen text NOT NULL,
    action text NOT NULL,
    mutation boolean NOT NULL DEFAULT false,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    expected_revision bigint,
    idempotency_key uuid,
    consumed_at timestamptz,
    result_ref jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours'
);

CREATE INDEX r116_callback_handles_user_exp_idx
    ON r116_callback_handles(user_id, expires_at);

CREATE INDEX r116_callback_handles_expires_idx
    ON r116_callback_handles(expires_at);

CREATE TABLE r116_confirm_receipts (
    user_id uuid NOT NULL REFERENCES users(id),
    quote_id uuid NOT NULL REFERENCES task_price_quotes(id),
    idempotency_key uuid NOT NULL,
    category text NOT NULL CHECK (category IN ('image', 'video', 'audio', 'music')),
    job_ref text NOT NULL,
    binding_id uuid,
    model_title text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, quote_id),
    UNIQUE (user_id, idempotency_key)
);

CREATE TABLE r116_job_cancellations (
    quote_id uuid PRIMARY KEY REFERENCES task_price_quotes(id),
    user_id uuid NOT NULL REFERENCES users(id),
    category text NOT NULL CHECK (category IN ('image', 'video', 'audio', 'music')),
    released boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION r116_cleanup_expired(p_limit integer DEFAULT 500) RETURNS integer LANGUAGE plpgsql AS $$
DECLARE
    v_lim integer := LEAST(GREATEST(COALESCE(p_limit, 500), 1), 5000);
    v_total integer := 0;
    v_part integer := 0;
BEGIN
    WITH doomed AS (
        SELECT token FROM r116_callback_handles
        WHERE expires_at <= now()
        ORDER BY expires_at ASC
        LIMIT v_lim
    )
    DELETE FROM r116_callback_handles h
    USING doomed d
    WHERE h.token = d.token;
    GET DIAGNOSTICS v_part = ROW_COUNT;
    v_total := v_total + v_part;

    WITH doomed AS (
        SELECT id FROM owned_uploads
        WHERE purpose = 'generation' AND state = 'staged' AND expires_at <= now()
        ORDER BY expires_at ASC
        LIMIT v_lim
    )
    DELETE FROM owned_uploads u
    USING doomed d
    WHERE u.id = d.id;
    GET DIAGNOSTICS v_part = ROW_COUNT;
    v_total := v_total + v_part;

    WITH doomed AS (
        SELECT id FROM r116_studio_drafts
        WHERE expires_at <= now()
        ORDER BY expires_at ASC
        LIMIT v_lim
    )
    DELETE FROM r116_studio_drafts s
    USING doomed d
    WHERE s.id = d.id;
    GET DIAGNOSTICS v_part = ROW_COUNT;
    v_total := v_total + v_part;

    RETURN v_total;
END
$$;

DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY['r116_confirm_receipts', 'r116_job_cancellations'] LOOP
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

    FOREACH t IN ARRAY ARRAY['owned_uploads', 'r116_studio_drafts', 'r116_studio_uploads', 'r116_callback_handles'] LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC', t);
        IF to_regrole('elevenbot_app') IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app', t);
        END IF;
    END LOOP;

    REVOKE ALL ON FUNCTION r116_cleanup_expired(integer) FROM PUBLIC;

    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        GRANT SELECT, INSERT, DELETE ON owned_uploads TO elevenbot_app;
        GRANT UPDATE(state, deleted_at) ON owned_uploads TO elevenbot_app;
        GRANT SELECT, INSERT, UPDATE, DELETE ON r116_studio_drafts TO elevenbot_app;
        GRANT SELECT, INSERT, DELETE ON r116_studio_uploads TO elevenbot_app;
        GRANT SELECT, INSERT, DELETE ON r116_callback_handles TO elevenbot_app;
        GRANT UPDATE(consumed_at, result_ref) ON r116_callback_handles TO elevenbot_app;
        GRANT EXECUTE ON FUNCTION r116_cleanup_expired(integer) TO elevenbot_app;
    END IF;
END $$;
