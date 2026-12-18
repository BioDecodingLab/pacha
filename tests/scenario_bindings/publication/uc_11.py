"""The scenario binding of UC-11, Export the dataset, for the flow whose operations have bodies.

Flow V5 lifts the mark «not public» from photos that show no person. A coordinator states that two
photos show neither a person nor a vehicle, and PACHA refuses when an annotator's answer on their
sequence holds a person, naming that answer (UC-11 V5.2). The world is Annotation's file with 96
marks, as the scenario has them, because the lift and the query that names the answer are
Annotation's operations. The first example, where the annotator answered blank, waits for the
operation that records a blank answer, and the package for publication that the scenario then
reads belongs to the export, which no task has built. Every other flow reports pending, with its
reason, until the task that builds the export binds its steps.
"""

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.errors import AnswerHoldsPersonOrVehicle
from pacha.shared_kernel.dtos import PersonOrVehicleAnswer
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import MediaId, ModelId, PersonId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.answers import AnswerScene
from tests.support.scenario_worlds import digest_of, unknown_step

_MINE: Final = frozenset({"V5"})
"""The flows whose steps this binding performs; binding another flow's steps adds it here."""
_STEPS_WAIT: Final = "its steps wait for the task that builds the export of a package"
_MARKED: Final = 96
"""The media that show people in the scenario, whose marks the package leaves out."""
_STUMP_PHOTOS: Final = 2
"""The photos of a tree stump that the model took for a person."""
_SHOW_PEOPLE: Final = re.compile(
    r"96 media of «Survey 2025» show people by an answer or a proposal and are left out of its"
    r" package for publication"
)
_STUMP_STATION: Final = (
    "2 of them are photos of CAM06, a station where no sensitive species has been named"
)
_MODEL_ERRED: Final = "in these 2 photos the model took a tree stump for a person"
_ANSWERED: Final = re.compile(
    r"an annotator answered (?P<answer>blank|«persona») on the sequence of these photos"
)
_STATED: Final = (
    "Greta, a coordinator, states that the 2 photos show neither a person nor a vehicle"
)
_NAMED: Final = "PACHA names that answer and lifts nothing"


@dataclass
class LiftWorld:
    """The annotator's sequence of two photos, among 96 media that carry a mark not public.

    Attributes:
        scene: The annotator's taken batch, whose sequence holds the two photos of the tree stump.
        coordinator: Greta, who lifts the marks.
        refused: The answers that PACHA named when it refused a lift, one for each photo.
        before: The digest of the module's file before Greta stated her case.
    """

    scene: AnswerScene
    coordinator: PersonId
    refused: list[AnswerHoldsPersonOrVehicle] = field(default_factory=list)
    before: bytes = b""

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with the sequence and the coordinator, and close its files at the end.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world:
            scene = AnswerScene.take(world)
            world.media.orders[scene.sequence] = scene.media
            coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
            yield cls(scene, coordinator)

    @property
    def _photos(self) -> tuple[MediaId, ...]:
        return self.scene.media[:_STUMP_PHOTOS]

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        _refuse_other_flows(step)
        text = step.text
        if _SHOW_PEOPLE.fullmatch(text):
            self._mark_media()
        elif text == _STUMP_STATION:
            return  # The two photos are the first two media of the sequence, marked below.
        elif text == _MODEL_ERRED:
            self.scene.propose(self.scene.person, 0.9, ModelId(uuid.uuid4()))
        elif (answered := _ANSWERED.fullmatch(text)) is not None:
            self._annotator_answers(answered["answer"])
        else:
            self._unknown(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        _refuse_other_flows(step)
        if step.text != _STATED:
            self._unknown(step)
        self.before = self.snapshot()
        for medium in self._photos:
            try:
                self.scene.world.service.lift_not_public_mark(self.coordinator, medium)
            except AnswerHoldsPersonOrVehicle as refusal:
                self.refused.append(refusal)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        _refuse_other_flows(step)
        if step.text != _NAMED:
            self._unknown(step)
        named = self.scene.world.service.get_answer_holding_person_or_vehicle(
            self.coordinator, self._photos[0]
        )
        lifted = self.scene.world.rows("SELECT COUNT(*) FROM not_public_mark WHERE lifted = 1")
        return (
            isinstance(named, PersonOrVehicleAnswer)
            and named.author == self.scene.holder
            and named.value == "persona"
            and len(self.refused) == _STUMP_PHOTOS
            and lifted == [(0,)]
            and self.snapshot() == self.before
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return digest_of(self.scene.world)

    def _mark_media(self) -> None:
        # The two photos of the stump and 94 other media carry a mark that nobody lifted.
        media = [*self._photos, *(MediaId(uuid.uuid4()) for _ in range(_MARKED - _STUMP_PHOTOS))]
        with self.scene.world.own.transaction() as connection:
            connection.executemany(
                "INSERT INTO not_public_mark (id, lifted, medium, lifted_by, set_by)"
                " VALUES (?, 0, ?, NULL, ?)",
                [(str(uuid.uuid4()), str(medium), str(uuid.uuid4())) for medium in media],
            )

    def _annotator_answers(self, answer: str) -> None:
        if answer == "blank":
            pytest.skip(
                f"{PENDING} UC-11 flow V5: a blank answer has no record yet, so"
                " record_sequence_answers refuses the answer of the first example"
            )
        scene = self.scene
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_value SET name = ? WHERE id = ?",
                (to_column(wording_of("persona")), str(scene.person)),
            )
        scene.record(scene.answer(scene.chose(scene.person)))
        # The batch, the take and the answer arrive in the order written, as the store has them.
        scene.world.arrive(*(record for batch in scene.world.outbox.appended for record in batch))

    def _unknown(self, step: Step) -> NoReturn:
        unknown_step("UC-11", step)


def _refuse_other_flows(step: Step) -> None:
    """Report a flow pending, with its reason, unless this binding performs its steps.

    Raises:
        pytest.skip.Exception: The flow is not one of this binding's.
    """
    if step.flow not in _MINE:
        pytest.skip(f"{PENDING} UC-11 flow {step.flow}: {_STEPS_WAIT}")


open_world = LiftWorld.open
__all__ = ["LiftWorld", "open_world"]
