"""The scene of the two operations on late acts, over one founder's computer (CE-7).

Iker's message arrived at 8:40 and an answer of his at 8:50, both after his role had ended, so a
coordinator may count them. A second answer, refused because his role never allowed it, arrived at
8:55, and no coordinator may count that one (UC-10 E18). The scene writes the rows as the exchange
writes them, never through the operations under test (D-1047).
"""

import uuid
from collections.abc import Mapping
from typing import Final

from pacha.shared_kernel.enumerations import NotCountedReason, Role
from pacha.shared_kernel.identifiers import (
    BatchCode,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, new_record_id
from pacha.shared_kernel.values import UncountedAnswer
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.store import MembershipRows
from tests.support.clock import START
from tests.support.exchange_queries import IKER, IKER_KEY, at, refuse
from tests.support.founding import FoundingWorld

SEQUENCE: Final = SequenceId(uuid.UUID(int=0x5E0))
FIELD: Final = ObservationFieldId(uuid.UUID(int=0xF1E1D))
BATCH: Final = BatchCode("EST26-0518-3c9e")


def _refused(record_type: str, **body: str) -> Record:
    """Make a record of Iker's, which his own computer wrote before the scene starts."""
    return Record(
        identifier=RecordId(new_record_id(START)),
        type=record_type,
        version=1,
        author=IKER,
        key=IKER_KEY,
        time=START,
        superseded_record=None,
        body={**body},
    )


MESSAGE: Final = _refused("Message", sequence=str(SEQUENCE), field=str(FIELD), text="two guans")
ANSWER: Final = _refused("Answer", value="Cervicabra")
FORBIDDEN: Final = _refused("Answer", value="Cervicabra")
LATE: Final[tuple[Record, ...]] = (MESSAGE, ANSWER)
REASON: Final = NotCountedReason.ROLE_OR_ACCESS_ENDED


def arrange_late_acts(world: FoundingWorld) -> None:
    """Write the three refused acts, and what Annotation knows of the late answer."""
    for minute, record, may_count in (
        (40, MESSAGE, True),
        (50, ANSWER, True),
        (55, FORBIDDEN, False),
    ):
        stamped = at(8, minute)
        refuse(
            world,
            record,
            (stamped, stamped),
            number=minute,
            may_count=may_count,
            folder=SHARED_FOLDER,
        )
    world.late_work.uncounted.append(
        UncountedAnswer(
            answer=ANSWER.identifier,
            author=IKER,
            sequence=SEQUENCE,
            field=FIELD,
            batch=BATCH,
            reason=None,
            replaced_by=None,
            arrived_at=at(8, 50),
        )
    )


def coordinator_in_force(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Tell whether the caller exists and holds the coordinator role now."""
    person = PersonId(uuid.UUID(str(arguments["coordinator"])))
    with world.own.transaction() as connection:
        rows = MembershipRows(connection)
        return rows.person(person) is not None and Role.COORDINATOR in rows.roles_in_force(
            person, world.clock.now()
        )
