CREATE TABLE audience_segments (
 id uuid PRIMARY KEY, name text NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),
 revision bigint NOT NULL CHECK(revision>0), predicate jsonb NOT NULL,
 created_by uuid NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(), archived boolean NOT NULL DEFAULT false
);
CREATE TABLE audience_segment_versions (
 segment_id uuid NOT NULL REFERENCES audience_segments(id), revision bigint NOT NULL,
 name text NOT NULL, predicate jsonb NOT NULL, predicate_hash text NOT NULL,
 actor_id uuid NOT NULL REFERENCES users(id), operation_id uuid NOT NULL UNIQUE,
 request_hash text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(segment_id,revision)
);
CREATE TRIGGER audience_segment_versions_immutable BEFORE UPDATE OR DELETE ON audience_segment_versions
 FOR EACH ROW EXECUTE FUNCTION immutable_row();
CREATE INDEX audience_segments_recent ON audience_segments(updated_at DESC,id);
CREATE TABLE audience_previews (
 id uuid PRIMARY KEY, segment_id uuid NOT NULL, revision bigint NOT NULL,
 actor_id uuid NOT NULL REFERENCES users(id), fingerprint text NOT NULL,
 unique_count integer NOT NULL CHECK(unique_count>=0), exclusions jsonb NOT NULL,
 consent_basis text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 expires_at timestamptz NOT NULL DEFAULT now()+interval '10 minutes',
 FOREIGN KEY(segment_id,revision) REFERENCES audience_segment_versions(segment_id,revision)
);
CREATE TABLE audience_preview_members (
 preview_id uuid NOT NULL REFERENCES audience_previews(id), user_id uuid NOT NULL REFERENCES users(id),
 telegram_id bigint NOT NULL, PRIMARY KEY(preview_id,user_id), UNIQUE(preview_id,telegram_id)
);
CREATE TABLE r109_communication_campaigns (
 campaign_id uuid PRIMARY KEY REFERENCES telegram_broadcasts(id),
 preview_id uuid NOT NULL UNIQUE REFERENCES audience_previews(id),
 stopped_by uuid REFERENCES users(id), stop_reason text, stopped_at timestamptz,
 created_by uuid NOT NULL REFERENCES users(id), transport text NOT NULL DEFAULT 'isolated' CHECK(transport='isolated'),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE campaign_recipients (
 campaign_id uuid NOT NULL REFERENCES telegram_broadcasts(id), user_id uuid NOT NULL REFERENCES users(id),
 telegram_id bigint NOT NULL, segment_revision bigint NOT NULL,
 eligibility_hash text NOT NULL, frozen_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(campaign_id,user_id), UNIQUE(campaign_id,telegram_id)
);
CREATE TABLE campaign_click_tokens (
 token_hash bytea PRIMARY KEY, campaign_id uuid NOT NULL, user_id uuid NOT NULL,
 button_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(campaign_id,user_id) REFERENCES campaign_recipients(campaign_id,user_id),
 UNIQUE(campaign_id,user_id,button_id)
);
CREATE TABLE campaign_click_events (
 event_id uuid PRIMARY KEY, token_hash bytea NOT NULL REFERENCES campaign_click_tokens(token_hash),
 occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX campaign_click_events_token ON campaign_click_events(token_hash);
CREATE TRIGGER audience_previews_immutable BEFORE UPDATE OR DELETE ON audience_previews
 FOR EACH ROW EXECUTE FUNCTION immutable_row();
CREATE TRIGGER audience_preview_members_immutable BEFORE UPDATE OR DELETE ON audience_preview_members
 FOR EACH ROW EXECUTE FUNCTION immutable_row();
CREATE TRIGGER campaign_recipients_immutable BEFORE UPDATE OR DELETE ON campaign_recipients
 FOR EACH ROW EXECUTE FUNCTION immutable_row();
CREATE TRIGGER campaign_click_events_immutable BEFORE UPDATE OR DELETE ON campaign_click_events
 FOR EACH ROW EXECUTE FUNCTION immutable_row();
REVOKE ALL ON audience_segments,audience_segment_versions,audience_previews,audience_preview_members,
 r109_communication_campaigns,campaign_recipients,campaign_click_tokens,campaign_click_events FROM PUBLIC;
DO $$ BEGIN IF to_regrole('elevenbot_app') IS NOT NULL THEN
 REVOKE ALL ON audience_segment_versions,audience_previews,audience_preview_members,
  r109_communication_campaigns,campaign_recipients,campaign_click_tokens,campaign_click_events FROM elevenbot_app;
 GRANT SELECT,INSERT ON audience_segment_versions,audience_previews,audience_preview_members,
  r109_communication_campaigns,campaign_recipients,campaign_click_tokens,campaign_click_events TO elevenbot_app;
 GRANT SELECT,INSERT,UPDATE ON audience_segments TO elevenbot_app;
 GRANT UPDATE(stopped_by,stop_reason,stopped_at) ON r109_communication_campaigns TO elevenbot_app;
END IF; END $$;
