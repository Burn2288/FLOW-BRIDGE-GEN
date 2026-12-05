-- Additive R1-22 support policy, cross-transport cooldown state, report-only bans,
-- append-only ticket status events with DB-enforced closed-ticket lock, immutable EXIF-stripped
-- image attachments, and admin idempotency receipts.
-- Preserves all existing support_tickets, support_messages, and support_operator_replies rows.

-- 1. Support report policy heads & immutable version history (seeded rev-0: 300s / 5 min).
CREATE TABLE support_policy_heads (
    policy_key text PRIMARY KEY CHECK (policy_key = 'global'),
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    published_id uuid,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE support_policy_versions (
    id uuid PRIMARY KEY,
    policy_key text NOT NULL REFERENCES support_policy_heads(policy_key) CHECK (policy_key = 'global'),
    revision bigint NOT NULL CHECK (revision >= 0),
    state text NOT NULL CHECK (state IN ('published', 'superseded')),
    cooldown_seconds integer NOT NULL CHECK (cooldown_seconds BETWEEN 0 AND 86400 AND cooldown_seconds % 60 = 0),
    allowed_mime text[] NOT NULL DEFAULT ARRAY['image/jpeg', 'image/png', 'image/webp'],
    max_images integer NOT NULL DEFAULT 3 CHECK (max_images = 3),
    max_image_bytes bigint NOT NULL DEFAULT 5242880 CHECK (max_image_bytes = 5242880),
    max_request_bytes bigint NOT NULL DEFAULT 15728640 CHECK (max_request_bytes = 15728640),
    max_pixels bigint NOT NULL DEFAULT 20000000 CHECK (max_pixels = 20000000),
    actor_id uuid REFERENCES users(id),
    reason text NOT NULL DEFAULT '',
    rollback_of uuid REFERENCES support_policy_versions(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (policy_key, revision)
);

CREATE UNIQUE INDEX support_policy_versions_one_published
    ON support_policy_versions(policy_key) WHERE state = 'published';

CREATE INDEX support_policy_versions_history_idx
    ON support_policy_versions(policy_key, revision DESC, created_at DESC);

ALTER TABLE support_policy_heads
    ADD CONSTRAINT support_policy_heads_published_fk
        FOREIGN KEY (published_id) REFERENCES support_policy_versions(id);

CREATE FUNCTION r122_support_policy_versions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'support_policy_versions rows cannot be deleted';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.policy_key IS DISTINCT FROM OLD.policy_key
       OR NEW.revision IS DISTINCT FROM OLD.revision
       OR NEW.cooldown_seconds IS DISTINCT FROM OLD.cooldown_seconds
       OR NEW.allowed_mime IS DISTINCT FROM OLD.allowed_mime
       OR NEW.max_images IS DISTINCT FROM OLD.max_images
       OR NEW.max_image_bytes IS DISTINCT FROM OLD.max_image_bytes
       OR NEW.max_request_bytes IS DISTINCT FROM OLD.max_request_bytes
       OR NEW.max_pixels IS DISTINCT FROM OLD.max_pixels
       OR NEW.actor_id IS DISTINCT FROM OLD.actor_id
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.rollback_of IS DISTINCT FROM OLD.rollback_of
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'support_policy_versions content columns are immutable';
    END IF;
    IF OLD.state = 'published' AND NEW.state = 'superseded' THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'support_policy_versions rows are immutable';
END
$$;

CREATE TRIGGER support_policy_versions_r122_guard
    BEFORE UPDATE OR DELETE ON support_policy_versions
    FOR EACH ROW EXECUTE FUNCTION r122_support_policy_versions_guard();

INSERT INTO support_policy_heads(policy_key, revision) VALUES ('global', 0);

INSERT INTO support_policy_versions(
    id, policy_key, revision, state, cooldown_seconds, actor_id, reason
) VALUES (
    md5('r122-support-policy-seed:global:0')::uuid,
    'global',
    0,
    'published',
    300,
    NULL,
    'Initial seeded R1-D08 support cooldown policy (300s)'
);

UPDATE support_policy_heads
SET published_id = md5('r122-support-policy-seed:global:0')::uuid
WHERE policy_key = 'global';

-- 2. Cross-transport atomic per-user report cooldown state (keyed by internal user_id).
CREATE TABLE support_user_report_state (
    user_id uuid PRIMARY KEY REFERENCES users(id),
    last_create_at timestamptz NOT NULL,
    last_ticket_id uuid REFERENCES support_tickets(id),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- 3. Scoped report-only bans (NEVER touches users.blocked) + immutable audit log.
CREATE TABLE support_report_bans (
    user_id uuid PRIMARY KEY REFERENCES users(id),
    banned boolean NOT NULL DEFAULT false,
    scope text NOT NULL DEFAULT 'report_create' CHECK (scope = 'report_create'),
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    actor_id uuid REFERENCES users(id),
    reason text NOT NULL DEFAULT '',
    changed_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX support_report_bans_active_idx
    ON support_report_bans(banned, changed_at DESC, user_id);

CREATE TABLE support_report_ban_audit (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id),
    revision bigint NOT NULL CHECK (revision >= 1),
    before_banned boolean NOT NULL,
    after_banned boolean NOT NULL,
    scope text NOT NULL DEFAULT 'report_create' CHECK (scope = 'report_create'),
    actor_id uuid NOT NULL REFERENCES users(id),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 200),
    operation_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, revision)
);

CREATE INDEX support_report_ban_audit_user_idx
    ON support_report_ban_audit(user_id, revision DESC, created_at DESC);

-- 4. Additive status lifecycle projection on support_tickets + append-only status events.
ALTER TABLE support_tickets
    DROP CONSTRAINT IF EXISTS support_tickets_status_check;

ALTER TABLE support_tickets
    ADD CONSTRAINT support_tickets_status_check CHECK (status IN ('open', 'closed'));

ALTER TABLE support_tickets
    ADD COLUMN status_revision bigint NOT NULL DEFAULT 0 CHECK (status_revision >= 0),
    ADD COLUMN closed_at timestamptz,
    ADD COLUMN closed_by uuid REFERENCES users(id),
    ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();

DROP TRIGGER IF EXISTS support_tickets_immutable ON support_tickets;

CREATE FUNCTION r122_support_tickets_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'immutable ledger';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.owner_id IS DISTINCT FROM OLD.owner_id
       OR NEW.request_id IS DISTINCT FROM OLD.request_id
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'immutable ledger';
    END IF;
    IF NEW.status_revision < OLD.status_revision THEN
        RAISE EXCEPTION 'support ticket status revision cannot decrease';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status AND NEW.status_revision <= OLD.status_revision THEN
        RAISE EXCEPTION 'support ticket status change requires revision increment';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER support_tickets_immutable
    BEFORE UPDATE OR DELETE ON support_tickets
    FOR EACH ROW EXECUTE FUNCTION r122_support_tickets_guard();

CREATE TABLE support_ticket_status_events (
    id uuid PRIMARY KEY,
    ticket_id uuid NOT NULL REFERENCES support_tickets(id),
    revision bigint NOT NULL CHECK (revision >= 1),
    status text NOT NULL CHECK (status IN ('open', 'closed')),
    actor_id uuid NOT NULL REFERENCES users(id),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 200),
    operation_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (ticket_id, revision)
);

