"""The world of V3 of UC-05, in which a person withdraws the hand-back before she confirms it.

Withdrawing calls no operation: the preview changes nothing, so the person who goes back from it
keeps her assignment as it was (UC-05 V3). Nora holds an annotation batch, and Petra, an expert,
holds a review batch of one field.
"""

import re
import uuid
from typing import TYPE_CHECKING, NoReturn

from pacha.shared_kernel.dtos import Answer, HandBackPreview
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentState,
    HandBackReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    PersonId,
)
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.hand_back_flows import HandBackMain
from tests.support.window_work import WindowWork

if TYPE_CHECKING:
    from collections.abc import Callable

_OPEN = re.compile(r'annotator "(?P<who>\w+)" holds batch "(?P<code>[\w-]+)" with sequence 21 open')
_HELD = (AssignmentState.ISSUED, AssignmentState.BEING_WORKED)


class HandBackWithdrawn:
    """Performs the steps of V3 over the world of the main flow, which holds Nora's batch."""

    def __init__(self, main: HandBackMain) -> None:
        """Keep the world of Nora's batch.

        Args:
            main: The world whose annotator holds a batch of 34 sequences.
        """
        self._main = main
        self._preview: HandBackPreview | None = None
        self._petra: tuple[PersonId, AssignmentId, FieldOfASequenceId] | None = None

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        if (held := _OPEN.fullmatch(step.text)) is not None:
            self._nora(held["code"])
        elif step.text == 'expert "Petra" holds a review batch with one field open':
            self._petra_takes()
        else:
            self._main.given(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        acts: dict[str, Callable[[], None]] = {
            "Nora asks to hand back the batch": self._nora_asks,
            "Nora withdraws the hand-back": _nothing,
            "Nora answers sequence 21 and hands the batch back afterwards": self._answer_and_leave,
            "Petra asks to hand back the review batch": self._petra_asks,
            "Petra withdraws the hand-back": _nothing,
            "Petra answers that field in Review sequence": self._petra_answers,
        }
        act = acts.get(step.text)
        if act is None:
            self._unknown(step)
        act()

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        checks: dict[str, Callable[[], bool]] = {
            "PACHA warns that the work on sequence 21 will not count": self._warns_of_sequence,
            "nothing changes: the assignment stays open, the batch stays with Nora, and no"
            " hand-back is recorded": lambda: self._still_held(self._main.scene.assignment),
            "the assignment of Nora closes as Handed back": self._handed_back,
            "PACHA warns about the field that Petra has open": self._warns_of_field,
            "nothing changes: the assignment of Petra stays open, and the review batch stays with"
            " Petra": lambda: self._still_held(self._petras()[1]),
            "the answer of Petra to that field is recorded, and the review batch stays with"
            " Petra": self._answer_recorded,
        }
        check = checks.get(step.text)
        if check is None:
            self._unknown(step)
        return check()

    def _nora(self, code: str) -> None:
        world, scene = self._main.world, self._main.scene
        world.people.names[scene.holder] = "Nora"
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch SET code = ?", (code,))
        self._open_in_window(WindowWork(open_sequence=scene.act.offer.sequences[20]))

    def _open_in_window(self, work: WindowWork) -> None:
        world = self._main.world
        world.work = work
        world.service = world.wired(world.media)

    def _nora_asks(self) -> None:
        scene = self._main.scene
        self._preview = self._main.world.service.get_hand_back_preview(
            scene.holder, scene.assignment
        )

    def _answer_and_leave(self) -> None:
        world, scene = self._main.world, self._main.scene
        scene.act.scene.seed_answer(
            scene.holder,
            scene.act.offer.sequences[20],
            scene.listed,
            assignment=scene.assignment,
        )
        self._open_in_window(WindowWork())
        self._nora_asks()
        world.service.hand_back_assignment(
            scene.holder, scene.assignment, HandBackReason.NO_TIME, None
        )
        scene.act.land()

    def _handed_back(self) -> bool:
        scene = self._main.scene
        result = self._main.world.service.get_hand_back_result(scene.holder, scene.assignment)
        return result.state is AssignmentState.HANDED_BACK

    def _petra_takes(self) -> None:
        world, scene = self._main.world, self._main.scene.act.scene
        petra = scene.person("Petra", Role.EXPERT)
        offer = scene.review_batch(doubts=1)
        world.media.sizes[offer.batch] = 1_000
        world.service.take_batch(petra, offer.batch)
        assignment = AssignmentId(scene.written()[-1].identifier)
        world.arrive(*scene.written())
        ((row,),) = world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(offer.sequences[0])
        )
        field = FieldOfASequenceId(uuid.UUID(str(row)))
        self._petra = (petra, assignment, field)
        self._open_in_window(WindowWork(open_field=field))

    def _petra_asks(self) -> None:
        petra, assignment, _ = self._petras()
        self._preview = self._main.world.service.get_hand_back_preview(petra, assignment)

    def _petra_answers(self) -> None:
        petra, _, field = self._petras()
        blank = Answer(
            kind=AnswerKind.NOT_VISIBLE, value=None, rank=None, count=None, comment=None, tracks=()
        )
        self._main.world.service.record_answer(petra, field, blank)

    def _petras(self) -> tuple[PersonId, AssignmentId, FieldOfASequenceId]:
        assert self._petra is not None, "Petra takes her review batch first"
        return self._petra

    def _shown(self) -> HandBackPreview:
        assert self._preview is not None, "the preview comes before the warning"
        return self._preview

    def _warns_of_sequence(self) -> bool:
        return self._shown().open_sequence == self._main.scene.act.offer.sequences[20]

    def _warns_of_field(self) -> bool:
        return self._shown().open_field == self._petras()[2]

    def _still_held(self, assignment: AssignmentId) -> bool:
        world = self._main.world
        ((state,),) = world.rows("SELECT state FROM assignment WHERE id = ?", str(assignment))
        handed_back = world.rows(
            "SELECT id FROM assignment_closing WHERE assignment = ?", str(assignment)
        )
        return AssignmentState(str(state)) in _HELD and not handed_back

    def _answer_recorded(self) -> bool:
        petra, assignment, field = self._petras()
        answered = self._main.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE a.classified_by = ? AND o.field_of_a_sequence = ?",
            str(petra),
            str(field),
        )
        ((state,),) = self._main.world.rows(
            "SELECT state FROM assignment WHERE id = ?", str(assignment)
        )
        return len(answered) == 1 and AssignmentState(str(state)) in _HELD

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return self._main.snapshot()

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-05 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)


def _nothing() -> None:
    """Withdraw: the person goes back from the preview, which called no command (UC-05 V3)."""


__all__ = ["HandBackWithdrawn"]
