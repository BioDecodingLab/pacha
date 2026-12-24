"""A web server on the loopback address, which plays an outside service in one test (D-1119)."""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

from pacha.local_api.loopback import bind_loopback_socket

type Reply = Callable[[bytes], tuple[int, bytes]]
"""Turns a request's body into a status and a body to answer."""


@contextmanager
def serve_http(
    method: str, reply: Reply, date: str | None = None, location: str | None = None
) -> Iterator[str]:
    """Run a web server on the loopback address that answers one method with a reply function.

    Args:
        method: The HTTP method to answer, such as «POST»; the server refuses the others.
        reply: The function that turns a request's body into a status and a body.
        date: The text of a «Date» header to send, or None for no header.
        location: The address to which a redirect sends the client, or None for no header.

    Yields:
        The server's address, ending in «/».
    """

    class _Handler(BaseHTTPRequestHandler):
        def answer(self) -> None:
            size = int(self.headers.get("Content-Length", "0"))
            status, body = reply(self.rfile.read(size))
            self.send_response_only(status)
            if date is not None:
                self.send_header("Date", date)
            if location is not None:
                self.send_header("Location", location)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002  # pylint: disable=redefined-builtin  # http.server names it.
            # The tests read the answers, not the server's log.
            del format, args

    # http.server finds the handler of a method by its name, such as do_POST.
    setattr(_Handler, f"do_{method}", _Handler.answer)
    bound = bind_loopback_socket()
    server = HTTPServer(bound.getsockname(), _Handler, bind_and_activate=False)
    server.socket.close()
    server.socket = bound
    server.server_activate()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = bound.getsockname()[:2]
    try:
        yield f"http://{host}:{port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
