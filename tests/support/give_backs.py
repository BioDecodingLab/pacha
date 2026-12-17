"""A specialist who holds fields that an expert escalated to her, and who gives some of them back.

The scene takes a review batch of two doubtful fields (tests/support/review_answers.py), makes a
specialist, and lands the escalation that another expert writes (UC-19 main.1, E8).
"""

import datetime as dt
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import AssignmentId, FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.review_answers import ReviewScene

REASON = "nada que distinga a las dos pavas es visible"
LIMIT = dt.timedelta(days=7)


@dataclass
class GiveBackScene:
    """An escalation of every doubtful field of a review batch to one specialist.

    Attributes:
        scene: The review batch, which its expert took.
        specialist: The person who holds the escalation.
        escalation: The escalation's identifier.
        fields: The fields that the escalation holds, in the batch's order.
    """

    scene: ReviewScene
    specialist: PersonId
    escalation: AssignmentId
    fields: tuple[FieldOfASequenceId, ...]

    @classmethod
    def issued(cls, world: PartitionWorld, *, fields: int = 2, doubts: int = 2) -> Self:
        """Take the review batch and land the escalation of its first fields to a specialist.

        Args:
            world: A fresh world.
            fields: How many of the batch's doubtful fields the escalation holds.
            doubts: How many doubtful fields the batch holds, one in each sequence.

        Returns:
            The scene, with the escalation Issued.
        """
        scene = ReviewScene.take(world, doubts=doubts)
        specialist = scene.another_expert(Role.SPECIALIST)
        held = scene.fields[:fields]
        escalation = scene.escalate_to(specialist, *held, time_limit=LIMIT)
        return cls(scene, specialist, escalation, held)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def give_back(
        self, field: FieldOfASequenceId | None = None, reason: str = REASON, *, land: bool = True
    ) -> list[Record]:
        """Give a field back as the specialist, one minute after the last act.

        Args:
            field: The field, the first one of the escalation when None.
            reason: Her reason.
            land: Whether the records arrive at once, as the cloud store hands them back.

        Returns:
            The records that the act wrote.
        """
        self.world.clock.advance(dt.timedelta(minutes=1))
        self.world.service.give_back_field(self.specialist, field or self.fields[0], reason)
        written = list(self.world.outbox.appended[-1])
        if land:
            self.world.arrive(*written)
        return written

    def row(self) -> tuple[object, ...]:
        """Read the escalation's state and the moment it completed."""
        return self.world.rows(
            "SELECT state, completed_at FROM assignment WHERE id = ?", str(self.escalation)
        )[0]

    def given_back(self) -> list[tuple[object, ...]]:
        """Read the give-backs: the field and the reason of each, in the order of the fields."""
        return self.world.rows("SELECT field, reason FROM give_back ORDER BY field")
