"""The scenario binding of UC-52, Consult sequences.

Flow V8 reads one person's answers, and its steps live here. The flows main, V2, V3, V4, V5, V6 and
V7 read the list, a sequence, the review queue, a batch and a conversation, and their steps live in
``consult_flows``. Flow V1 reads the imports that Media lists beside Annotation's list of a card's
sequences, and its steps live in ``uc_52_imports``. The other flows wait for what the table below
names.

The world wires the real service, outbox, bus and subscriber over a file of its own, and plays the
cloud store, which receives each record that the people sign (tests/acceptance/steps/scenario.py).
"""

import hashlib
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.shared_kernel.dtos import AnswerComparison
from pacha.shared_kernel.enumerations import AssignmentState, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import AssignmentId, FieldValueId
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.scenario_bindings.annotation.consult_flows import ConsultFlows
from tests.scenario_bindings.annotation.uc_52_gaps import GapFlows
from tests.scenario_bindings.annotation.uc_52_imports import ImportsFlow
from tests.support.annotation import PartitionWorld
from tests.support.assign_queries import give_value, seed_vote
from tests.support.media_world import MediaWorld
from tests.support.offer_scene import OfferScene
from tests.support.take import Offer, Scene

_SEQUENCES: Final = 10
_DIFFERING: Final = 6
"""How many of the batch's ten sequences the answer of the person differs on, as flow V8 says."""
_NAMES: Final = ("tapir", "deer")
_FLOWS: Final = frozenset({"main", "V2", "V3", "V4", "V5", "V6", "V7"})
_GAP_FLOWS: Final = frozenset({"V9", "E1", "E2", "E3"})


