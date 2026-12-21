"""Manage the Strava push webhook subscription (create | view | delete)."""
from __future__ import annotations

import sys

import httpx

from app.config import get_settings


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"create", "view", "delete"}:
        raise SystemExit("Usage: python scripts/setup_strava_webhook.py <create|view|delete>")

    action = sys.argv[1]
    settings = get_settings()
    base = f"{settings.strava_api_base.rstrip('/')}/push_subscriptions"

    with httpx.Client(timeout=15.0) as client:
        if action == "create":
            resp = client.post(
                base,
                data={
                    "client_id": settings.strava_client_id,
                    "client_secret": settings.strava_client_secret,
                    "callback_url": f"{settings.app_url}/api/webhook/strava",
                    "verify_token": settings.strava_verify_token,
                },
            )
            print(resp.status_code, resp.text)
        elif action == "view":
            resp = client.get(
                base,
                params={"client_id": settings.strava_client_id, "client_secret": settings.strava_client_secret},
            )
            print(resp.status_code, resp.text)
        else:
            if not settings.strava_subscription_id:
                raise SystemExit("Set STRAVA_SUBSCRIPTION_ID in .env before deleting.")
            resp = client.delete(
                f"{base}/{settings.strava_subscription_id}",
                params={"client_id": settings.strava_client_id, "client_secret": settings.strava_client_secret},
            )
            print(resp.status_code, resp.text)


if __name__ == "__main__":
    main()
