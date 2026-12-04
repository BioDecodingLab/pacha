"""Scenes for a coordinator's acts on batches: cancel, delete, free, change and discard (UC-06).

A scene cuts its batches through the commands of UC-06, lets an annotator take and answer them
through the commands of UC-01 and UC-02, and lands each act's records as one file that reaches the
module, as the exchange lands another computer's file (D-370). Only what no operation writes yet is
seeded.
"""

import uuid
from dataclasses import dataclass, field
from typing import Final, Self

from pacha.shared_kernel.dtos import BatchChange, BatchPart
from pacha.shared_kernel.enumerations import AnswerDisposition, ChangeKind, Role
from pacha.shared_kernel.identifiers import (
    BatchId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import (
    REQUEST_SIZE,
    PartitionWorld,
    proposed_annotation,
    station_scope,
)
from tests.support.answers import AnswerScene
from tests.support.take import Offer, Scene

REASON: Final = "she should have cut it by station, not by card"
"""The coordinator's reason in the scenes of UC-06 V6 and V8."""


def batch_change(
    kind: ChangeKind,
    batches: tuple[BatchId, ...],
    *,
    parts: tuple[tuple[SequenceId, ...], ...] = (),
    sequences: tuple[SequenceId, ...] = (),
    reason: str | None = None,
) -> BatchChange:
    """Make the change that a coordinator confirms at UC-06 V9.3.

    Args:
        kind: A split, a merge, a move or a take-out.
        batches: The batches it names.
        parts: The sequences of each new batch of a split or a merge.
        sequences: The sequences of a move or a take-out.
        reason: The coordinator's reason, which a move or a take-out carries.

    Returns:
        The change, with no warning confirmed.
    """
    return BatchChange(
        kind=kind,
        batches=batches,
        parts=tuple(BatchPart(sequences=part) for part in parts),
        sequences=sequences,
        reason=reason,
        warning_confirmed=False,
    )


@dataclass
class ActScene:
    """A coordinator, a batch of the module and the records that landed so far.

    Attributes:
        world: The wired module.
        scene: The scene that cut the batches.
        offer: The batch that the act is about.
        coordinator: The coordinator who acts.
        answers: The annotator's scene when an annotator took the batch, else None.
        landed: The positions in the outbox of the acts that reached the module already.
        together: Whether the records of an act land as one file with one stamp, or each on a
            minute of its own, as a replay of the records lands them.
    """

    world: PartitionWorld
    scene: Scene
    offer: Offer
    coordinator: PersonId
    answers: AnswerScene | None = None
    landed: set[int] = field(default_factory=set)
    together: bool = True

    @classmethod
    def cut(
        cls, world: PartitionWorld, *, sequences: int = 3, fields: int = 1, together: bool = True
    ) -> Self:
        """Cut one annotation batch that nobody holds, and land its records.

        Args:
            world: A fresh world.
            sequences: How many sequences the batch holds.
            fields: How many fields it asks.
            together: Whether each act lands as one file; false lands each record on its own minute.

        Returns:
            The scene.
        """
        scene = Scene(world)
        coordinator = scene.person("coordinator", Role.COORDINATOR)
        offer = scene.annotation_batch(sequences=sequences, fields=fields)
        made = cls(world, scene, offer, coordinator, together=together)
        made.land()
        return made

    @classmethod
    def taken(cls, world: PartitionWorld, *, sequences: int = 3, together: bool = True) -> Self:
        """Cut an annotation batch that an annotator takes, and land the records so far.

        Args:
            world: A fresh world.
            sequences: How many sequences the batch holds.
            together: Whether each act lands as one file; false lands each record on its own minute.

        Returns:
            The scene, whose ``answers`` hold the annotator's assignment.
        """
        answers = AnswerScene.take(world, sequences=sequences)
        scene = Scene(world)
        coordinator = scene.person("coordinator", Role.COORDINATOR)
        made = cls(world, scene, answers.offer, coordinator, answers, together=together)
        made.land()
        return made

    def land(self, *positions: int) -> None:
        """Land acts of the outbox, one file for each act, in the order given.

        Args:
            *positions: The positions in the outbox of the acts to land, which lets a test land
                another coordinator's act between two acts of the first; none lands every act that
                has not landed, oldest first.
        """
        appended = self.world.outbox.appended
        for position in positions or tuple(p for p in range(len(appended)) if p not in self.landed):
            if self.together:
                self.world.arrive_in_one_file(*appended[position])
            else:
                self.world.arrive(*appended[position])
            self.landed.add(position)

    def answer(self) -> list[str]:
        """Let the annotator answer the first sequence, and land what she wrote.

        Returns:
            The identifiers of her answers, one for each field she answered.
        """
        assert self.answers is not None
        self.answers.record()
        self.land()
        rows = self.world.rows(
            "SELECT id FROM answer WHERE assignment = ? ORDER BY id", str(self.answers.assignment)
        )
        return [str(row[0]) for row in rows]

    def free_while_an_answer_is_in_flight(self) -> list[Record]:
        """Free the unanswered sequences while the annotator's answer is still on her computer.

        The answer's records stay off the disk and the bus, as if she wrote them elsewhere, so
        the coordinator's screen shows no answer and frees every sequence (UC-06 V8.2).

        Returns:
            The answer's records, which the caller lands before the freeing's.
        """
        assert self.answers is not None
        with self.world.outbox.held() as in_flight:
            self.answers.record()
        records = list(in_flight)  # pylint: disable=not-an-iterable  # held() yields a list.
        self.world.service.free_unanswered_sequences(
            self.coordinator, self.offer.batch, "away", warning_confirmed=True
        )
        return records

    def cancel_elsewhere(self, reason: str) -> list[Record]:
        """Make the records of another coordinator's cancellation that keeps the answers.

        The records stay off the disk and the bus, as if another computer wrote them.

        Args:
            reason: The coordinator's reason.

        Returns:
            The cancellation's records, which the caller lands before this computer's own act.
        """
        other = self.scene.person("second coordinator", Role.COORDINATOR)
        with self.world.outbox.held() as elsewhere:
            self.world.service.cancel_batch(other, self.offer.batch, reason, AnswerDisposition.KEEP)
        return list(elsewhere)  # pylint: disable=not-an-iterable  # held() yields a list.

    def another_batch(self, *, sequences: int = 2, same_fields: bool = True) -> Offer:
        """Cut a second annotation batch that nobody holds, asking the first batch's fields.

        Args:
            sequences: How many sequences it holds.
            same_fields: Whether it asks the fields of the first batch, or fields of its own.

        Returns:
            The batch.
        """
        founded = self.offer.fields if same_fields else ()
        made = self.scene.annotation_batch(sequences=sequences, founded=founded)
        self.land()
        return made

    def another_locked(
        self, *, sequences: int = 2, same_fields: bool = True
    ) -> tuple[Offer, PartitionLockId]:
        """Cut a second batch and lock the levels of both, as a coordinator does before a move.

        Args:
            sequences: How many sequences the second batch holds.
            same_fields: Whether it asks the fields of the first batch, or fields of its own.

        Returns:
            The second batch and the lock that covers both batches.
        """
        other = self.another_batch(sequences=sequences, same_fields=same_fields)
        return other, self.lock(self.offer, other)

    def split_in_two(self, lock: PartitionLockId, *, at: int = 2) -> None:
        """Ask to split the scene's batch in two, at the given number of sequences (UC-06 V9.3).

        Args:
            lock: The lock that the coordinator holds.
            at: How many sequences the first part holds.
        """
        sequences = self.offer.sequences
        change = batch_change(
            ChangeKind.SPLIT, (self.offer.batch,), parts=(sequences[:at], sequences[at:])
        )
        self.world.service.change_batch(self.coordinator, lock, change)

    def lock(self, *offers: Offer, holder: PersonId | None = None) -> PartitionLockId:
        """Lock the levels of the batches, as a coordinator does before a change (UC-06 V9.1).

        Args:
            *offers: The batches the change touches; none locks the scene's own batch.
            holder: The coordinator who takes the lock; None gives the scene's own.

        Returns:
            The lock's identifier.
        """
        named = offers or (self.offer,)
        scope = station_scope(*(batch.station for batch in named))
        self.world.cover(scope, *(sequence for batch in named for sequence in batch.sequences))
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.service.lock_partition(holder or self.coordinator, lock, scope)
        return lock

    def state(self, batch: BatchId | None = None) -> tuple[str, str | None, str | None]:
        """Read a batch's state, its cancel reason and the date it was deleted.

        Args:
            batch: The batch; None reads the scene's own.

        Returns:
            The three columns.
        """
        row = self.world.rows(
            "SELECT state, cancel_reason, deleted_at FROM batch WHERE id = ?",
            str(batch or self.offer.batch),
        )[0]
        return (
            str(row[0]),
            None if row[1] is None else str(row[1]),
            None if row[2] is None else str(row[2]),
        )

    def held(self, batch: BatchId | None = None) -> set[SequenceId]:
        """Read the sequences that a batch's memberships hold now.

        Args:
            batch: The batch; None reads the scene's own.

        Returns:
            The sequences.
        """
        rows = self.world.rows(
            "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 1",
            str(batch or self.offer.batch),
        )
        return {SequenceId(uuid.UUID(str(row[0]))) for row in rows}

    def held_twice(self) -> list[SequenceId]:
        """List the sequences that two open batches hold, which I-27 forbids (D-493).

        Returns:
            The sequences, which none should be.
        """
        rows = self.world.rows(
            "SELECT m.sequence FROM batch_membership m JOIN batch b ON b.id = m.batch"
            " WHERE b.state = 'Open' AND m.held = 1 GROUP BY m.sequence HAVING COUNT(*) > 1"
        )
        return [SequenceId(uuid.UUID(str(row[0]))) for row in rows]

    def open_batches(self) -> list[tuple[str, str]]:
        """Read the identifier and the code of every open batch, by code.

        Returns:
            The pairs.
        """
        rows = self.world.rows("SELECT id, code FROM batch WHERE state = 'Open' ORDER BY code")
        return [(str(row[0]), str(row[1])) for row in rows]

    def cuts_again(
        self, sequences: set[SequenceId], fields: tuple[ObservationFieldId, ...]
    ) -> None:
        """Let another coordinator cut a new batch of the sequences, which works if they are free.

        Args:
            sequences: The sequences that the coordinator cuts.
            fields: The fields the new batch asks.

        Raises:
            ValueError: An open batch still holds one of the sequences.
        """
        ordered = tuple(sorted(sequences, key=str))
        scope = station_scope(StationId(uuid.uuid4()))
        self.world.cover(scope, *ordered)
        other = PersonId(uuid.uuid4())
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.service.lock_partition(other, lock, scope)
        proposal = proposed_annotation(ordered, frozenset(fields), key="again")
        self.world.service.accept_partition(other, lock, [proposal], REQUEST_SIZE)

    def records_of(self, record_type: str) -> list[Record]:
        """List the records of one type that the module wrote, in order.

        Args:
            record_type: The record's type.

        Returns:
            The records.
        """
        return [r for act in self.world.outbox.appended for r in act if r.type == record_type]
