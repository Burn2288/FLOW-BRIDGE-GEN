-- Poll definitions/content only. Delivery authority stays in the R109 queue.
CREATE TABLE r110_polls (
 id uuid PRIMARY KEY, revision bigint NOT NULL CHECK(revision>0),
 version_id uuid, queue_campaign_id uuid UNIQUE REFERENCES telegram_broadcasts(id),
 created_by uuid NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE r110_poll_versions (
 id uuid PRIMARY KEY, poll_id uuid NOT NULL REFERENCES r110_polls(id), revision bigint NOT NULL,
 title text NOT NULL CHECK(length(title) BETWEEN 1 AND 100),
 question text NOT NULL CHECK(length(question) BETWEEN 1 AND 200),
 options jsonb NOT NULL CHECK(jsonb_typeof(options)='array' AND jsonb_array_length(options) BETWEEN 2 AND 10),
 multiple_answers boolean NOT NULL, anonymous boolean NOT NULL DEFAULT false CHECK(NOT anonymous),
 disclosure text NOT NULL, content_hash text NOT NULL,
 segment_id uuid NOT NULL, segment_revision bigint NOT NULL,
 actor_id uuid NOT NULL REFERENCES users(id), reason text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(poll_id,revision),
 FOREIGN KEY(segment_id,segment_revision) REFERENCES audience_segment_versions(segment_id,revision)
);
ALTER TABLE r110_polls ADD FOREIGN KEY(version_id) REFERENCES r110_poll_versions(id);
CREATE TABLE r110_poll_operations (
 actor_id uuid NOT NULL REFERENCES users(id), operation_id uuid NOT NULL,
 request_hash text NOT NULL, result jsonb NOT NULL, PRIMARY KEY(actor_id,operation_id)
);
CREATE TABLE r110_poll_previews (
 id uuid PRIMARY KEY, poll_id uuid NOT NULL REFERENCES r110_polls(id),
 version_id uuid NOT NULL REFERENCES r110_poll_versions(id), revision bigint NOT NULL,
 audience_preview_id uuid NOT NULL UNIQUE REFERENCES audience_previews(id),
 actor_id uuid NOT NULL REFERENCES users(id), fingerprint text NOT NULL,
 expires_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
-- Actual source table: isolated receipts never enter either consumer table.
CREATE TABLE campaign_polls (
 telegram_poll_id text PRIMARY KEY CHECK(length(telegram_poll_id) BETWEEN 1 AND 200 AND telegram_poll_id NOT LIKE 'isolated:%'),
 campaign_id uuid NOT NULL REFERENCES telegram_broadcasts(id),
 poll_version_id uuid NOT NULL REFERENCES r110_poll_versions(id), campaign_revision bigint NOT NULL,
 recipient_user_id uuid NOT NULL REFERENCES users(id), chat_id bigint NOT NULL, message_id bigint NOT NULL CHECK(message_id>0),
 anonymous boolean NOT NULL CHECK(NOT anonymous), multiple_answers boolean NOT NULL,
 option_map jsonb NOT NULL CHECK(jsonb_typeof(option_map)='object'),
 verified_transport boolean NOT NULL CHECK(verified_transport), sent_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(chat_id,message_id), UNIQUE(campaign_id,recipient_user_id), UNIQUE(telegram_poll_id,recipient_user_id),
 FOREIGN KEY(campaign_id,recipient_user_id) REFERENCES campaign_recipients(campaign_id,user_id)
);
CREATE INDEX campaign_polls_version ON campaign_polls(poll_version_id,recipient_user_id);
CREATE TABLE r110_isolated_polls (LIKE campaign_polls INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES);
-- LIKE does not copy FKs; add them explicitly and replace the namespace check.
ALTER TABLE r110_isolated_polls DROP CONSTRAINT campaign_polls_telegram_poll_id_check;
ALTER TABLE r110_isolated_polls ADD CHECK(telegram_poll_id LIKE 'isolated:%');
ALTER TABLE r110_isolated_polls ADD FOREIGN KEY(poll_version_id) REFERENCES r110_poll_versions(id),
 ADD FOREIGN KEY(campaign_id,recipient_user_id) REFERENCES campaign_recipients(campaign_id,user_id);
CREATE INDEX r110_isolated_polls_version ON r110_isolated_polls(poll_version_id,recipient_user_id);
CREATE TABLE r110_poll_update_receipts (
 source_kind text NOT NULL CHECK(source_kind IN ('telegram','isolated')), update_id bigint NOT NULL CHECK(update_id>=0),
 telegram_poll_id text NOT NULL, telegram_user_id bigint NOT NULL, option_ids integer[] NOT NULL,
 payload_hash text NOT NULL, disposition text NOT NULL CHECK(disposition IN ('applied','obsolete','quarantined')),
 reason text, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), PRIMARY KEY(source_kind,update_id)
);
DO $$ DECLARE prefix text; mapping text; BEGIN
 FOREACH prefix IN ARRAY ARRAY['','r110_isolated_'] LOOP
  mapping:=CASE WHEN prefix='' THEN 'campaign_polls' ELSE 'r110_isolated_polls' END;
  EXECUTE format('CREATE TABLE %I (
   update_id bigint PRIMARY KEY, telegram_poll_id text NOT NULL REFERENCES %I(telegram_poll_id),
   user_id uuid NOT NULL REFERENCES users(id), telegram_user_id bigint NOT NULL,
   option_ids integer[] NOT NULL, previous_option_ids integer[],
   disposition text NOT NULL CHECK(disposition IN (''applied'',''obsolete'')),
   occurred_at timestamptz, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
   FOREIGN KEY(telegram_poll_id,user_id) REFERENCES %I(telegram_poll_id,recipient_user_id))',prefix||'poll_answer_events',mapping,mapping);
  EXECUTE format('CREATE INDEX ON %I(telegram_poll_id,user_id,update_id DESC)',prefix||'poll_answer_events');
  EXECUTE format('CREATE TABLE %I (
   telegram_poll_id text NOT NULL REFERENCES %I(telegram_poll_id), user_id uuid NOT NULL REFERENCES users(id),
   latest_update_id bigint NOT NULL REFERENCES %I(update_id), option_ids integer[] NOT NULL,
   changed_at timestamptz NOT NULL DEFAULT clock_timestamp(), PRIMARY KEY(telegram_poll_id,user_id),
   FOREIGN KEY(telegram_poll_id,user_id) REFERENCES %I(telegram_poll_id,recipient_user_id))',
   prefix||'poll_current_answers',mapping,prefix||'poll_answer_events',mapping);
 END LOOP;
