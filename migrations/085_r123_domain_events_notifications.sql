-- Additive R1-23 Canonical Domain Events, Notification Routing, Outbox, and Delivery Lifecycle schema.
-- Strictly additive: seeds notification_route_heads rev-0 (no routes configured) and empty approved test targets.
-- Preserves all migrations 001..084 and enforces least-privilege grants for elevenbot_app.

-- 1. Canonical immutable domain events (shared seam for R1-23 notifications & R1-20 manual credit).
CREATE TABLE domain_events (
    id uuid PRIMARY KEY,
    event_type text NOT NULL CHECK (event_type IN (
        'finance.topup.credited',
        'finance.manual.credited',
        'payment.failed',
        'payment.reconciliation_required',
        'generation.succeeded',
        'generation.failed',
        'generation.uncertain',
        'support.ticket_created',
        'support.reply_recorded',
        'operations.delivery_failed'
    )),
    kind text CHECK (kind IS NULL OR kind IN ('image', 'video', 'audio', 'music')),
    selector_key text GENERATED ALWAYS AS (event_type || ':' || COALESCE(kind, '')) STORED,
    aggregate_type text NOT NULL CHECK (char_length(btrim(aggregate_type)) BETWEEN 1 AND 64),
    aggregate_id text NOT NULL CHECK (char_length(btrim(aggregate_id)) BETWEEN 1 AND 128),
    aggregate_revision bigint CHECK (aggregate_revision IS NULL OR aggregate_revision >= 0),
    source_key text NOT NULL UNIQUE CHECK (char_length(btrim(source_key)) BETWEEN 1 AND 256),
    user_id uuid REFERENCES users(id),
    actor_id uuid REFERENCES users(id),
    request_id uuid,
    channel text NOT NULL DEFAULT 'server' CHECK (char_length(btrim(channel)) BETWEEN 1 AND 32),
    schema_version integer NOT NULL DEFAULT 1 CHECK (schema_version >= 1),
    safe_payload jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(safe_payload) = 'object'),
    financial_ledger_id uuid REFERENCES ledger(id) DEFERRABLE INITIALLY DEFERRED,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    CHECK (
        (event_type IN ('generation.succeeded', 'generation.failed', 'generation.uncertain') AND kind IS NOT NULL)
        OR (event_type NOT IN ('generation.succeeded', 'generation.failed', 'generation.uncertain') AND kind IS NULL)
    )
);

CREATE UNIQUE INDEX domain_events_aggregate_rev_uq
    ON domain_events(aggregate_type, aggregate_id, event_type, aggregate_revision)
    WHERE aggregate_revision IS NOT NULL;

CREATE INDEX domain_events_type_occurred_idx
    ON domain_events(event_type, occurred_at DESC, id DESC);

CREATE INDEX domain_events_user_idx
    ON domain_events(user_id, occurred_at DESC)
    WHERE user_id IS NOT NULL;

-- 2. Singleton notification route head (rev-0 baseline, no routes configured).
CREATE TABLE notification_route_heads (
    id text PRIMARY KEY CHECK (id = 'default'),
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 200),
    updated_by uuid REFERENCES users(id),
    updated_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO notification_route_heads(id, revision, reason, updated_by)
VALUES ('default', 0, 'Initial baseline (no routes configured)', NULL);

CREATE FUNCTION r123_notification_route_heads_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'notification_route_heads cannot be deleted'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.revision < OLD.revision THEN
        RAISE EXCEPTION 'notification_route_heads revision cannot decrease'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER notification_route_heads_r123_guard
    BEFORE UPDATE OR DELETE ON notification_route_heads
    FOR EACH ROW EXECUTE FUNCTION r123_notification_route_heads_guard();

