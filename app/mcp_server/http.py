"""HTTP integration of the MCP server into the FastAPI app.

The MCP endpoint is served at ``/mcp`` (Streamable HTTP transport) by the same
process and port as the chat UI, so it works locally, in Docker and on Cloud Run.

Security:
  - ``MCP_API_KEY`` set   → every request needs "Authorization: Bearer <key>" or
                            "X-API-Key: <key>" (use X-API-Key if the Cloud Run service
                            is private and the Authorization header holds the Google token).
  - no key, locally       → open, but only reachable via localhost (DNS-rebinding protection).
  - no key, on Cloud Run  → MCP is disabled, so the public service never gives away
                            free Gemini access.
"""

import hmac
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from app import config
from app.mcp_server.server import mcp_server

logger = structlog.get_logger(__name__)

MCP_PATH = "/mcp"

# Base64 file uploads (10 MB) grow to ~13.4 MB; leave room for the JSON envelope.
_MAX_REQUEST_BODY_BYTES = 16 * 1024 * 1024


class ApiKeyMiddleware:
    """Pure ASGI middleware that rejects requests without the configured API key.

    Pure ASGI (instead of BaseHTTPMiddleware) so streamed MCP responses are untouched.
    """

    def __init__(self, app: ASGIApp, api_key: str) -> None:
        self._app = app
        self._api_key = api_key.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not self._is_authorized(scope):
            body = json.dumps({"error": "Missing or invalid API key"}).encode()
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"www-authenticate", b'Bearer realm="mcp"'),
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return
        await self._app(scope, receive, send)

    def _is_authorized(self, scope: Scope) -> bool:
        headers = dict(scope.get("headers") or [])
        candidates = [headers.get(b"x-api-key", b"")]
        auth = headers.get(b"authorization", b"")
        if auth[:7].lower() == b"bearer ":
            candidates.append(auth[7:].strip())
        return any(c and hmac.compare_digest(c, self._api_key) for c in candidates)


class LoopbackOnlyMiddleware:
    """Without an API key the endpoint answers only this machine: the Host check alone can
    be faked by any client on the network (the server binds 0.0.0.0)."""

    _LOOPBACK = {"127.0.0.1", "::1", "localhost"}

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        client = (scope.get("client") or ("", 0))[0]
        if scope["type"] == "http" and client not in self._LOOPBACK:
            await send({"type": "http.response.start", "status": 403,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body",
                        "body": b'{"error": "MCP without MCP_API_KEY is only open to localhost"}'})
            return
        await self._app(scope, receive, send)


def mcp_enabled() -> bool:
    """Whether the MCP endpoint should be served in this environment."""
    if not config.MCP_ENABLED:
        return False
    if config.IS_CLOUD_RUN and not config.MCP_API_KEY:
        logger.warning("MCP endpoint disabled: set MCP_API_KEY to enable it on Cloud Run")
        return False
    return True


def create_mcp_route() -> Route:
    """Build the ``/mcp`` route (call once, before the app starts)."""
    if config.IS_CLOUD_RUN:
        # The Host header is the *.run.app domain; access is protected by the API key.
        security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    else:
        # Only accept requests addressed to localhost (blocks DNS-rebinding attacks).
        security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
        )

    # Creates the session manager. Stateless + JSON responses: every request is
    # self-contained, which suits Cloud Run (no sticky sessions between instances).
    mcp_server.streamable_http_app(
        streamable_http_path=MCP_PATH,
        stateless_http=True,
        json_response=True,
        max_request_body_size=_MAX_REQUEST_BODY_BYTES,
        transport_security=security,
    )
    asgi_app: ASGIApp = StreamableHTTPASGIApp(mcp_server.session_manager)
    if config.MCP_API_KEY:
        asgi_app = ApiKeyMiddleware(asgi_app, config.MCP_API_KEY)
    else:
        asgi_app = LoopbackOnlyMiddleware(asgi_app)

    logger.info(
        "MCP endpoint enabled",
        path=MCP_PATH,
        auth="api-key" if config.MCP_API_KEY else "none (localhost only)",
    )
    return Route(MCP_PATH, endpoint=asgi_app)


@asynccontextmanager
async def mcp_lifespan() -> AsyncIterator[None]:
    """Run the MCP session manager for the lifetime of the FastAPI app."""
    async with mcp_server.session_manager.run():
        yield
