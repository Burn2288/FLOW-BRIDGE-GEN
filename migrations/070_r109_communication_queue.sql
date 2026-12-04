-- Extend the existing queue; no second sender or runtime activation.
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
