"""A file read in chunks from rclone streams, closes its connection and reports a broken one."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import cast

import pytest
import requests

from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.rclones import listening_at


@dataclass
class _Answer:
    """A reply of rclone's daemon whose body breaks after its first chunk, if told to."""

    breaks: bool = False
    closed: bool = False
    ok: bool = True

    def iter_content(self, size: int) -> Iterator[bytes]:
        del size  # The test sends its own chunks.
        yield b"first"
        if self.breaks:
            message = "the connection broke"
            raise requests.exceptions.ChunkedEncodingError(message)
        yield b"second"

    def close(self) -> None:
        self.closed = True


@dataclass
class _Session:
    """A session that answers every request with one reply and notes how it was asked."""

    answer: _Answer
    streamed: list[object] = field(default_factory=list)
    waited: list[object] = field(default_factory=list)

    def request(self, method: str, url: str, **options: object) -> _Answer:
        del method, url  # The test reads only the options.
        self.streamed.append(options["stream"])
        self.waited.append(options["timeout"])
        return self.answer


def _control(session: _Session) -> RcloneControl:
    return RcloneControl(listening_at("http://127.0.0.1:9/"), cast("requests.Session", session))


def test_the_file_streams_and_the_connection_closes_when_the_reader_stops_early() -> None:
    session = _Session(_Answer())

    with _control(session).downloading("/", "a file") as chunks:
        first = next(chunks)

    assert first == b"first"
    assert session.streamed == [True]
    assert session.answer.closed


def test_a_connection_that_breaks_between_two_chunks_is_the_store_not_answering() -> None:
    session = _Session(_Answer(breaks=True))

    with (
        _control(session).downloading("/", "a file") as chunks,
        pytest.raises(CloudStoreUnreachableError, match="stopped answering"),
    ):
        list(chunks)

    assert session.answer.closed


def test_a_control_for_a_person_who_waits_gives_up_after_the_seconds_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The impatient control opens a session of its own, so one session answers both controls.
    session = _Session(_Answer())
    monkeypatch.setattr(requests, "Session", lambda: session)
    patient = RcloneControl(listening_at("http://127.0.0.1:9/"))

    for control in (patient, patient.giving_up_after(10)):
        with control.downloading("/", "a file") as chunks:
            next(chunks)

    assert session.waited == [300, 10]
