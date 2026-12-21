"""Generate a one-time Strava OAuth 2.0 authorization URL with CSRF state."""
from __future__ import annotations

import secrets
from urllib.parse import urlencode

from app.config import get_settings
from app.platform.bootstrap import build_redis
from app.storage.oauth_state import create_oauth_state

STRAVA_AUTH_URL = "https://www.strava.com/oauth/authorize"


def main() -> None:
    settings = get_settings()
    redis = build_redis(settings)
    state = secrets.token_urlsafe(24)
    create_oauth_state(redis, state, ttl_seconds=600)

    params = {
        "client_id": settings.strava_client_id,
        "redirect_uri": f"{settings.app_url}/api/oauth/strava/callback",
        "response_type": "code",
        "approval_prompt": "auto",
        "scope": "read,activity:read_all",
        "state": state,
    }
    print("Open this URL in your browser to connect Strava to VayuFit:\n")
    print(f"{STRAVA_AUTH_URL}?{urlencode(params)}")


if __name__ == "__main__":
    main()
