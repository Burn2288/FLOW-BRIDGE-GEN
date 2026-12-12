-- Canonical durable successor to provider_lifecycle's process-local mock.
-- No job, quote, wallet, model or existing adapter rows are changed.
CREATE TABLE provider_registry_heads (
 provider_key text PRIMARY KEY, revision bigint NOT NULL CHECK(revision>0),
 draft_id uuid,published_id uuid,enabled boolean NOT NULL DEFAULT false,
 archived boolean NOT NULL DEFAULT false,created_by uuid NOT NULL REFERENCES users(id),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE provider_config_versions (
 id uuid PRIMARY KEY,provider_key text NOT NULL REFERENCES provider_registry_heads(provider_key),
 revision bigint NOT NULL,title text NOT NULL,template_kind text NOT NULL CHECK(template_kind IN ('sync_json','async_json','multipart')),
 config jsonb NOT NULL,content_hash text NOT NULL,actor_id uuid NOT NULL REFERENCES users(id),
 reason text NOT NULL,rollback_of uuid REFERENCES provider_config_versions(id),
 created_at timestamptz NOT NULL DEFAULT now(),UNIQUE(provider_key,revision)
);
ALTER TABLE provider_registry_heads ADD FOREIGN KEY(draft_id) REFERENCES provider_config_versions(id);
ALTER TABLE provider_registry_heads ADD FOREIGN KEY(published_id) REFERENCES provider_config_versions(id);
CREATE TABLE provider_validation_evidence (
 id uuid PRIMARY KEY,provider_key text NOT NULL REFERENCES provider_registry_heads(provider_key),
 version_id uuid NOT NULL REFERENCES provider_config_versions(id),fingerprint text NOT NULL,head_revision bigint NOT NULL,
 actor_id uuid NOT NULL REFERENCES users(id),kind text NOT NULL CHECK(kind IN ('preview','fixture')),
 result jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),expires_at timestamptz NOT NULL DEFAULT now()+interval '10 minutes'
);
CREATE TABLE provider_registry_audit (
 id uuid PRIMARY KEY,provider_key text NOT NULL REFERENCES provider_registry_heads(provider_key),
 revision bigint NOT NULL,version_id uuid REFERENCES provider_config_versions(id),actor_id uuid NOT NULL REFERENCES users(id),
 action text NOT NULL,reason text NOT NULL,created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE provider_registry_operations (
 actor_id uuid NOT NULL REFERENCES users(id),operation_id uuid NOT NULL,request_hash text NOT NULL,
 result jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),PRIMARY KEY(actor_id,operation_id)
);
CREATE TABLE provider_status_observations (
 id uuid PRIMARY KEY,provider_key text NOT NULL REFERENCES provider_registry_heads(provider_key),
 version_id uuid NOT NULL REFERENCES provider_config_versions(id),kind text NOT NULL CHECK(kind IN ('catalog','balance')),
 result jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX provider_versions_history ON provider_config_versions(provider_key,revision DESC);
CREATE INDEX provider_observations_history ON provider_status_observations(provider_key,kind,created_at DESC);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['provider_config_versions','provider_validation_evidence','provider_registry_audit','provider_registry_operations','provider_status_observations'] LOOP
  EXECUTE format('CREATE TRIGGER %I BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_row()',t||'_immutable',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['provider_registry_heads','provider_config_versions','provider_validation_evidence','provider_registry_audit','provider_registry_operations','provider_status_observations'] LOOP
  EXECUTE format('REVOKE ALL ON %I FROM PUBLIC',t);
  IF to_regrole('elevenbot_app') IS NOT NULL THEN
   EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app',t);
   EXECUTE format('GRANT SELECT,INSERT ON %I TO elevenbot_app',t);
  END IF;
 END LOOP;
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  GRANT UPDATE(revision,draft_id,published_id,enabled,archived) ON provider_registry_heads TO elevenbot_app;
 END IF;
END $$;
