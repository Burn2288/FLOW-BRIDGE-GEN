-- Extend the existing queue; no second sender or runtime activation.
-- Migration 030 removed 029's opt-out; restore it for current dispatch checks.
ALTER TABLE identities ADD COLUMN IF NOT EXISTS broadcast_opt_out boolean NOT NULL DEFAULT false;
ALTER TABLE telegram_broadcasts DROP CONSTRAINT telegram_broadcasts_state_check;
ALTER TABLE telegram_broadcasts ADD CONSTRAINT telegram_broadcasts_state_check
 CHECK(state IN ('draft','cancelled','running','done','stopped','r109_queued'));
ALTER TABLE telegram_broadcasts
 ADD COLUMN r109_test_only boolean NOT NULL DEFAULT false;
ALTER TABLE telegram_broadcast_deliveries
 ADD COLUMN claim_token uuid,
 ADD COLUMN lease_until timestamptz,
 ADD COLUMN attempt integer NOT NULL DEFAULT 0 CHECK(attempt>=0),
 ADD COLUMN retry_deadline timestamptz NOT NULL DEFAULT (now()+interval '24 hours'),
 ADD COLUMN dispatched_at timestamptz,
 ADD COLUMN safe_error text;
ALTER TABLE telegram_broadcast_deliveries DROP CONSTRAINT telegram_broadcast_deliveries_status_check;
ALTER TABLE telegram_broadcast_deliveries ADD CONSTRAINT telegram_broadcast_deliveries_status_check
 CHECK(status IN ('pending','claimed','sending','sent','unavailable','error','unknown','stopped','opted_out','suppressed'));
CREATE INDEX telegram_broadcast_claim_expiry ON telegram_broadcast_deliveries(lease_until)
 WHERE status IN ('claimed','sending');
