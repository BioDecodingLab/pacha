"""The handler of the record that a conversation makes beside its messages (UC-45, D-1056).

A coordinator's erasure of a message's text leaves the message's mark in its place and its
fingerprint untouched, so its author's record file still checks (D-953, D-957).

The handler writes its rows once for a record and leaves them as they are at a second handing, so
a replay in arrival order rebuilds the same rows (C52 of D-1079, D-1091). It reads the keys it
needs from the body first, and a body without them changes no row, since one wrong body must not
hold back every record behind it (D-370). The record shows at once on the computer that made it,
where it still waits for its stamp. A record that the arrival check refuses changes no row, as
D-370 asks, with one exception: the computer that made an erasure keeps the erasure's row and the
message without its text until a replay, since her screen must not show again a text that she
chose to erase (D-957).

A coordinator's choice to read a field early is a shown field, which the handler of
shown_records.py derives for this act and for the acts that show answers (D-744).
"""

import json
from typing import Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, ValidationError

from pacha.annotation.answer_records import MessageHandler
from pacha.annotation.domain import MessageErasure
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import MessageId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

MESSAGE_ERASURE: Final = MessageErasure.record_type

CONVERSATION_TABLES: Final = ("message_erasure",)
"""The tables that only these handlers write, which a replay clears and rebuilds."""


class _ErasureBody(BaseModel):
    """The keys of an erasure's body, as ``MessageErasure.body`` writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    message: MessageId
    erased_by: PersonId
    erased_at: AwareDatetime
    reason: str
    place: dict[str, JsonValue] = Field(default_factory=dict)


def _read[B: BaseModel](reading: type[B], record: Record) -> B | None:
    # A computer judges a record by its signature and its author's right to write it, not by its
    # body, so a body that lacks its keys is read as none and changes no row (D-370).
    try:
        return reading.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


class MessageErasureHandler:
    """Derives the erasure of a message's text from its record, and takes the text out of the row.

    The row keeps the message's author, role, date and field, so the mark «mensaje eliminado»
    keeps its place (D-957). Only the person whom the body names as the eraser and who signed the
    record may erase: a body that names another person contradicts its own signature and changes
    nothing, as an answer's version does (UC-45 V7).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._messages = MessageHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the erasure's row and drop the text of its message.

        Args:
            record: The erasure's record.
            arrival: The record's arrival key, which the erasure does not read.
        """
        del arrival  # The row shows at once on the eraser's computer (D-957); a stamp adds none.
        body = _read(_ErasureBody, record)
        if body is None or body.erased_by != record.author:
            return
        if record.verdict is Verdict.NOT_COUNTED:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO message_erasure (id, erased_at, reason, erased_by, message)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                str(record.identifier),
                to_column(body.erased_at),
                body.reason,
                to_column(body.erased_by),
                to_column(body.message),
            ),
        )
        # An erasure that comes before its message finds no row, and the message's handler drops
        # the text when its record arrives (D-1091).
        self._connection.execute(
            "UPDATE message SET text = NULL, erased = 1 WHERE id = ?", (to_column(body.message),)
        )
        if body.place:
            # Synchronisation and membership blanks the message's record on every computer and
            # takes it out of the history (D-953). The erasure then gives the message's row, so the
            # conversation still shows «mensaje eliminado» in its place after a replay (D-957). A
            # message that the arrival check refused stays out of the conversation (UC-45 E2.1).
            counts = body.place.get("counted") is not False
            message = record.model_copy(
                update={
                    "identifier": RecordId(body.message),
                    "body": body.place,
                    "verdict": Verdict.COUNTS if counts else Verdict.NOT_COUNTED,
                }
            )
            self._messages.handle(message, None)
