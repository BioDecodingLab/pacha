"""Integration tests of the download of a public model's weights (S12 of D-1061, UC-28 E7).

The download reads an invented public source over HTTP, on a port that the system chooses. The
source announces the file's size, continues a download from a byte on, and a test makes it fail,
cut a response or ignore a range. No test waits for a real pause: each one gives the download a
sleep that records the pause, so a retry costs no time (D-1119).
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.models.downloads import (
    RETRY_PAUSES,
    Download,
    DownloadProgress,
    RefusedDownloadError,
    RequestsTransport,
    TransientDownloadError,
)
from tests.support.model_files import ModelServer, model_server

# More bytes than one read takes, so a response cut in the middle leaves the first reads whole.
READ: Final = 65_536
"""The bytes that one read of the download takes."""
CONTENT: Final = bytes(range(256)) * 1_200
PATH: Final = "weights.onnx"


class _Pauses:
    """Records each pause that the download asks for, in place of waiting."""

    def __init__(self) -> None:
        self.seconds: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.seconds.append(seconds)


def _fetch(
    server: ModelServer, part: Path, *, pauses: _Pauses, expected: int = len(CONTENT)
) -> DownloadProgress:
    progress = DownloadProgress()
    download = Download(RequestsTransport(), RETRY_PAUSES, pauses)
    download.fetch(server.address(PATH), part, expected, progress)
    return progress


@pytest.fixture
def server() -> Iterator[ModelServer]:
    with model_server() as running:
        running.files[PATH] = CONTENT
        yield running


def test_a_file_arrives_whole_with_its_size_counted(server: ModelServer, tmp_path: Path) -> None:
    part = tmp_path / "weights.part"
    pauses = _Pauses()

    progress = _fetch(server, part, pauses=pauses)

    assert part.read_bytes() == CONTENT
    assert (progress.received, progress.expected) == (len(CONTENT), len(CONTENT))
    assert not pauses.seconds


def test_the_size_that_the_source_announces_stands_in_for_the_table_s(
    server: ModelServer, tmp_path: Path
) -> None:
    progress = _fetch(server, tmp_path / "weights.part", pauses=_Pauses(), expected=1)

    assert progress.expected == len(CONTENT)


@pytest.mark.parametrize("cut_at", [1, READ, len(CONTENT) - 1], ids=["one byte", "a read", "last"])
def test_a_response_cut_in_the_middle_continues_from_the_bytes_that_arrived(
    server: ModelServer, tmp_path: Path, cut_at: int
) -> None:
    server.cuts, server.cut_after = 1, cut_at
    part = tmp_path / "weights.part"
    pauses = _Pauses()

    _fetch(server, part, pauses=pauses)

    assert part.read_bytes() == CONTENT
    assert pauses.seconds == [RETRY_PAUSES[0]]
    # A read that the cut interrupts is lost, so the second request asks for the bytes after
    # the last whole read that the first response left in the file.
    kept = cut_at // READ * READ
    assert server.ranges == [None, f"bytes={kept}-" if kept else None]


def test_a_source_that_ignores_the_range_replaces_the_part_file_with_the_whole_file(
    server: ModelServer, tmp_path: Path
) -> None:
    part = tmp_path / "weights.part"
    part.write_bytes(CONTENT[:1_000])
    server.ignores_range = True

    progress = _fetch(server, part, pauses=_Pauses())

    assert part.read_bytes() == CONTENT
    assert progress.received == len(CONTENT)
    assert server.ranges == ["bytes=1000-"]


def test_a_part_file_continues_from_its_last_byte(server: ModelServer, tmp_path: Path) -> None:
    part = tmp_path / "weights.part"
    part.write_bytes(CONTENT[:70_000])

    progress = _fetch(server, part, pauses=_Pauses())

    assert part.read_bytes() == CONTENT
    assert (server.ranges, progress.received) == (["bytes=70000-"], len(CONTENT))


def test_a_part_file_as_large_as_the_file_asks_the_source_for_nothing(
    server: ModelServer, tmp_path: Path
) -> None:
    part = tmp_path / "weights.part"
    part.write_bytes(CONTENT)

    progress = _fetch(server, part, pauses=_Pauses())

    assert server.ranges == []
    assert progress.received == len(CONTENT)


def test_a_part_file_that_the_source_cannot_continue_starts_the_file_again(
    server: ModelServer, tmp_path: Path
) -> None:
    part = tmp_path / "weights.part"
    part.write_bytes(CONTENT + b"more")
    pauses = _Pauses()

    # The part file is larger than the file, so the source answers 416 and the next try starts over.
    _fetch(server, part, pauses=pauses)

    assert part.read_bytes() == CONTENT
    assert pauses.seconds == [RETRY_PAUSES[0]]


def test_a_server_error_is_tried_again_after_each_pause(
    server: ModelServer, tmp_path: Path
) -> None:
    server.statuses = [503, 429]
    pauses = _Pauses()

    _fetch(server, tmp_path / "weights.part", pauses=pauses)

    assert pauses.seconds == list(RETRY_PAUSES[:2])


def test_a_download_that_meets_a_fault_at_every_try_gives_up_after_the_last_pause(
    server: ModelServer, tmp_path: Path
) -> None:
    server.statuses = [503] * (len(RETRY_PAUSES) + 1)
    pauses = _Pauses()

    with pytest.raises(TransientDownloadError):
        _fetch(server, tmp_path / "weights.part", pauses=pauses)

    assert pauses.seconds == list(RETRY_PAUSES)
    assert len(server.ranges) == len(RETRY_PAUSES) + 1


def test_a_refused_address_is_not_tried_again(server: ModelServer, tmp_path: Path) -> None:
    pauses = _Pauses()

    with pytest.raises(RefusedDownloadError):
        Download(RequestsTransport(), RETRY_PAUSES, pauses).fetch(
            server.address("absent.onnx"), tmp_path / "weights.part", 10, DownloadProgress()
        )

    assert not pauses.seconds
    assert len(server.ranges) == 1


def test_a_file_cut_at_every_try_leaves_what_arrived_in_the_part_file(
    server: ModelServer, tmp_path: Path
) -> None:
    server.cuts, server.cut_after = 100, 70_000
    part = tmp_path / "weights.part"
    progress = DownloadProgress()

    with pytest.raises(TransientDownloadError):
        Download(RequestsTransport(), (), _Pauses()).fetch(
            server.address(PATH), part, len(CONTENT), progress
        )

    # The first read arrived whole, and the read that the cut interrupted is lost.
    assert part.read_bytes() == CONTENT[:READ]
    assert progress.received == READ


def test_a_source_that_does_not_answer_is_a_fault_that_another_try_may_cure(
    tmp_path: Path,
) -> None:
    with model_server() as gone:
        address = gone.address(PATH)
    pauses = _Pauses()

    with pytest.raises(TransientDownloadError):
        Download(RequestsTransport(), (0.5,), pauses).fetch(
            address, tmp_path / "weights.part", 10, DownloadProgress()
        )

    assert pauses.seconds == [0.5]
