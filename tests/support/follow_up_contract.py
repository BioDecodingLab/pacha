"""The contract bindings of the five operations that give back, doubt, release, exclude and lift.

The operations are give_back_field, doubt_field, release_prioritised_set, exclude_person_answers
and lift_not_public_mark. Each world is the scene of the unit tests of its operation. A binding
lands the records that the act wrote before it reads a postcondition, since each of these handlers
waits for the arrival of its record, and it reads the rows that the handler derived
(tests/contracts/operations/contract.py).
"""

import hashlib
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import ReviewReason, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import ModelId, PersonId, SequenceId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.coordinators import FakeCoordinators
from tests.support.exclusions import Exclusions
from tests.support.give_backs import REASON, GiveBackScene
from tests.support.marks import MarkScene
from tests.support.review_answers import ReviewScene

_WORDS: Final = "la foto de la derecha muestra otra especie"
_PERSON_VALUE: Final = "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)"


def _digest(world: PartitionWorld) -> bytes:
    # The module's file and the number of acts that reached the outbox (tests/contracts).
    digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
    digest.update(str(len(world.outbox.appended)).encode())
    return digest.digest()


def _land_the_last_act(world: PartitionWorld, landed: list[int]) -> None:
    # The records of an act arrive once, and a postcondition read later finds them derived.
    if landed != [len(world.outbox.appended)]:
        world.arrive(*world.outbox.appended[-1])
        landed[:] = [len(world.outbox.appended)]


def _field_exists(world: PartitionWorld, identifier: object) -> bool:
    return bool(world.rows("SELECT 1 FROM field_of_a_sequence WHERE id = ?", str(identifier)))


