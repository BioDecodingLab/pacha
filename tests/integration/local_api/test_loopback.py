"""Integration tests of the local API's socket against the computer's own network stack."""

import socket

from pacha.local_api.loopback import LOOPBACK_HOST, bind_loopback_socket


def test_the_socket_binds_only_the_loopback_address() -> None:
    with bind_loopback_socket() as bound:
        host, _ = bound.getsockname()

    assert host == LOOPBACK_HOST == "127.0.0.1"


def test_the_system_chooses_a_free_port() -> None:
    with bind_loopback_socket() as bound:
        _, port = bound.getsockname()

    assert port > 0


def test_two_launches_get_two_ports() -> None:
    with bind_loopback_socket() as first, bind_loopback_socket() as second:
        first_port = first.getsockname()[1]
        second_port = second.getsockname()[1]

    assert first_port != second_port


def test_a_client_on_the_same_computer_reaches_the_socket() -> None:
    with bind_loopback_socket() as bound:
        bound.listen()
        address = bound.getsockname()
        with socket.create_connection(address, timeout=5) as client:
            accepted, _ = bound.accept()
            accepted.close()

            assert client.getpeername() == address