CREATE UNIQUE INDEX support_ticket_status_events_actor_op_uq
    ON support_ticket_status_events(actor_id, operation_id) WHERE operation_id IS NOT NULL;

CREATE INDEX support_ticket_status_events_ticket_idx
    ON support_ticket_status_events(ticket_id, revision DESC, created_at DESC);

-- Allow empty body ONLY when accompanied by 1..3 attached images (enforced by deferred constraint trigger).
ALTER TABLE support_messages
    DROP CONSTRAINT IF EXISTS support_messages_body_check;

ALTER TABLE support_messages
    ADD CONSTRAINT support_messages_body_check
        CHECK (char_length(body) BETWEEN 0 AND 2000 AND octet_length(body) <= 8000);

-- DB-level atomic close/send race isolation: reject inserts on closed tickets even in raw SQL.
CREATE FUNCTION r122_require_open_ticket() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    t_status text;
BEGIN
    SELECT status INTO t_status FROM support_tickets WHERE id = NEW.ticket_id FOR SHARE;
    IF t_status IS NULL THEN
        RAISE EXCEPTION 'NOT_FOUND: support ticket does not exist'
            USING ERRCODE = 'foreign_key_violation';
    END IF;
    IF t_status = 'closed' THEN
        RAISE EXCEPTION 'TICKET_CLOSED: cannot write to closed support ticket'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER support_messages_require_open_ticket
    BEFORE INSERT ON support_messages
    FOR EACH ROW EXECUTE FUNCTION r122_require_open_ticket();

