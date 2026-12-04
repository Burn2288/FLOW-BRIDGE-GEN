-- Editor metadata only: existing telegram_broadcast_deliveries owns every claim.
CREATE TABLE r111_broadcasts (
 id uuid PRIMARY KEY, revision bigint NOT NULL CHECK(revision>0), version_id uuid,
 queue_campaign_id uuid UNIQUE REFERENCES telegram_broadcasts(id),
 created_by uuid NOT NULL REFERENCES users(id),created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE r111_broadcast_versions (
 id uuid PRIMARY KEY,broadcast_id uuid NOT NULL REFERENCES r111_broadcasts(id),revision bigint NOT NULL,
 title text NOT NULL,content jsonb NOT NULL,content_hash text NOT NULL,
 segment_id uuid NOT NULL,segment_revision bigint NOT NULL,actor_id uuid NOT NULL REFERENCES users(id),
 reason text NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),UNIQUE(broadcast_id,revision),
 FOREIGN KEY(segment_id,segment_revision) REFERENCES audience_segment_versions(segment_id,revision)
);
ALTER TABLE r111_broadcasts ADD FOREIGN KEY(version_id) REFERENCES r111_broadcast_versions(id);
CREATE TABLE r111_broadcast_operations (
 actor_id uuid NOT NULL REFERENCES users(id),operation_id uuid NOT NULL,request_hash text NOT NULL,
 result jsonb NOT NULL,PRIMARY KEY(actor_id,operation_id)
);
CREATE TABLE r111_broadcast_previews (
 id uuid PRIMARY KEY,broadcast_id uuid NOT NULL REFERENCES r111_broadcasts(id),version_id uuid NOT NULL REFERENCES r111_broadcast_versions(id),
 actor_id uuid NOT NULL REFERENCES users(id),audience_preview_id uuid NOT NULL UNIQUE REFERENCES audience_previews(id),
 fingerprint text NOT NULL,expires_at timestamptz NOT NULL,created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE r111_delivery_stages (
 campaign_id uuid NOT NULL,chat_id bigint NOT NULL,stage text NOT NULL CHECK(stage IN ('primary','album','companion')),
 position integer NOT NULL,version_id uuid NOT NULL REFERENCES r111_broadcast_versions(id),
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sending','sent','error','unknown','stopped')),
 dispatch_fence uuid,attempts integer NOT NULL DEFAULT 0,message_ids bigint[] NOT NULL DEFAULT '{}',safe_error text,
 changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),PRIMARY KEY(campaign_id,chat_id,stage),
 FOREIGN KEY(campaign_id,chat_id) REFERENCES telegram_broadcast_deliveries(broadcast_id,chat_id)
);
CREATE TABLE r111_stage_events (
 id uuid PRIMARY KEY,campaign_id uuid NOT NULL,chat_id bigint NOT NULL,stage text NOT NULL,
 status text NOT NULL,dispatch_fence uuid,message_ids bigint[] NOT NULL,safe_error text,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(campaign_id,chat_id,stage) REFERENCES r111_delivery_stages(campaign_id,chat_id,stage)
);
CREATE TABLE r111_button_tokens (
 token_hash bytea PRIMARY KEY,token text NOT NULL UNIQUE,campaign_id uuid NOT NULL,
 version_id uuid NOT NULL REFERENCES r111_broadcast_versions(id),user_id uuid NOT NULL,
 button_id uuid NOT NULL,target_url text NOT NULL,stage text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(campaign_id,user_id) REFERENCES campaign_recipients(campaign_id,user_id),
 UNIQUE(campaign_id,user_id,button_id)
);
CREATE TABLE r111_click_events (
 event_id uuid PRIMARY KEY,token_hash bytea NOT NULL REFERENCES r111_button_tokens(token_hash),
 attribution text NOT NULL CHECK(attribution IN ('verified_subject','unverified_visit')),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX r111_click_token ON r111_click_events(token_hash);
CREATE FUNCTION r111_stage_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
 IF TG_OP='DELETE' OR (OLD.status='sent' AND NEW IS DISTINCT FROM OLD) THEN
  RAISE EXCEPTION 'immutable accepted stage';
 END IF;
 IF (NEW.campaign_id,NEW.chat_id,NEW.stage,NEW.position,NEW.version_id) IS DISTINCT FROM
    (OLD.campaign_id,OLD.chat_id,OLD.stage,OLD.position,OLD.version_id) THEN RAISE EXCEPTION 'immutable stage identity'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER r111_stage_guard BEFORE UPDATE OR DELETE ON r111_delivery_stages FOR EACH ROW EXECUTE FUNCTION r111_stage_guard();
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['r111_broadcast_versions','r111_broadcast_operations','r111_broadcast_previews',
  'r111_stage_events','r111_button_tokens','r111_click_events'] LOOP
  EXECUTE format('CREATE TRIGGER %I BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_row()',t||'_immutable',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['r111_broadcasts','r111_broadcast_versions','r111_broadcast_operations','r111_broadcast_previews',
  'r111_delivery_stages','r111_stage_events','r111_button_tokens','r111_click_events'] LOOP
  EXECUTE format('REVOKE ALL ON %I FROM PUBLIC',t);
  IF to_regrole('elevenbot_app') IS NOT NULL THEN
   EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app',t);
   EXECUTE format('GRANT SELECT,INSERT ON %I TO elevenbot_app',t);
  END IF;
 END LOOP;
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  GRANT UPDATE(revision,version_id,queue_campaign_id) ON r111_broadcasts TO elevenbot_app;
  GRANT UPDATE(status,dispatch_fence,attempts,message_ids,safe_error,changed_at) ON r111_delivery_stages TO elevenbot_app;
 END IF;
END $$;
