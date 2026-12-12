-- Additive R1-13 catalogue revision and stable internal model identities.
-- Preserves R1-12 provider registry rows, audit history, and existing job tables.
ALTER TABLE provider_registry_heads
 ADD COLUMN catalog_revision bigint NOT NULL DEFAULT 0 CHECK (catalog_revision >= 0);

CREATE TABLE provider_catalog_models (
 stable_model_id uuid PRIMARY KEY,
 provider_key text NOT NULL REFERENCES provider_registry_heads(provider_key),
 external_model_id text NOT NULL,
 display_name text NOT NULL,
 first_seen_revision bigint NOT NULL CHECK(first_seen_revision > 0),
 last_seen_revision bigint NOT NULL CHECK(last_seen_revision > 0),
 present_in_latest boolean NOT NULL DEFAULT true,
 first_seen_at timestamptz NOT NULL DEFAULT now(),
 last_seen_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(provider_key, external_model_id)
);

CREATE INDEX provider_catalog_models_provider
 ON provider_catalog_models(provider_key, present_in_latest DESC, external_model_id);

CREATE FUNCTION r113_catalog_model_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP = 'DELETE' THEN
  RAISE EXCEPTION 'provider_catalog_models rows cannot be deleted';
 END IF;
 IF NEW.stable_model_id IS DISTINCT FROM OLD.stable_model_id
    OR NEW.provider_key IS DISTINCT FROM OLD.provider_key
    OR NEW.external_model_id IS DISTINCT FROM OLD.external_model_id
    OR NEW.first_seen_revision IS DISTINCT FROM OLD.first_seen_revision
    OR NEW.first_seen_at IS DISTINCT FROM OLD.first_seen_at THEN
  RAISE EXCEPTION 'provider_catalog_models identity columns are immutable';
 END IF;
 RETURN NEW;
END $$;

CREATE TRIGGER provider_catalog_models_guard
 BEFORE UPDATE OR DELETE ON provider_catalog_models
 FOR EACH ROW EXECUTE FUNCTION r113_catalog_model_guard();

DO $$ BEGIN
 REVOKE ALL ON provider_catalog_models FROM PUBLIC;
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  REVOKE ALL ON provider_catalog_models FROM elevenbot_app;
  GRANT SELECT, INSERT ON provider_catalog_models TO elevenbot_app;
  GRANT UPDATE(display_name, last_seen_revision, present_in_latest, last_seen_at) ON provider_catalog_models TO elevenbot_app;
  GRANT UPDATE(catalog_revision) ON provider_registry_heads TO elevenbot_app;
 END IF;
END $$;
