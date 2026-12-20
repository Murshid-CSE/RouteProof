"""Bound JSON writes before the API decodes or validates their contents."""

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

MAX_JSON_BYTES = 2 * 1024 * 1024


class JSONWrites:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or not scope["path"].startswith("/api/")
        ):
            await self.app(scope, receive, send)
            return
        content_type = (
            Headers(scope=scope)
            .get("content-type", "")
            .split(";", 1)[0]
            .strip()
            .lower()
        )
        if content_type != "application/json":
            response = JSONResponse(
                {"detail": "Send Content-Type: application/json."}, status_code=415
            )
            await response(scope, receive, send)
            return

        body = bytearray()
        while True:
            chunk = await receive()
            if chunk["type"] == "http.disconnect":
                return
            data = chunk.get("body", b"")
            if len(body) + len(data) > MAX_JSON_BYTES:
                response = JSONResponse(
                    {"detail": "JSON request exceeds 2 MiB."}, status_code=413
                )
                await response(scope, receive, send)
                return
            body.extend(data)
            if not chunk.get("more_body", False):
                break

        async def replay():
            nonlocal body
            if body is not None:
                data, body = bytes(body), None
                return {"type": "http.request", "body": data, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