@dataclass
class GiveBackBinding:
    """Arranges and reads the clauses of give_back_field."""

    given: GiveBackScene
    landed: list[int]

    @classmethod
    @contextmanager
    def open_world(cls, folder: Path) -> Iterator["GiveBackBinding"]:
        """Open a world with an escalation of two fields to a specialist."""
        with PartitionWorld.open(folder) as world:
            yield cls(GiveBackScene.issued(world), [])

    def arrange(self, clause: Clause) -> Call:
        """Close her escalation for X1; every other clause is a plain call."""
        if clause.identifier == "X1":
            self.given.scene.close(self.given.escalation, "Cancelled")
        return Call(
            self.given.world.service,
            {
                "specialist": self.given.specialist,
                "field_of_a_sequence": self.given.fields[0],
                "reason": REASON,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 from the arranged state."""
        world, given = self.given.world, self.given
        reading = world.people.readings.get(given.specialist)
        field = call.arguments["field_of_a_sequence"]
        return {
            "P1": reading is not None,
            "P2": _field_exists(world, field),
            "P3": reading is not None and Role.SPECIALIST in reading.roles_in_force,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q5 from the give-back's row, once its record arrived."""
        del call
        assert result is None
        _land_the_last_act(self.given.world, self.landed)
        rows = self.given.world.rows(
            "SELECT escalation, field, given_back_at, reason FROM give_back"
        )
        if clause.identifier == "Q1":
            return len(rows) == 1
        if len(rows) != 1:
            return False
        escalation, field, given_back_at, reason = rows[0]
        now = to_column(self.given.world.clock.now())
        checks: dict[str, bool] = {
            "Q2": escalation == str(self.given.escalation),
            "Q3": field == str(self.given.fields[0]),
            "Q4": given_back_at == now,
            "Q5": reason == REASON,
        }
        return checks[clause.identifier]

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts in the outbox."""
        return _digest(self.given.world)


@dataclass
class DoubtBinding:
    """Arranges and reads the clauses of doubt_field."""

    scene: ReviewScene
    landed: list[int]

    @classmethod
    @contextmanager
    def open_world(cls, folder: Path) -> Iterator["DoubtBinding"]:
        """Open a world with a review batch that an expert took."""
        with PartitionWorld.open(folder) as world:
            yield cls(ReviewScene.take(world), [])

    def arrange(self, clause: Clause) -> Call:
        """Every clause is a plain call: the doubt always carries her words."""
        del clause
        return Call(
            self.scene.world.service,
            {
                "expert": self.scene.expert,
                "field_of_a_sequence": self.scene.field,
                "doubt": Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=_WORDS),
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 from the arranged state."""
        world, scene = self.scene.world, self.scene
        reading = world.people.readings.get(scene.expert)
        doubt = call.arguments["doubt"]
        assert isinstance(doubt, Doubt)
        states = world.rows("SELECT state FROM field_of_a_sequence WHERE id = ?", str(scene.field))
        return {
            "P1": reading is not None,
            "P2": bool(states),
            "P3": (
                reading is not None
                and Role.EXPERT in reading.roles_in_force
                and states[0][0] != "Final"
                and doubt.reason is ReviewReason.DOUBTED_IN_AN_ANALYSIS
            ),
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the entry and the message after the records arrived."""
        del call
        assert result is None
        scene = self.scene
        _land_the_last_act(scene.world, self.landed)
        entries = scene.world.rows(
            "SELECT field_of_a_sequence, raised_by FROM review_queue_entry WHERE reason = ?",
            ReviewReason.DOUBTED_IN_AN_ANALYSIS.value,
        )
        messages = scene.world.rows(
            "SELECT field_of_a_sequence, author, written_at, author_role, text FROM message"
        )
        if clause.identifier == "Q1":
            return len(entries) == 1
        if clause.identifier in {"Q2", "Q3"}:
            wanted = (str(scene.field), str(scene.expert))
            return entries == [wanted]
        if len(messages) != 1:
            return False
        field, author, written_at, role, text = messages[0]
        checks: dict[str, bool] = {
            "Q6": True,
            "Q7": field == str(scene.field),
            "Q8": author == str(scene.expert),
            "Q9": written_at == to_column(scene.world.clock.now()),
            "Q10": role == Role.EXPERT.value,
            "Q11": text == _WORDS,
        }
        return checks[clause.identifier]

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts in the outbox."""
        return _digest(self.scene.world)


@dataclass
class ReleaseBinding:
    """Arranges and reads the clauses of release_prioritised_set."""

    world: PartitionWorld
    expert: PersonId
    sequences: list[SequenceId]
    model: ModelId

    @classmethod
    @contextmanager
    def open_world(cls, folder: Path) -> Iterator["ReleaseBinding"]:
        """Open a world with an expert and three sequences to release."""
        with PartitionWorld.open(folder) as world:
            expert = world.people.give(PersonId(uuid.uuid4()), Role.EXPERT)
            sequences = [SequenceId(uuid.UUID(int=n)) for n in (5, 2, 9)]
            yield cls(world, expert, sequences, ModelId(uuid.uuid4()))

    def arrange(self, clause: Clause) -> Call:
        """Every clause is a plain call: the sequences come in an order of their own."""
        del clause
        return Call(
            self.world.service,
            {"expert": self.expert, "sequences": self.sequences, "ranked_by": self.model},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4: the screen offers only what the world holds, so the rest is given."""
        del call
        found = precondition.identifier
        if found == "P1":
            return self.expert in self.world.people.readings
        if found == "P2":
            return bool(self.sequences)
        return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the set's row, in the order released."""
        del call
        assert result is None
        rows = self.world.rows(
            "SELECT sequences, ranked_by, released_by, released_at FROM prioritised_set"
        )
        if clause.identifier == "Q1":
            return len(rows) == 1
        if len(rows) != 1:
            return False
        kept, ranked_by, released_by, released_at = rows[0]
        checks: dict[str, bool] = {
            "Q2": json.loads(str(kept)) == [str(each) for each in self.sequences],
            "Q3": ranked_by == str(self.model),
            "Q4": released_by == str(self.expert),
            "Q5": released_at == to_column(self.world.clock.now()),
        }
        return checks[clause.identifier]

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts in the outbox."""
        return _digest(self.world)


@dataclass
class ExclusionBinding:
    """Arranges and reads the clauses of exclude_person_answers."""

    scene: Exclusions
    landed: list[int]

    @classmethod
    @contextmanager
    def open_world(cls, folder: Path) -> Iterator["ExclusionBinding"]:
        """Open a world with four counted answers of two people in two roles."""
        with PartitionWorld.open(folder) as world:
            yield cls(Exclusions.seeded(world), [])

    def arrange(self, clause: Clause) -> Call:
        """Every clause is a plain call that excludes the expert answers of one person."""
        del clause
        return Call(
            self.scene.world.service,
            {
                "coordinator": self.scene.coordinator,
                "person": self.scene.person,
                "role": Role.EXPERT,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 from the arranged state."""
        world, scene = self.scene.world, self.scene
        found = precondition.identifier
        if found in {"P1", "P2"}:
            return {scene.coordinator, scene.person} <= set(world.people.readings)
        role = call.arguments["role"]
        assert isinstance(role, Role)
        counted = world.rows(
            "SELECT id FROM answer WHERE classified_by = ? AND author_role = ? AND counted = 1",
            str(scene.person),
            role.value,
        )
        return role in (Role.EXPERT, Role.SPECIALIST) and bool(counted)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the discard's rows after its record arrived."""
        del call
        assert result is None
        scene = self.scene
        _land_the_last_act(scene.world, self.landed)
        discards = scene.world.rows("SELECT id, discarded_at, reason FROM discard")
        named = {
            str(row[0]) for row in scene.world.rows("SELECT answer FROM discard_discarded_answers")
        }
        if clause.identifier == "Q1":
            return len(discards) == 1
        if len(discards) != 1:
            return False
        checks: dict[str, bool] = {
            "Q2": named == set(scene.hers),
            "Q3": discards[0][1] == to_column(scene.world.clock.now()),
            "Q4": discards[0][2] == "role removed",
        }
        return checks[clause.identifier]

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts in the outbox."""
        return _digest(self.scene.world)


@dataclass
class LiftBinding:
    """Arranges and reads the clauses of lift_not_public_mark."""

    marked: MarkScene
    landed: list[int]

    @classmethod
    @contextmanager
    def open_world(cls, folder: Path) -> Iterator["LiftBinding"]:
        """Open a world with a reader of coordinators and two marks on two media."""
        with PartitionWorld.open(folder, coordinators=FakeCoordinators()) as world:
            yield cls(MarkScene.marked(world), [])

    def arrange(self, clause: Clause) -> Call:
        """For X1, a current answer that holds a person keeps the mark; the rest is plain."""
        marked = self.marked
        if clause.identifier == "X1":
            scene = marked.scene
            answer = scene.scene.seed_answer(
                scene.another_expert(), scene.sequence, scene.observation_field
            )
            with marked.world.own.transaction() as connection:
                connection.execute(_PERSON_VALUE, (answer, str(scene.person)))
        return Call(
            marked.world.service,
            {"coordinator": marked.coordinator, "medium": marked.medium_of(marked.marks[0])},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 from the arranged state."""
        marked = self.marked
        world = marked.world
        reading = world.people.readings.get(marked.coordinator)
        medium = call.arguments["medium"]
        return {
            "P1": reading is not None and Role.COORDINATOR in reading.roles_in_force,
            "P2": any(medium in each for each in world.media.orders.values()),
            "P3": bool(
                world.rows(
                    "SELECT 1 FROM not_public_mark WHERE medium = ? AND lifted = 0", str(medium)
                )
            ),
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: each mark of the medium names the coordinator after the lift arrived."""
        assert result is None
        _land_the_last_act(self.marked.world, self.landed)
        rows = self.marked.world.rows(
            "SELECT lifted, lifted_by FROM not_public_mark WHERE medium = ?",
            str(call.arguments["medium"]),
        )
        wanted = [(1, str(self.marked.coordinator))]
        return clause.identifier == "Q1" and rows == wanted

    def snapshot(self) -> bytes:
        """Digest the module's file and the acts in the outbox."""
        return _digest(self.marked.world)
