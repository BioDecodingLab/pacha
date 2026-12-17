"""The fixtures that the package tests of Publication and analysis share."""

import socket

import pytest


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse every connection and every name lookup, so a check that fetched a schema fails.

    The package check must run without a connection (QA-7, C17 of D-1066).
    """

    def refuse(*_: object, **__: object) -> None:
        message = "the code reached for the network"
        raise AssertionError(message)

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