-- 3. Versioned notification routes (excludes finance.manual.credited from admin group routes).
CREATE TABLE notification_route_versions (
    id uuid PRIMARY KEY,
    revision bigint NOT NULL CHECK (revision > 0),
    event_family text NOT NULL CHECK (event_family IN (
        '__default__',
        'finance.topup.credited',
        'payment.failed',
        'payment.reconciliation_required',
        'generation.succeeded',
        'generation.failed',
        'generation.uncertain',
        'support.ticket_created',
        'support.reply_recorded',
        'operations.delivery_failed'
    )),
    kind text CHECK (kind IS NULL OR kind IN ('image', 'video', 'audio', 'music')),
    selector_key text GENERATED ALWAYS AS (event_family || ':' || COALESCE(kind, '')) STORED,
    is_default boolean NOT NULL DEFAULT false,
    enabled boolean NOT NULL DEFAULT false,
    group_id bigint CHECK (group_id IS NULL OR group_id < 0),
    thread_id integer CHECK (thread_id IS NULL OR thread_id > 0),
    state text NOT NULL CHECK (state IN ('published', 'superseded', 'disabled', 'archived')),
    supersedes_id uuid REFERENCES notification_route_versions(id),
    rollback_of uuid REFERENCES notification_route_versions(id),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 200),
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz,
    CHECK ((event_family = '__default__') = is_default),
    CHECK (thread_id IS NULL OR group_id IS NOT NULL),
    CHECK (NOT enabled OR group_id IS NOT NULL),
    CHECK (state <> 'disabled' OR NOT enabled),
    CHECK (
        (event_family IN ('generation.succeeded', 'generation.failed', 'generation.uncertain') AND kind IS NOT NULL)
        OR (event_family NOT IN ('generation.succeeded', 'generation.failed', 'generation.uncertain') AND kind IS NULL)
    )
);

CREATE UNIQUE INDEX notification_route_versions_published_selector_uq
    ON notification_route_versions(selector_key)
    WHERE state = 'published';

CREATE INDEX notification_route_versions_rev_idx
    ON notification_route_versions(revision DESC, event_family, kind);

CREATE FUNCTION r123_notification_route_versions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'notification_route_versions cannot be deleted'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.revision IS DISTINCT FROM OLD.revision
       OR NEW.event_family IS DISTINCT FROM OLD.event_family
       OR NEW.kind IS DISTINCT FROM OLD.kind
       OR NEW.is_default IS DISTINCT FROM OLD.is_default
       OR NEW.enabled IS DISTINCT FROM OLD.enabled
       OR NEW.group_id IS DISTINCT FROM OLD.group_id
       OR NEW.thread_id IS DISTINCT FROM OLD.thread_id
       OR NEW.supersedes_id IS DISTINCT FROM OLD.supersedes_id
       OR NEW.rollback_of IS DISTINCT FROM OLD.rollback_of
       OR NEW.reason IS DISTINCT FROM OLD.reason
       OR NEW.created_by IS DISTINCT FROM OLD.created_by
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
       OR NEW.published_at IS DISTINCT FROM OLD.published_at THEN
        RAISE EXCEPTION 'notification_route_versions content columns are immutable'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.state <> 'published' OR NEW.state NOT IN ('superseded', 'disabled', 'archived') THEN
        RAISE EXCEPTION 'invalid state transition on notification_route_versions'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER notification_route_versions_r123_guard
    BEFORE UPDATE OR DELETE ON notification_route_versions
    FOR EACH ROW EXECUTE FUNCTION r123_notification_route_versions_guard();

