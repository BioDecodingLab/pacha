"""The steps of UC-02 V19: other people's answers finish the batch before Nora reaches the end.

Nora answers 78 of the 88 sequences of her batch. Three other annotators then answer the last
10 sequences through the real service, and the rule makes each of those fields Final, so nothing
is left for her (UC-02 V19.1). The 78 answers of Nora are seeded as the rows that her records
give, since the scenario needs their number and not their making.
"""

import uuid
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import AssignmentNotice, SequenceAnswer
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.identifiers import AssignmentId, PersonId, SequenceId, TrackId
from tests.acceptance.steps.scenario import Step
from tests.support.answers import AnswerScene, given_value
from tests.support.take import Scene

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

SEQUENCES: Final = 88
"""The sequences of the batch in V19."""
_ANSWERED: Final = 78
"""The sequences that Nora answered before the others finished the batch."""
_AGREEING: Final = 3
"""The annotators who agree on a value before the field becomes Final (D-691)."""


class CompleteSteps:
    """Performs the steps of V19 over the world of one scenario."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world whose batch the steps work on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self.notice: AssignmentNotice | None = None

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    def given(self, step: Step) -> bool:
        """Arrange the Given step of V19.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if (
            step.flow != "V19"
            or step.text != "Nora has answered 78 of the 88 sequences of the batch"
        ):
            return False
        scene = self._scene
        seeding = Scene(self._world.world)
        for sequence in scene.offer.sequences[:_ANSWERED]:
            seeding.seed_answer(scene.holder, sequence, scene.listed, assignment=scene.assignment)
        return True

    def when(self, step: Step) -> bool:
        """Carry out the When step of V19.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        text = "other people's answers complete the last 10 sequences before Nora reaches them"
        if step.flow != "V19" or step.text != text:
            return False
        scene, service = self._scene, self._world.world.service
        last = scene.offer.sequences[_ANSWERED:]
        tracks = {sequence: scene.add_track(sequence) for sequence in last}
        for number in range(_AGREEING):
            other = Scene(self._world.world).person(f"annotator {number}", Role.ANNOTATOR)
            service.take_batch(other, scene.offer.batch)
            self._world.land_what_was_written()
            assignment = self._assignment_of(other)
            for sequence in last:
                answer = self._answer(sequence, tracks[sequence])
                service.list_rule_violations(other, sequence, answer)
                service.record_sequence_answers(other, assignment, sequence, answer)
            self._world.land_what_was_written()
        return True

    def _assignment_of(self, person: PersonId) -> AssignmentId:
        (row,) = self._world.world.rows("SELECT id FROM assignment WHERE holder = ?", str(person))
        return AssignmentId(uuid.UUID(str(row[0])))

    def _answer(self, sequence: SequenceId, track: TrackId) -> SequenceAnswer:
        scene = self._scene
        return scene.answer_tracks(
            {track: (scene.chose(scene.values[0]), given_value(scene.number, "1"))},
            sequence=sequence,
        )

    def then(self, step: Step) -> bool | None:
        """Read a Then step of V19.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        reads: dict[str, Callable[[], bool]] = {
            "PACHA marks the assignment of Nora Complete and tells Nora that nothing was left to"
            " answer": self._complete,
            "the 78 answers of Nora stay recorded and count": self._answers_stay,
        }
        read = reads.get(step.text) if step.flow == "V19" else None
        return None if read is None else read()

    def _complete(self) -> bool:
        scene = self._scene
        self.notice = self._world.world.service.get_assignment_notice(
            scene.holder, scene.assignment
        )
        return self.notice.kind is NoticeKind.COMPLETED and self.notice.sequences_left == 0

    def _answers_stay(self) -> bool:
        scene = self._scene
        rows = self._world.world.rows(
            "SELECT COUNT(*) FROM answer WHERE classified_by = ? AND counted = 1 AND state = ?",
            str(scene.holder),
            "Current",
        )
        return rows == [(_ANSWERED,)]
