"""The contract bindings of assign_batch, release_batch and set_assignment_idle_days.

Each world is a batch cut by a coordinator through the commands of UC-06, and the people of UC-07.
Each exception clause breaks one condition of its contract and leaves the others true, and each
postcondition is read from the rows that the subscriber derived from the act's records
(tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.take import Offer, Scene

TIME_LIMIT: Final = dt.timedelta(days=3)
"""A specialist's time limit, as a coordinator gives it in an escalation (UC-07 V3.1, D-504)."""


def _digest(world: PartitionWorld) -> bytes:
    digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
    digest.update(str(len(world.outbox.appended)).encode())
    return digest.digest()


@dataclass
class AssignBatchBinding:
    """The contract binding of assign_batch.

    Attributes:
        scene: The world, with the people it made.
        coordinator: The coordinator who names the person.
        person: The person named.
        offer: The batch she is named on.
        time_limit: The time limit the naming gives, only for a specialist.
    """

    scene: Scene
    coordinator: PersonId
    person: PersonId
    offer: Offer
    time_limit: dt.timedelta | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with an annotation batch that nobody holds.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            scene = Scene(world)
            coordinator = scene.person("coordinator", Role.COORDINATOR)
            person = scene.person("annotator", Role.ANNOTATOR)
            yield cls(scene, coordinator, person, scene.annotation_batch())

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: an exception breaks one condition, any other clause breaks none.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        breaks = {
            "X1": self._she_is_inactive,
            "X2": self._she_holds_it,
            "X3": self._a_coordinator_cancels_it,
            "X4": self._she_answered_everything,
            "X5": self._another_person_fills_the_last_place,
            "Q6": self._a_specialist_on_a_review_batch,
        }.get(clause.identifier)
        if breaks is not None:
            breaks()
        named = NamedPerson(person=self.person, time_limit=self.time_limit)
        namings = {BatchNaming(batch=self.offer.batch, people=frozenset({named}))}
        return Call(self.world.service, {"coordinator": self.coordinator, "namings": namings})

    def _she_is_inactive(self) -> None:
        self.world.people.give(self.person, Role.ANNOTATOR, status=PersonStatus.INACTIVE)

    def _she_holds_it(self) -> None:
        self.world.service.take_batch(self.person, self.offer.batch)

    def _a_coordinator_cancels_it(self) -> None:
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch SET state = 'Cancelled', cancel_reason = ? WHERE id = ?",
                ("a coordinator cancelled it", str(self.offer.batch)),
            )

    def _she_answered_everything(self) -> None:
        for sequence in self.offer.sequences:
            for observation_field in self.offer.fields:
                self.scene.seed_answer(self.person, sequence, observation_field)

    def _another_person_fills_the_last_place(self) -> None:
        # With a limit of one person, the annotator who took the batch first fills it (UC-07 E7).
        other = self.scene.person("other annotator", Role.ANNOTATOR)
        self.world.service.take_batch(other, self.offer.batch)
        self.world.limits.allowed[self.offer.batch] = 1

    def _a_specialist_on_a_review_batch(self) -> None:
        self.offer = self.scene.review_batch()
        self.world.people.give(self.person, Role.SPECIALIST)
        self.time_limit = TIME_LIMIT

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        del call  # The binding keeps the call's arguments.
        readings = self.world.people.readings
        found = precondition.identifier
        if found == "P1":
            return self.coordinator in readings
        if found == "P2":
            batch = self.world.rows("SELECT 1 FROM batch WHERE id = ?", str(self.offer.batch))
            return bool(batch) and self.person in readings
        message = f"no binding reads the precondition {found}"
        raise AssertionError(message)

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
        rows = self.world.rows(
            "SELECT b.batch, a.holder, a.assigned_by, a.issued_at, a.time_limit FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE a.holder = ?",
            str(self.person),
        )
        found = clause.identifier
        if found == "Q1":
            return len(rows) == 1
        if len(rows) != 1:
            return False
        batch, holder, assigned_by, issued_at, time_limit = rows[0]
        now = self.world.clock.now().astimezone(dt.UTC).isoformat(timespec="microseconds")
        expected = {
            "Q2": (batch, str(self.offer.batch)),
            "Q3": (holder, str(self.person)),
            "Q4": (assigned_by, str(self.coordinator)),
            "Q5": (issued_at, now),
            "Q6": (time_limit, TIME_LIMIT // dt.timedelta(microseconds=1)),
        }.get(found)
        if expected is None:
            message = f"no binding reads the postcondition {found}"
            raise AssertionError(message)
        return expected[0] == expected[1]

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return _digest(self.world)


@dataclass
class ReleaseBatchBinding:
    """The contract binding of release_batch.

    Attributes:
        scene: The world, with the people it made.
        coordinator: The coordinator who releases the batch.
        offer: The batch held off the offer.
    """

    scene: Scene
    coordinator: PersonId
    offer: Offer

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with an annotation batch held off the offer.

        The hand-back for a media problem that holds a batch off belongs to a later task (UC-05),
        so the world sets the batch's flag as that hand-back leaves it.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            scene = Scene(world)
            coordinator = scene.person("coordinator", Role.COORDINATOR)
            offer = scene.annotation_batch()
            hold_off(world, offer)
            yield cls(scene, coordinator, offer)

    def arrange(self, clause: Clause) -> Call:
        """Arrange the plain release, since the contract has no exception.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # Every clause of release_batch reads the same release.
        arguments = {"coordinator": self.coordinator, "batch": self.offer.batch}
        return Call(self.scene.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        del call
        found = precondition.identifier
        if found == "P1":
            return self.coordinator in self.scene.world.people.readings
        if found == "P2":
            return held_off(self.scene.world, self.offer) is not None
        if found == "P3":
            return held_off(self.scene.world, self.offer) is True
        message = f"no binding reads the precondition {found}"
        raise AssertionError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the batch is no longer held off the offer.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows show it.
        """
        del call
        assert result is None
        if clause.identifier != "Q1":
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        return held_off(self.scene.world, self.offer) is False

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return _digest(self.scene.world)


def hold_off(world: PartitionWorld, offer: Offer) -> None:
    """Hold a batch off the offer, as a hand-back for a media problem leaves it (UC-05).

    Args:
        world: The wired module.
        offer: The annotation batch.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE annotation_batch SET held_off_offer = 1 WHERE id = ?", (str(offer.batch),)
        )


def release_twice(
    world: PartitionWorld, coordinator: PersonId, offer: Offer
) -> tuple[Record, Record]:
    """Hold a batch off the offer and release it, twice, so the second release supersedes the first.

    Args:
        world: The wired module.
        coordinator: The coordinator who releases the batch.
        offer: The annotation batch.

    Returns:
        The record of the first release and the record of the second.
    """
    first = release_held(world, coordinator, offer)
    second = release_held(world, coordinator, offer)
    return first, second


def release_held(world: PartitionWorld, coordinator: PersonId, offer: Offer) -> Record:
    """Hold a batch off the offer and release it through ``release_batch``.

    Args:
        world: The wired module.
        coordinator: The coordinator who releases the batch.
        offer: The annotation batch.

    Returns:
        The record of the release, which waits for its arrival.
    """
    hold_off(world, offer)
    world.service.release_batch(coordinator, offer.batch)
    (record,) = world.outbox.appended[-1]
    return record


def held_off(world: PartitionWorld, offer: Offer) -> bool | None:
    """Read whether an annotation batch is held off the offer.

    Args:
        world: The wired module.
        offer: The batch.

    Returns:
        The flag, or None when the file holds no such annotation batch.
    """
    rows = world.rows("SELECT held_off_offer FROM annotation_batch WHERE id = ?", str(offer.batch))
    return None if not rows else bool(rows[0][0])


@dataclass
class IdleDaysBinding:
    """The contract binding of set_assignment_idle_days.

    Attributes:
        scene: The world, with the people it made.
        coordinator: The coordinator who changes the setting.
    """

    scene: Scene
    coordinator: PersonId

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world whose organisation keeps its starting settings.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            scene = Scene(world)
            yield cls(scene, scene.person("coordinator", Role.COORDINATOR))

    def arrange(self, clause: Clause) -> Call:
        """Arrange 0 days for X1, the value of UC-07 E9, and 30 days for every other clause.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        days = 0 if clause.identifier == "X1" else 30
        arguments = {"coordinator": self.coordinator, "assignment_idle_days": days}
        return Call(self.scene.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator exists and holds the coordinator role.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds.
        """
        del call
        if precondition.identifier != "P1":
            message = f"no binding reads the precondition {precondition.identifier}"
            raise AssertionError(message)
        reading = self.scene.world.people.readings.get(self.coordinator)
        return reading is not None and Role.COORDINATOR in reading.roles_in_force

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the organisation keeps the new days once the setting's record arrives.

        A setting counts once its record arrives (UC-07 V7.2), so the world lands the record that
        the call wrote, as the cloud store would, and reads the row.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the organisation keeps the days of the call.
        """
        assert result is None
        if clause.identifier != "Q1":
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        world = self.scene.world
        world.arrive(*world.outbox.appended[-1])
        rows = world.rows(
            "SELECT assignment_idle_days FROM organisation_settings WHERE organisation = ?",
            str(world.people.organisation),
        )
        return rows == [(call.arguments["assignment_idle_days"],)]

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return _digest(self.scene.world)
