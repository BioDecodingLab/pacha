"""Invented model files and an invented public source, for the tests of the model source.

The repository holds no model weights (C23 of D-1066), so a test builds a tiny detector with the
onnx package and serves its bytes from a local HTTP server on a port that the system chooses. The
server answers as a public source does: it announces the file's size, continues a download from
a byte on, and a test makes it fail, cut a response short or give other bytes. No test of the
pull-request checks reaches the network (D-1119).
"""

import hashlib
import re
import tempfile
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Final, cast

import onnx

from pacha.models.public_models import PublicModel
from pacha.shared_kernel.dtos import ModelToImport
from tests.support.detectors import CANDIDATES, TINY_INPUT, Candidate, tiny_detector

SOURCE: Final = "Invented Wildlife Lab"
"""The invented public source of the tests' models."""

CATEGORIES: Final = ("animal", "person")
"""The categories of the tiny detector, which its candidates fix (two scores for each box)."""

_RANGE: Final = re.compile(r"bytes=(\d+)-")

_PADDING_ATTEMPTS: Final = 16
"""How many lengths of padding a test tries, which covers the bytes that give the text's length."""


def detector_file(
    path: Path,
    *,
    names: Sequence[str] | None = CATEGORIES,
    imgsz: tuple[int, int] | None = None,
    dynamic_input: bool = False,
    candidates: Sequence[Candidate] = CANDIDATES,
) -> Path:
    """Write the tiny detector with the metadata that an Ultralytics export carries.

    Args:
        path: The file to write, inside the test's folder.
        names: The categories that the file names, or None for a file that names none.
        imgsz: The height and width that the file's metadata gives for its input, or None.
        dynamic_input: Whether the input's height and width are left open.
        candidates: The detector's candidates, which fix its number of categories.

    Returns:
        The path of the written file.
    """
    tiny_detector(path, candidates)
    model = onnx.load(path)
    if names is not None:
        entry = model.metadata_props.add()
        entry.key, entry.value = "names", str(dict(enumerate(names)))
    if imgsz is not None:
        entry = model.metadata_props.add()
        entry.key, entry.value = "imgsz", str(list(imgsz))
    if dynamic_input:
        for position in (2, 3):
            _open(model.graph.input[0].type.tensor_type.shape.dim[position], f"side{position}")
    onnx.save(model, path)
    return path


def _open(dimension: onnx.TensorShapeProto.Dimension, name: str) -> None:
    dimension.Clear()
    dimension.dim_param = name


def detector_bytes(
    size: int | None = None,
    *,
    names: Sequence[str] | None = CATEGORIES,
    input_size: int = TINY_INPUT,
) -> bytes:
    """Give the tiny detector's file as bytes, as an invented public source serves it.

    A test of a download needs a file of several reads, which the tiny detector alone is not, so
    the file may carry an unused text in its metadata. ONNX Runtime ignores that text.

    Args:
        size: The exact number of bytes of the file, or None for the detector's own size.
        names: The categories that the file names, or None for a file that names none.
        input_size: The side of the detector's fixed square input.

    Returns:
        The bytes of an ONNX file that opens as a model.

    Raises:
        ValueError: When the detector weighs more than ``size``, or no text gives that size.
    """
    with tempfile.TemporaryDirectory() as folder:
        path = tiny_detector(Path(folder) / "detector.onnx", input_size=input_size)
        model = onnx.load(path)
    if names is not None:
        entry = model.metadata_props.add()
        entry.key, entry.value = "names", str(dict(enumerate(names)))
    if size is not None:
        _pad_to(model, size)
    return bytes(model.SerializeToString())


def _pad_to(model: onnx.ModelProto, size: int) -> None:
    entry = model.metadata_props.add()
    entry.key = "padding"
    room = size - model.ByteSize()
    if room < 0:
        problem = f"the detector weighs {model.ByteSize()} bytes, more than the {size} asked"
        raise ValueError(problem)
    # The text takes its own length and the few bytes that give that length, so the first fit
    # lies a few characters under the room.
    for length in range(room, max(room - _PADDING_ATTEMPTS, -1), -1):
        entry.value = "x" * length
        if model.ByteSize() == size:
            return
    problem = f"no padding gives a file of {size} bytes"
    raise ValueError(problem)


def public_line(content: bytes, address: str, *, name: str = "Tiny Detector") -> PublicModel:
    """Make the line of the table that describes a file served at an address.

    Args:
        content: The file's bytes, which give the line's digest and size.
        address: Where the test's server serves the file.
        name: The model's name.

    Returns:
        The line, whose input size and categories are those of the tiny detector.
    """
    return PublicModel(
        source=SOURCE,
        name=name,
        version="v1",
        size="compact",
        address=address,
        file_name="tiny-detector.onnx",
        sha256=hashlib.sha256(content).hexdigest(),
        weights_bytes=len(content),
        input_size=TINY_INPUT,
        categories=CATEGORIES,
    )


