"""The download of a public model's weights: asking the source, trying again and counting bytes.

The adapter that stores a model's weights checks them with the table's SHA-256 and with ONNX
Runtime, and it keeps those checks apart from this module, which only brings bytes (C15 of
D-1066). A download keeps what arrived in a part file, so a new try continues where the last one
stopped, and a person who imports the model again after a failure does not start over (UC-28 E7).
Public models download with requests (S12 of D-1061).
"""

import contextlib
import re
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Final, Protocol

import requests

RETRY_PAUSES: Final = (1.0, 2.0, 4.0)
"""The seconds before each new try after a fault, so a download makes four tries at most.

UC-50 E1 waits 1, 2 and 4 minutes between the tries of a background task. The import of a model
is a call that a person waits for, so it waits seconds, and her own new import continues from
the part file (UC-28 E7).
"""

_CHUNK: Final = 1 << 16
"""The bytes that one read takes. A connection that drops loses at most the read in progress, so
a small read keeps what arrived before the drop for the part file."""
_CONNECT_SECONDS: Final = 10
_READ_SECONDS: Final = 60
_RANGE_TOTAL: Final = re.compile(r"bytes \d+-\d+/(\d+)")


class TransientDownloadError(Exception):
    """A fault that another try may cure: no answer, a cut connection or a server error."""


class RefusedDownloadError(Exception):
    """The source refuses the address, as with a missing file, so another try changes nothing."""


@dataclass(frozen=True, slots=True)
class Reply:
    """What a source answered to one request for a file.

    Attributes:
        status: 200 when the body is the whole file, 206 when it continues from the byte asked
            for, and 416 when the source cannot give that byte.
        announced: The size of the whole file that the source announced, or None when it
            announced none.
        chunks: The body, in pieces.
    """

    status: int
    announced: int | None
    chunks: Iterator[bytes]


class Transport(Protocol):
    """The outside service that gives a file's bytes, so that a test plugs in a fake (C12)."""

    def get(self, address: str, start: int) -> AbstractContextManager[Reply]:
        """Ask for a file from a byte on.

        Args:
            address: Where the file lies.
            start: The first byte to give; 0 asks for the whole file.

        Returns:
            A with block that gives the reply and closes the connection on leaving.

        Raises:
            TransientDownloadError: The source gave no answer or a server error.
            RefusedDownloadError: The source refuses the address.
        """


class RequestsTransport:
    """Serves Transport with requests, asking for the bytes as they are, with no compression."""

    @contextlib.contextmanager
    def get(self, address: str, start: int) -> Iterator[Reply]:
        """Ask the source for the file from a byte on.

        Args:
            address: Where the file lies.
            start: The first byte to give; 0 asks for the whole file.

        Yields:
            The reply, whose body streams until the with block ends.

        Raises:
            TransientDownloadError: The source gave no answer, a cut connection or a server
                error, which the caller may try again.
            RefusedDownloadError: The source refuses the address.
        """
        # The size that a source announces counts the bytes on the wire, so asking for no
        # compression keeps it equal to the file's size, which the table's digest checks (S12 of
        # D-1061).
        headers = {"Accept-Encoding": "identity"}
        if start:
            headers["Range"] = f"bytes={start}-"
        try:
            with requests.get(
                address, headers=headers, stream=True, timeout=(_CONNECT_SECONDS, _READ_SECONDS)
            ) as response:
                _refuse_unless_usable(response.status_code, address)
                yield Reply(
                    response.status_code,
                    _announced(response),
                    response.iter_content(_CHUNK),
                )
        except (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ) as error:
            message = f"the source of {address} stopped answering: {type(error).__name__}"
            raise TransientDownloadError(message) from error