END $$;
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['r110_poll_versions','r110_poll_operations','r110_poll_previews',
  'campaign_polls','r110_isolated_polls','poll_answer_events','r110_isolated_poll_answer_events','r110_poll_update_receipts'] LOOP
  EXECUTE format('CREATE TRIGGER %I BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_row()',t||'_immutable',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['r110_polls','r110_poll_versions','r110_poll_operations','r110_poll_previews',
  'campaign_polls','r110_isolated_polls','poll_answer_events','r110_isolated_poll_answer_events',
  'r110_poll_update_receipts','poll_current_answers','r110_isolated_poll_current_answers'] LOOP
  EXECUTE format('REVOKE ALL ON %I FROM PUBLIC',t);
  IF to_regrole('elevenbot_app') IS NOT NULL THEN
   EXECUTE format('REVOKE ALL ON %I FROM elevenbot_app',t);
   EXECUTE format('GRANT SELECT,INSERT ON %I TO elevenbot_app',t);
  END IF;
 END LOOP;
 IF to_regrole('elevenbot_app') IS NOT NULL THEN
  GRANT UPDATE(revision,version_id,queue_campaign_id) ON r110_polls TO elevenbot_app;
  GRANT UPDATE ON poll_current_answers,r110_isolated_poll_current_answers TO elevenbot_app;
 END IF;
END $$;
