"""Same-origin writes, bounded bodies, private browser sessions, and rate limits."""

from __future__ import annotations

import os
import time
from collections import OrderedDict
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, Response
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

COOKIE = "roamrare_session"
BODY_LIMIT = 65536


class RequestBoundary:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)

        async def output(message: Message) -> None:
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                h["X-RoamRare-Backend"] = "FastAPI"
                h["X-Content-Type-Options"] = "nosniff"
                h["Cache-Control"] = "private, no-store"
            await send(message)

        async def reject(status: int, error: str) -> None:
            await JSONResponse({"error": error}, status_code=status)(scope, receive, output)

        if scope["method"] not in {"GET", "HEAD", "OPTIONS"}:
            origin = headers.get("origin")
            try:
                configured = os.environ.get("ROAMRARE_PUBLIC_ORIGIN", "").rstrip("/")
                permitted = (
                    (
                        origin.rstrip("/") == configured
                        if configured
                        else urlsplit(origin).scheme in {"http", "https"}
                        and urlsplit(origin).netloc == headers.get("host")
                    )
                    if origin
                    else True
                )
            except ValueError:
                permitted = False
            if not permitted or headers.get("sec-fetch-site") == "cross-site":
                await reject(403, "This request must originate from RoamRare.")
                return
            if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                await reject(415, "Send the request as application/json.")
                return
            try:
                size = int(headers.get("content-length", "0"))
            except ValueError:
                await reject(400, "Invalid request length.")
                return
            if size > BODY_LIMIT:
                await reject(413, "The request is too large.")
                return
            body = bytearray()
            while True:
                packet = await receive()
                if packet["type"] == "http.disconnect":
                    return
                chunk = packet.get("body", b"")
                if len(body) + len(chunk) > BODY_LIMIT:
                    await reject(413, "The request is too large.")
                    return
                body.extend(chunk)
                if not packet.get("more_body", False):
                    break
            delivered = False

            async def replay() -> Message:
                nonlocal delivered
                if not delivered:
                    delivered = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            await self.app(scope, replay, output)
        else:
            await self.app(scope, receive, output)


class RateLimiter:
    """Bounded, per-process limits, suitable for the single-worker preview."""

    def __init__(self) -> None:
        self.windows: OrderedDict[str, tuple[float, int]] = OrderedDict()

    def check(self, session: str) -> None:
        now = time.monotonic()
        expires, count = self.windows.get(session, (now + 60, 0))
        if expires <= now:
            expires, count = now + 60, 0
        if count >= 35:
            raise HTTPException(
                429,
                "Please try again in a minute.",
                headers={"Retry-After": str(max(1, int(expires - now) + 1))},
            )
        self.windows[session] = (expires, count + 1)
        self.windows.move_to_end(session)
        while len(self.windows) > 5000:
            self.windows.popitem(last=False)


async def browser_session(request: Request, response: Response) -> str:
    value = request.cookies.get(COOKIE, "")
    try:
        parsed = UUID(value)
        if parsed.version != 4 or str(parsed) != value:
            raise ValueError("Not a canonical v4 session")
    except ValueError:
        value = str(uuid4())
        override = os.environ.get("ROAMRARE_COOKIE_SECURE")
        secure = (
            (override.lower() in {"true", "1", "yes"})
            if override is not None
            else (request.url.scheme == "https" or os.environ.get("NODE_ENV") == "production")
        )
        response.set_cookie(
            COOKIE, value, max_age=365 * 86400, path="/", httponly=True, secure=secure, samesite="lax"
        )
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        request.app.state.limiter.check(value)
    return value