-- 4. Owner-approved synthetic test targets (EMPTY by default; no hardcoded real group IDs).
CREATE TABLE notification_approved_test_targets (
    id uuid PRIMARY KEY,
    group_id bigint NOT NULL CHECK (group_id < 0),
    thread_id integer CHECK (thread_id IS NULL OR thread_id > 0),
    label text NOT NULL CHECK (char_length(btrim(label)) BETWEEN 1 AND 120),
    approved_by_user_id uuid NOT NULL REFERENCES users(id),
    approval_reference text NOT NULL UNIQUE CHECK (char_length(btrim(approval_reference)) BETWEEN 1 AND 200),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX notification_approved_test_targets_lookup_idx
    ON notification_approved_test_targets(group_id, COALESCE(thread_id, 0))
    WHERE active = true;

CREATE FUNCTION r123_approved_test_targets_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'notification_approved_test_targets cannot be deleted'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.group_id IS DISTINCT FROM OLD.group_id
       OR NEW.thread_id IS DISTINCT FROM OLD.thread_id
       OR NEW.label IS DISTINCT FROM OLD.label
       OR NEW.approved_by_user_id IS DISTINCT FROM OLD.approved_by_user_id
       OR NEW.approval_reference IS DISTINCT FROM OLD.approval_reference
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'notification_approved_test_targets content columns are immutable'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER notification_approved_test_targets_r123_guard
    BEFORE UPDATE OR DELETE ON notification_approved_test_targets
    FOR EACH ROW EXECUTE FUNCTION r123_approved_test_targets_guard();

-- 5. Transactional notification outbox with pinned route/destination and lease fencing.
CREATE TABLE notification_outbox (
    id uuid PRIMARY KEY,
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    event_id uuid REFERENCES domain_events(id),
    delivery_purpose text NOT NULL CHECK (delivery_purpose IN ('admin_group', 'user_direct', 'route_test')),
    stage text NOT NULL DEFAULT 'notify' CHECK (char_length(btrim(stage)) BETWEEN 1 AND 32),
    delivery_key text NOT NULL UNIQUE CHECK (char_length(btrim(delivery_key)) BETWEEN 1 AND 256),
    route_version_id uuid REFERENCES notification_route_versions(id),
    route_revision bigint CHECK (route_revision IS NULL OR route_revision >= 0),
    target_chat_id bigint,
    target_thread_id integer CHECK (target_thread_id IS NULL OR target_thread_id > 0),
    user_id uuid REFERENCES users(id),
    state text NOT NULL CHECK (state IN (
        'pending', 'claimed', 'sending', 'sent',
        'retry_wait', 'unavailable', 'failed', 'unknown', 'suppressed'
    )),
    suppressed_reason text,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts integer NOT NULL DEFAULT 5 CHECK (max_attempts BETWEEN 1 AND 20),
    next_at timestamptz NOT NULL DEFAULT now(),
    deadline_at timestamptz NOT NULL DEFAULT now() + interval '24 hours',
    fence uuid,
    lease_until timestamptz,
    message_ids bigint[],
    last_error text,
    is_synthetic boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (target_thread_id IS NULL OR target_chat_id IS NOT NULL),
    CHECK (
        (delivery_purpose = 'route_test' AND is_synthetic = true)
        OR (delivery_purpose IN ('admin_group', 'user_direct') AND event_id IS NOT NULL)
    ),
    CHECK (
        delivery_purpose <> 'admin_group'
        OR target_chat_id IS NULL
        OR target_chat_id < 0
    )
);

CREATE INDEX notification_outbox_due_idx
    ON notification_outbox(next_at, created_at, id)
    WHERE state IN ('pending', 'retry_wait');

CREATE INDEX notification_outbox_lease_idx
    ON notification_outbox(lease_until)
    WHERE state IN ('claimed', 'sending');

CREATE INDEX notification_outbox_event_idx
    ON notification_outbox(event_id, created_at DESC)
    WHERE event_id IS NOT NULL;

CREATE INDEX notification_outbox_list_idx
    ON notification_outbox(created_at DESC, id DESC);

CREATE FUNCTION r123_notification_outbox_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'notification_outbox cannot be deleted'
            USING ERRCODE = 'check_violation';
    END IF;
    -- Pinned routing, event identity, destination, and deadline are strictly immutable after enqueue.
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.event_id IS DISTINCT FROM OLD.event_id
       OR NEW.delivery_purpose IS DISTINCT FROM OLD.delivery_purpose
       OR NEW.stage IS DISTINCT FROM OLD.stage
       OR NEW.delivery_key IS DISTINCT FROM OLD.delivery_key
       OR NEW.route_version_id IS DISTINCT FROM OLD.route_version_id
       OR NEW.route_revision IS DISTINCT FROM OLD.route_revision
       OR NEW.target_chat_id IS DISTINCT FROM OLD.target_chat_id
       OR NEW.target_thread_id IS DISTINCT FROM OLD.target_thread_id
       OR NEW.user_id IS DISTINCT FROM OLD.user_id
       OR NEW.max_attempts IS DISTINCT FROM OLD.max_attempts
       OR NEW.deadline_at IS DISTINCT FROM OLD.deadline_at
       OR NEW.is_synthetic IS DISTINCT FROM OLD.is_synthetic
       OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'notification_outbox pinned routing and identity columns are immutable'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.revision < OLD.revision THEN
        RAISE EXCEPTION 'notification_outbox revision cannot decrease'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.state = 'sent' AND NEW.state <> 'sent' THEN
        RAISE EXCEPTION 'sent notification_outbox delivery cannot leave sent state'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.state = 'suppressed' AND NEW.state <> 'suppressed' THEN
        RAISE EXCEPTION 'suppressed notification_outbox delivery cannot leave suppressed state'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.state = 'unknown' AND NEW.state IN ('pending', 'claimed', 'sending') THEN
        RAISE EXCEPTION 'unknown notification_outbox delivery cannot be auto-claimed without reconcile'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER notification_outbox_r123_guard
    BEFORE UPDATE OR DELETE ON notification_outbox
    FOR EACH ROW EXECUTE FUNCTION r123_notification_outbox_guard();

-- 6. Delivery attempt history (immutable once outcome <> 'in_flight').
CREATE TABLE notification_delivery_attempts (
    id uuid PRIMARY KEY,
    outbox_id uuid NOT NULL REFERENCES notification_outbox(id),
    attempt_no integer NOT NULL CHECK (attempt_no >= 0),
    fence uuid,
    outcome text NOT NULL CHECK (outcome IN (
        'in_flight', 'sent', 'retryable', 'rejected', 'unavailable',
        'failed', 'unknown', 'reconciled_sent', 'reconciled_not_sent'
    )),
    error_code text,
    retry_after_seconds integer CHECK (retry_after_seconds IS NULL OR retry_after_seconds >= 0),
    message_ids bigint[],
    evidence_ref text,
    actor_id uuid REFERENCES users(id),
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);

CREATE INDEX notification_delivery_attempts_outbox_idx
    ON notification_delivery_attempts(outbox_id, started_at DESC, id DESC);

CREATE FUNCTION r123_notification_delivery_attempts_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'notification_delivery_attempts cannot be deleted'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.outcome <> 'in_flight' THEN
        RAISE EXCEPTION 'finalized notification_delivery_attempts row is immutable'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.outbox_id IS DISTINCT FROM OLD.outbox_id
       OR NEW.attempt_no IS DISTINCT FROM OLD.attempt_no
       OR NEW.fence IS DISTINCT FROM OLD.fence
       OR NEW.started_at IS DISTINCT FROM OLD.started_at THEN
        RAISE EXCEPTION 'notification_delivery_attempts identity columns are immutable'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER notification_delivery_attempts_r123_guard
    BEFORE UPDATE OR DELETE ON notification_delivery_attempts
    FOR EACH ROW EXECUTE FUNCTION r123_notification_delivery_attempts_guard();

-- 6b. Durable authoritative evidence records bound to exact outbox delivery + unknown attempt + outcome.
CREATE TABLE notification_delivery_evidence (
    id uuid PRIMARY KEY,
    evidence_ref text NOT NULL UNIQUE CHECK (char_length(btrim(evidence_ref)) BETWEEN 8 AND 200),
    outbox_id uuid NOT NULL REFERENCES notification_outbox(id),
    attempt_id uuid NOT NULL REFERENCES notification_delivery_attempts(id),
    attempt_no integer NOT NULL CHECK (attempt_no >= 1),
    verified_outcome text NOT NULL CHECK (verified_outcome IN ('sent', 'not_sent')),
    source_kind text NOT NULL CHECK (source_kind IN ('telegram_receipt', 'admin_chat_audit', 'transport_log', 'synthetic_test')),
    message_ids bigint[],
    recorded_by_user_id uuid REFERENCES users(id),
    details jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(details) = 'object'),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    CHECK (
        (verified_outcome = 'sent' AND message_ids IS NOT NULL AND cardinality(message_ids) >= 1)
        OR (verified_outcome = 'not_sent' AND (message_ids IS NULL OR cardinality(message_ids) = 0))
    )
);

