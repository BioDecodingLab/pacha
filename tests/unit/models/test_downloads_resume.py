"""Property tests of the download's resume rule: the part file only ever grows toward the file.

A source that drops the connection after any number of bytes, as often as the pauses allow,
never leaves the part file with a byte that is not in the file, and the last try completes it. The
source here lives in memory, so the properties run hundreds of cases in a moment (D-1119).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.models.downloads import Download, DownloadProgress, Reply, TransientDownloadError

PAUSES: Final = (0.0, 0.0, 0.0)
"""Three pauses give four tries."""


def _no_wait(seconds: float) -> None:
    del seconds  # A retry in a test costs no time.


class _DroppingSource:
    """Gives a file in tries that drop after a set number of bytes, then in a try that ends."""

    def __init__(self, content: bytes, drops: list[int]) -> None:
        self._content = content
        self._drops = list(drops)
        self.starts: list[int] = []

    @contextmanager
    def get(self, address: str, start: int) -> Iterator[Reply]:
        del address  # The one file of this source needs no address.
        self.starts.append(start)
        body = self._content[start:]
        status = 206 if start else 200
        drop = self._drops.pop(0) if self._drops else None
        if drop is None or drop >= len(body):
            yield Reply(status, len(self._content), iter([body]))
            return

        def dropping() -> Iterator[bytes]:
            yield body[:drop]
            message = "the connection dropped"
            raise TransientDownloadError(message)

        yield Reply(status, len(self._content), dropping())


@settings(deadline=None)
@given(
    content=st.binary(min_size=1, max_size=300),
    drops=st.lists(st.integers(min_value=0, max_value=300), max_size=len(PAUSES)),
)
def test_a_download_that_drops_at_most_as_often_as_it_has_pauses_still_gives_the_whole_file(
    tmp_path_factory: pytest.TempPathFactory, content: bytes, drops: list[int]
) -> None:
    part = tmp_path_factory.mktemp("download") / "weights.part"
    source = _DroppingSource(content, drops)
    progress = DownloadProgress()

    Download(source, PAUSES, _no_wait).fetch(
        "http://invented/weights", part, len(content), progress
    )

    assert part.read_bytes() == content
    assert progress.received == len(content)


@settings(deadline=None)
@given(
    content=st.binary(min_size=1, max_size=300),
    drops=st.lists(st.integers(min_value=0, max_value=300), max_size=len(PAUSES)),
)
def test_each_try_continues_from_the_end_of_the_part_file(
    tmp_path_factory: pytest.TempPathFactory, content: bytes, drops: list[int]
) -> None:
    part = tmp_path_factory.mktemp("download") / "weights.part"
    source = _DroppingSource(content, drops)

    Download(source, PAUSES, _no_wait).fetch(
        "http://invented/weights", part, len(content), DownloadProgress()
    )

    # A try that starts at a byte asks for the file from there, and the first try from the start.
    assert source.starts == sorted(source.starts)
    assert source.starts[0] == 0
    assert source.starts[-1] <= len(content)
