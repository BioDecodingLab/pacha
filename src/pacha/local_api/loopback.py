"""The socket of the local API, which answers only on the computer (ADR-0014, D-1050).

The core binds the loopback address, which no other computer can reach, and lets the
system choose a free port. Two launches, or two tests run in parallel, therefore never
fight over one port (D-1119).
"""

import socket
from typing import Final

LOOPBACK_HOST: Final = "127.0.0.1"
_ANY_FREE_PORT: Final = 0


def bind_loopback_socket() -> socket.socket:
    """Bind a TCP socket to the loopback address on a port that the system chooses.

    The caller reads the port with ``getsockname()`` and closes the socket, best in a
    ``with`` block. Binding does not listen, so the server that takes the socket starts
    listening when it is ready.

    Returns:
        A bound socket that has not started listening.
    """
    bound = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        bound.bind((LOOPBACK_HOST, _ANY_FREE_PORT))
    except OSError:
        # A socket that failed to bind still holds a descriptor, which nobody else closes.
        bound.close()
        raise
    return bound