CREATE INDEX notification_delivery_evidence_outbox_attempt_idx
    ON notification_delivery_evidence(outbox_id, attempt_id, recorded_at DESC);

CREATE FUNCTION r123_delivery_evidence_bind_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM notification_delivery_attempts a
        WHERE a.id = NEW.attempt_id
          AND a.outbox_id = NEW.outbox_id
          AND a.attempt_no = NEW.attempt_no
          AND a.outcome = 'unknown'
    ) THEN
        RAISE EXCEPTION 'notification_delivery_evidence must bind to an existing unknown attempt for the same outbox delivery'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER notification_delivery_evidence_r123_bind_guard
    BEFORE INSERT ON notification_delivery_evidence
    FOR EACH ROW EXECUTE FUNCTION r123_delivery_evidence_bind_guard();

-- 7. Admin idempotency receipts & immutable admin audit trail.
CREATE TABLE notification_admin_operations (
    actor_id uuid NOT NULL REFERENCES users(id),
    operation_id uuid NOT NULL,
    request_hash text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (actor_id, operation_id)
);

CREATE TABLE notification_admin_audit (
    id uuid PRIMARY KEY,
    actor_id uuid NOT NULL REFERENCES users(id),
    operation text NOT NULL CHECK (char_length(btrim(operation)) BETWEEN 1 AND 64),
    route_version_id uuid REFERENCES notification_route_versions(id),
    outbox_id uuid REFERENCES notification_outbox(id),
    before_state jsonb,
    after_state jsonb,
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 200),
    request_id uuid,
    occurred_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX notification_admin_audit_occurred_idx
    ON notification_admin_audit(occurred_at DESC, id DESC);