@dataclass
class ReadingWorld:  # pylint: disable=too-many-instance-attributes  # One scene of flow V8.
    """A world for flow V8, in which a coordinator reads one person's answers before a cancellation.

    Attributes:
        scene: The wired module with the people it made.
        offer: The batch, once a Given step cut it.
        holder: The person whose answers the coordinator reads.
        assignment: Her assignment.
        values: The two values of the batch's field, by name.
        read: What the last When step read.
    """

    scene: Scene
    offer: Offer | None = None
    holder: str | None = None
    assignment: AssignmentId | None = None
    values: dict[str, FieldValueId] = field(default_factory=dict)
    read: list[AnswerComparison] = field(default_factory=list)
    assignments: dict[str, AssignmentId] = field(default_factory=dict)
    flows: ConsultFlows | None = None
    imports: ImportsFlow | None = None
    gaps: GapFlows | None = None
    open_media: Callable[[], MediaWorld] | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with ExitStack() as stack, PartitionWorld.open(folder / "annotation") as world:
            # Media's world opens only for the flow that reads the imports, in a folder of its own.
            def open_media() -> MediaWorld:
                return stack.enter_context(MediaWorld.open(folder / "media"))

            yield cls(Scene(world), open_media=open_media)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-52 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def _consult(self) -> ConsultFlows:
        if self.flows is None:
            self.flows = ConsultFlows(self.scene)
        return self.flows

    def _imports(self) -> ImportsFlow:
        if self.imports is None:
            assert self.open_media is not None, "the world was opened with Media's opener"
            self.imports = ImportsFlow(self.scene, self.open_media)
        return self.imports

    def _bound_apart(self, keyword: Keyword, step: Step) -> bool:
        """Run a step that a module of its own binds: those of flows V1, V9, E1, E2 and E3.

        Returns:
            False when no such module binds the step, so this module reads it.
        """
        if step.flow not in _GAP_FLOWS:
            return step.flow == "V1" and self._imports().run(keyword, step)
        if self.gaps is None:
            assert self.open_media is not None, "the world was opened with Media's opener"
            self.gaps = GapFlows(self.scene, self.open_media)
        if not self.gaps.run(keyword, step):
            self._unknown(step)
        return True

    def _only_v8(self, step: Step) -> None:
        if step.flow != "V8":
            pytest.skip(f"{PENDING} UC-52 flow {step.flow} waits for the operations of its steps")

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        if step.flow in _FLOWS:
            self._consult().given(step)
            return
        if self._bound_apart(Keyword.GIVEN, step):
            return
        self._only_v8(step)
        text = step.text
        if (
            named := re.fullmatch(r"(.+) is a coordinator who holds no expert role", text)
        ) is not None:
            self.scene.person(named[1], Role.COORDINATOR)
        elif (
            cancelling := re.fullmatch(
                r"(.+) is cancelling the assignment of (.+) on batch [\w-]+ \(UC-07 V2\)", text
            )
        ) is not None:
            self._hold(cancelling[2])
        elif re.fullmatch(
            r"the answer of .+ differs from the others' leading answer in 6 sequences", text
        ):
            self._answers()
        else:
            self._unknown(step)

    def _hold(self, holder: str) -> None:
        # Two other annotators hold the batch beside her, so the others have a leading answer.
        offers = OfferScene(self.scene)
        self.offer = offers.batch(sequences=_SEQUENCES)
        self.holder = holder
        taken = {
            name: offers.take(self.scene.person(name, Role.ANNOTATOR), self.offer)
            for name in (holder, "other one", "other two")
        }
        self.assignment = AssignmentId(taken[holder].identifier)
        self.assignments = {name: AssignmentId(record.identifier) for name, record in taken.items()}
        for position, label in enumerate(_NAMES):
            value = FieldValueId(uuid.uuid4())
            self.values[label] = value
            give_value(self.world, self.offer.fields[0], value, label, position)

    def _answers(self) -> None:
        # The two others answer the tapir on every sequence, so it leads. She answers the deer on
        # the first six sequences and the tapir on the rest, and the first six become Final as the
        # tapir, which the others' answers settled.
        assert self.offer is not None
        assert self.holder is not None
        for position, sequence in enumerate(self.offer.sequences):
            for name, species in (
                ("other one", "tapir"),
                ("other two", "tapir"),
                (self.holder, "deer" if position < _DIFFERING else "tapir"),
            ):
                seed_vote(
                    self.scene,
                    self.scene.people[name],
                    sequence,
                    self.offer.fields[0],
                    self.values[species],
                    assignment=self.assignments[name],
                )
        for sequence in self.offer.sequences[:_DIFFERING]:
            row = self.world.rows(
                "SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(sequence)
            )[0][0]
            self.scene.finalise(sequence, self.offer.fields[0])
            with self.world.own.transaction() as connection:
                connection.execute(
                    "INSERT INTO field_of_a_sequence_final_values"
                    " (field_of_a_sequence, field_value) VALUES (?, ?)",
                    (str(row), str(self.values["tapir"])),
                )

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        if step.flow in _FLOWS:
            self._consult().when(step)
            return
        if self._bound_apart(Keyword.WHEN, step):
            return
        self._only_v8(step)
        text = step.text
        if re.fullmatch(
            r".+ opens the answers of .+ one by one, before choosing to keep or discard them", text
        ):
            self.read = self._reading()
        elif re.fullmatch(r".+ has read the answers", text):
            return  # Reading changes nothing, so the choice stays where it was.
        else:
            self._unknown(step)

    def _reading(self) -> list[AnswerComparison]:
        assert self.holder is not None
        return self.world.service.list_person_answers(
            self.scene.people["Valeria Montes"],
            self.scene.people[self.holder],
            self.assignment,
        )

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        if step.flow in _FLOWS:
            return self._consult().then(step)
        if self._bound_apart(Keyword.THEN, step):
            return True
        self._only_v8(step)
        text = step.text
        if re.fullmatch(
            r"PACHA shows first the 6 sequences in which the answer of .+ differs from the others'"
            r" leading answer",
            text,
        ):
            shown = self._reading()
            return len(shown) == _SEQUENCES and [each.differs for each in shown] == [
                True
            ] * _DIFFERING + [False] * (_SEQUENCES - _DIFFERING)
        if re.fullmatch(
            r"each shows the answer of .+ beside the leading answer and the Final value", text
        ):
            first = self._reading()[:_DIFFERING]
            return all(
                (each.answer_value, each.leading_answer, each.final_value)
                == ("deer", "tapir", "tapir")
                for each in first
            )
        if re.fullmatch(r".+ returns to the choice to keep or discard the answers", text):
            # The choice is still open: the assignment she reads is the one she is cancelling.
            states = self.world.rows(
                "SELECT state FROM assignment WHERE id = ?", str(self.assignment)
            )
            return states == [(AssignmentState.ISSUED.value,)]
        return self._unknown(step)

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(
            f"{len(self.world.outbox.appended)}:{len(self.world.history.arrivals)}".encode()
        )
        if self.imports is not None:
            digest.update(self.imports.snapshot())
        if self.gaps is not None:
            digest.update(self.gaps.snapshot())
        return digest.digest()


open_world = ReadingWorld.open
__all__ = ["ReadingWorld", "open_world"]
