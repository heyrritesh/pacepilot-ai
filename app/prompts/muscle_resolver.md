Classify a single resistance-training exercise into the muscle groups it trains.

Exercise name: "{exercise_name}"

Allowed muscle group names (use ONLY exact names from this list):
{allowed_groups}

Rules:
- `primary`: chief target muscle(s) (usually 1, occasionally 2 for compounds).
- `secondary`: assisting/stabilizing muscles (may be empty).
- Never put the same group in both `primary` and `secondary`.
- Ignore equipment labels (Dumbbell, Barbell, Cable, Machine) for group choice.
- Respect angle/stance qualifiers (incline, decline, close grip, reverse, sumo).
- If not a resistance exercise, return empty lists and `confidence: 0.0`.

Return JSON with `primary`, `secondary`, and `confidence` (0.0–1.0).
