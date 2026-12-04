-- One DB authority; existing identity consent evidence is deliberately untouched.
CREATE TABLE legal_document_versions (
 id uuid PRIMARY KEY, kind text NOT NULL CHECK(kind IN ('terms','privacy')),
 revision bigint NOT NULL CHECK(revision>0),
 state text NOT NULL CHECK(state IN ('draft','published')),
 markdown text NOT NULL CHECK(octet_length(markdown) BETWEEN 1 AND 102400),
 sanitized_html text NOT NULL,
 content_hash text NOT NULL CHECK(content_hash ~ '^[0-9a-f]{64}$'),
 raw_source_hash text NOT NULL CHECK(raw_source_hash ~ '^[0-9a-f]{64}$'),
 source_kind text NOT NULL CHECK(source_kind IN ('package_import','admin')),
 source_version text,
 rollback_of uuid REFERENCES legal_document_versions(id),
 actor_id uuid REFERENCES users(id), reason text NOT NULL CHECK(length(reason) BETWEEN 1 AND 200),
 effective_at timestamptz, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(kind,revision), UNIQUE(id,content_hash), UNIQUE(kind,id),
 CHECK((state='published')=(effective_at IS NOT NULL)),
 CHECK(source_kind<>'admin' OR actor_id IS NOT NULL)
);
CREATE INDEX legal_versions_history ON legal_document_versions(kind,revision DESC);
-- Historical versions never change state. Only these pointers select authority.
CREATE TABLE legal_document_heads (
 kind text PRIMARY KEY CHECK(kind IN ('terms','privacy')),
 revision bigint NOT NULL DEFAULT 0 CHECK(revision>=0),
 published_id uuid, draft_id uuid,
 FOREIGN KEY(kind,published_id) REFERENCES legal_document_versions(kind,id),
 FOREIGN KEY(kind,draft_id) REFERENCES legal_document_versions(kind,id)
);
INSERT INTO legal_document_heads(kind) VALUES('terms'),('privacy');
CREATE TABLE legal_publication_state (
 id integer PRIMARY KEY CHECK(id=1), revision bigint NOT NULL DEFAULT 0
);
INSERT INTO legal_publication_state(id) VALUES(1);
CREATE TABLE legal_previews (
 id uuid PRIMARY KEY, kind text NOT NULL REFERENCES legal_document_heads(kind),
 document_version_id uuid NOT NULL REFERENCES legal_document_versions(id),
 published_version_id uuid REFERENCES legal_document_versions(id),
 expected_revision bigint NOT NULL, actor_id uuid NOT NULL REFERENCES users(id),
 fingerprint text NOT NULL CHECK(fingerprint ~ '^[0-9a-f]{64}$'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 expires_at timestamptz NOT NULL
);
CREATE TABLE legal_audit (
 id bigserial PRIMARY KEY, action text NOT NULL CHECK(action IN ('legal.draft_saved','legal.published','legal.rollback','legal.draft_deleted')),
 kind text NOT NULL, version_id uuid REFERENCES legal_document_versions(id),
 previous_id uuid REFERENCES legal_document_versions(id),
 actor_id uuid NOT NULL REFERENCES users(id), reason text NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE legal_consents (
 user_id uuid NOT NULL REFERENCES users(id),
 document_version_id uuid NOT NULL,
 content_hash text NOT NULL,
 accepted_at timestamptz NOT NULL,
 channel text NOT NULL CHECK(channel IN ('bot','user_app')),
 request_id uuid NOT NULL,
 source_kind text NOT NULL DEFAULT 'explicit' CHECK(source_kind='explicit'),
 PRIMARY KEY(user_id,document_version_id),
 FOREIGN KEY(document_version_id,content_hash) REFERENCES legal_document_versions(id,content_hash)
);
CREATE INDEX legal_consents_user_time ON legal_consents(user_id,accepted_at DESC);
-- Revocation/reacceptance is append-only, including reaccepting an old exact pair.
CREATE TABLE legal_consent_events (
 id bigserial PRIMARY KEY, user_id uuid NOT NULL REFERENCES users(id),
 action text NOT NULL CHECK(action IN ('accepted','revoked')),
 terms_id uuid, terms_hash text, privacy_id uuid, privacy_hash text,
 channel text NOT NULL CHECK(channel IN ('bot','user_app')), request_id uuid NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(user_id,request_id),
 FOREIGN KEY(terms_id,terms_hash) REFERENCES legal_document_versions(id,content_hash),
 FOREIGN KEY(privacy_id,privacy_hash) REFERENCES legal_document_versions(id,content_hash),
 CHECK((action='accepted' AND terms_id IS NOT NULL AND terms_hash IS NOT NULL
        AND privacy_id IS NOT NULL AND privacy_hash IS NOT NULL)
    OR (action='revoked' AND terms_id IS NULL AND terms_hash IS NULL
        AND privacy_id IS NULL AND privacy_hash IS NULL))
);
CREATE INDEX legal_consent_latest ON legal_consent_events(user_id,id DESC);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['legal_document_versions','legal_previews','legal_audit','legal_consents','legal_consent_events'] LOOP
  EXECUTE format('CREATE TRIGGER %I BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_row()',t||'_immutable',t);
 END LOOP;
END $$;
REVOKE ALL ON legal_document_versions,legal_document_heads,legal_publication_state,
 legal_previews,legal_audit,legal_consents,legal_consent_events FROM PUBLIC;
REVOKE ALL ON SEQUENCE legal_audit_id_seq,legal_consent_events_id_seq FROM PUBLIC;
DO $$ BEGIN IF to_regrole('elevenbot_app') IS NOT NULL THEN
 REVOKE ALL ON legal_document_versions,legal_document_heads,legal_publication_state,
  legal_previews,legal_audit,legal_consents,legal_consent_events FROM elevenbot_app;
 REVOKE ALL ON SEQUENCE legal_audit_id_seq,legal_consent_events_id_seq FROM elevenbot_app;
 GRANT SELECT,INSERT ON legal_document_versions,legal_previews,legal_audit,
  legal_consents,legal_consent_events TO elevenbot_app;
 GRANT SELECT ON legal_document_heads,legal_publication_state TO elevenbot_app;
 GRANT UPDATE(revision,published_id,draft_id) ON legal_document_heads TO elevenbot_app;
 GRANT UPDATE(revision) ON legal_publication_state TO elevenbot_app;
 GRANT USAGE,SELECT ON SEQUENCE legal_audit_id_seq,legal_consent_events_id_seq TO elevenbot_app;
END IF; END $$;
