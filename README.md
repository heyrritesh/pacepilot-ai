# pacepilot-ai (**VayuFit**)

[![CI](https://github.com/heyrritesh/pacepilot-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/heyrritesh/pacepilot-ai/actions/workflows/ci.yml)
[![Live App](https://img.shields.io/badge/live-pacepilot--ai.vercel.app-C8FF00?logo=vercel&logoColor=black)](https://pacepilot-ai.vercel.app)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Live Dashboard:** https://pacepilot-ai.vercel.app  
**VayuFit** is a hybrid strength & endurance AI fitness coach built with **Python**, **PostgreSQL**, **Upstash Redis / QStash**, **Google Gemini**, **Telegram**, and a built-in **tactical dark-mode HUD web dashboard**.

It works out of the box in **Strava-Free mode** (`STRAVA_ENABLED=false`) — paste a Hevy workout, type a 1-line run (`Run 5.2 km in 29 min avg hr 150`), or drop a `.gpx`/`.tcx` file from either the browser or Telegram. Optional Strava API/webhook ingestion can be enabled at any time. **All arithmetic (volume, e1RM, PRs, HR zones, decoupling, ACWR, push/pull ratio) is computed deterministically in plain Python — the LLM only interprets precomputed numbers and never calculates them.**

---

## Screenshots

### HUD Overview & Interactive Muscle Exposure Map
Live KPIs, Front/Back SVG Muscle Exposure Map (color-coded by 30-day tonnage), Volume Trend, 12-week consistency heatmap, dynamic XP/Level/Streak HUD, and live bot handle resolved via Telegram `getMe`.

![VayuFit HUD Overview](docs/dashboard-overview.png)

### Sports-Science Analytics & Charts
Estimated 1RM progression (Epley), Muscle Volume Distribution, Push vs Pull balance ratio, Rep-Range Mix (Strength / Hypertrophy / Endurance), and dual-axis Running Distance & Pace trend.

![VayuFit Analytics and Charts](docs/dashboard-analytics.png)

### Quests, Progressive Overload & Frequency Gaps
Automatic next-session target weights (`Boss Lifts & Next Targets`), stalled-lift / deload alerts, `<2×/wk` muscle frequency gaps (`Side Quests`), and relative strength (`× BW`) unlocked by logging bodyweight.

![VayuFit Quests and Directives](docs/dashboard-quests.png)

### AI Coach Chat (Synced with Telegram)
30-minute Redis-backed sliding-window coaching chat shared between the web dashboard and your Telegram bot, with explicit focus tracking and quick-prompt chips.

![VayuFit AI Coach Chat](docs/dashboard-coach.png)

---

## Key Features

### Tactical HUD Web Dashboard (`app/web/dashboard_ui.py`)
- **HUD Overview:** Trailing 7-day volume, distance, sessions, total PRs, dynamic XP/Level/Streak readout, `7d`/`30d`/`90d`/`All` filters, interactive Front/Back SVG Muscle Exposure Map, and 12-week consistency heatmap.
- **Analytics & Charts:** Epley e1RM progression selector, Muscle Volume horizontal bars, Push vs Pull balance doughnut, Rep-Range Mix (Strength `1–5` / Hypertrophy `6–12` / Endurance `13+`), and Running Distance & Pace dual-axis chart.
- **Quests & Directives:** Deterministic stalled-lift detection (no e1RM gain in 3+ sessions), muscle frequency gap alerts (`<2×/week`), recommended next-session target weights, and relative strength (`e1RM / bodyweight`).
- **Activity Log & Trophy Room:** Full session history (responsive desktop table + mobile card list), workout detail modal with sets, computed metrics, Markdown AI coaching report, cascade delete, PR explorer, and one-click **CSV / JSON data export**.
- **+ Mission Log:** Browser ingestion for Hevy workout pastes, 1-line runs, and `.gpx`/`.tcx` uploads — runs deterministic metrics + Gemini coaching analysis and persists the briefing to Postgres immediately.
- **AI Coach Chat:** Shared 30-minute Redis session synced live with your Telegram bot.
- **Stamina & Sleep Readiness:** Daily bodyweight, sleep hours, soreness, and energy CRUD tracker feeding relative-strength ratios and coaching context.
- **Muscle Loadout:** Inspect and manually override LLM-learned exercise-to-muscle mappings (`source='manual'` overrides are protected from overwrite).
- **Productivity UX:** `Ctrl+K` / `⌘K` command palette, Desktop/Mobile preview toggle, mobile bottom nav, Quick-Start guide modal, optional `DASHBOARD_PASSWORD` auth guard, and dynamic Telegram bot username resolution via `getMe`.

### Zero-Hallucination Sports-Science Engine (`app/metrics/`)
- **Strength:** Total tonnage, Epley/Brzycki e1RM, PR detection, bilateral dumbbell doubling, fatigue drop-off, push/pull & upper/lower balance ratios, stalled-lift & progressive overload recommendations.
- **Endurance:** Δt-weighted HR zones, aerobic decoupling, Efficiency Factor, TRIMP, Acute:Chronic Workload Ratio (ACWR), and automatic run classification.
- **3-Tier Muscle Resolution:** Static JSON seed → PostgreSQL cache (`learned_exercise_muscles`) → one-time structured LLM classification with vocabulary allowlist (`manual` overrides protected).

### Telegram Bot (Strava-Free + Optional Strava Mode)
- Accepts pasted Hevy workout text, quick 1-line runs, and `.gpx`/`.tcx` file uploads directly in chat.
- Proactive post-workout briefing burst with inline action buttons (`Chart`, `vs last time`, `Next session`, `Ask`) + 30-minute conversational follow-up.
- **Commands:** `/start`, `/help`, `/last`, `/week`, `/pr`, `/chart [exercise]`, `/compare`, `/muscles`, `/profile [goal <text>]`, `/forget`, `/debug`.
- **24 Dark-Themed Matplotlib Chart Presets (`app/charts/`):** 12 strength (`s01`–`s12`), 10 endurance (`e01`–`e10`), and 2 cross-domain (`x01`–`x02`), rendered in-memory via `Agg`.

### Security & Production Hardening
- Fernet-encrypted OAuth tokens at rest + owner-safe Redis distributed refresh lock (UUID + Lua compare-and-delete)
- Atomic single-use CSRF OAuth `state` (`GETDEL`) + owner athlete-ID verification
- Constant-time webhook/dashboard secret checks + QStash HS256 JWT verification
- Idempotent PostgreSQL writes (child rows replaced transactionally per activity ID)
- Telegram `update_id` deduplication + HTML whitelist sanitizer / tag-balanced chunker
- Secret-redacting logging filter wired at startup (redacts Telegram bot tokens in URLs; silences `httpx`/`httpcore` INFO logs)
- Graceful deterministic fallbacks when Gemini is disabled, unavailable (`503`/`429`), or hits its UTC daily call cap

---

## Architecture

```mermaid
flowchart LR
    User["Athlete (Browser / Telegram)"] -->|Web UI & REST API| API["api/index.py (WSGI)"]
    User -->|Paste / Run / GPX / Commands| TG["Telegram Bot (Polling or Webhook)"]
    Strava["Strava API & Webhooks (Optional)"] -->|POST /api/webhook/strava| API
    TG -->|Webhook| API
    TG -->|Long-Polling| Poll["scripts/run_telegram_bot.py"]
    API -->|dedupe & enqueue| QStash["Upstash QStash"]
    QStash -->|JWT-verified POST /api/worker| Worker["app/web/worker.py"]
    Poll --> Worker
    Worker --> Data["Data Agent (Pure-Python Metrics & Parsers)"]
    API -->|/api/dashboard/*| Data
    Data --> PG["PostgreSQL (Neon / Supabase)"]
    Worker --> Mem["Session Manager (Upstash Redis, 30m TTL)"]
    API -->|/api/dashboard/chat| Mem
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
| Backend & Entrypoint | Python 3.12+, single WSGI entrypoint (`api/index.py`), Vercel Serverless + Cron, Docker |
| Web Dashboard | Responsive dark-mode HUD (`app/web/dashboard_ui.py`), Chart.js, inline SVG muscle map, Lucide icons |
| Validation & HTTP | `pydantic` v2, `pydantic-settings`, `httpx` |
| AI / LLM | Google Gemini (`google-genai`, structured JSON output, versioned `app/prompts/*.md`) |
| Database | PostgreSQL (`psycopg[binary]` v3) with idempotent SQL migrations |
| Cache & Queue | Upstash Redis (REST) & Upstash QStash |
| Visualization | Matplotlib (`Agg`), NumPy |
| Security | `cryptography` (Fernet), `pyjwt` (HS256), `hmac` constant-time checks, regex log redaction |
| Quality & CI | `pytest`, `pytest-cov`, `ruff`, `mypy`, GitHub Actions |

---

## Repository Layout

```text
api/index.py          Single WSGI entrypoint (Vercel + Gunicorn compatible)
docs/                 Live dashboard screenshots referenced by README
app/
  config.py           Centralized env-var loading & fail-fast validation
  clients/            Telegram, Gemini, and optional Strava API clients
  agents/             Orchestrator, Data Agent, Strength/Endurance Analysts, Chart, Conversation
  metrics/            Pure-Python strength & endurance engines + 3-tier muscle resolver
  charts/             Dark theme + 24 Matplotlib PNG presets (s01–s12, e01–e10, x01–x02)
  parsers/            Hevy description parser, quick 1-line run parser, GPX/TCX parser
  memory/             Redis 30-minute sliding-window session state
  render/             Restricted Markdown -> sanitized, balanced, chunked Telegram HTML
  security/           Auth verification, Fernet crypto, secret-redacting log filter
  storage/            Postgres repos (dashboard, history, muscles, readiness, profile), Redis, QStash
  prompts/            Versioned prompt templates (*.md)
  web/                Dashboard UI & REST API, webhook handlers, and worker pipeline
  platform/           WSGI adapter & dependency-injection wiring
migrations/           Idempotent SQL schema files (001–003)
scripts/              CLIs: run_dashboard, run_telegram_bot, apply_migrations, webhooks, OAuth, wipe
tests/                58 unit + WSGI integration tests & real Hevy fixtures
```

---

## Quick Start

### 1. Install & Configure

```bash
cp .env.example .env
# Fill in credentials in .env — never commit .env

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Generate local secrets:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_hex(32))"                                    # INTERNAL_API_SECRET
python -c "import secrets; print(secrets.token_hex(16))"                                    # TELEGRAM_WEBHOOK_SECRET
```

### 2. Apply Database Schema

```bash
python scripts/apply_migrations.py
```

Applies `001_init.sql`, `002_learned_exercise_muscles.sql`, and `003_readiness_logs.sql` (safe to re-run — all statements use `IF NOT EXISTS`).

### 3. Run Locally (Strava-Free Mode)

With `STRAVA_ENABLED=false` in `.env`, run the web dashboard and Telegram bot in two terminals:

```bash
# Terminal 1 — Web Dashboard at http://127.0.0.1:8000
python scripts/run_dashboard.py --host 127.0.0.1 --port 8000

# Terminal 2 — Telegram bot live polling
python scripts/run_telegram_bot.py
```

### 4. Run with Docker Compose

```bash
docker compose up --build
# Health check: curl http://localhost:8000/api/health
```

### 5. Deploy to Vercel (Free Tier)

1. Import this repository in [Vercel](https://vercel.com).
2. Add every variable from [`.env.example`](./.env.example) in **Project Settings → Environment Variables**.
   - Set `DASHBOARD_PASSWORD` before exposing the dashboard publicly (enforced via `X-Dashboard-Key` / `Bearer` token).
   - Set `CRON_SECRET` to the exact same value as `INTERNAL_API_SECRET`.
3. Deploy, set `APP_URL` to your `https://<app>.vercel.app` URL, and redeploy.
4. Register the Telegram webhook:

```bash
python scripts/setup_telegram_webhook.py set
```

*(Optional — only if `STRAVA_ENABLED=true`)*:

```bash
python scripts/bootstrap_oauth.py
python scripts/setup_strava_webhook.py create   # copy returned id into STRAVA_SUBSCRIPTION_ID & redeploy
python scripts/backfill_history.py --days 90    # optional: seed history for day-one PRs & ACWR
```

---

## Dashboard REST API

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/`, `/dashboard` | Tactical HUD web dashboard (injects live bot handle from `getMe`) |
| `GET` | `/api/health` | Service health + `strava_enabled` flag |
| `GET` | `/api/dashboard/overview` | 7d KPIs, totals, and athlete profile |
| `GET` | `/api/dashboard/activities` | Recent activity log |
| `GET` / `DELETE` | `/api/dashboard/activity?id=<id>` | Full detail + AI briefing / cascade delete |
| `GET` | `/api/dashboard/prs` | Lifetime personal records |
| `GET` | `/api/dashboard/exercises` | Distinct logged exercises |
| `GET` | `/api/dashboard/charts/volume` | Session tonnage trend |
| `GET` | `/api/dashboard/charts/e1rm?exercise=<key>` | Estimated 1RM time series |
| `GET` | `/api/dashboard/charts/muscles?days=30` | Muscle-group volume totals |
| `GET` | `/api/dashboard/charts/calendar?weeks=12` | Consistency heatmap counts |
| `GET` | `/api/dashboard/charts/analytics?days=30` | Push/Pull ratio, Rep-Range Mix, and Running trend |
| `GET` | `/api/dashboard/insights` | Stalled lifts, `<2×/wk` gaps, next targets, relative strength |
| `POST` | `/api/dashboard/ingest` | Ingest Hevy paste, 1-line run, or `.gpx`/`.tcx` (base64) + AI report |
| `GET` / `POST` | `/api/dashboard/chat/history`, `/api/dashboard/chat` | Shared 30-min Redis coaching chat (+ `/chat/forget`) |
| `GET` / `POST` | `/api/dashboard/muscles` | List / manually override exercise-to-muscle mappings |
| `GET` / `POST` / `DELETE` | `/api/dashboard/readiness` | Daily bodyweight, sleep, soreness, and energy tracker |
| `POST` | `/api/dashboard/profile` | Update athlete goal, HR thresholds, bodyweight, and units |
| `GET` | `/api/dashboard/export?format=csv\|json` | One-click export of activities, sets, and PRs |

---

## Environment Variables

See [`.env.example`](./.env.example) for the complete annotated template:

| Group | Variables |
|---|---|
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_OWNER_CHAT_ID` |
| Strava (Optional) | `STRAVA_ENABLED` (`false` default), `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET`, `STRAVA_VERIFY_TOKEN`, `STRAVA_ATHLETE_ID`, `STRAVA_API_BASE`, `STRAVA_SUBSCRIPTION_ID` |
| Gemini | `GEMINI_API_KEY`, `GEMINI_MODEL_ORCHESTRATOR` (`gemini-3.1-flash-lite`), `GEMINI_MODEL_ANALYST` (`gemini-3.5-flash-lite`), `GEMINI_MODEL_CONVERSATION` (`gemini-3.5-flash-lite`), `GEMINI_DAILY_CALL_CAP` |
| Storage & Queue | `DATABASE_URL`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`, `QSTASH_TOKEN`, `QSTASH_CURRENT_SIGNING_KEY`, `QSTASH_NEXT_SIGNING_KEY` |
| App & Security | `APP_URL`, `ENCRYPTION_KEY`, `INTERNAL_API_SECRET`, `DASHBOARD_PASSWORD`, `CRON_SECRET` (Vercel), `SESSION_TTL_SECONDS`, `LOG_LEVEL`, `STRAVA_LLM_ANALYSIS_ENABLED`, `STRAVA_CACHE_TTL_DAYS`, `BRIEFING_MIN_DURATION_SECONDS`, `BRIEFING_MIN_DISTANCE_METERS` |
| Athlete Profile | `MAX_HR`, `RESTING_HR`, `LTHR`, `BODYWEIGHT_KG`, `WEIGHT_UNIT`, `DISTANCE_UNIT`, `TRAINING_GOAL` |

> **Privacy:** Use a billed Google Cloud project for `GEMINI_API_KEY` if sending personal health data. Set `STRAVA_LLM_ANALYSIS_ENABLED=false` to run purely on deterministic analytics.

---

## Testing & Linting

```bash
ruff check api app scripts tests
mypy app
pytest --cov=app
```

Current status: **58 passed, 0 failed** (unit + WSGI integration tests covering metrics math, parsers, HTML sanitizer/chunker, 24 charts, dynamic bot handle injection, dashboard REST APIs, chat lifecycle, and Strava-Free workflows).

---

## Future Improvements

- **Faster AI Coach Chat:** Add optimistic UI rendering, in-flight duplicate-send guard, and keyword fast-routing to skip the extra Gemini orchestrator call on straightforward intents (PRs, weekly summary, last workout) and reduce free-tier RPM usage.
- **Additional In-Chat Chart Presets:** Wire more presets (`s05_session_vs_last`, `e02_hr_over_time_zoned`, `x01_training_load_acwr`) directly into conversational follow-up replies.
- **Multi-Tenant Support:** Per-athlete profiles, isolated Telegram chat IDs, and encrypted per-user credentials.
- **Live Postgres CI Job:** Run integration tests against a `services: postgres` container in GitHub Actions.
