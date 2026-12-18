"""The world of the agreement queries: two annotators who answered the species of three sequences.

The scene seeds the rows that the tasks of the answers write, with the module's own SQL, because the
measure reads them: a species field with three values (a species, a species of another genus and a
genus), an annotation assignment for each annotator and her counted answers. The annotators agree on
two sequences and differ on the third (UC-09 main). The contract binding arranges the state that
each clause needs and reads each result back (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import hashlib
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Self

from pacha.shared_kernel.dtos import AgreementScope
from pacha.shared_kernel.enumerations import AssignmentKind, FieldReaders, Role, TaxonRank
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.take import Scene

ADDED: Final = dt.datetime(2029, 1, 1, tzinfo=dt.UTC)
"""When the organisation added the field's values, before any answer."""

NAMES: Final = ("tapir", "mountain tapir", "tapir genus")
"""The names of the three values: a species, a species of another genus and a genus."""


@dataclass
class AgreementScene:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """Two annotators, a species field and the answers they gave on three sequences.

    Attributes:
        world: The wired module.
        scene: The scene that made the people.
        coordinator: The coordinator who measures.
        annotators: The two annotators, the first of whom answers every sequence alike.
        assignments: The annotation assignment of each annotator.
        field: The species field.
        values: Its three values, as the names give them.
        sequences: The three sequences of the scope.
        scope: The scope of the measure.
    """

    world: PartitionWorld
    scene: Scene
    coordinator: PersonId
    annotators: tuple[PersonId, PersonId]
    assignments: tuple[AssignmentId, AssignmentId]
    field: ObservationFieldId
    values: tuple[FieldValueId, FieldValueId, FieldValueId]
    sequences: tuple[SequenceId, SequenceId, SequenceId]
    scope: AgreementScope

    @classmethod
    def open(cls, world: PartitionWorld) -> Self:
        """Seed the field, its values, the assignments and the answers.

        Args:
            world: A fresh world.

        Returns:
            The scene, whose annotators differ on the last sequence only.
        """
        scene = Scene(world)
        coordinator = scene.person("coordinator", Role.COORDINATOR)
        people = (scene.person("Iker", Role.ANNOTATOR), scene.person("Nora", Role.ANNOTATOR))
        field = ObservationFieldId(uuid.uuid4())
        world.give_field(field, FieldReaders.EVERY_MEMBER)
        values = tuple(FieldValueId(uuid.uuid4()) for _ in NAMES)
        sequences = tuple(SequenceId(uuid.uuid4()) for _ in range(3))
        scope = AgreementScope(
            surveys=frozenset(),
            deployments=frozenset(),
            batches=frozenset(),
            people=frozenset(people),
            period_start=None,
            period_end=None,
        )
        world.reads.agreed[scope] = frozenset(sequences)
        assignments = tuple(AssignmentId(uuid.uuid4()) for _ in people)
        made = cls(
            world,
            scene,
            coordinator,
            (people[0], people[1]),
            (assignments[0], assignments[1]),
            field,
            (values[0], values[1], values[2]),
            (sequences[0], sequences[1], sequences[2]),
            scope,
        )
        made._seed_list()
        made._seed_assignments()
        for place, sequence in enumerate(sequences):
            made.answer(0, sequence, values[0])
            made.answer(1, sequence, values[1] if place == 2 else values[0])
        return made

    def _seed_list(self) -> None:
        with self.world.own.transaction() as connection:
            for place, (value, name) in enumerate(zip(self.values, NAMES, strict=True)):
                connection.execute(
                    "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                    " added_at, retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, ?)",
                    (
                        str(value),
                        to_column(wording_of(name)),
                        ADDED.isoformat(timespec="microseconds"),
                        str(self.field),
                        place,
                    ),
                )
                connection.execute(
                    "INSERT INTO species (id, scientific_name, rank, feeding_guild, sensitive,"
                    ' identified_individually, taxonomic_group, "group")'
                    " VALUES (?, ?, ?, NULL, 0, 0, NULL, NULL)",
                    (
                        str(value),
                        f"Tapirus {name.split()[0]}",
                        (TaxonRank.GENUS if place == 2 else TaxonRank.SPECIES).value,
                    ),
                )

    def _seed_assignments(self) -> None:
        self._seed_assignment_rows(self.assignments)

    def _seed_assignment_rows(self, assignments: tuple[AssignmentId, AssignmentId]) -> None:
        with self.world.own.transaction() as connection:
            for person, assignment in zip(self.annotators, assignments, strict=True):
                connection.execute(
                    "INSERT INTO assignment (id, issued_at, opened_at, time_limit, kind,"
                    " last_answer_at, completed_at, state, holder, assigned_by)"
                    " VALUES (?, ?, NULL, NULL, ?, NULL, NULL, 'Issued', ?, ?)",
                    (
                        str(assignment),
                        ADDED.isoformat(timespec="microseconds"),
                        AssignmentKind.ANNOTATION.value,
                        str(person),
                        str(person),
                    ),
                )

    def give_blind_batch(self, batch: BatchId, sequence: SequenceId) -> None:
        """Seed a blind batch that holds the sequence and that both annotators work on.

        Args:
            batch: The batch's identifier.
            sequence: The sequence that the batch holds.
        """
        self._give_batch(batch, sequence, self.assignments, blind=True)

    def give_plain_batch(
        self, batch: BatchId, sequence: SequenceId
    ) -> tuple[AssignmentId, AssignmentId]:
        """Seed a batch that hides no proposal, holds the sequence and has an assignment of each.

        Args:
            batch: The batch's identifier.
            sequence: The sequence that the batch holds.

        Returns:
            The two annotators' assignments in this batch, apart from those of the scene.
        """
        assignments = (AssignmentId(uuid.uuid4()), AssignmentId(uuid.uuid4()))
        self._seed_assignment_rows(assignments)
        self._give_batch(batch, sequence, assignments, blind=False)
        return assignments

    def _give_batch(
        self,
        batch: BatchId,
        sequence: SequenceId,
        assignments: tuple[AssignmentId, AssignmentId],
        *,
        blind: bool,
    ) -> None:
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO annotation_batch (id, blind, held_off_offer, priority, sequences,"
                " record, recorded_fields, arrived) VALUES (?, ?, 0, NULL, '[]', NULL, '[]', 1)",
                (str(batch), int(blind)),
            )
            connection.execute(
                "INSERT INTO batch_membership (id, rank, period, held, freed_because, sequence,"
                " batch, freeing, arrived) VALUES (?, NULL, '[]', 1, NULL, ?, ?, NULL, 1)",
                (str(uuid.uuid4()), str(sequence), str(batch)),
            )
            for assignment in assignments:
                connection.execute(
                    "INSERT INTO batch_assignment (id, covered_sequences, batch)"
                    " VALUES (?, '[]', ?)",
                    (str(assignment), str(batch)),
                )

    def answer(self, annotator: int, sequence: SequenceId, value: FieldValueId) -> str:
        """Seed a counted answer of an annotator that chooses one value.

        Args:
            annotator: Which annotator, 0 or 1.
            sequence: The sequence.
            value: The value she chose.

        Returns:
            The answer's identifier.
        """
        answer = self.scene.seed_answer(
            self.annotators[annotator], sequence, self.field, assignment=self.assignments[annotator]
        )
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET classification_timestamp = ? WHERE id = ?",
                ((ADDED + dt.timedelta(days=1)).isoformat(timespec="microseconds"), answer),
            )
            connection.execute(
                "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
                (answer, str(value)),
            )
        return answer


