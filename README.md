# pacepilot-ai (**VayuFit**)

[![CI](https://github.com/heyrritesh/pacepilot-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/heyrritesh/pacepilot-ai/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**VayuFit** is a production-grade, personal AI fitness coaching bot on Telegram powered by **Strava webhooks**, **deterministic Python sports science analytics**, **Matplotlib chart generation**, and **Google Gemini** multi-agent reasoning.

Every completed strength session (synced from Hevy to Strava) or endurance workout triggers an automated deep-dive briefing with charts within ~60 seconds, followed by a 30-minute sliding-window coaching conversation. **All arithmetic happens in plain Python — the LLM never calculates numbers.**

---

## Screenshots / Demo

> _Placeholders — add GIFs/screenshots of live Telegram briefings and charts once deployed._
>
> - `docs/demo-strength-briefing.png` — Post-workout lifting briefing + volume-by-muscle chart
> - `docs/demo-run-briefing.png` — Post-run Δt-weighted HR zone chart + decoupling analysis
> - `docs/demo-chat.gif` — Multi-turn follow-up conversation with in-chat e1RM chart

---

## Key Features

- **Zero-Hallucination Math:** Volume, Epley/Brzycki e1RM, PRs, bilateral dumbbell doubling, fatigue drop-off, push/pull & upper/lower ratios, Δt-weighted HR zones, aerobic decoupling, Efficiency Factor, TRIMP, ACWR, and run classification are all computed deterministically in `app/metrics/`.
- **Proactive + Conversational Coaching:**
  - Mode A: Automatic multi-message briefing burst with inline action buttons (`Chart`, `vs last time`, `Next session`, `Ask`).
  - Mode B: 30-minute Redis-backed sliding-window chat with explicit focus state, pronoun resolution, and live in-conversation chart rendering.
- **24 Dark-Themed Chart Presets (`app/charts/`):** 12 strength (`s01`–`s12`), 10 endurance (`e01`–`e10`), and 2 cross-domain (`x01`–`x02`), rendered in-memory via Matplotlib `Agg`.
- **Self-Maintaining Muscle Group Resolution:** Static JSON seed → PostgreSQL cache (`learned_exercise_muscles`) → one-time LLM classification with vocabulary allowlist and confidence floor (`manual` overrides protected).
- **No Hevy Pro Required:** Parses Hevy's Strava activity description directly (validated against real export fixtures in `tests/fixtures/`).
- **Production Hardening:**
  - Fernet-encrypted OAuth tokens at rest + owner-safe Redis distributed refresh lock
  - Atomic single-use CSRF OAuth `state` (`GETDEL`) + owner athlete-ID verification
  - Constant-time webhook secret checks + QStash HS256 JWT verification (base64 body digest)
  - Idempotent PostgreSQL writes (child rows replaced transactionally per `strava_id`)
  - Telegram `update_id` deduplication + HTML whitelist sanitizer/tag-balanced chunker
  - Strava HTTP 429 retry/backoff, pagination helper, and Redis-cached rate limits
  - Secret-redacting logging filter wired at startup
  - Graceful deterministic fallbacks when Gemini is disabled or hits its UTC daily call cap
- **Full Command Suite:** `/start`, `/help`, `/last`, `/week`, `/pr`, `/chart [exercise]`, `/compare`, `/profile [goal <text>]`, `/forget`, `/debug`.

---

## Architecture

```mermaid
flowchart LR
    Strava["Strava API & Webhooks"] -->|POST /api/webhook/strava| API["api/index.py (WSGI)"]
    Telegram["Telegram Bot Webhook"] -->|POST /api/webhook/telegram| API
    Cron["Vercel Cron"] -->|GET /api/cron/*| API
    API -->|dedupe & enqueue| QStash["Upstash QStash"]
    QStash -->|JWT-verified POST /api/worker| Worker["app/web/worker.py"]
    Worker -->|fetch activity/streams/laps| Strava
    Worker --> Data["Data Agent (Pure Python Metrics & Parser)"]
    Data --> PG["PostgreSQL (Neon / Supabase)"]
    Worker --> Mem["Session Manager (Upstash Redis, 30m TTL)"]
    Worker --> Agents["Gemini Agents (Orchestrator / Analysts / Chart / Chat)"]
    Agents --> Charts["Matplotlib Renderer (24 PNG Presets)"]
    Agents --> Render["Telegram HTML Sanitizer & Chunker"]
    Charts --> TGOut["Telegram sendMessage / sendPhoto"]
    Render --> TGOut
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Runtime & Deployment | Python 3.12, single WSGI entrypoint (`api/index.py`), Vercel Serverless + Cron, Docker |
| Validation & HTTP | `pydantic` v2, `pydantic-settings`, `httpx` |
| AI / LLM | Google Gemini (`google-genai`, structured JSON output, versioned `app/prompts/*.md`) |
| Database | PostgreSQL (`psycopg[binary]` v3) |
| Cache & Queue | Upstash Redis (REST) & Upstash QStash |
| Visualization | Matplotlib (`Agg`), NumPy |
| Security | `cryptography` (Fernet), `pyjwt` (HS256), `hmac` constant-time checks, regex log redaction |
| Quality & CI | `pytest`, `pytest-cov`, `ruff`, `mypy`, GitHub Actions |

---

## Repository Layout

```text
api/index.py          Single WSGI entrypoint (Vercel + Gunicorn compatible)
app/
  config.py           Centralized env-var loading & fail-fast validation
  clients/            Strava, Telegram, and Gemini API clients
  agents/             Orchestrator, Data Agent, Strength/Endurance Analysts, Chart, Conversation
  metrics/            Pure-Python strength & endurance engines + 3-tier muscle resolver
  charts/             Dark theme + 24 Matplotlib PNG presets (s01–s12, e01–e10, x01–x02)
  parsers/            Hevy-to-Strava description parser
  memory/             Redis 30-minute sliding-window session state
  render/             Restricted Markdown -> sanitized, balanced, chunked Telegram HTML
  security/           Auth verification, Fernet crypto, secret-redacting log filter
  storage/            Postgres repos, Redis client, atomic OAuth state, owner-safe lock, QStash
  prompts/            Versioned prompt templates (*.md)
  web/                Transport-agnostic handlers & worker pipeline
  platform/           WSGI adapter & dependency-injection wiring
migrations/           Idempotent SQL schema files
scripts/              CLI tools (migrations, OAuth, webhooks, backfill, wipe)
tests/                Unit + WSGI integration tests & real Hevy fixtures
```

---

## Setup Instructions

### 1. Local Development

```bash
cp .env.example .env
# Fill in credentials in .env — never commit .env

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest
```

Generate local secrets:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_hex(32))"                                    # INTERNAL_API_SECRET
python -c "import secrets; print(secrets.token_hex(16))"                                    # STRAVA_VERIFY_TOKEN / TELEGRAM_WEBHOOK_SECRET
```

### 2. Apply Database Schema

```bash
python scripts/apply_migrations.py
```

### 3. Run Locally with Docker Compose

```bash
docker compose up --build
# Health check: curl http://localhost:8000/api/health
```

### 4. Deploy to Vercel (Free Tier)

1. Push this repo to GitHub and import it in [Vercel](https://vercel.com).
2. Add every variable from `.env.example` in **Project Settings → Environment Variables**.
3. Also add `CRON_SECRET` set to the exact same value as `INTERNAL_API_SECRET`.
4. Deploy and copy your live `https://<app>.vercel.app` URL into `APP_URL`, then redeploy.
5. Run one-time setup scripts locally with your `.env` configured:

```bash
python scripts/bootstrap_oauth.py
python scripts/setup_strava_webhook.py create   # copy returned id into STRAVA_SUBSCRIPTION_ID & redeploy
python scripts/setup_telegram_webhook.py set
python scripts/backfill_history.py --days 90    # optional: seed history for day-one PRs & ACWR
```

---

## Environment Variables

See [`.env.example`](./.env.example) for the complete, documented list:

| Group | Variables |
|---|---|
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_OWNER_CHAT_ID` |
| Strava | `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET`, `STRAVA_VERIFY_TOKEN`, `STRAVA_ATHLETE_ID`, `STRAVA_API_BASE`, `STRAVA_SUBSCRIPTION_ID` |
| Gemini | `GEMINI_API_KEY`, `GEMINI_MODEL_ORCHESTRATOR`, `GEMINI_MODEL_ANALYST`, `GEMINI_MODEL_CONVERSATION`, `GEMINI_DAILY_CALL_CAP` |
| Storage & Queue | `DATABASE_URL`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`, `QSTASH_TOKEN`, `QSTASH_CURRENT_SIGNING_KEY`, `QSTASH_NEXT_SIGNING_KEY` |
| App & Security | `APP_URL`, `ENCRYPTION_KEY`, `INTERNAL_API_SECRET`, `CRON_SECRET` (Vercel), `SESSION_TTL_SECONDS`, `LOG_LEVEL`, `STRAVA_LLM_ANALYSIS_ENABLED`, `STRAVA_CACHE_TTL_DAYS`, `BRIEFING_MIN_DURATION_SECONDS`, `BRIEFING_MIN_DISTANCE_METERS` |
| Athlete Profile | `MAX_HR`, `RESTING_HR`, `LTHR`, `BODYWEIGHT_KG`, `WEIGHT_UNIT`, `DISTANCE_UNIT`, `TRAINING_GOAL` |

> **Privacy:** Use a billed Google Cloud project for `GEMINI_API_KEY` if sending personal health data. Set `STRAVA_LLM_ANALYSIS_ENABLED=false` to run purely on deterministic analytics.

---

## Testing & Linting

```bash
ruff check api app scripts tests
mypy app
pytest --cov=app
```

---

## Future Improvements

- `/muscles` Telegram command to inspect and manually override LLM-learned muscle mappings (`source='manual'`).
- Render additional in-conversation chart types (`s05_session_vs_last`, `e02_hr_over_time_zoned`, `x01_training_load_acwr`) directly from Postgres history.
- Multi-tenant user support (per-athlete OAuth tokens, profiles, and Telegram chat isolation).
- Optional lightweight web dashboard (read-only training log & PR explorer) alongside the Telegram bot.
- Real Postgres integration tests in CI using a GitHub Actions `services: postgres` container.
