"""The steps of UC-02 V12: Nora answers her last sequence and ends the batch.

The batch holds 40 sequences, and Media's real service brings the photo of the first to her laptop,
so the end of the batch crosses the two modules (D-1057). Ending needs the cloud store, unlike an
answer: the local API's own enforcement point refuses it while the store does not answer (CE-4).

The harness asks each step to call the operation that its row names
(tests/acceptance/steps/scenario.py), and the refused end never reaches the service. A second
computer whose store answers therefore ends a batch of its own at that step, which shows that the
silent store alone stops hers.
"""

import datetime as dt
import uuid
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import AnswerCounts, FieldAnswer
from pacha.shared_kernel.enumerations import AssignmentState
from pacha.shared_kernel.identifiers import MediaId, SequenceId, TrackId
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_02_changes import perform
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, blank_answer, given_value
from tests.support.store_connection import StoreConnection

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld
    from tests.scenario_bindings.annotation.uc_02_changes import ChangeSteps

FLOW: Final = "V12"
"""The flow that these steps belong to."""
SIZES: Final = {FLOW: 40}
"""The sequences of Nora's batch."""
_FLAGGED: Final = 2
_BATCH_BYTES: Final = 1_000_000
"""What the batch's media take on her computer, which the end of the batch frees."""


