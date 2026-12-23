"""The row of an erased message whose own record lost its body (D-953, D-957)."""

import datetime as dt
import uuid
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.annotation.answer_records import MessageHandler
from pacha.annotation.conversation_records import MessageErasureHandler
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict

_AT = dt.datetime(2030, 3, 14, 9, 0, tzinfo=dt.UTC)
_WRITER, _COORDINATOR = (PersonId(uuid.UUID(int=number)) for number in (1, 2))
_MESSAGE = RecordId(uuid.UUID("0190f2a4-0000-7000-8000-000000000001"))
_ERASURE = RecordId(uuid.UUID("0190f2a4-0000-7000-8000-000000000002"))
_PLACE: dict[str, JsonValue] = {
    "written_at": _AT.isoformat(),
    "author_role": Role.EXPERT.value,
    "sequence": str(uuid.UUID(int=11)),
    "author": str(_WRITER),
    "field_of_a_sequence": str(uuid.UUID(int=12)),
}


def _record(
    kind: str, identifier: RecordId, author: PersonId, body: dict[str, JsonValue]
) -> Record:
    return Record(
        identifier=identifier,
        type=kind,
        version=1,
        author=author,
        key=ComputerKeyId("a" * 64),
        time=_AT,
        superseded_record=None,
        body=body,
    )


@pytest.mark.parametrize("counted", [True, False], ids=["counted", "refused"])
def test_an_erasure_keeps_the_messages_place_whether_or_not_the_message_still_comes(
    tmp_path: Path, *, counted: bool
) -> None:
    verdict = Verdict.COUNTS if counted else Verdict.NOT_COUNTED
    message = _record("Message", _MESSAGE, _WRITER, {**_PLACE, "text": "555 0101"}).model_copy(
        update={"verdict": verdict}
    )
    erased: dict[str, JsonValue] = {
        "message": str(_MESSAGE),
        "erased_by": str(_COORDINATOR),
        "erased_at": _AT.isoformat(),
        "reason": "a phone number",
        "place": {**_PLACE, "counted": counted},
    }
    erasure = _record("MessageErasure", _ERASURE, _COORDINATOR, erased)
    rows = []

    for number, comes in enumerate((True, False)):
        folder = tmp_path / str(number)
        folder.mkdir()
        with open_own_file(folder) as own, own.transaction():
            if comes:
                MessageHandler(own).handle(message, None)
            MessageErasureHandler(own).handle(erasure, None)
            rows.append(own.connection.execute("SELECT * FROM message").fetchall())
            shown = own.connection.execute(
                "SELECT text, erased, author, counted FROM message"
            ).fetchall()

        # The erasure of a refused message brings no message into the conversation (UC-45 E2.1).
        assert shown == [(None, 1, str(_WRITER), int(counted))]
    assert rows[0] == rows[1]