@dataclass
class AgreementBinding:
    """The contract binding of the three agreement queries.

    Attributes:
        operation: The query under test.
        agreement: The scene.
    """

    operation: str
    agreement: AgreementScene

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for one query.

        Args:
            operation: The query's name.

        Returns:
            The binding's open_world.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(operation, AgreementScene.open(world))

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.agreement.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the clause needs, and give the call.

        Args:
            clause: The clause; X1 of get_agreement_figures leaves one answer on each sequence.

        Returns:
            The service and the query's arguments.
        """
        scene = self.agreement
        if clause.identifier == "X1":
            with self.world.own.transaction() as connection:
                connection.execute(
                    "DELETE FROM observation WHERE id IN"
                    " (SELECT id FROM answer WHERE classified_by = ?)",
                    (str(scene.annotators[1]),),
                )
        arguments: dict[str, dict[str, object]] = {
            "get_agreement_figures": {
                "coordinator": scene.coordinator,
                "scope": scene.scope,
                "fields": {scene.field},
                "taxon_rank": None,
            },
            "get_field_disagreements": {
                "coordinator": scene.coordinator,
                "scope": scene.scope,
                "field": scene.field,
                "taxon_rank": None,
            },
            "list_species_list_ranks": {"coordinator": scene.coordinator},
        }
        return Call(self.world.service, arguments[self.operation])

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        if precondition.param == "coordinator":
            return call.arguments["coordinator"] in self.world.people.readings
        if precondition.param in {"fields", "field"}:
            return bool(
                self.world.rows(
                    "SELECT 1 FROM observation_field WHERE id = ?", str(self.agreement.field)
                )
            )
        return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result says what the world holds.
        """
        del clause, call
        scene = self.agreement
        if self.operation == "list_species_list_ranks":
            return result == [TaxonRank.SPECIES, TaxonRank.GENUS]
        listed: Sequence[Any] | None = getattr(result, "disagreeing_sequences", None) or getattr(
            result, "disagreements", None
        )
        if listed is None or len(listed) != 1 or listed[0].sequence != scene.sequences[2]:
            return False
        pairs: Sequence[Any] = getattr(result, "confused_pairs", None) or ()
        figures: Sequence[Any] = getattr(result, "fields", ())
        return (
            len(pairs) == 1
            and pairs[0].sequences_explained == 1
            and (
                self.operation == "get_field_disagreements"
                or (
                    len(figures) == 1
                    and figures[0].alpha is not None
                    and figures[0].raw_agreement > 0
                )
            )
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()
