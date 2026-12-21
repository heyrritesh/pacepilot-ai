"""Strava webhook validation (GET) and fast event enqueue (POST).

POST always returns HTTP 200 after validating/logging because Strava drops
webhook events permanently after repeated non-200 responses.
"""
from __future__ import annotations

import json
import logging
from typing import Protocol

from app.security.auth import event_hash, verify_strava_verify_token, verify_strava_webhook_identity
from app.storage.event_log import EventLog
from app.web.types import WebResponse

logger = logging.getLogger(__name__)


class QueuePublisher(Protocol):
    def publish(self, destination_url: str, payload: dict, delay_seconds: int | None = None) -> dict: ...


def handle_get(query: dict[str, str], *, verify_token: str) -> WebResponse:
    if not verify_strava_verify_token(query.get("hub.verify_token"), verify_token):
        return WebResponse.json(403, {"error": "invalid verify_token"})
    return WebResponse.json(200, {"hub.challenge": query.get("hub.challenge", "")})


def handle_post(
    body: bytes,
    *,
    expected_subscription_id: int,
    expected_athlete_id: int,
    event_log: EventLog,
    queue: QueuePublisher,
    worker_url: str,
) -> WebResponse:
    try:
        payload = json.loads(body)
        subscription_id = payload.get("subscription_id")
        owner_id = payload.get("owner_id")

        if not verify_strava_webhook_identity(
            subscription_id,
            owner_id,
            expected_subscription_id=expected_subscription_id,
            expected_athlete_id=expected_athlete_id,
        ):
            if expected_subscription_id < 0:
                logger.error(
                    "STRAVA_SUBSCRIPTION_ID is not configured — dropping webhook for subscription %s.",
                    subscription_id,
                )
            else:
                logger.info(
                    "Ignoring Strava event for subscription %s / owner %s.",
                    subscription_id,
                    owner_id,
                )
            return WebResponse.json(200, {"status": "ignored_not_ours"})

        object_type = payload.get("object_type")
        aspect_type = payload.get("aspect_type")
        object_id = payload.get("object_id")
        event_time = int(payload.get("event_time", 0))

        if object_type == "athlete" and payload.get("updates", {}).get("authorized") == "false":
            queue.publish(worker_url, {"kind": "strava_deauthorized"})
            return WebResponse.json(200, {"status": "deauth_queued"})

        if object_type != "activity":
            return WebResponse.json(200, {"status": "ignored_object_type"})

        h = event_hash("strava", str(object_id), str(aspect_type), event_time)
        if not event_log.try_claim(provider="strava", event_hash=h, payload=payload):
            return WebResponse.json(200, {"status": "duplicate"})

        queue.publish(
            worker_url,
            {
                "kind": "strava_activity",
                "object_id": object_id,
                "object_type": object_type,
                "aspect_type": aspect_type,
                "event_hash": h,
            },
        )
        return WebResponse.json(200, {"status": "queued"})
    except Exception:
        logger.exception("Unhandled error in Strava webhook POST handler.")
        return WebResponse.json(200, {"status": "error_logged"})
