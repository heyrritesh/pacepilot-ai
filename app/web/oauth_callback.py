"""Strava OAuth 2.0 callback handler with atomic CSRF state and athlete-ID verification."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Protocol

import httpx

from app.clients.strava import StravaTokens
from app.web.types import WebResponse

logger = logging.getLogger(__name__)

STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"


class TokenSaver(Protocol):
    def save(self, tokens: StravaTokens) -> None: ...


def handle_get(
    query: dict[str, str],
    *,
    consume_state: Callable[[str], bool],
    client_id: str,
    client_secret: str,
    token_store: TokenSaver,
    expected_athlete_id: int | None = None,
    http_client: httpx.Client | None = None,
) -> WebResponse:
    error = query.get("error")
    if error:
        return WebResponse.text(200, f"Authorization denied: {error}")

    code = query.get("code")
    state = query.get("state")
    if not code or not state:
        return WebResponse.json(400, {"error": "missing code or state"})
    if not consume_state(state):
        return WebResponse.json(400, {"error": "invalid or expired state — restart authorization"})

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=15.0)
    try:
        response = client.post(
            STRAVA_TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "grant_type": "authorization_code",
            },
        )
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPError:
        logger.exception("Strava OAuth token exchange failed.")
        return WebResponse.json(502, {"error": "failed to exchange authorization code with Strava"})
    finally:
        if owns_client:
            client.close()

    athlete = data.get("athlete") or {}
    athlete_id = athlete.get("id")
    if expected_athlete_id is not None and athlete_id is not None and int(athlete_id) != expected_athlete_id:
        logger.warning("Rejected OAuth callback for unexpected athlete_id=%s", athlete_id)
        return WebResponse.json(403, {"error": "authorized Strava athlete does not match configured owner"})

    token_store.save(
        StravaTokens(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_at=int(data["expires_at"]),
        )
    )
    return WebResponse.text(200, "VayuFit connected to Strava. You can close this tab.")
