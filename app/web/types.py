"""Transport-agnostic HTTP response container shared across handlers."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class WebResponse:
    status: int
    body: bytes
    content_type: str = "application/json"
    headers: dict[str, str] = field(default_factory=dict)

    @classmethod
    def json(cls, status: int, data: dict[str, Any]) -> WebResponse:
        return cls(
            status=status,
            body=json.dumps(data).encode("utf-8"),
            content_type="application/json",
        )

    @classmethod
    def text(cls, status: int, message: str) -> WebResponse:
        return cls(status=status, body=message.encode("utf-8"), content_type="text/plain; charset=utf-8")
