"""The contract binding of answer_register_notes_line: two typed notes of one visit."""

import uuid
from typing import Final

from pacha.field_register.records import NOTES_ANSWER
from pacha.field_register.tables import KeptAnswerRow
from pacha.shared_kernel.enumerations import FileState, RegisterNotesAnswer
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import VisitId
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld

VISIT: Final = VisitId(uuid.UUID(int=0x80CF))


def _call(world: RegisterWorld, answer: RegisterNotesAnswer) -> Arguments:
    world.kept_answer(VISIT, "Rain since dawn")
    world.kept_answer(VISIT, "Tracks of a deer near the camera")
    return {"coordinator": COORDINATOR, "answer": answer}


def _states(world: RegisterWorld) -> set[tuple[str, str | None]]:
    return {(row.file_state, row.file_state_since) for row in world.rows(KeptAnswerRow)}


def _unanswered(world: RegisterWorld) -> bool:
    return all(r.type != NOTES_ANSWER for r in world.outbox.waiting.made)


open_world = opener(
    Binding(
        plain=lambda world: _call(world, RegisterNotesAnswer.STILL_NEEDED),
        arranged={
            "Q1": lambda world: _call(world, RegisterNotesAnswer.ERASE),
            "Q2": lambda world: _call(world, RegisterNotesAnswer.ERASE),
        },
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, _args: _unanswered(world),
        },
        holds={
            "Q1": lambda world, _args: (
                {state for state, _ in _states(world)} == {FileState.IN_THE_RECYCLE_BIN.value}
            ),
            "Q2": lambda world, _args: (
                {since for _, since in _states(world)} == {to_column(world.clock.now())}
            ),
        },
    )
)
