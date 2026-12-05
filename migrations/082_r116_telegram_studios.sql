-- R1-16: Durable Telegram 4-studio drafts, bounded owned uploads, opaque callback handles,
-- idempotent confirmation receipts, and safe cancellation records.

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
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id),
    draft_id uuid REFERENCES r116_studio_drafts(id) ON DELETE SET NULL,
    field_name text NOT NULL,
    detected_mime text NOT NULL,
    byte_size integer NOT NULL CHECK (byte_size BETWEEN 1 AND 52428800),
    sha256 text NOT NULL,
    filename text NOT NULL DEFAULT 'upload',
    payload bytea NOT NULL CHECK (octet_length(payload) BETWEEN 1 AND 52428800),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours'
);

CREATE INDEX r116_studio_uploads_user_idx
    ON r116_studio_uploads(user_id, expires_at);

CREATE INDEX r116_studio_uploads_expires_idx
    ON r116_studio_uploads(expires_at);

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
        SELECT id FROM r116_studio_uploads
        WHERE expires_at <= now()
        ORDER BY expires_at ASC
        LIMIT v_lim
    )
    DELETE FROM r116_studio_uploads u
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

    FOREACH t IN ARRAY ARRAY['r116_studio_drafts', 'r116_studio_uploads', 'r116_callback_handles'] LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC', t);
        IF to_regrole('elevenbot_app') IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app', t);
        END IF;
    END LOOP;

    REVOKE ALL ON FUNCTION r116_cleanup_expired(integer) FROM PUBLIC;

    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON r116_studio_drafts TO elevenbot_app;
        GRANT SELECT, INSERT, DELETE ON r116_studio_uploads TO elevenbot_app;
        GRANT SELECT, INSERT, DELETE ON r116_callback_handles TO elevenbot_app;
        GRANT UPDATE(consumed_at, result_ref) ON r116_callback_handles TO elevenbot_app;
        GRANT EXECUTE ON FUNCTION r116_cleanup_expired(integer) TO elevenbot_app;
    END IF;
END $$;
