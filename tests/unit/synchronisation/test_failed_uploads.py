"""Unit tests of the count that stops a file at its third failed check (UC-10 E29, D-971)."""

import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.identifiers import MediaId, PersonId
from pacha.synchronisation.failed_uploads import FailedUploads, FailureReports
from pacha.synchronisation.tables import open_own_file
from tests.support.media_upload import KeptFailureReports

_PERSON: Final = PersonId(uuid.UUID(int=7))
_PHOTO: Final = "CAM03_R1/DCIM/05150001.JPG"


class _StoppedReports(FailureReports):
    """Stops PACHA while it writes the record, as a power cut would."""

    def write(self, author: PersonId, path: str, medium: MediaId | None) -> None:
        raise InterruptedError(author, path, medium)


def test_a_stop_during_the_report_leaves_one_try_whose_failure_reports_the_file(
    tmp_path: Path,
) -> None:
    reports = KeptFailureReports()
    with open_own_file(tmp_path) as own:
        stopped = FailedUploads(own, _StoppedReports())
        stopped.count(_PERSON, _PHOTO)
        stopped.count(_PERSON, _PHOTO)
        with pytest.raises(InterruptedError):
            stopped.count(_PERSON, _PHOTO)
        left = stopped.tries_left(_PHOTO)

        FailedUploads(own, reports).count(_PERSON, _PHOTO)

    assert left == 1
    assert reports.written == [(_PERSON, _PHOTO, None)]
