"""A coordinator's list of late acts beside an Annotation world, over the real files of both.

The list and the decision belong to Synchronisation and membership, and the answers to Annotation.
``LateDesk`` therefore founds a coordinator's computer beside the world, and Annotation's
subscriber hears the acts that arrive there through the real ``ArrivalHistory``. The arrivals that
the world already held stay where they are, and one history gives both in arrival order.
"""

import heapq
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Self

from pacha.shared_kernel.bus import Arrival, ArrivedRecords
from pacha.shared_kernel.dtos import LateActsSummary
from pacha.shared_kernel.enumerations import (
    LateActsChoice,
    RefusedActReason,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import PersonId, RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import AnswerView, OwnerFile
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.late_counts import count_decided, refuse_again
from pacha.synchronisation.records import LATE_ACTS_DECISION
from tests.support.annotation import KEY, PartitionWorld
from tests.support.annotation_records import digest_from_empty
from tests.support.bus import History, arrival
from tests.support.founding import (
    DETAILS,
    PLACE,
    SHARED,
    FoundingWorld,
    NoExchange,
    access,
    founding_world,
)
from tests.support.key_registrations import keep_arrived_in_file
from tests.support.people import founder_of


@dataclass
class BothHistories(ArrivedRecords):
    """The arrivals of the world's fake history and of the real store, in one arrival order."""

    world: History
    store: ArrivalHistory

    def after(self, checkpoint: ArrivalKey | None) -> Iterator[Arrival]:
        """List the arrivals of both after a checkpoint, in arrival order."""
        return heapq.merge(
            self.world.after(checkpoint), self.store.after(checkpoint), key=lambda each: each.key
        )

    def count_through(self, checkpoint: ArrivalKey) -> int:
        """Count the arrivals of both up to a checkpoint.

        A subscriber that starts over lists the arrivals before it clears its rows, and counts
        them once the rows are gone. The rows that the scene wrote by hand therefore return here.
        """
        if self.world.at_replay is not None:
            self.world.at_replay()
        return self.world.count_through(checkpoint) + self.store.count_through(checkpoint)


class Landing(NoExchange):
    """The exchange of a computer whose connection returns, which lands what a step says."""

    def __init__(self) -> None:
        """Land nothing until a step says what arrives."""
        self.land: Callable[[], None] = lambda: None

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Land the acts of the step."""
        del member, trigger, scope  # The step says what waited, whoever asks for the exchange.
        self.land()


@dataclass
class LateDesk:
    """A coordinator's computer with the late acts of one Annotation world.

    Attributes:
        world: The Annotation world.
        computer: The computer of the coordinator who decides.
        coordinator: That coordinator, the founder of the computer's organisation.
        landing: The exchange that ``synchronise`` runs.
    """

    world: PartitionWorld
    computer: FoundingWorld
    coordinator: PersonId
    landing: Landing

    @classmethod
    @contextmanager
    def beside(cls, world: PartitionWorld) -> Iterator[Self]:
        """Open the computer in a folder of the world, and let the world's bus hear its store.

        Args:
            world: The Annotation world.

        Yields:
            The computer beside the world, closed at the end of the block.
        """
        folder = world.folder / "desk"
        folder.mkdir()
        landing = Landing()
        with founding_world(folder, exchange=landing) as computer:
            computer.service.found_organisation(access(), PLACE, DETAILS)
            coordinator = founder_of(computer)
            annotation = OwnerFile.of(world.folder, Module.ANNOTATION)
            computer.late_work.source = AnswerView(annotation)
            world.listen_to(BothHistories(world.history, ArrivalHistory(computer.own)))
            _forget_founding(computer)
            yield cls(world, computer, coordinator, landing)

    def synchronise(self, land: Callable[[], None]) -> None:
        """Synchronise once the connection returns, through the operation that the window calls.

        Args:
            land: Lands the acts that waited for the connection.
        """
        self.landing.land = land
        self.computer.service.synchronise(
            self.coordinator,
            SynchronisationTrigger.CONNECTION_RETURNED,
            SynchronisationScope.RECORDS_AND_MEDIA,
        )

    def arrive(
        self,
        record: Record,
        *,
        minute: int | None = None,
        refused: bool = False,
        may_count: bool = True,
    ) -> None:
        """Land a record in the coordinator's store, and let every module hear it.

        Args:
            record: The record.
            minute: The minute of its stamp; the one after the last arrival by default.
            refused: Whether the arrival check refused it because its author's role had ended.
            may_count: Whether a coordinator may count a refused record; False for one refused for
                its key or its signature (UC-10 E18).
        """
        if minute is None:
            self.world.minutes += 1
            minute = self.world.minutes
        with self.computer.own.transaction() as connection:
            refuse_again(connection)
        stamp = arrival(record, minute).key.stamp
        self.world.outbox.arrived(record)
        keep_arrived_in_file(
            self.computer.own,
            record,
            record.key,
            arrived_at=stamp,
            counts=not refused,
            folder=SHARED_FOLDER,
        )
        with self.computer.own.transaction() as connection:
            if refused:
                connection.execute(
                    "INSERT INTO refused_act (id, record, reason, coordinator_may_count)"
                    " VALUES (?1, ?1, ?2, ?3)",
                    (
                        str(record.identifier),
                        to_column(RefusedActReason.ACT_NOT_ALLOWED),
                        int(may_count),
                    ),
                )
            count_decided(connection)
        self.world.bus.catch_up()

    def refuse_for_key(self, *acts: RecordId) -> None:
        """Let the arrival check refuse acts for their author's key, once its revocation landed.

        The check judges every arrival again when a file lands, so an act that a coordinator could
        count until then counts by no decision any more (UC-10 E18).

        Args:
            *acts: The acts, which the check refused already because their author's role had ended.
        """
        with self.computer.own.transaction() as connection:
            refuse_again(connection)
            connection.executemany(
                "UPDATE refused_act SET coordinator_may_count = 0 WHERE id = ?",
                [(str(act),) for act in acts],
            )
            count_decided(connection)
        self.world.bus.catch_up()

    def move(self, *answers: RecordId) -> None:
        """Move answers that arrived in the world's fake history into the coordinator's store.

        Args:
            *answers: The answers. The store takes a record without an answer's body for one that
                the scene wrote by hand, which Annotation then leaves as it is.
        """
        for answer in answers:
            key = next(
                (each for each in self.world.history.arrivals if each.record == answer), None
            )
            if key is None:
                self.arrive(make_record_of_seeded(answer, self.world))
                continue
            record = self.world.history.arrivals.pop(key).record
            keep_arrived_in_file(
                self.computer.own, record, record.key, arrived_at=key.stamp, folder=SHARED_FOLDER
            )
        self.world.bus.catch_up()

    def digest_from_empty(self, folder: Path) -> str:
        """Digest the Annotation file of a new computer that hears every act that arrived so far.

        Args:
            folder: A folder that does not exist yet, for the new computer's file.

        Returns:
            The digest, which equals the world's own when the acts give one state (D-694).
        """
        # The rows that the scene wrote by hand belong to the world's file alone.
        history = replace(self.world.history, at_replay=None)
        arrived = BothHistories(history, ArrivalHistory(self.computer.own))
        return digest_from_empty(folder, arrived, self.world)

    def listed(self) -> list[LateActsSummary]:
        """List the late acts, as the coordinator reads them."""
        return self.computer.service.list_late_acts(self.coordinator)

    def decide(self, *acts: RecordId, choice: LateActsChoice = LateActsChoice.COUNT) -> Record:
        """Let the coordinator decide on some acts, without landing her decision.

        Returns:
            The record of her decision, for a test whose acts lie in one folder.
        """
        before = set(self._waiting())
        self.computer.service.decide_late_acts(self.coordinator, set(acts), choice)
        [made] = [record for name, record in self._waiting().items() if name not in before]
        assert made.type == LATE_ACTS_DECISION
        return made

    def _waiting(self) -> dict[RecordId, Record]:
        return {each.identifier: each for each in self.computer.outbox.records_for(SHARED)}


def _forget_founding(computer: FoundingWorld) -> None:
    # The founding's records concern the computer alone, so Annotation hears none of them.
    with computer.own.transaction() as connection:
        connection.execute("DELETE FROM record")


def make_record_of_seeded(answer: RecordId, world: PartitionWorld) -> Record:
    """Stand in for the record of an answer whose rows the scene wrote by hand."""
    return Record(
        identifier=answer,
        type="Answer",
        version=1,
        author=PersonId(uuid.uuid4()),
        key=KEY,
        time=world.clock.now(),
        superseded_record=None,
        body={},
    )