def _refuse_unless_usable(status: int, address: str) -> None:
    """Raise for a status that gives no bytes: a server error is transient, any other refuses."""
    usable = (HTTPStatus.OK, HTTPStatus.PARTIAL_CONTENT, HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
    if status in usable:
        return
    message = f"the source of {address} answered {status}"
    if status >= HTTPStatus.INTERNAL_SERVER_ERROR or status == HTTPStatus.TOO_MANY_REQUESTS:
        raise TransientDownloadError(message)
    raise RefusedDownloadError(message)


def _announced(response: requests.Response) -> int | None:
    """Read the size of the whole file from a reply's headers, or None when it names none."""
    if response.status_code == HTTPStatus.PARTIAL_CONTENT:
        matched = _RANGE_TOTAL.fullmatch(response.headers.get("Content-Range", ""))
        return int(matched.group(1)) if matched else None
    length = response.headers.get("Content-Length", "")
    return int(length) if length.isdigit() else None


@dataclass(slots=True)
class DownloadProgress:
    """How far a download got, which the adapter reads when a person asks how it ended.

    Attributes:
        received: The bytes of the file that the part file holds.
        expected: The size of the whole file as the source announced it, or as the table gives
            it when the source announced none.
    """

    received: int = 0
    expected: int = 0


class Download:
    """Brings a file's bytes into a part file, trying again after a fault and continuing a part.

    The bytes go to the part file only; the caller checks them and moves them into place.
    """

    def __init__(
        self,
        transport: Transport,
        pauses: Sequence[float] = RETRY_PAUSES,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Keep the source, the pauses between tries and the way to wait.

        Args:
            transport: The outside service that gives the bytes.
            pauses: The seconds before each new try; the download makes one try more than there
                are pauses.
            sleep: Waits for some seconds; a test gives one that records the pauses.
        """
        self._transport = transport
        self._pauses = tuple(pauses)
        self._sleep = sleep

    def fetch(self, address: str, part: Path, expected: int, progress: DownloadProgress) -> None:
        """Bring the whole file into the part file, continuing what the part file holds.

        Args:
            address: Where the file lies.
            part: The part file, in a folder that exists. It keeps the bytes that arrived, even
                when the download fails.
            expected: The size of the file that the table gives, which stands for the announced
                size when the source announces none.
            progress: Receives the bytes received and the size expected as they change.

        Raises:
            TransientDownloadError: Every try met a fault that another try might cure.
            RefusedDownloadError: The source refuses the address.
        """
        progress.received = part.stat().st_size if part.is_file() else 0
        progress.expected = expected
        if progress.received == expected:
            # A part file as large as the table's file arrived whole before a stop, so the
            # caller only checks it, and a new import after a failure costs no download (UC-28 E7).
            return
        for pause in (*self._pauses, None):
            try:
                self._once(address, part, progress)
            except TransientDownloadError:
                if pause is None:
                    raise
                self._sleep(pause)
            else:
                return

    def _once(self, address: str, part: Path, progress: DownloadProgress) -> None:
        """Make one try: ask from the byte that the part file reaches and append what comes."""
        start = part.stat().st_size if part.is_file() else 0
        with self._transport.get(address, start) as reply:
            if reply.status == HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE:
                # The part file holds bytes that the source cannot continue, so the next try
                # starts the file again and the download never joins bytes of two files (S12 of
                # D-1061).
                part.unlink(missing_ok=True)
                progress.received = 0
                message = f"the source of {address} cannot continue from byte {start}"
                raise TransientDownloadError(message)
            # A source that ignores the range answers 200 with the whole file, which replaces
            # the part file, so the bytes of the file never repeat (S12 of D-1061).
            continued = reply.status == HTTPStatus.PARTIAL_CONTENT
            if reply.announced is not None:
                progress.expected = reply.announced
            progress.received = start if continued else 0
            with part.open("ab" if continued else "wb") as file:
                for chunk in reply.chunks:
                    file.write(chunk)
                    progress.received += len(chunk)
        if progress.received < progress.expected:
            message = f"the file of {address} stopped at {progress.received} of {progress.expected}"
            raise TransientDownloadError(message)