CREATE TRIGGER support_operator_replies_require_open_ticket
    BEFORE INSERT ON support_operator_replies
    FOR EACH ROW EXECUTE FUNCTION r122_require_open_ticket();

-- 5. Immutable EXIF-stripped image attachments (1..3 per message, <= 5 MiB each, <= 15 MiB total, <= 20 MP).
CREATE TABLE support_attachments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES users(id),
    ticket_id uuid REFERENCES support_tickets(id),
    message_id uuid REFERENCES support_messages(id),
    ordinal integer CHECK (ordinal IS NULL OR ordinal BETWEEN 0 AND 2),
    state text NOT NULL DEFAULT 'staged' CHECK (state IN ('staged', 'attached', 'expired')),
    mime_type text NOT NULL CHECK (mime_type IN ('image/jpeg', 'image/png', 'image/webp')),
    byte_size bigint NOT NULL CHECK (byte_size BETWEEN 1 AND 5242880),
    width integer NOT NULL CHECK (width > 0),
    height integer NOT NULL CHECK (height > 0),
    sha256 text NOT NULL,
    filename text NOT NULL DEFAULT '',
    payload bytea NOT NULL CHECK (octet_length(payload) = byte_size),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '1 hour',
    attached_at timestamptz,
    CHECK ((width::bigint * height::bigint) <= 20000000),
    CHECK (
        (state = 'staged' AND ticket_id IS NULL AND message_id IS NULL AND ordinal IS NULL AND attached_at IS NULL)
        OR (state = 'attached' AND ticket_id IS NOT NULL AND message_id IS NOT NULL AND ordinal IS NOT NULL AND attached_at IS NOT NULL)
        OR (state = 'expired' AND ticket_id IS NULL AND message_id IS NULL AND ordinal IS NULL)
    )
);

CREATE UNIQUE INDEX support_attachments_message_ordinal_uq
    ON support_attachments(message_id, ordinal) WHERE message_id IS NOT NULL;

CREATE INDEX support_attachments_ticket_idx
    ON support_attachments(ticket_id, message_id, ordinal) WHERE ticket_id IS NOT NULL;

CREATE INDEX support_attachments_owner_state_idx
    ON support_attachments(owner_id, state, created_at DESC);

