"""The WebSocket that pushes each change of the Desktop shell's lists to the window (D-1059).

The window opens the socket ``/changes`` with the launch key, and the core sends one message per
changed list, such as ``{"list": "notices"}``, or ``{"list": "exchange"}`` for the exchange. The
window then reads that list, or the exchange's standing, again through its address. The message
carries the name only, so it never carries a person's data, and changes that come close together
reach the window as one message per name.
"""

import asyncio
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

from starlette.websockets import WebSocket

from pacha.desktop_shell.changes import ShellList
from pacha.shared_kernel.frozen import FrozenModel

CHANGES_PATH: Final = "/changes"
"""The socket's address on the local API; a WebSocket has no operation of the catalog."""


class ListChanged(FrozenModel):
    """The message that tells the window which list, or the exchange, to read again.

    Attributes:
        list: The shell's list that changed, or ``EXCHANGE``.
    """

    list: ShellList


class Subscription:
    """The names that changed since one window last read its socket's messages.

    The core announces changes from its own thread, and the socket reads them on the event loop,
    so each change crosses to the loop through ``call_soon_threadsafe``.
    """

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        """Bind the subscription to the event loop of its socket.

        Args:
            loop: The loop that runs the socket.
        """
        self._loop = loop
        self._changed: set[ShellList] = set()
        self._ready = asyncio.Event()

    def deliver(self, changed: ShellList) -> None:
        """Hand a change to the socket's loop, from any thread.

        Args:
            changed: The shell's list that changed, or ``EXCHANGE``.
        """
        self._loop.call_soon_threadsafe(self._add, changed)

    def _add(self, changed: ShellList) -> None:
        self._changed.add(changed)
        self._ready.set()

    async def changed_lists(self) -> list[ShellList]:
        """Wait for at least one change, then give every name that changed, once each.

        Returns:
            The changed names, in the order of ShellList.
        """
        await self._ready.wait()
        self._ready.clear()
        changed = [item for item in ShellList if item in self._changed]
        self._changed.clear()
        return changed


class ChangeFeed:
    """Hands each change of a list to every open socket; it serves the shell's ListChanges."""

    def __init__(self) -> None:
        """Make a feed with no socket open."""
        self._lock = threading.Lock()
        self._subscriptions: set[Subscription] = set()

    def announce(self, changed: ShellList) -> None:
        """Tell every open socket that a list or the exchange changed.

        Args:
            changed: The shell's list that changed, or ``EXCHANGE``.
        """
        with self._lock:
            subscriptions = tuple(self._subscriptions)
        for subscription in subscriptions:
            subscription.deliver(changed)

    @contextmanager
    def subscription(self) -> Iterator[Subscription]:
        """Receive the changes for the length of a with block, on the running event loop.

        Yields:
            The subscription of one socket.
        """
        subscription = Subscription(asyncio.get_running_loop())
        with self._lock:
            self._subscriptions.add(subscription)
        try:
            yield subscription
        finally:
            with self._lock:
                self._subscriptions.discard(subscription)


async def push_changes(websocket: WebSocket, feed: ChangeFeed) -> None:
    """Send each change to one window until the window closes its socket.

    The launch-key guard has already admitted the socket, so this function only accepts it. The
    subscription starts before the accept, so no change announced after the window's opening
    succeeds goes missing.

    Args:
        websocket: The window's socket.
        feed: The feed of changes.
    """
    with feed.subscription() as subscription:
        await websocket.accept()
        closed = asyncio.create_task(_until_closed(websocket))
        try:
            while True:
                changes = asyncio.create_task(subscription.changed_lists())
                await asyncio.wait({changes, closed}, return_when=asyncio.FIRST_COMPLETED)
                if closed.done():
                    changes.cancel()
                    return
                for changed in changes.result():
                    await websocket.send_text(ListChanged(list=changed).model_dump_json())
        finally:
            closed.cancel()


async def _until_closed(websocket: WebSocket) -> None:
    # The window sends nothing on this socket, so any message other than the close is ignored.
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass
