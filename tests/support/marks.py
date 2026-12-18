"""Two media of one sequence that a program's proposal marked not public, and a coordinator.

The scene takes a review batch (tests/support/review_answers.py), lands a mark on each of the
sequence's two media as the detector's check of a photo writes it, and gives the world a reader
of coordinators (UC-11 V5, D-966). A proposal sets these marks, so a lift may override them: a
mark that a current answer set stays until that answer changes (UC-11 V5.2).
"""

import uuid
from dataclasses import dataclass
from typing import Self

from pacha.annotation.domain import NotPublicMark, NotPublicMarkId
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import MediaId, ObservationId, PersonId, RecordId
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import KEY, PartitionWorld
from tests.support.coordinators import FakeCoordinators
from tests.support.review_answers import ReviewScene


def proposal_mark(world: PartitionWorld, medium: MediaId, author: PersonId) -> Record:
    """Write the record of a mark that a program's proposal sets, without landing it.

    Args:
        world: The wired module, whose clock dates the record.
        medium: The medium that the proposal shows a person on.
        author: The person whose computer ran the model.

    Returns:
        The mark's record. It names a proposal, which no row of an answer holds, as its setter.
    """
    return _mark_record(world, medium, author, ObservationId(uuid.uuid4()))


def brought_photo_mark(world: PartitionWorld, medium: MediaId, author: PersonId) -> Record:
    """Write the record of a mark that the detector's check of a brought photo sets (UC-49).

    Args:
        world: The wired module, whose clock dates the record.
        medium: The brought photo.
        author: The expert who gave the photo.

    Returns:
        The mark's record, which names no answer as its setter (A61).
    """
    return _mark_record(world, medium, author, None)


def _mark_record(
    world: PartitionWorld, medium: MediaId, author: PersonId, set_by: ObservationId | None
) -> Record:
    now = world.clock.now()
    mark = NotPublicMark(
        id=NotPublicMarkId(new_record_id(now)),
        lifted=False,
        medium=medium,
        lifted_by=None,
        set_by=set_by,
    )
    return Record(
        identifier=RecordId(mark.id),
        type=NotPublicMark.record_type,
        version=1,
        author=author,
        key=KEY,
        time=now,
        superseded_record=None,
        body=mark.body(),
    )


@dataclass
class MarkScene:
    """A world whose first sequence holds two marks, one for each of its media.

    Attributes:
        scene: The review batch, whose expert has not answered yet.
        coordinator: A coordinator, whom the world's reader of coordinators names.
        coordinators: The reader of coordinators, which tests change.
        marks: The records that a proposal wrote to set the two marks, one for each medium.
    """

    scene: ReviewScene
    coordinator: PersonId
    coordinators: FakeCoordinators
    marks: tuple[Record, Record]

    @classmethod
    def marked(cls, world: PartitionWorld) -> Self:
        """Land a mark on each medium of the first sequence, as a program's proposal sets them.

        Args:
            world: A world opened with the same ``coordinators`` reader that is passed here.

        Returns:
            The scene.
        """
        assert isinstance(world.coordinators, FakeCoordinators)
        scene = ReviewScene.take(world)
        coordinator = scene.another_expert(Role.COORDINATOR)
        world.coordinators.coordinators.add(coordinator)
        marks = tuple(proposal_mark(world, medium, scene.expert) for medium in scene.media)
        world.arrive(*marks)
        return cls(scene, coordinator, world.coordinators, (marks[0], marks[1]))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def medium_of(self, mark: Record) -> MediaId:
        """Give the medium that a mark record names."""
        return MediaId(uuid.UUID(str(mark.body["medium"])))

    def lift(self, medium: MediaId | None = None, *, land: bool = True) -> list[Record]:
        """Lift the marks of a medium as the coordinator, and land the records of the lift.

        Args:
            medium: The medium; the first mark's when None.
            land: Whether the records arrive at once.

        Returns:
            The records that the act wrote.
        """
        self.world.service.lift_not_public_mark(
            self.coordinator, medium or self.medium_of(self.marks[0])
        )
        written = list(self.world.outbox.appended[-1])
        if land:
            self.world.arrive(*written)
        return written

    def mark_rows(self) -> dict[str, tuple[int, str | None]]:
        """Read each mark: whether it is lifted and by whom, keyed by its identifier."""
        return {
            str(row[0]): (int(str(row[1])), None if row[2] is None else str(row[2]))
            for row in self.world.rows("SELECT id, lifted, lifted_by FROM not_public_mark")
        }
