"""Same-origin checks against cross-site requests from other websites in the user's browser.

Browsers send an ``Origin`` header with WebSocket handshakes and with cross-site POST /
DELETE requests. If it is there, it must name this app's own host – otherwise any page the
user visits could open the chat WebSocket or submit a form to ``localhost``. Requests
without ``Origin`` (curl, MCP clients, same-origin GETs) are not browser cross-site calls.
"""

from urllib.parse import urlsplit


def same_origin(origin: str | None, host: str | None) -> bool:
    if not origin:
        return True
    if origin == "null" or not host:
        return False
    return urlsplit(origin).netloc.lower() == host.lower()
