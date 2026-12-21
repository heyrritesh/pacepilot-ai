-- Daily bodyweight, sleep, soreness, and energy readiness logs.
-- Enables relative strength (e1RM / bodyweight) and recovery-aware coaching.

CREATE TABLE IF NOT EXISTS readiness_logs (
    log_date      DATE PRIMARY KEY,
    bodyweight_kg DOUBLE PRECISION CHECK (bodyweight_kg IS NULL OR bodyweight_kg > 0),
    sleep_hours   DOUBLE PRECISION CHECK (sleep_hours IS NULL OR (sleep_hours >= 0 AND sleep_hours <= 24)),
    soreness      SMALLINT CHECK (soreness IS NULL OR (soreness >= 1 AND soreness <= 10)),
    energy        SMALLINT CHECK (energy IS NULL OR (energy >= 1 AND energy <= 10)),
    notes         TEXT NOT NULL DEFAULT '',
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
