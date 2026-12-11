"""Push notifications to the open browser tabs (WebSocket connections).

Background work that finishes after a request – the knowledge curator – has no
request to answer. It publishes a message here, and every open chat connection of
this instance receives it (the app has one user; the knowledge base is shared).
"""

from typing import Awaitable, Callable

import structlog

logger = structlog.get_logger(__name__)

Sender = Callable[[dict], Awaitable[None]]
_subscribers: dict[str, Sender] = {}


def subscribe(key: str, send: Sender) -> None:
    _subscribers[key] = send


def unsubscribe(key: str) -> None:
    _subscribers.pop(key, None)


async def publish(message: dict) -> int:
    """Send to every open connection; returns how many got it."""
    sent = 0
    for key, send in list(_subscribers.items()):
        try:
            await send(message)
            sent += 1
        except Exception as e:  # connection closed meanwhile
            logger.info("Notification not delivered", connection=key, reason=str(e))
            _subscribers.pop(key, None)
    return sent
