"""Tests of the local API's socket when the system refuses to bind it."""

import socket

import pytest

from pacha.local_api import loopback


def test_a_socket_that_fails_to_bind_is_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    closings: list[str] = []

    class RefusingSocket(socket.socket):
        """A socket whose bind fails, as when the system has no free port left."""

        def bind(self, address: object, /) -> None:
            del address
            message = "no free port"
            raise OSError(message)

        def close(self) -> None:
            closings.append("closed")
            super().close()

    monkeypatch.setattr(socket, "socket", RefusingSocket)

    with pytest.raises(OSError, match="no free port"):
        loopback.bind_loopback_socket()

    assert closings == ["closed"]
