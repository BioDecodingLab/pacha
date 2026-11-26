"""The scenario binding of UC-02, Annotate sequence, for the flows whose every operation has a body.

The flows V2 and V3 call only ``record_sequence_answers``, so they run now. V3 stops at its fourth
step, which reads the consensus rule of each field (issue #83); that task adds V3's later steps.
The other flows also call queries that a later task builds (task Q-A3), and the harness reports
them pending until then. The task that builds those queries adds the steps of its flows here.

The world wires the real service, outbox, bus and subscriber over a file of its own, and fakes
what other modules do (tests/support/answers.py). Its batch asks two fields: a list field that
plays the species, and the count. The window counts the tracks of each species and sends that
number as the count (UC-02 main.3), so this world sends it too.
"""

import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.domain import READY_DOUBT
from pacha.shared_kernel.enumerations import AnswerKind, TrackKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import FieldValueId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import START, AnswerScene

# The dictionary gives the ready doubt in English; the screen and the record carry its Spanish.
_READY_TEXTS: Final = {"I don't know": READY_DOUBT}
# No code yet counts a coarser rank at every rank above it, or sends the finer rank to the experts
# by itself: both belong to the consensus rule of each field (UC-02 V3.2).
_RANKS_WAIT: Final = (
    f"{PENDING} UC-02 flow V3: a genus that counts at every rank above it, and the species sent"
    " to the experts by itself, wait for the consensus rule of each field (issue #83)"
)


@dataclass
class AnswerWorld:
    """A world for the flows of UC-02 that only record answers.

    Attributes:
        world: The wired module.
        scene: Nora's batch, taken, once the background identifies her.
        values: The values of the species field that a step names, by their names.
        landed: The records that already arrived, so each lands once.
    """

    world: PartitionWorld
    scene: AnswerScene | None = None
    values: dict[str, FieldValueId] = field(default_factory=dict)
    landed: set[object] = field(default_factory=set)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(world)

    @property
    def _scene(self) -> AnswerScene:
        if self.scene is None:
            message = "the background identifies Nora before any other step"
            raise AssertionError(message)
        return self.scene

    def _land_what_was_written(self) -> None:
        # The cloud store receives the batch, the take and the answers in the order written.
        written = [record for batch in self.world.outbox.appended for record in batch]
        waiting = [r for r in written if r.identifier not in self.landed]
        self.landed.update(r.identifier for r in waiting)
        self.world.arrive(*waiting)

    def _answers_of_nora(self) -> list[tuple[object, ...]]:
        # One row per answer: its kind, whether it counts and is flagged, its field and number.
        return self.world.rows(
            "SELECT a.answer_kind, a.counted, a.flagged, s.field, o.number_value, a.id"
            " FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? ORDER BY s.field",
            str(self._scene.holder),
        )

    def _species_answer(self) -> tuple[object, ...]:
        (species,) = [row for row in self._answers_of_nora() if row[3] == str(self._scene.listed)]
        return species

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        text = step.text
        if text == "an organisation with the default consensus rule":
            # The founding record gives the organisation its rule's first version (UC-37).
            self.world.arrive(founding_record(self.world.clock))
        elif text == 'annotator "Nora" is identified':
            self.scene = AnswerScene.take(self.world)
        elif text in {
            "a sequence with one track of a small animal",
            "a sequence shows a small spotted cat that is a tigrillo or a margay",
        }:
            self._one_animal_track()
            if "Leopardus" not in self.values:
                self._add_value("Leopardus")
        elif text == "the batch asks the species for small cats":
            # The batch asks the list field that plays the species. The rank that a rule accepts
            # for a species group has no table yet, and only a step that waits reads it.
            return
        else:
            self._unknown(step)

    def _one_animal_track(self) -> None:
        scene = self._scene
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE track SET kind = ? WHERE id = ?", (TrackKind.ANIMAL.value, str(scene.track))
            )
            # The species takes one value, unlike the behaviour (D-688).
            connection.execute(
                "UPDATE observation_field SET several_values = 0 WHERE id = ?", (str(scene.listed),)
            )

    def _add_value(self, name: str) -> None:
        value = FieldValueId(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 3)",
                (str(value), name, START.isoformat(), str(self._scene.listed)),
            )
        self.values[name] = value

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        scene = self._scene
        if step.text == "Nora flags the species and writes no doubt":
            species = scene.flag(None)
        elif step.text == 'Nora answers the genus "Leopardus"':
            species = scene.chose(self.values[step.quoted[0]])
        else:
            self._unknown(step)
        tracks = self.world.rows(
            "SELECT COUNT(*) FROM track WHERE sequence = ?", str(scene.sequence)
        )
        scene.record(scene.answer(species, number=str(tracks[0][0])))
        self._land_what_was_written()

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.

        Raises:
            pytest.skip.Exception: The step reads a rule that a later task builds.
        """
        holds: dict[str, Callable[[Step], bool]] = {
            'the doubt of the flag reads "I don\'t know"': self._ready_doubt,
            "PACHA counts 1 from the track": self._count,
            "PACHA saves the answers and sends the species to the experts": self._flagged,
        }
        if step.text.startswith('PACHA keeps "Leopardus" as the answer of Nora'):
            if not self._kept_genus(step):
                return False
            pytest.skip(_RANKS_WAIT)
        check = holds.get(step.text)
        if check is None:
            self._unknown(step)
        assert check is not None  # _unknown raises, so a check exists past this line.
        return check(step)

    def _ready_doubt(self, step: Step) -> bool:
        doubts = self.world.rows(
            "SELECT m.text FROM message m JOIN answer a ON a.id = m.flagged_answer"
            " WHERE a.classified_by = ?",
            str(self._scene.holder),
        )
        return doubts == [(_READY_TEXTS[step.quoted[0]],)]

    def _count(self, step: Step) -> bool:
        # PACHA counts the tracks of each species, and the count's answer keeps that number.
        (expected,) = step.numbers
        tracks = self.world.rows(
            "SELECT COUNT(*) FROM track WHERE sequence = ?", str(self._scene.sequence)
        )
        counts = [row[4] for row in self._answers_of_nora() if row[4] is not None]
        return tracks == [(int(expected),)] and counts == [float(expected)]

    def _flagged(self, step: Step) -> bool:
        # A flag sends the field to an expert (D-564): the answer is unknown, which is not a
        # vote, and the doubt that flags it concerns the species of the sequence.
        del step
        answers = self._answers_of_nora()
        kind, _counted, flagged, _field, _number, answer = self._species_answer()
        doubt_on = self.world.rows(
            "SELECT s.field FROM message m JOIN field_of_a_sequence s"
            " ON s.id = m.field_of_a_sequence WHERE m.flagged_answer = ?",
            str(answer),
        )
        return (
            len(answers) == 2
            and all(row[1] == 1 for row in answers)
            and (kind, flagged) == (AnswerKind.UNKNOWN.value, 1)
            and doubt_on == [(str(self._scene.listed),)]
        )

    def _kept_genus(self, step: Step) -> bool:
        kind, counted, flagged, _field, _number, answer = self._species_answer()
        named = self.world.rows(
            "SELECT field_value FROM observation_values WHERE observation = ?", str(answer)
        )
        return (kind, counted, flagged) == (AnswerKind.VALUE.value, 1, 0) and named == [
            (str(self.values[step.quoted[0]]),)
        ]

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-02 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(
            f"{len(self.world.outbox.appended)}:{len(self.world.history.arrivals)}".encode()
        )
        return digest.digest()


open_world = AnswerWorld.open
__all__ = ["AnswerWorld", "open_world"]
