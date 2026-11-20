"""Two overlapping writes of one key's series in one folder take the numbers 1 and 2.

The clock's exchange and an urgent act's exchange may write a file of the same key and folder at
once (UC-10). Each number of the series names exactly one file, so the second write waits for the
first. Threading events order the two writes; no test sleeps (D-1119).
"""

import threading
import uuid
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Final, Self

import pytest

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId
from pacha.shared_kernel.record_files import RecordSigner
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from tests.support.records import sample_record, signer_for_test

if TYPE_CHECKING:
    from pacha.shared_kernel.values import SentFile

_FOLDER: Final = SharedFolder(folder="invented-folder", shared_by="a coordinator")
_ORGANISATION: Final = OrganisationId(uuid.UUID("5f0c7e1a-2b3d-4c5e-8f9a-0b1c2d3e4f50"))
# A bound on each wait, so a broken lock fails the test instead of hanging the run.
_PATIENCE: Final = 30.0


class _WatchedLock:
    """The outbox's lock, which tells when a second thread finds it held."""

    def __init__(self, contended: threading.Event) -> None:
        self._lock = threading.Lock()
        self._contended = contended

    def __enter__(self) -> Self:
        if not self._lock.acquire(blocking=False):
            self._contended.set()
            self._lock.acquire()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._lock.release()


class _FirstSignaturePauses:
    """Signs with one key; the first signature waits until the second write has gone ahead.

    The second write goes ahead when it signs, as it can while the first holds no lock, or when
    it finds the outbox's lock held.
    """

    def __init__(self, signer: RecordSigner, first_signing: threading.Event) -> None:
        self._signer = signer
        self._first_signing = first_signing
        self.second_went_ahead = threading.Event()
        self._calls = 0
        self._count = threading.Lock()

    @property
    def key(self) -> ComputerKeyId:
        return self._signer.key

    def public_key(self) -> bytes:
        return self._signer.public_key()

    def sign(self, message: bytes) -> bytes:
        with self._count:
            self._calls += 1
            first = self._calls == 1
        if first:
            self._first_signing.set()
            assert self.second_went_ahead.wait(_PATIENCE), "the second write never started"
        else:
            self.second_went_ahead.set()
        return self._signer.sign(message)


def test_two_overlapping_writes_of_one_series_take_the_numbers_one_and_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first_signing = threading.Event()
    signer = _FirstSignaturePauses(signer_for_test(), first_signing)
    results: dict[str, SentFile | None] = {}
    errors: list[BaseException] = []
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(_FOLDER)) as outbox:
        monkeypatch.setattr(outbox, "_lock", _WatchedLock(signer.second_went_ahead))
        outbox.append(sample_record(key=signer.key))
        waiting = outbox.records_for(_FOLDER)

        def write(name: str) -> None:
            try:
                path = tmp_path / f"{name}.jsonl"
                results[name] = outbox.write_file(_FOLDER, waiting, _ORGANISATION, signer, path)
            except Exception as error:  # noqa: BLE001  # pylint: disable=broad-exception-caught  # The test reports every failure of a thread.
                errors.append(error)

        first = threading.Thread(target=write, args=("clock",))
        second = threading.Thread(target=write, args=("urgent",))
        first.start()
        assert first_signing.wait(_PATIENCE)
        second.start()
        first.join(_PATIENCE)
        second.join(_PATIENCE)

    assert not errors
    numbers = {name: sent.number for name, sent in results.items() if sent is not None}
    assert numbers == {"clock": 1, "urgent": 2}
