"""Small, dependency-free security boundaries for the public reference service."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from threading import Lock
from time import monotonic
from typing import Any

from fastapi import Request
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

SAFE_HOSTED_GET_PREFIXES = (
    "/datasets",
    "/references",
    "/hosted/references",
)
SAFE_HOSTED_GET_EXACT = {
    "/",
    "/health",
    "/version",
    "/lab/capabilities",
    "/lab/gpt/status",
}
SAFE_HOSTED_POST_EXACT = {"/hosted/scientist/reference"}


def hosted_route_allowed(method: str, path: str, *, docs_enabled: bool) -> bool:
    """Fail closed: public mode exposes only immutable evidence and bounded GPT."""

    normalized_method = method.upper()
    if normalized_method == "OPTIONS":
        return True
    if normalized_method == "GET":
        if path in SAFE_HOSTED_GET_EXACT:
            return True
        if path.startswith(SAFE_HOSTED_GET_PREFIXES):
            return True
        return docs_enabled and path in {"/docs", "/redoc", "/openapi.json"}
    return normalized_method == "POST" and path in SAFE_HOSTED_POST_EXACT


class RequestSizeLimitMiddleware:
    """Reject oversized hosted request bodies, including chunked bodies."""

    def __init__(self, app: ASGIApp, limit: Callable[[], int], enabled: Callable[[], bool]):
        self.app = app
        self.limit = limit
        self.enabled = enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or not self.enabled()
            or scope.get("method") in {"GET", "HEAD", "OPTIONS"}
        ):
            await self.app(scope, receive, send)
            return
        limit = self.limit()
        headers = Headers(scope=scope)
        declared = headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            await JSONResponse(
                {"detail": "Request body exceeds the hosted-reference limit."},
                status_code=413,
            )(scope, receive, send)
            return
        buffered: list[Message] = []
        total = 0
        while True:
            message = await receive()
            buffered.append(message)
            if message["type"] == "http.disconnect":
                break
            total += len(message.get("body", b""))
            if total > limit:
                await JSONResponse(
                    {"detail": "Request body exceeds the hosted-reference limit."},
                    status_code=413,
                )(scope, receive, send)
                return
            if not message.get("more_body", False):
                break
        iterator = iter(buffered)

        async def replay() -> Message:
            try:
                return next(iterator)
            except StopIteration:
                return {"type": "http.disconnect"}

        await self.app(scope, replay, send)


class SlidingWindowLimiter:
    """Bound anonymous request bursts without adding a shared-state dependency."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, maximum: int, *, window_seconds: float = 60.0) -> bool:
        current = monotonic()
        with self._lock:
            events = self._events[key]
            while events and current - events[0] >= window_seconds:
                events.popleft()
            if len(events) >= maximum:
                return False
            events.append(current)
            if len(self._events) > 10_000:
                stale = [name for name, values in self._events.items() if not values]
                for name in stale[:2_000]:
                    self._events.pop(name, None)
            return True


def client_key(request: Request, *, trust_proxy_headers: bool) -> str:
    host = request.client.host if request.client else "unknown"
    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "").split(",", 1)[0].strip()
        if forwarded:
            host = forwarded
    return host


def set_security_headers(request: Request, response: Any) -> Any:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


async def add_security_headers(request: Request, call_next: Callable[..., Awaitable[Any]]) -> Any:
    return set_security_headers(request, await call_next(request))
