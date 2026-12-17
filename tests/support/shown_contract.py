"""The contract bindings of open_field_answers, open_sequence_answers and open_field_disagreements.

The world is the answered sequence of tests/support/shown_fields.py, whose list field has two
answers that differ and whose count has two that agree. For the first two commands the coordinator
has already shown the count, one minute before the call, so each guard «for each field f of todo»
meets a field that it must leave alone. Each postcondition is read from the rows that the
subscriber derived from the act's records (tests/contracts/operations/contract.py).
"""

import hashlib
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Self

from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.shown_fields import OPEN_SCOPE, ShownScene

_FIELD_ANSWERS = "open_field_answers"
_SEQUENCE_ANSWERS = "open_sequence_answers"
_DISAGREEMENTS = "open_field_disagreements"


@dataclass
class ShownBinding:
    """Arranges and reads the clauses of the three commands that show answers on purpose.

    Attributes:
        scene: The answered sequence and its coordinator.
        operation: The operation that the binding serves.
        earlier: The field that she showed before the call, which the call must leave alone.
        first_shown_at: The time at which she showed it, as a column keeps it.
    """

    scene: ShownScene
    operation: str
    earlier: FieldOfASequenceId | None = None
    first_shown_at: str | None = None

    @classmethod
    def opener(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the open_world of one operation's binding."""

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(ShownScene.found(world), operation)

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: she showed the count earlier, and the call comes a minute later.

        Args:
            clause: The clause to arrange; none of the three commands has an exception.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # The commands have no exception, so every clause needs the same state.
        scene = self.scene
        if self.operation == _DISAGREEMENTS:
            return Call(
                self.world.service,
                {
                    "coordinator": scene.coordinator,
                    "scope": OPEN_SCOPE,
                    "field": scene.listed,
                    "taxon_rank": None,
                },
            )
        self.earlier = scene.count_field
        self.world.service.open_field_answers(scene.coordinator, {scene.count_field})
        (row,) = scene.shown_rows(scene.count_field)
        self.first_shown_at = str(row[1])
        self.world.clock.advance(timedelta(minutes=1))
        if self.operation == _SEQUENCE_ANSWERS:
            return Call(
                self.world.service,
                {"coordinator": scene.coordinator, "sequence": scene.sequence},
            )
        return Call(
            self.world.service,
            {
                "coordinator": scene.coordinator,
                "fields_of_a_sequence": {scene.listed_field, scene.count_field},
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        scene = self.scene
        found = precondition.identifier
        if found == "P1":
            return scene.coordinator in self.world.people.readings
        if found == "P2" and self.operation == _FIELD_ANSWERS:
            named = call.arguments["fields_of_a_sequence"]
            assert isinstance(named, set)
            return all(self._exists("field_of_a_sequence", str(each)) for each in named)
        if found == "P2" and self.operation == _SEQUENCE_ANSWERS:
            return bool(
                self.world.rows(
                    "SELECT 1 FROM field_of_a_sequence WHERE sequence = ?", str(scene.sequence)
                )
            )
        if found == "P2":
            # She gave the scope that the figures read, so the fake reads know it (UC-09 V3.2).
            return call.arguments["scope"] in self.world.reads.agreed
        if found == "P3" and self.operation == _DISAGREEMENTS:
            return self._exists("observation_field", str(scene.listed))
        # The screen warns and asks her to confirm before it calls the command (UC-52 main.3,
        # UC-09 V3.2), so the world holds nothing that the binding could break.
        return found in {"P3", "P4"}

    def _exists(self, table: str, row: str) -> bool:
        statements = {
            "field_of_a_sequence": "SELECT 1 FROM field_of_a_sequence WHERE id = ?",
            "observation_field": "SELECT 1 FROM observation_field WHERE id = ?",
        }
        return bool(self.world.rows(statements[table], row))

    def _todo(self, call: Call) -> list[FieldOfASequenceId]:
        # The fields of the call that she had not shown, as the contract's definition of todo.
        scene = self.scene
        if self.operation == _FIELD_ANSWERS:
            named = call.arguments["fields_of_a_sequence"]
            assert isinstance(named, set)
            return sorted((each for each in named if each != self.earlier), key=str)
        if self.operation == _SEQUENCE_ANSWERS:
            return sorted(
                (each for each in (scene.listed_field, scene.count_field) if each != self.earlier),
                key=str,
            )
        return [scene.listed_field]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows after the call.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows show it.
        """
        assert result is None
        scene = self.scene
        person = str(scene.coordinator)
        now = to_column(self.world.clock.now())
        todo = self._todo(call)
        checks: dict[str, Callable[[], bool]] = {
            # One new shown field for each field of todo, and none for the field she showed before.
            "Q1": lambda: (
                all(
                    [(person, now)] == [(row[0], row[1]) for row in scene.shown_rows(each)]
                    for each in todo
                )
                and self._earlier_unchanged()
            ),
            "Q2": lambda: all(person in scene.shown_by(each) for each in todo),
            "Q3": lambda: all({row[1] for row in scene.shown_rows(each)} == {now} for each in todo),
        }
        return checks[clause.identifier]()

    def _earlier_unchanged(self) -> bool:
        if self.earlier is None:
            return True
        rows = self.scene.shown_rows(self.earlier)
        return [(str(self.scene.coordinator), self.first_shown_at)] == [
            (row[0], row[1]) for row in rows
        ]

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()
