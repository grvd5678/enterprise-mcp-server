"""Pure ASGI middleware for SSE/HTTP API key authentication and sliding-window rate limiting."""

from collections import defaultdict, deque
import json
import secrets
import time
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send


async def _send_json_error(
    send: Send,
    status_code: int,
    detail: str,
    extra_headers: list[tuple[bytes, bytes]] | None = None,
) -> None:
    """Send a minimal JSON error response directly over ASGI without buffering streams."""
    body = json.dumps({"error": detail}).encode("utf-8")
    headers: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    if extra_headers:
        headers.extend(extra_headers)

    await send({"type": "http.response.start", "status": status_code, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class BearerAuthMiddleware:
    """Pure ASGI Bearer token authentication middleware for SSE and Streamable HTTP transports."""

    def __init__(self, app: ASGIApp, api_key: str | None, exempt_paths: set[str] | None = None) -> None:
        self.app = app
        self.api_key = api_key
        self.exempt_paths = exempt_paths or {"/health"}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.api_key:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in self.exempt_paths:
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        auth_header = headers.get(b"authorization", b"").decode("latin-1")

        if not auth_header.startswith("Bearer "):
            await _send_json_error(
                send,
                401,
                "Missing or invalid Authorization Bearer token.",
                [(b"www-authenticate", b"Bearer")],
            )
            return

        token = auth_header[len("Bearer "):].strip()
        if not secrets.compare_digest(token, self.api_key):
            await _send_json_error(
                send,
                401,
                "Invalid API key.",
                [(b"www-authenticate", b"Bearer")],
            )
            return

        await self.app(scope, receive, send)


class RateLimitMiddleware:
    """Pure ASGI sliding-window rate limiter per client IP."""

    def __init__(self, app: ASGIApp, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.app = app
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = defaultdict(deque)

    def _get_client_ip(self, scope: Scope) -> str:
        headers = dict(scope.get("headers", []))
        forwarded = headers.get(b"x-forwarded-for", b"").decode("latin-1").strip()
        if forwarded:
            return forwarded.split(",")[0].strip()
        client: Any = scope.get("client")
        return client[0] if client else "unknown"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self.max_requests <= 0:
            await self.app(scope, receive, send)
            return

        client_ip = self._get_client_ip(scope)
        now = time.monotonic()
        cutoff = now - self.window_seconds

        timestamps = self._requests[client_ip]
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()

        if len(timestamps) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - timestamps[0])))
            await _send_json_error(
                send,
                429,
                f"Rate limit exceeded ({self.max_requests} requests per {self.window_seconds}s).",
                [(b"retry-after", str(retry_after).encode("ascii"))],
            )
            return

        timestamps.append(now)
        await self.app(scope, receive, send)
