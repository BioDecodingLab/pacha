"""The bodies of the Field register's records that carry no row of their own, and their handler.

A reference distance and the yearly answer on the register's notes travel as records whose body
names what they change elsewhere (D-1088, UC-51 V6.3). Their models check each body on both
sides, and the handler applies the notes answer to the kept answers it names.
"""

# pylint: disable=duplicate-code  # Each record handler of the module checks a record the same way.

import datetime as dt
import json

from pydantic import JsonValue, model_validator

from pacha.field_register import domain
from pacha.field_register.record_versions import RECORD_VERSION
from pacha.field_register.tables import KeptAnswerRow
from pacha.shared_kernel.enumerations import FileState, RegisterNotesAnswer
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey


class ReferenceDistanceBody(FrozenModel):
    """The body of a reference distance's record, which Media reads to set its medium (D-1088).

    Attributes:
        medium: The photo that was taken at the known distance.
        distance_metres: The distance, in metres, above zero.
    """

    medium: MediaId
    distance_metres: float

    @classmethod
    def of(cls, reference: domain.ReferenceDistance) -> "ReferenceDistanceBody":
        """Give the body of a reference distance.

        Args:
            reference: The value that the coordinator recorded.

        Returns:
            The body.
        """
        return cls(medium=reference.medium, distance_metres=reference.distance_metres)


class NotesAnswerBody(FrozenModel):
    """The body of a coordinator's answer to the yearly question on the register's notes.

    An answer of Erase names the kept answers that it sends to «Papelera» and the time that they
    entered it, from the trusted clock (D-371, D-968). Every computer therefore bins the same
    answers, which the author's computer held, at the same time. An answer that the notes are
    still needed changes nothing and closes the yearly line alone (UC-51 V6.3).

    Attributes:
        answer: The coordinator's answer.
        binned_at: The time that the kept answers entered the bin; None for StillNeeded.
        kept_answers: The kept answers that went to the bin; none for StillNeeded.
    """

    answer: RegisterNotesAnswer
    binned_at: dt.datetime | None
    kept_answers: tuple[domain.KeptAnswerId, ...]

    @model_validator(mode="after")
    def _erase_names_its_time(self) -> "NotesAnswerBody":
        """Refuse an Erase without its time, and a StillNeeded that bins anything.

        Raises:
            ValueError: When the body breaks that rule.
        """
        erase = self.answer is RegisterNotesAnswer.ERASE
        if erase != (self.binned_at is not None) or (not erase and self.kept_answers):
            message = "only an answer of Erase bins kept answers, and it names their time"
            raise ValueError(message)
        return self


def plain_body(model: FrozenModel) -> dict[str, JsonValue]:
    """Give a body model as the JSON values that a record carries.

    Args:
        model: The body.

    Returns:
        Its fields as JSON values: identifiers and instants as text.
    """
    plain: dict[str, JsonValue] = json.loads(model.model_dump_json())
    return plain


class NotesAnswerHandler:
    """Sends to «Papelera» the kept answers that a coordinator's yearly answer names (UC-51 V6.3).

    The handler writes the state and the time that the record names, so a second handing leaves
    the same rows (C52 of D-1079). A record that the arrival check refuses changes nothing.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Apply one answer to the kept answers that it names.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.

        Raises:
            ValueError: When the record's version or body does not fit its type.
        """
        del arrival  # The rows follow from the body alone, so the position changes nothing.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        if record.version != RECORD_VERSION:
            message = f"the Field register reads version 1 of {record.type}, not {record.version}"
            raise ValueError(message)
        body = NotesAnswerBody.model_validate_json(json.dumps(record.body))
        if body.binned_at is None:
            return
        named = [str(kept) for kept in body.kept_answers]
        KeptAnswerRow.update(
            file_state=FileState.IN_THE_RECYCLE_BIN.value,
            file_state_since=to_column(body.binned_at),
        ).where(KeptAnswerRow.id.in_(named)).execute()