def public_choice(line: PublicModel) -> ModelToImport:
    """Make the choice of a person who imports the line's model as a public model."""
    return ModelToImport(
        public_source=line.source,
        weights_file=None,
        model_name=line.name,
        model_version=line.version,
        model_size=line.size,
    )


def public_row(
    source: str = SOURCE, name: str = "Net", version: str = "v1", size: str = "compact"
) -> ModelToImport:
    """Make the row that the import dialog lists for a public model, with no weights file."""
    return ModelToImport(
        public_source=source,
        weights_file=None,
        model_name=name,
        model_version=version,
        model_size=size,
    )


def file_choice(path: Path, *, name: str = "Own Detector") -> ModelToImport:
    """Make the choice of a person who gives a file."""
    return ModelToImport(
        public_source=None,
        weights_file=str(path),
        model_name=name,
        model_version="v1",
        model_size="compact",
    )


@dataclass
class ModelServer:
    """An invented public source, which a test arranges before it downloads.

    Attributes:
        host: The address that the server listens on, such as ``http://127.0.0.1:41873``.
        files: The bytes of each file by the path that its address ends with.
        statuses: The statuses that the next responses answer, in order, before the server gives
            any file, such as ``[503, 503]`` for two server errors.
        cut_after: How many bytes a cut response writes before the connection closes, as when
            the connection drops. The response announces the whole size.
        cuts: How many of the next responses the server cuts.
        ignores_range: Whether the server answers the whole file to a request for a part.
        ranges: The ``Range`` header of every request, in order; None for a request without one.
    """

    host: str
    files: dict[str, bytes] = field(default_factory=dict)
    statuses: list[int] = field(default_factory=list)
    cut_after: int = 0
    cuts: int = 0
    ignores_range: bool = False
    ranges: list[str | None] = field(default_factory=list)

    def address(self, path: str) -> str:
        """Give the address of a file that the server serves."""
        return f"{self.host}/{path}"


class _Server(ThreadingHTTPServer):
    """The HTTP server, which keeps the state that its handlers read."""

    state: ModelServer


class _Handler(BaseHTTPRequestHandler):
    """Answers each request as an invented public source does."""

    # The base class names this method and its parameter, so no rule of naming applies to them.
    # pylint: disable-next=invalid-name  # BaseHTTPRequestHandler calls the method by its verb.
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002  # The base's name.
        """Keep the test's output free of one line per request."""

    # pylint: disable-next=invalid-name  # BaseHTTPRequestHandler calls the method by its verb.
    def do_GET(self) -> None:
        """Answer one request: the arranged statuses first, then the file or a refusal."""
        state = cast("_Server", self.server).state
        state.ranges.append(self.headers.get("Range"))
        if state.statuses:
            self._answer(state.statuses.pop(0), b"", {})
            return
        content = state.files.get(self.path.lstrip("/"))
        if content is None:
            self._answer(HTTPStatus.NOT_FOUND, b"", {})
            return
        self._give(state, content)

    def _give(self, state: ModelServer, content: bytes) -> None:
        asked = None if state.ignores_range else _RANGE.fullmatch(self.headers.get("Range", ""))
        start = int(asked.group(1)) if asked else 0
        if asked and start >= len(content):
            self._answer(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, b"", {})
            return
        body = content[start:]
        headers = {}
        if asked:
            headers["Content-Range"] = f"bytes {start}-{len(content) - 1}/{len(content)}"
        status = HTTPStatus.PARTIAL_CONTENT if asked else HTTPStatus.OK
        written = None
        if state.cuts > 0:
            state.cuts -= 1
            written = state.cut_after
        self._answer(status, body, headers, written)

    def _answer(
        self, status: int, body: bytes, headers: dict[str, str], written: int | None = None
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body if written is None else body[:written])
        self.wfile.flush()
        # The server closes each connection, so a cut response ends the way a dropped one does.
        self.close_connection = True


@contextmanager
def model_server() -> Iterator[ModelServer]:
    """Run an invented public source on a port that the system chooses.

    Yields:
        The server's state, which the test changes while the server runs.
    """
    with _Server(("127.0.0.1", 0), _Handler) as server:
        server.state = ModelServer(host=f"http://127.0.0.1:{server.server_address[1]}")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.state
        finally:
            server.shutdown()
            thread.join()
