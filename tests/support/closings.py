"""A specialist named on a review batch with a time limit, for the tests of the hand-backs (UC-05).

A coordinator names the specialist through ``assign_batch``, and the scene lands every record as
the cloud store hands it back, so the rows come from the real outbox, bus and subscriber
(D-1056). A test then hands the assignment back, by her or at the time limit, and lands the
records in an order of its own; ``elsewhere`` keeps an act's records off this computer, as if
another computer wrote them (D-370).
"""

import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Final, Self

from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import HandBackReason, Role
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.bus import arrival
from tests.support.clock import START
from tests.support.take import Offer, Scene

TIME_LIMIT: Final = dt.timedelta(days=14)
"""The specialist's time limit of UC-05 V4."""

NOTE: Final = "two of its clips do not play"
"""A note that a hand-back carries (UC-05 V2)."""


@dataclass
class ClosingScene:
    """A coordinator, a specialist who holds a review batch, and the records landed so far.

    Attributes:
        scene: The scene that cut the batch and made the people.
        coordinator: The coordinator who named the specialist.
        holder: The specialist.
        offer: The review batch.
        assignment: Her assignment.
        landed: How many acts of the outbox have reached the module.
    """

    scene: Scene
    coordinator: PersonId
    holder: PersonId
    offer: Offer
    assignment: AssignmentId
    landed: int = field(default=0)

    @classmethod
    def open(cls, world: PartitionWorld, *, time_limit: dt.timedelta | None = TIME_LIMIT) -> Self:
        """Name a specialist on a review batch and land every record.

        Args:
            world: A fresh world.
            time_limit: Her time limit, or None for an assignment without one.

        Returns:
            The scene, with her assignment Issued.
        """
        scene = Scene(world)
        coordinator = scene.person("coordinator", Role.COORDINATOR)
        holder = scene.person("specialist", Role.SPECIALIST)
        offer = scene.review_batch()
        named = NamedPerson(person=holder, time_limit=time_limit)
        world.service.assign_batch(
            coordinator, {BatchNaming(batch=offer.batch, people=frozenset({named}))}
        )
        made = cls(scene, coordinator, holder, offer, AssignmentId(scene.written()[-1].identifier))
        made.land()
        return made

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    @property
    def issued_at(self) -> dt.datetime:
        """The trusted time of her assignment's issue."""
        rows = self.world.rows(
            "SELECT issued_at FROM assignment WHERE id = ?", str(self.assignment)
        )
        return dt.datetime.fromisoformat(str(rows[0][0]))

    def land(self) -> None:
        """Land the acts of the outbox that have not landed, one minute apart, oldest first."""
        appended = self.world.outbox.appended
        for act in appended[self.landed :]:
            self.arrive(*act)
        self.landed = len(appended)

    def arrive(self, *records: Record) -> None:
        """Land records after the trusted time, one minute apart, as the notaries stamp them.

        A record reaches the cloud store after its act, so its stamp follows the clock that a
        test moved forward (D-371).

        Args:
            *records: The records, in the order they arrive.
        """
        self.world.minutes = max(self.world.minutes, self._elapsed())
        self.world.arrive(*records)

    def receive(self, records: Sequence[Record], order: Sequence[int]) -> None:
        """Stamp records one minute apart after the trusted time, then land them in another order.

        A record that lands before the checkpoint makes the subscriber clear its derived rows and
        replay every arrived record, as a file that comes late does (D-597, D-1091).

        Args:
            records: The records, in the order of their stamps.
            order: Their positions in the order this computer receives them.
        """
        first = max(self.world.minutes, self._elapsed()) + 1
        stamped = [arrival(record, first + offset) for offset, record in enumerate(records)]
        self.world.minutes = first + len(records) - 1
        for position in order:
            self.world.history.land(stamped[position])
            self.world.bus.catch_up()

    def _elapsed(self) -> int:
        return (self.world.clock.now() - START) // dt.timedelta(minutes=1)

    def hand_back(
        self, reason: HandBackReason = HandBackReason.NO_TIME, note: str | None = None
    ) -> None:
        """Let the specialist hand her assignment back.

        Args:
            reason: Her reason.
            note: Her note, or None.
        """
        self.world.service.hand_back_assignment(self.holder, self.assignment, reason, note)

    def elsewhere(self, act: Callable[[], None]) -> list[Record]:
        """Run an act whose records stay off this computer, as if another computer wrote them.

        Args:
            act: The act.

        Returns:
            Its records, which the test lands when it chooses.
        """
        with self.world.outbox.held() as records:
            act()
        return list(records)  # pylint: disable=not-an-iterable  # held() yields a list.

    def state(self) -> str:
        """Read the state that the file derives for her assignment."""
        rows = self.world.rows("SELECT state FROM assignment WHERE id = ?", str(self.assignment))
        return str(rows[0][0])

    def closing_rows(self) -> tuple[list[str], list[str]]:
        """Read the records that name a closing row and a hand-back row of any assignment."""
        closings = self.world.rows("SELECT id FROM assignment_closing ORDER BY id")
        hand_backs = self.world.rows("SELECT id FROM hand_back ORDER BY id")
        return [str(row[0]) for row in closings], [str(row[0]) for row in hand_backs]

    def closings(self) -> list[tuple[object, ...]]:
        """Read each closing row of her assignment: its record, moment, reason and note."""
        return self.world.rows(
            "SELECT c.id, c.closed_at, h.reason, h.note FROM assignment_closing c"
            " JOIN hand_back h ON h.id = c.id WHERE c.assignment = ? ORDER BY c.id",
            str(self.assignment),
        )

    def overdue_at(self, offset: dt.timedelta) -> dt.datetime:
        """Move the trusted clock to the end of her time limit plus an offset, and return it.

        Args:
            offset: How far from the limit's last instant; negative moves before it.

        Returns:
            The new trusted time.
        """
        moment = self.issued_at + TIME_LIMIT + offset
        return self.world.clock.advance(moment - self.world.clock.now())

    def this_computer_belongs_to(self, person: PersonId) -> None:
        """Register the world's key to a person, as Synchronisation's file would.

        Args:
            person: The person whose computer this is.
        """
        self.world.people.keys[self.world.key] = person