-- 8. Immutability triggers and least-privilege grants for elevenbot_app.
DO $$ DECLARE t text; BEGIN
    FOREACH t IN ARRAY ARRAY[
        'domain_events',
        'notification_delivery_evidence',
        'notification_admin_operations',
        'notification_admin_audit'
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
        'notification_route_heads',
        'notification_route_versions',
        'notification_approved_test_targets',
        'notification_outbox',
        'notification_delivery_attempts'
    ] LOOP
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC', t);
        IF to_regrole('elevenbot_app') IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app', t);
        END IF;
    END LOOP;

    IF to_regrole('elevenbot_app') IS NOT NULL THEN
        GRANT SELECT ON notification_route_heads TO elevenbot_app;
        GRANT UPDATE(revision, reason, updated_by, updated_at) ON notification_route_heads TO elevenbot_app;

        GRANT SELECT, INSERT ON notification_route_versions TO elevenbot_app;
        GRANT UPDATE(state) ON notification_route_versions TO elevenbot_app;

        GRANT SELECT, INSERT ON notification_approved_test_targets TO elevenbot_app;
        GRANT UPDATE(active) ON notification_approved_test_targets TO elevenbot_app;

        GRANT SELECT, INSERT ON notification_outbox TO elevenbot_app;
        GRANT UPDATE(
            revision, state, suppressed_reason, attempts, next_at,
            fence, lease_until, message_ids, last_error, updated_at
        ) ON notification_outbox TO elevenbot_app;

        GRANT SELECT, INSERT ON notification_delivery_attempts TO elevenbot_app;
        GRANT UPDATE(
            outcome, error_code, retry_after_seconds,
            message_ids, evidence_ref, actor_id, finished_at
        ) ON notification_delivery_attempts TO elevenbot_app;
    END IF;
END $$;
