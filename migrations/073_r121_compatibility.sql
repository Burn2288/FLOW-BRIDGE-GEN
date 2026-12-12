-- Preserve pre-cutover evidence as unknown hash, never as current consent.
CREATE TABLE legacy_legal_consents (
 platform text NOT NULL, external_id bigint NOT NULL, user_id uuid NOT NULL REFERENCES users(id),
 terms_version text NOT NULL, accepted_at timestamptz NOT NULL,
 evidence_kind text NOT NULL DEFAULT 'legacy_version_hash_unknown' CHECK(evidence_kind='legacy_version_hash_unknown'),
 PRIMARY KEY(platform,external_id)
);
INSERT INTO legacy_legal_consents(platform,external_id,user_id,terms_version,accepted_at)
 SELECT platform,external_id,user_id,terms_version,accepted_at FROM identities
 WHERE terms_version IS NOT NULL AND accepted_at IS NOT NULL;
CREATE TRIGGER legacy_legal_consents_immutable BEFORE UPDATE OR DELETE ON legacy_legal_consents
 FOR EACH ROW EXECUTE FUNCTION immutable_row();
REVOKE ALL ON legacy_legal_consents FROM PUBLIC;
DO $$ BEGIN IF to_regrole('elevenbot_app') IS NOT NULL THEN
 REVOKE ALL ON legacy_legal_consents FROM elevenbot_app;
 GRANT SELECT ON legacy_legal_consents TO elevenbot_app;
END IF; END $$;

-- One statement/snapshot for SQL consumers; legacy projection alone cannot grant access.
CREATE FUNCTION r121_consent_current(subject uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT EXISTS(
  SELECT 1 FROM legal_document_heads t
  JOIN legal_document_versions tv ON tv.id=t.published_id
  JOIN legal_document_heads p ON p.kind='privacy'
  JOIN legal_document_versions pv ON pv.id=p.published_id
  JOIN LATERAL(SELECT * FROM legal_consent_events e WHERE e.user_id=subject ORDER BY e.id DESC LIMIT 1) e ON true
  WHERE t.kind='terms' AND e.action='accepted'
   AND e.terms_id=tv.id AND e.terms_hash=tv.content_hash
   AND e.privacy_id=pv.id AND e.privacy_hash=pv.content_hash
   AND EXISTS(SELECT 1 FROM legal_consents c WHERE c.user_id=subject AND c.document_version_id=tv.id AND c.content_hash=tv.content_hash)
   AND EXISTS(SELECT 1 FROM legal_consents c WHERE c.user_id=subject AND c.document_version_id=pv.id AND c.content_hash=pv.content_hash)
   AND EXISTS(SELECT 1 FROM identities i WHERE i.user_id=subject AND i.accepted_at IS NOT NULL)
 )
$$;
REVOKE ALL ON FUNCTION r121_consent_current(uuid) FROM PUBLIC;
DO $$ BEGIN IF to_regrole('elevenbot_app') IS NOT NULL THEN
 GRANT EXECUTE ON FUNCTION r121_consent_current(uuid) TO elevenbot_app;
END IF; END $$;
