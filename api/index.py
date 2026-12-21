"""Single Vercel Python WSGI entrypoint for VayuFit (pacepilot-ai)."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.clients.telegram import TelegramClient
from app.config import get_settings
from app.platform.bootstrap import build_worker_deps
from app.platform.http_adapter import read_body, read_headers, read_query, wsgi_response
from app.security.auth import constant_time_eq
from app.security.crypto import TokenCipher
from app.security.redact import configure_logging
from app.storage.db import Database
from app.storage.event_log import EventLog
from app.storage.oauth_state import consume_oauth_state
from app.storage.oauth_tokens import PostgresTokenStore
from app.storage.queue import QStashQueue
from app.storage.redis import UpstashRedis
from app.web import cron, oauth_callback, strava_webhook, telegram_webhook
from app.web import worker as worker_module
from app.web.types import WebResponse


def create_app(
    *,
    settings: Any | None = None,
    db: Any | None = None,
    redis: Any | None = None,
    event_log: Any | None = None,
    queue: Any | None = None,
    token_store: Any | None = None,
    telegram: Any | None = None,
    worker_deps: Any | None = None,
) -> Callable[[dict[str, Any], Callable[..., Any]], list[bytes]]:
    """App factory enabling full WSGI integration tests without live credentials."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    _db = db or Database(cfg.database_url)
    _redis = redis or UpstashRedis(cfg.upstash_redis_rest_url, cfg.upstash_redis_rest_token)
    _event_log = event_log or EventLog(_db)
    _queue = queue or QStashQueue(cfg.qstash_token)
    _worker_url = f"{cfg.app_url}/api/worker"
    _token_store = token_store or PostgresTokenStore(_db, TokenCipher(cfg.encryption_key))
    _telegram = telegram or TelegramClient(cfg.telegram_bot_token)
    _worker_deps = worker_deps or build_worker_deps(cfg)

    def _check_cron_auth(headers: dict[str, str]) -> bool:
        return constant_time_eq(headers.get("Authorization", ""), f"Bearer {cfg.internal_api_secret}")

    def _route_get(path: str, environ: dict[str, Any]) -> WebResponse:
        if path == "/api/health":
            return WebResponse.json(
                200,
                {
                    "status": "ok",
                    "service": "vayufit",
                    "strava_enabled": bool(getattr(cfg, "strava_enabled", True)),
                },
            )

        if path == "/api/webhook/strava":
            if not getattr(cfg, "strava_enabled", True):
                return WebResponse.json(200, {"status": "strava_disabled"})
            return strava_webhook.handle_get(read_query(environ), verify_token=cfg.strava_verify_token)

        if path == "/api/oauth/strava/callback":
            if not getattr(cfg, "strava_enabled", True):
                return WebResponse.json(404, {"error": "strava integration disabled"})
            return oauth_callback.handle_get(
                read_query(environ),
                consume_state=lambda state: consume_oauth_state(_redis, state),
                client_id=cfg.strava_client_id,
                client_secret=cfg.strava_client_secret,
                token_store=_token_store,
                expected_athlete_id=cfg.strava_athlete_id,
            )

        if path == "/api/cron/purge_cache":
            if not _check_cron_auth(read_headers(environ)):
                return WebResponse.json(401, {"error": "unauthorized"})
            return WebResponse.json(200, {"purged_rows": cron.purge_expired_activities(_db)})

        if path == "/api/cron/weekly_digest":
            if not _check_cron_auth(read_headers(environ)):
                return WebResponse.json(401, {"error": "unauthorized"})
            stats = cron.compute_weekly_stats(_db)
            _telegram.send_markdown(cfg.telegram_owner_chat_id, cron.weekly_digest_text(**stats))
            return WebResponse.json(200, stats)

        return WebResponse.json(404, {"error": "not found"})

    def _route_post(path: str, environ: dict[str, Any]) -> WebResponse:
        if path == "/api/webhook/strava":
            if not getattr(cfg, "strava_enabled", True):
                return WebResponse.json(200, {"status": "strava_disabled"})
            return strava_webhook.handle_post(
                read_body(environ),
                expected_subscription_id=cfg.strava_subscription_id if cfg.strava_subscription_id is not None else -1,
                expected_athlete_id=cfg.strava_athlete_id,
                event_log=_event_log,
                queue=_queue,
                worker_url=_worker_url,
            )

        if path == "/api/webhook/telegram":
            return telegram_webhook.handle_post(
                read_headers(environ),
                read_body(environ),
                webhook_secret=cfg.telegram_webhook_secret,
                owner_chat_id=cfg.telegram_owner_chat_id,
                queue=_queue,
                worker_url=_worker_url,
            )

        if path == "/api/worker":
            return worker_module.handle_post(
                read_headers(environ),
                read_body(environ),
                endpoint_url=_worker_url,
                current_signing_key=cfg.qstash_current_signing_key,
                next_signing_key=cfg.qstash_next_signing_key,
                deps=_worker_deps,
            )

        return WebResponse.json(404, {"error": "not found"})

    def wsgi_app(environ: dict[str, Any], start_response: Callable[..., Any]) -> list[bytes]:
        method = environ.get("REQUEST_METHOD", "GET")
        path = environ.get("PATH_INFO", "")
        if method == "GET":
            response = _route_get(path, environ)
        elif method == "POST":
            response = _route_post(path, environ)
        else:
            response = WebResponse.json(405, {"error": "method not allowed"})
        return wsgi_response(response, start_response)

    return wsgi_app


# Lazy singleton initialization avoids touching env vars on test imports when using create_app().
_app_instance: Callable[[dict[str, Any], Callable[..., Any]], list[bytes]] | None = None


def app(environ: dict[str, Any], start_response: Callable[..., Any]) -> list[bytes]:
    global _app_instance
    if _app_instance is None:
        _app_instance = create_app()
    return _app_instance(environ, start_response)