CREATE FUNCTION r122_support_attachments_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    msg_count integer;
    msg_bytes bigint;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'support_attachments rows cannot be deleted';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.owner_id IS DISTINCT FROM OLD.owner_id
       OR NEW.mime_type IS DISTINCT FROM OLD.mime_type
       OR NEW.byte_size IS DISTINCT FROM OLD.byte_size
       OR NEW.width IS DISTINCT FROM OLD.width
       OR NEW.height IS DISTINCT FROM OLD.height
       OR NEW.sha256 IS DISTINCT FROM OLD.sha256
       OR NEW.filename IS DISTINCT FROM OLD.filename
       OR NEW.payload IS DISTINCT FROM OLD.payload
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.expires_at IS DISTINCT FROM OLD.expires_at THEN
        RAISE EXCEPTION 'support_attachments content columns are immutable';
    END IF;
    IF OLD.state IN ('attached', 'expired') THEN
        RAISE EXCEPTION 'attached or expired support_attachments rows are immutable';
    END IF;
    IF NEW.state = 'attached' THEN
        IF NOT EXISTS (
            SELECT 1 FROM support_tickets t
            JOIN support_messages m ON m.ticket_id = t.id
            WHERE t.id = NEW.ticket_id AND m.id = NEW.message_id AND t.owner_id = NEW.owner_id
        ) THEN
            RAISE EXCEPTION 'support attachment ticket/message owner mismatch'
                USING ERRCODE = 'foreign_key_violation';
        END IF;
        SELECT count(*), coalesce(sum(byte_size), 0)
          INTO msg_count, msg_bytes
          FROM support_attachments
         WHERE message_id = NEW.message_id AND state = 'attached' AND id <> NEW.id;
        IF msg_count >= 3 THEN
            RAISE EXCEPTION 'support message attachment count exceeds limit 3'
                USING ERRCODE = 'check_violation';
        END IF;
        IF msg_bytes + NEW.byte_size > 15728640 THEN
            RAISE EXCEPTION 'support message attachment total size exceeds 15 MiB'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.state <> 'expired' THEN
        RAISE EXCEPTION 'invalid support_attachments state transition';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER support_attachments_r122_guard
    BEFORE UPDATE OR DELETE ON support_attachments
    FOR EACH ROW EXECUTE FUNCTION r122_support_attachments_guard();

CREATE FUNCTION r122_support_message_has_content() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF char_length(btrim(NEW.body)) = 0
       AND NOT EXISTS (
           SELECT 1 FROM support_attachments a
           WHERE a.message_id = NEW.id AND a.state = 'attached'
       ) THEN
        RAISE EXCEPTION 'support message requires non-empty text or at least one attachment'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER support_messages_require_content
    AFTER INSERT ON support_messages
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION r122_support_message_has_content();

-- 6. Immutable admin idempotency receipts.
CREATE TABLE support_admin_operations (
    actor_id uuid NOT NULL REFERENCES users(id),
    operation_id uuid NOT NULL,
    request_hash text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (actor_id, operation_id)
);

-- 7. Immutability triggers and least-privilege grants.
DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY[
        'support_report_ban_audit',
        'support_ticket_status_events',
        'support_admin_operations'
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

    FOREACH t IN ARRAY ARRAY[
        'support_policy_heads',
        'support_policy_versions',
        'support_user_report_state',
        'support_report_bans',
        'support_attachments'
    ] LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC', t);
        IF to_regrole('elevenbot_app') IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app', t);
        END IF;
    END LOOP;

    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        GRANT SELECT ON support_policy_heads TO elevenbot_app;
        GRANT UPDATE(revision, published_id, updated_at) ON support_policy_heads TO elevenbot_app;
        GRANT SELECT, INSERT ON support_policy_versions TO elevenbot_app;
        GRANT UPDATE(state) ON support_policy_versions TO elevenbot_app;
        GRANT SELECT, INSERT ON support_user_report_state TO elevenbot_app;
        GRANT UPDATE(last_create_at, last_ticket_id, updated_at) ON support_user_report_state TO elevenbot_app;
        GRANT SELECT, INSERT ON support_report_bans TO elevenbot_app;
        GRANT UPDATE(banned, revision, actor_id, reason, changed_at) ON support_report_bans TO elevenbot_app;
        GRANT SELECT, INSERT ON support_attachments TO elevenbot_app;
        GRANT UPDATE(ticket_id, message_id, ordinal, state, attached_at) ON support_attachments TO elevenbot_app;
        GRANT UPDATE(status, status_revision, closed_at, closed_by, updated_at) ON support_tickets TO elevenbot_app;
    END IF;
END $$;
