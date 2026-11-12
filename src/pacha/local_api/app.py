"""The local API's application, which the window calls over HTTP and WebSocket (ADR-0013, D-1049).

The application starts with no address. Each operation of the catalog adds exactly one,
named as the catalog names it (S1 of D-1061, ADR-0025), so FastAPI's documentation pages
and its schema address stay off. Scripts read the schema from ``FastAPI.openapi()``.
"""

from typing import Final

from fastapi import FastAPI
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocketClose

from pacha.local_api.launch_key import LaunchKey

_BEARER_SCHEME: Final = "bearer"
# A close sent before the accept refuses the WebSocket handshake. The ASGI specification makes
# a real server answer it with HTTP 403, so the window sees a failed opening, which a browser
# reports as code 1006. Only Starlette's test client shows the code below, which RFC 6455 gives
# to a peer that breaks the server's policy.
_POLICY_VIOLATION: Final = 1008


def create_app(launch_key: LaunchKey) -> FastAPI:
    """Create the local API for one launch of the core.

    Args:
        launch_key: The key that the window handed the core at this start (S9 of D-1061).

    Returns:
        An application that refuses every request without the key.
    """
    application = FastAPI(
        title="PACHA local API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    application.add_middleware(LaunchKeyGuard, launch_key=launch_key)
    return application


class LaunchKeyGuard:
    """An ASGI middleware that refuses any request or socket that lacks the launch key.

    The guard runs before routing, so an unknown address and a known one get the same
    refusal, and a caller without the key learns nothing about the addresses. The key
    travels in the header ``Authorization: Bearer <key>``, which the window adds to its
    HTTP requests and to the opening of its WebSocket.

    Attributes:
        app: The application behind the guard.
        launch_key: The key of this launch.
    """

    def __init__(self, app: ASGIApp, launch_key: LaunchKey) -> None:
        """Wrap an application.

        Args:
            app: The application behind the guard.
            launch_key: The key of this launch.
        """
        self.app = app
        self.launch_key = launch_key

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass a request on when it carries the key, and refuse it otherwise.

        Args:
            scope: The ASGI scope of the connection.
            receive: The ASGI channel that brings the client's messages.
            send: The ASGI channel that takes the server's messages.
        """
        if scope["type"] not in {"http", "websocket"} or self._carries_key(scope):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await WebSocketClose(code=_POLICY_VIOLATION)(scope, receive, send)
            return
        refusal = JSONResponse(
            {"detail": "The request lacks the key of this launch."},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
        await refusal(scope, receive, send)

    def _carries_key(self, scope: Scope) -> bool:
        scheme, _, presented = Headers(scope=scope).get("authorization", "").partition(" ")
        # RFC 7235 makes the name of the scheme case-insensitive, and the key itself is not.
        if scheme.lower() != _BEARER_SCHEME:
            return False
        return self.launch_key.matches(presented)
