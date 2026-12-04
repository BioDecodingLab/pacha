"""The body of a MisplacedCopyRemoval record: what it names, and what it refuses.

The body names the removed copy as the copy's signed first line names its file, and the folder
that the copy was removed from (UC-10 E22, D-970). The first line counts a file's place in its
series from 1 and names its folder by a text that is never empty, so the body refuses the same.
"""

import json
import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import decode_record, encode_record
from pacha.synchronisation import records
from pacha.synchronisation.records import RecordMaker
from tests.support.clock import FakeClock

_AUTHOR: Final = PersonId(uuid.UUID("5d6e7f80-91a2-4b3c-8d4e-5f60718293a4"))
_KEY: Final = ComputerKeyId("ab" * 32)
_REMOVALS: Final = st.builds(
    records.MisplacedCopyRemovalBody,
    computer_key=st.text(alphabet="0123456789abcdef", min_size=64, max_size=64).map(ComputerKeyId),
    folder=st.text(min_size=1),
    number=st.integers(min_value=1),
    found_in=st.sampled_from(FolderKind),
)


def _body(**changes: object) -> dict[str, object]:
    return {
        "computer_key": "cd" * 32,
        "folder": "PACHA coordinators",
        "number": 12,
        "found_in": FolderKind.SHARED_FOLDER.value,
    } | changes


@given(body=_REMOVALS)
def test_a_removal_body_reads_back_from_its_record_line_as_it_was_written(
    body: records.MisplacedCopyRemovalBody,
) -> None:
    record = RecordMaker(FakeClock(), _KEY).make(
        records.MISPLACED_COPY_REMOVAL, body, author=_AUTHOR
    )

    decoded = decode_record(encode_record(record))

    assert records.read_body(records.MisplacedCopyRemovalBody, decoded) == body


def test_the_first_file_of_a_series_is_number_one() -> None:
    body = records.MisplacedCopyRemovalBody.model_validate_json(json.dumps(_body(number=1)))

    assert body.number == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"number": 0},
        {"folder": ""},
        {"found_in": "Shared folder"},
        {"computer_key": "CD" * 32},
    ],
    ids=["number before one", "empty folder", "folder outside the kinds", "upper-case key"],
)
def test_a_body_outside_what_a_first_line_can_name_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        records.MisplacedCopyRemovalBody.model_validate_json(json.dumps(_body(**changes)))
