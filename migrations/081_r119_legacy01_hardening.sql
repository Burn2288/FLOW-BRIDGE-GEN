-- LEGACY-01 pre-deploy hardening for R1-19 top-up preset invariants and invoice snapshot history.
-- Never removes existing legacy rows and preserves rev-0 non-XTR compatibility baseline.

CREATE OR REPLACE FUNCTION r119_enforce_preset_invariants() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    active_cnt integer;
BEGIN
    -- Unconditionally reject active XTR / telegram_stars presets unless an explicit owner policy is implemented.
    IF NEW.enabled AND NOT NEW.archived AND (NEW.gateway_id = 'telegram_stars' OR NEW.currency = 'XTR') THEN
        RAISE EXCEPTION 'XTR active topup presets are prohibited without owner policy'
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.enabled AND NOT NEW.archived AND (
        NEW.changed_by IS NOT NULL
        OR NEW.revision > 1
        OR EXISTS (SELECT 1 FROM r119_gateway_heads WHERE gateway_id = NEW.gateway_id AND revision > 0)
        OR EXISTS (SELECT 1 FROM r119_preset_versions WHERE gateway_id = NEW.gateway_id)
    ) THEN
        PERFORM pg_advisory_xact_lock(hashtextextended('r119-presets:' || NEW.gateway_id || ':' || NEW.currency, 0));

        IF EXISTS (
            SELECT 1 FROM topup_presets
            WHERE gateway_id = NEW.gateway_id
              AND currency = NEW.currency
              AND amount = NEW.amount
              AND enabled
              AND NOT archived
              AND (NEW.id IS NULL OR id <> NEW.id)
        ) THEN
            RAISE EXCEPTION 'duplicate active topup preset amount for gateway and currency'
                USING ERRCODE = 'unique_violation';
        END IF;

        SELECT count(*) INTO active_cnt
        FROM topup_presets
        WHERE gateway_id = NEW.gateway_id
          AND currency = NEW.currency
          AND enabled
          AND NOT archived
          AND (NEW.id IS NULL OR id <> NEW.id);

        IF active_cnt >= 12 THEN
            RAISE EXCEPTION 'active topup presets limit (12) exceeded for gateway and currency'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END
$$;

CREATE OR REPLACE FUNCTION r119_preserve_topup_snapshot() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (OLD.gateway_id IS NOT NULL AND NEW.gateway_id IS DISTINCT FROM OLD.gateway_id)
           OR (OLD.gateway_version_id IS NOT NULL AND NEW.gateway_version_id IS DISTINCT FROM OLD.gateway_version_id)
           OR (OLD.preset_id IS NOT NULL AND NEW.preset_id IS DISTINCT FROM OLD.preset_id)
           OR (OLD.preset_revision IS NOT NULL AND NEW.preset_revision IS DISTINCT FROM OLD.preset_revision)
           OR (OLD.selector_kind IS NOT NULL AND (
                NEW.gateway_id, NEW.gateway_version_id, NEW.preset_id, NEW.preset_revision, NEW.selector_kind
              ) IS DISTINCT FROM (
                OLD.gateway_id, OLD.gateway_version_id, OLD.preset_id, OLD.preset_revision, OLD.selector_kind
              )) THEN
            RAISE EXCEPTION 'topup gateway snapshot immutable';
        END IF;
    END IF;

    IF NEW.selector_kind IS NOT NULL AND (TG_OP = 'INSERT' OR OLD.selector_kind IS NULL) THEN
        IF NEW.gateway_id IS NOT NULL AND NEW.gateway_version_id IS NOT NULL THEN
            IF NOT EXISTS (
                SELECT 1 FROM payment_gateway_versions v
                WHERE v.id = NEW.gateway_version_id
                  AND v.gateway_id = NEW.gateway_id
            ) THEN
                RAISE EXCEPTION 'topup gateway_version_id does not belong to gateway_id'
                    USING ERRCODE = 'foreign_key_violation';
            END IF;
        END IF;

        IF NEW.selector_kind = 'preset'
           AND NEW.gateway_id IS NOT NULL
           AND NEW.preset_id IS NOT NULL
           AND NEW.preset_revision IS NOT NULL THEN
            IF NOT EXISTS (
                SELECT 1 FROM topup_presets p
                WHERE p.id = NEW.preset_id
                  AND p.gateway_id = NEW.gateway_id
            ) THEN
                RAISE EXCEPTION 'topup preset_id does not belong to gateway_id'
                    USING ERRCODE = 'foreign_key_violation';
            END IF;

            IF NOT (
                EXISTS (
                    SELECT 1 FROM r119_preset_versions pv
                    WHERE pv.preset_id = NEW.preset_id
                      AND pv.gateway_id = NEW.gateway_id
                      AND pv.revision = NEW.preset_revision
                )
                OR (
                    NEW.preset_revision = 1
                    AND EXISTS (
                        SELECT 1 FROM topup_presets p
                        WHERE p.id = NEW.preset_id
                          AND p.gateway_id = NEW.gateway_id
                          AND p.revision = 1
                    )
                )
            ) THEN
                RAISE EXCEPTION 'topup preset_revision does not exist for preset_id and gateway_id'
                    USING ERRCODE = 'foreign_key_violation';
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END
$$;
