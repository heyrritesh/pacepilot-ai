-- Learned exercise -> muscle-group mappings cached at runtime.
-- `source = 'manual'` rows are protected from automatic LLM overwrites.

CREATE TABLE IF NOT EXISTS learned_exercise_muscles (
    exercise_key     TEXT PRIMARY KEY,
    display_name     TEXT NOT NULL,
    primary_groups   TEXT[] NOT NULL DEFAULT '{}',
    secondary_groups TEXT[] NOT NULL DEFAULT '{}',
    source           TEXT NOT NULL DEFAULT 'llm' CHECK (source IN ('llm', 'manual')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
