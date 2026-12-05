-- Coverage starts here. Historical technical traffic is deliberately not backfilled.
CREATE TABLE r108_activity_coverage (
 id integer PRIMARY KEY CHECK(id=1), started_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO r108_activity_coverage(id) VALUES(1);
CREATE TABLE meaningful_events (
 source_id text PRIMARY KEY CHECK(length(source_id) BETWEEN 1 AND 100),
 user_id uuid NOT NULL REFERENCES users(id),
 channel text NOT NULL CHECK(channel IN ('bot','app')),
 event_type text NOT NULL CHECK(event_type IN ('bot.input','bot.callback','app.launch')),
 occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK(event_type LIKE channel||'.%')
);
CREATE INDEX meaningful_events_time ON meaningful_events(occurred_at,user_id,channel);
CREATE TABLE user_activity_first_seen (
 user_id uuid NOT NULL REFERENCES users(id), channel text NOT NULL CHECK(channel IN ('bot','app')),
 first_event_at timestamptz NOT NULL, last_event_at timestamptz NOT NULL,
 event_count bigint NOT NULL CHECK(event_count>0), PRIMARY KEY(user_id,channel)
);
REVOKE ALL ON r108_activity_coverage,meaningful_events,user_activity_first_seen FROM PUBLIC;
DO $$ BEGIN IF to_regrole('elevenbot_app') IS NOT NULL THEN
 REVOKE ALL ON r108_activity_coverage,meaningful_events,user_activity_first_seen FROM elevenbot_app;
 GRANT SELECT ON r108_activity_coverage TO elevenbot_app;
 GRANT SELECT,INSERT ON meaningful_events TO elevenbot_app;
 GRANT SELECT,INSERT,UPDATE ON user_activity_first_seen TO elevenbot_app;
END IF; END $$;