class EndingSteps:
    """Performs the steps of V12 on Nora's batch of 40 sequences."""

    def __init__(self, world: "AnswerWorld", changes: "ChangeSteps") -> None:
        """Keep the world of the scenario and the steps that hold Nora's laptop.

        Args:
            world: The world of the scenario.
            changes: The steps that hold Nora's laptop.
        """
        self._world = world
        self._changes = changes
        self._refused = False
        self._ended_online = False

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    @property
    def _connection(self) -> StoreConnection:
        return StoreConnection(self._world.world.folder, self._world.world.people)

    @property
    def _aside(self) -> SequenceId:
        return self._scene.offer.sequences[0]

    def given(self, step: Step) -> bool:
        """Arrange Nora's 40 sequences and the one that she set aside.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow != FLOW:
            return False
        arrange: dict[str, Callable[[], None]] = {
            "Nora holds 40 sequences in the assignment": self._take,
            "Nora set one of them aside without an answer or a flag": self._set_aside,
        }
        return perform(arrange, step.text)

    def when(self, step: Step) -> bool:
        """Carry out what Nora or her connection does.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow != FLOW:
            return False
        acts: dict[str, Callable[[], None]] = {
            "Nora answers the last of the other 39 sequences": self._answer_39,
            "Nora answers that sequence, the last of the 40": lambda: self._answer(self._aside),
            "Nora goes back to review the answers and corrects one species": self._correct,
            "the connection of Nora is down": self._connection.drop,
            "Nora tries to end the batch": self._try_to_end,
            "the connection returns": self._reconnect,
            "Nora ends the batch": self._end,
        }
        return perform(acts, step.text)

    def then(self, step: Step) -> bool | None:
        """Tell whether a Then step of V12 holds, reading the state only.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow != FLOW:
            return None
        checks: dict[str, Callable[[], bool]] = {
            "PACHA takes Nora to the sequence set aside and does not ask whether Nora ends the"
            " batch": lambda: self._next() == self._aside,
            "PACHA shows 37 answered, 2 flagged and 1 blank": lambda: (
                self._counts() == AnswerCounts(answered=37, flagged=2, blank=1)
            ),
            # The screen asks once no sequence is left for her, while her assignment is open.
            "PACHA asks whether Nora ends the batch": lambda: (
                self._next() is None and _state_of(self._scene) is AssignmentState.BEING_WORKED
            ),
            "PACHA says that ending the batch needs a connection": lambda: (
                self._refused and self._ended_online
            ),
            "PACHA ends nothing and keeps the assignment Being worked": lambda: (
                _state_of(self._scene) is AssignmentState.BEING_WORKED
            ),
            "the assignment of Nora is Complete": self._complete,
            "the photos and videos of the batch leave the computer of Nora, and the cloud store"
            " keeps them": self._only_in_the_cloud,
        }
        check = checks.get(step.text)
        return None if check is None else check()

    def _take(self) -> None:
        # Each sequence on her screen has one photo, which its view shows.
        for sequence in self._scene.offer.sequences:
            self._world.world.media.orders[sequence] = (MediaId(uuid.uuid4()),)
        self._world.world.media.local[self._scene.offer.batch] = _BATCH_BYTES
        self._changes.take_on_the_laptop()

    def _set_aside(self) -> None:
        scene = self._scene
        nothing = scene.answer_tracks({}, sequence=self._aside)
        scene.world.service.set_aside_sequence(scene.holder, scene.assignment, self._aside, nothing)

    def _answer_39(self) -> None:
        # Her last answers are the two flags and the blank, so 36 sequences hold a plain answer.
        scene = self._scene
        *plain, empty = scene.offer.sequences[1:]
        for sequence in plain[_FLAGGED:]:
            self._answer(sequence)
        for sequence in plain[:_FLAGGED]:
            self._answer(sequence, scene.flag(None))
        scene.record(blank_answer(empty), sequence=empty)
        self._world.land_what_was_written()

    def _answer(self, sequence: SequenceId, species: FieldAnswer | None = None) -> None:
        scene = self._scene
        given = (species or scene.chose(scene.values[0]), given_value(scene.number, "1"))
        self._save(sequence, {scene.add_track(sequence): given})
        self._world.land_what_was_written()

    def _save(self, sequence: SequenceId, given: dict[TrackId, tuple[FieldAnswer, ...]]) -> None:
        scene = self._scene
        answer = scene.answer_tracks(given, sequence=sequence)
        broken = scene.world.service.list_rule_violations(scene.holder, sequence, answer)
        assert not broken, broken
        # The list of her answers starts with the newest one, so no two share an instant.
        scene.world.clock.advance(dt.timedelta(seconds=1))
        scene.record(answer, sequence=sequence)

    def _correct(self) -> None:
        # She corrects the species of the sequence that she answered last, the one set aside.
        scene, service = self._scene, self._world.world.service
        last, *_ = service.list_sequences_answered_in_assignment(scene.holder, scene.assignment)
        assert last == self._aside, "the list starts with the newest answer"
        before = service.get_current_answer(scene.holder, last)
        asked = service.list_fields_to_answer(scene.holder, scene.assignment)
        assert before is not None, "Nora answered it before"
        assert scene.listed in {each.field for each in asked}, "the batch asks the species"
        (given,) = before.track_answers
        corrected = scene.chose(scene.values[1])
        self._save(last, {given.track: (corrected, given_value(scene.number, "1"))})
        self._world.land_what_was_written()
        after = service.get_current_answer(scene.holder, last)
        assert after is not None, "her corrected answer stands"
        assert corrected.value in {each.value for each in after.track_answers[0].field_answers}

    def _try_to_end(self) -> None:
        self._refused = self._connection.refuses("end_batch", self._scene.holder)
        folder = self._world.folder
        assert folder is not None, "the world opens in a folder of the scenario's own"
        with PartitionWorld.open(folder / "online") as online:
            other = AnswerScene.take(online)
            other.record()
            online.service.end_batch(other.holder, other.assignment)
            online.arrive(*(record for batch in online.outbox.appended for record in batch))
            self._ended_online = _state_of(other) is AssignmentState.COMPLETE

    def _reconnect(self) -> None:
        self._connection.restore()
        self._changes.send()

    def _end(self) -> None:
        # The local API asks the enforcement point before it calls the service, as this step does.
        scene = self._scene
        self._refused = self._connection.refuses("end_batch", scene.holder)
        scene.world.service.end_batch(scene.holder, scene.assignment)
        self._world.land_what_was_written()

    def _complete(self) -> bool:
        scene = self._scene
        freed = scene.world.service.get_space_freed(scene.holder, scene.assignment)
        return (
            not self._refused
            and _state_of(scene) is AssignmentState.COMPLETE
            and freed == _BATCH_BYTES
        )

    def _next(self) -> SequenceId | None:
        scene = self._scene
        shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)
        return None if shown is None else shown.sequence

    def _counts(self) -> AnswerCounts:
        scene = self._scene
        return scene.world.service.get_answer_counts(scene.holder, scene.assignment)

    def _only_in_the_cloud(self) -> bool:
        laptop = self._changes.laptop
        assert laptop is not None, "the laptop opens with the batch"
        laptop.update()
        return not laptop.store.copies and laptop.cloud.files.keys() == set(laptop.media.values())


def _state_of(scene: AnswerScene) -> AssignmentState:
    return scene.world.service.get_assignment(scene.holder, scene.assignment).state


__all__ = ["FLOW", "SIZES", "EndingSteps"]
