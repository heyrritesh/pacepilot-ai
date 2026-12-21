"""Minimal Upstash Redis REST client using JSON-array command payloads."""
from __future__ import annotations

from typing import Any

import httpx


class UpstashRedisError(RuntimeError):
    """Raised when Upstash Redis returns a command-level error."""


class UpstashRedis:
    def __init__(
        self,
        url: str,
        token: str,
        timeout: float = 5.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base = url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}
        self._client = client or httpx.Client(timeout=timeout)

    def _command(self, *parts: str) -> Any:
        response = self._client.post(f"{self._base}/", headers=self._headers, json=list(parts))
        response.raise_for_status()
        data = response.json()
        if data.get("error"):
            raise UpstashRedisError(data["error"])
        return data.get("result")

    def get(self, key: str) -> str | None:
        return self._command("GET", key)

    def get_del(self, key: str) -> str | None:
        """Atomically fetch and delete a key (prevents TOCTOU races)."""
        return self._command("GETDEL", key)

    def set(self, key: str, value: str, ex: int | None = None) -> None:
        if ex:
            self._command("SET", key, value, "EX", str(ex))
        else:
            self._command("SET", key, value)

    def set_nx(self, key: str, value: str, ex: int) -> bool:
        """Atomic SET NX EX — returns True only if this caller acquired the key."""
        return self._command("SET", key, value, "NX", "EX", str(ex)) == "OK"

    def delete(self, key: str) -> None:
        self._command("DEL", key)

    def expire(self, key: str, seconds: int) -> None:
        self._command("EXPIRE", key, str(seconds))

    def incr(self, key: str) -> int:
        return int(self._command("INCR", key))

    def eval_script(self, script: str, keys: list[str], args: list[str]) -> Any:
        """Execute a small server-side Lua script atomically."""
        return self._command("EVAL", script, str(len(keys)), *keys, *args)
