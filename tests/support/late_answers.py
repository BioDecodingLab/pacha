"""An answer that arrives after its author handed her batch back (CE-7).

Two annotators agreed on the count of a sequence, one person short of the default rule. The late
answer agrees with them, so the count becomes Final once a coordinator counts it.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.annotation.ports import ExchangesOfRecords
from pacha.shared_kernel.enumerations import FieldState, HandBackReason, Role
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, RecordId, SequenceId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.consensus import Voter, VoteScene


@dataclass
class LateAnswerScene:
    """The founded sequence, and the late answer to its count.

    Attributes:
        votes: The organisation, the batch and the annotators' answers.
        coordinator: The coordinator who decides on the late answer.
        author: The third annotator and her assignment, which closed before her answer arrived.
        answer: The record of her answer to the count.
    """

    votes: VoteScene
    coordinator: PersonId
    author: Voter
    answer: Record

    @classmethod
    @contextmanager
    def open(
        cls, folder: Path, *, landed: bool = True, exchanges: ExchangesOfRecords | None = None
    ) -> Iterator[Self]:
        """Open the scene in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the test's own.
            landed: Whether the late answer has arrived; False leaves its landing to the test.
            exchanges: Tells which exchange brought a record, or None to note no changed field.

        Yields:
            The scene.
        """
        with PartitionWorld.open(folder, exchanges=exchanges) as world:
            votes = VoteScene.found(world)
            for voter in (votes.first, votes.annotator()):
                votes.answer(voter)
                votes.arrive_written()
            late = votes.annotator()
            with world.outbox.held() as held:
                votes.answer(late)
            world.service.hand_back_assignment(
                late.person, late.assignment, HandBackReason.NO_TIME, None
            )
            votes.arrive_written()
            (answer,) = [each for each in list(held) if each.body.get("number_value") is not None]
            coordinator = PersonId(uuid.uuid4())
            world.people.give(coordinator, Role.COORDINATOR)
            if landed:
                votes.arrive([answer])
            yield cls(votes, coordinator, late, answer)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.votes.world

    @property
    def late(self) -> RecordId:
        """The late answer."""
        return self.answer.identifier

    @property
    def sequence(self) -> SequenceId:
        """The sequence that she answered."""
        return self.votes.answers.sequence

    @property
    def field(self) -> ObservationFieldId:
        """The observation field of the count."""
        return self.votes.answers.number

    def state(self) -> FieldState:
        """Read the state of the count, as the file holds it."""
        return FieldState(str(self.votes.state(count=True)[0]))

    def verdict(self) -> tuple[object, ...]:
        """Read whether the late answer counts, and why it does not."""
        ((counted, reason),) = self.world.rows(
            "SELECT counted, not_counted_reason FROM answer WHERE id = ?", str(self.late)
        )
        return counted, reason
