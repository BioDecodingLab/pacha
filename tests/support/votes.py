"""Counted answers made by hand, for the unit tests of the consensus rule (D-691).

Each answer takes the next serial number, which gives it its identifier, its author and its
arrival one minute after the answer before, unless the test names them.
"""

import datetime as dt
import itertools
import uuid
from typing import Final

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.rule import CountedAnswer
from pacha.shared_kernel.enumerations import AnswerKind, Role
from pacha.shared_kernel.identifiers import FieldValueId, ObservationId, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey

START: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
"""The instant from which the answers arrive, minute by minute."""

_serial = itertools.count(1)


def next_serial() -> int:
    """Give the next serial number, which no other answer of the test session takes."""
    return next(_serial)


def vote(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One answer has these parts.
    *values: FieldValueId,
    role: Role | None = Role.ANNOTATOR,
    author: int | None = None,
    kind: AnswerKind = AnswerKind.VALUE,
    number: float | None = None,
    flagged: bool = False,
    minute: int | None = None,
    written: dt.datetime = START,
    arrived: dt.datetime | None = None,
    raised_by_hand: bool = False,
    on_hand: ExpertsOnHand | None = None,
) -> CountedAnswer:
    """Make one counted answer; each call arrives after the one before unless a time is given.

    The answer arrives at `arrived`, else `minute` minutes after START, else one minute after the
    call before. It was written at `written`, which defaults to START. `on_hand` gives the
    experts that the organisation had at its arrival; None leaves them unknown, so nothing is
    waived.
    """
    serial = next_serial()
    return CountedAnswer(
        answer=ObservationId(uuid.UUID(int=serial)),
        author=PersonId(uuid.UUID(int=10_000 + serial if author is None else author)),
        arrival=ArrivalKey(
            arrived or START + dt.timedelta(minutes=serial if minute is None else minute),
            RecordId(uuid.UUID(int=serial)),
        ),
        role=role,
        kind=kind,
        values=frozenset(values),
        number=number,
        flagged=flagged,
        made_at=written,
        raised_by_hand=raised_by_hand,
        on_hand=on_hand,
    )
