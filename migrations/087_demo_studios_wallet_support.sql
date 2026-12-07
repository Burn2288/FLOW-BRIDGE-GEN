-- Additive FUNCTIONAL_TEST demo enablement support (zero new tables, zero live/TOPUP_V2 changes).
-- Allows task_reserve / task_capture / task_release on wallets(mode='demo') cleanly isolated
-- from live wallets and referral rewards, and admits synthetic 'demo' studio work rows.

ALTER TABLE ledger DROP CONSTRAINT ledger_task_movement;
ALTER TABLE ledger ADD CONSTRAINT ledger_task_movement CHECK(
    (task_quote_id IS NULL AND kind NOT IN ('task_reserve','task_capture','task_release','task_refund'))
 OR (task_quote_id IS NOT NULL AND job_id IS NULL AND payment_id IS NULL AND (
        (mode IN ('demo','live') AND (
            (kind='task_reserve' AND da<0 AND dr=-da)
         OR (kind='task_capture' AND da=0 AND dr<0)
         OR (kind='task_release' AND da>0 AND dr=-da)
        ))
     OR (mode='live' AND kind='task_refund' AND da>0 AND dr=0)
    ))
);

CREATE OR REPLACE FUNCTION verify_task_movement() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM task_price_quotes q
        WHERE q.id=NEW.task_quote_id AND q.user_id=NEW.user_id AND (q.price->>'total')::numeric=abs(NEW.dr)
    ) THEN RAISE EXCEPTION 'task movement mismatch'; END IF;
    IF NEW.kind<>'task_reserve' AND NOT EXISTS (
        SELECT 1 FROM ledger r WHERE r.task_quote_id=NEW.task_quote_id AND r.kind='task_reserve' AND r.mode=NEW.mode
    ) THEN RAISE EXCEPTION 'task reservation missing'; END IF;
    RETURN NEW;
END $$;

DROP TRIGGER zz_pin_referral_policy ON ledger;
CREATE TRIGGER zz_pin_referral_policy AFTER INSERT ON ledger
    FOR EACH ROW WHEN (NEW.kind='task_reserve' AND NEW.mode='live') EXECUTE FUNCTION pin_referral_policy();

DO $$
DECLARE c_name name;
BEGIN
    SELECT conname INTO c_name
    FROM pg_constraint
    WHERE conrelid='video_jobs'::regclass AND contype='c'
      AND pg_get_constraintdef(oid) LIKE '%anymodel%';
    IF c_name IS NOT NULL THEN
        EXECUTE format('ALTER TABLE video_jobs DROP CONSTRAINT %I', c_name);
    END IF;
END $$;
ALTER TABLE video_jobs ADD CONSTRAINT video_jobs_provider_check
    CHECK (provider IN ('clodex','anymodel','demo'));

DO $$
DECLARE c_name name;
BEGIN
    SELECT conname INTO c_name
    FROM pg_constraint
    WHERE conrelid='task_speech_works'::regclass AND contype='c'
      AND pg_get_constraintdef(oid) LIKE '%anymodel%';
    IF c_name IS NOT NULL THEN
        EXECUTE format('ALTER TABLE task_speech_works DROP CONSTRAINT %I', c_name);
    END IF;
END $$;
ALTER TABLE task_speech_works ADD CONSTRAINT task_speech_works_provider_check
    CHECK (provider IN ('anymodel','clodex','demo'));

DO $$
DECLARE u_name name;
BEGIN
    SELECT conname INTO u_name
    FROM pg_constraint
    WHERE conrelid='clodex_music_jobs'::regclass AND contype='u'
      AND pg_get_constraintdef(oid) = 'UNIQUE (provider, user_id)';
    IF u_name IS NOT NULL THEN
        EXECUTE format('ALTER TABLE clodex_music_jobs DROP CONSTRAINT %I', u_name);
    END IF;
END $$;
CREATE UNIQUE INDEX clodex_music_jobs_pilot_one_per_user
    ON clodex_music_jobs(provider, user_id)
    WHERE provider <> 'demo';

ALTER TABLE image_works DROP CONSTRAINT image_works_filename_check;
ALTER TABLE image_works ADD CONSTRAINT image_works_filename_check
    CHECK (filename IN ('result.png','result.jpg','result.bin','test.png','demo.png'));
