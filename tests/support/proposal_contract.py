"""The contract bindings of accept_proposals and clear_proposals.

accept_proposals runs in the batch of tests/support/answers.py, where two models proposed the same
value for the scene's animal. clear_proposals runs in the boxed scene of tests/support/boxes.py,
where she drew the scene's animal and the detector found a second one. Each exception clause
breaks one condition of the contract and leaves the others true, and each postcondition is read
from the rows that the subscriber derived from the act's records, as the author's computer shows
them (tests/contracts/operations/contract.py).
"""

import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from pacha.shared_kernel.dtos import ProposalAcceptance
from pacha.shared_kernel.enumerations import AcceptanceScope
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import ModelId, TrackId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.boxes import BoxScene


@dataclass
class ProposalBinding:
    """Arranges and reads the clauses of the two commands on the proposals of a sequence.

    Attributes:
        scene: The taken batch.
        operation: The operation that the binding serves.
        proposals: The proposals that the models made on the scene's animal, by identifier.
        detected: The animal that the detector found, for clear_proposals only.
    """

    scene: AnswerScene
    operation: str
    proposals: tuple[str, ...] = ()
    detected: TrackId | None = field(default=None)

    @classmethod
    def opener(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the open_world of one operation's binding."""

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                if operation == "clear_proposals":
                    boxed = BoxScene.boxed(world)
                    yield cls(boxed.answers, operation, detected=boxed.detected_track())
                    return
                scene = AnswerScene.take(world)
                first, second = ModelId(uuid.uuid4()), ModelId(uuid.uuid4())
                made = tuple(
                    scene.propose(scene.values[0], probability, model)
                    for probability, model in ((0.9, first), (0.8, second))
                )
                yield cls(scene, operation, made)

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: an exception breaks one condition, a guard gives its arguments.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        scene = self.scene
        if clause.identifier == "X1":
            # A closing task writes the state; until it exists the test writes it (UC-05).
            with self.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE assignment SET state = 'Handed back' WHERE id = ?",
                    (str(scene.assignment),),
                )
        arguments: dict[str, object] = {"annotator": scene.holder, "sequence": scene.sequence}
        if self.operation == "accept_proposals":
            arguments["acceptance"] = ProposalAcceptance(
                scope=AcceptanceScope.ONE_VALUE,
                track=scene.track,
                field=scene.listed,
                value=str(scene.values[0]),
                model=None,
            )
        return Call(self.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        scene, clearing = self.scene, self.operation == "clear_proposals"
        checks: dict[str, Callable[[], bool]] = {
            "P1": lambda: scene.holder in self.world.people.readings,
            "P2": lambda: scene.sequence in scene.offer.sequences,
            # The two commands number their preconditions apart: P3 of clearing is her assignment.
            "P3": lambda: self._holds_assignment() if clearing else self._names_what_exists(call),
            "P4": self._holds_assignment,
        }
        if precondition.identifier not in checks:
            message = f"no binding reads the precondition {precondition.identifier}"
            raise AssertionError(message)
        return checks[precondition.identifier]()

    def _names_what_exists(self, call: Call) -> bool:
        scene = self.scene
        acceptance = call.arguments["acceptance"]
        assert isinstance(acceptance, ProposalAcceptance)
        track = self.world.rows(
            "SELECT 1 FROM track WHERE id = ? AND sequence = ?",
            str(scene.track),
            str(scene.sequence),
        )
        asked = self.world.rows(
            "SELECT 1 FROM observation_field WHERE id = ?", str(acceptance.field)
        )
        return acceptance.track == scene.track and bool(track) and bool(asked)

    def _holds_assignment(self) -> bool:
        scene = self.scene
        rows = self.world.rows(
            "SELECT 1 FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " JOIN batch_membership m ON m.batch = b.batch"
            " WHERE a.id = ? AND a.holder = ? AND m.sequence = ?",
            str(scene.assignment),
            str(scene.holder),
            str(scene.sequence),
        )
        return bool(rows)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows after the call.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows show it.
        """
        del call
        assert result is None
        if self.operation == "clear_proposals":
            return self._cleared()
        scene = self.scene
        answers = self.world.rows(
            "SELECT a.id, a.classified_by, o.field_of_a_sequence, a.assignment,"
            " o.classification_timestamp FROM answer a JOIN observation o ON o.id = a.id"
        )
        if len(answers) != 1:
            return False
        answer = answers[0]
        taken = {
            str(row[0])
            for row in self.world.rows(
                "SELECT proposal FROM answer_accepted_proposals WHERE answer = ?", str(answer[0])
            )
        }
        named = {
            str(row[0])
            for row in self.world.rows(
                "SELECT field_value FROM observation_values WHERE observation = ?", str(answer[0])
            )
        }
        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: True,
            "Q2": lambda: answer[1] == str(scene.holder),
            "Q3": lambda: answer[2] == scene.row_of(scene.listed),
            "Q4": lambda: answer[3] == str(scene.assignment),
            "Q5": lambda: answer[4] == str(to_column(self.world.clock.now())),
            "Q6": lambda: taken == set(self.proposals),
            "Q7": lambda: named == {str(scene.values[0])},
        }
        if clause.identifier not in checks:
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        return checks[clause.identifier]()

    def _cleared(self) -> bool:
        # Her drawn animal ends, and the detector's animal and every proposal stay recorded.
        ended = {str(row[0]) for row in self.world.rows("SELECT removed FROM removal_record")}
        stays = self.world.rows("SELECT id FROM track WHERE origin = 'detected'")
        return (
            str(self.scene.track) in ended
            and self.detected is not None
            and str(self.detected) not in ended
            and stays == [(str(self.detected),)]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the records that the outbox received and the cleared work."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        digest.update(str(len(self.world.work.cleared)).encode())
        return digest.digest()
