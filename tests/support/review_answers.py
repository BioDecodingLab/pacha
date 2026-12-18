"""A review batch that an expert took, and the fields she answers, sets aside or escalates (UC-16).

The scene cuts a review batch of doubtful fields, one in each sequence, and lets an expert take
it. It seeds what no record gives yet: the track of the first doubtful field, its boxes' media,
and the values of the list field, among them a value whose Camtrap DP term is a person
(tests/support/answers.py does the same for an annotator's batch).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Self

from pacha.annotation.domain import Escalation
from pacha.shared_kernel.dtos import Answer, BoxSummary, TrackEdit
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    BoxOrigin,
    FieldReaders,
    Role,
    TaxonRank,
    TrackKind,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import KEY, PartitionWorld, wording_of
from tests.support.answers import START, insert_row
from tests.support.take import Offer, Scene


@dataclass
class ReviewScene:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """The expert's review batch, taken, with what her answers name.

    Attributes:
        scene: The scene that cut the batch and made its people.
        world: The wired module.
        expert: The expert, who took the batch.
        offer: The review batch.
        assignment: Her assignment.
        fields: The rows of the doubtful fields, one in each sequence of the batch.
        observation_field: The observation field that the batch holds in each sequence.
        track: The track of the first doubtful field, whose row it labels.
        values: Two plain values of the list field.
        person: A value of the list field that shows a person.
        media: The two media of the first sequence.
    """

    scene: Scene
    world: PartitionWorld
    expert: PersonId
    offer: Offer
    assignment: AssignmentId
    fields: tuple[FieldOfASequenceId, ...]
    observation_field: ObservationFieldId
    track: TrackId
    values: tuple[FieldValueId, FieldValueId]
    person: FieldValueId
    media: tuple[MediaId, MediaId]

    @classmethod
    def take(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A review batch has these parts.
        cls,
        world: PartitionWorld,
        *,
        doubts: int = 2,
        readers: FieldReaders = FieldReaders.EVERY_MEMBER,
        held: tuple[SequenceId, ...] = (),
        media: tuple[MediaId, MediaId] | None = None,
        holder: PersonId | None = None,
    ) -> Self:
        """Cut the review batch, let the expert take it and seed the rows her answers name.

        Args:
            world: A fresh world.
            doubts: How many doubtful fields the batch holds, one in each sequence.
            readers: Who may answer the batch's field. A field kept to coordinators makes the
                expert a coordinator too, since only a coordinator takes such a batch.
            held: The first sequences of the batch, when Media's real world made them.
            media: The two media of the first sequence, when Media's real world made them.
            holder: An expert who already exists in the world and takes the batch; a new expert
                takes it when None.

        Returns:
            The scene.
        """
        scene = Scene(world)
        kept = readers is FieldReaders.COORDINATORS_ONLY
        expert = holder or scene.person(
            "expert", Role.EXPERT, *((Role.COORDINATOR,) if kept else ())
        )
        offer = scene.review_batch(doubts=doubts, readers=readers, held=held)
        world.media.sizes[offer.batch] = 1_000
        world.service.take_batch(expert, offer.batch)
        rows = tuple(
            FieldOfASequenceId(
                uuid.UUID(str(world.rows(_ROW_OF, str(each), str(offer.fields[0]))[0][0]))
            )
            for each in offer.sequences
        )
        made = cls(
            scene=scene,
            world=world,
            expert=expert,
            offer=offer,
            assignment=AssignmentId(scene.written()[-1].identifier),
            fields=rows,
            observation_field=offer.fields[0],
            track=TrackId(uuid.uuid4()),
            values=_two_new_values(),
            person=FieldValueId(uuid.uuid4()),
            media=media or _two_new_media(),
        )
        made.seed()
        return made

    @property
    def field(self) -> FieldOfASequenceId:
        """The row of the first doubtful field, which carries the track."""
        return self.fields[0]

    @property
    def sequence(self) -> SequenceId:
        """The sequence of the first doubtful field."""
        return self.offer.sequences[0]

    def seed(self) -> None:
        """Seed the track of the first field, the values of the list and the media order."""
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'animal', 'drawn', ?, NULL)",
                (str(self.track), str(self.sequence)),
            )
            connection.execute(
                "UPDATE field_of_a_sequence SET track = ? WHERE id = ?",
                (str(self.track), str(self.field)),
            )
            connection.executemany(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position)"
                " VALUES (?, ?, NULL, 0, ?, ?, 0, ?, ?)",
                [
                    (
                        str(value),
                        to_column(wording_of("an invented value")),
                        term,
                        START.isoformat(),
                        str(self.observation_field),
                        position,
                    )
                    for position, (value, term) in enumerate(
                        ((self.values[0], None), (self.values[1], None), (self.person, "human"))
                    )
                ],
            )
            for medium in self.media:
                connection.execute(
                    "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                    " track) VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', 0.9, NULL, ?, ?, ?)",
                    (str(uuid.uuid4()), str(medium), str(uuid.uuid4()), str(self.track)),
                )
        self.world.media.orders[self.sequence] = self.media

    def add_animal(self) -> FieldOfASequenceId:
        """Add the row of the first doubtful field for a second animal of the same sequence.

        The review batch holds one row of the field, as the holding of a doubt names a sequence
        and a field only.

        Returns:
            The new row.
        """
        track = TrackId(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 2, 'animal', 'drawn', ?, NULL)",
                (str(track), str(self.sequence)),
            )
        return self.add_row(self.observation_field, track)

    def add_row(
        self, observation_field: ObservationFieldId, track: TrackId | None
    ) -> FieldOfASequenceId:
        """Add the row of a field of the first sequence, Open and waiting for one answer.

        Args:
            observation_field: The observation field.
            track: The track that the row labels, or None for a field asked once per sequence.

        Returns:
            The new row.
        """
        return insert_row(self.world, self.sequence, observation_field, track)

    def another_expert(self, *roles: Role) -> PersonId:
        """Make another active person who holds these roles, an expert when none is given.

        Args:
            *roles: Her roles in force.

        Returns:
            Her identifier.
        """
        return self.scene.person(str(uuid.uuid4()), *(roles or (Role.EXPERT,)))

    def escalation_record(
        self,
        holder: PersonId,
        *fields: FieldOfASequenceId,
        time_limit: dt.timedelta | None = None,
        sender: PersonId | None = None,
        identifier: uuid.UUID | None = None,
    ) -> Record:
        """Write the record of an escalation that an expert issues, without landing it.

        Args:
            holder: The person who receives the fields.
            *fields: The fields she receives, the first doubtful field when none is given.
            time_limit: A specialist's time limit, or None.
            sender: The expert who issues it, a new one when None.
            identifier: The escalation's identifier, when a test needs its place in an ordering;
                a new one when None.

        Returns:
            The escalation's record, issued at the fake clock's time.
        """
        now = self.world.clock.now()
        sender = sender or self.another_expert()
        escalation = Escalation(
            AssignmentId(new_record_id(now) if identifier is None else identifier),
            holder,
            sender,
            now,
            escalated_fields=frozenset(fields or (self.field,)),
            time_limit=time_limit,
        )
        return Record(
            identifier=RecordId(escalation.id),
            type=Escalation.record_type,
            version=1,
            author=sender,
            key=KEY,
            time=now,
            superseded_record=None,
            body=escalation.body(),
        )

    def escalate_to(
        self,
        holder: PersonId,
        *fields: FieldOfASequenceId,
        time_limit: dt.timedelta | None = None,
    ) -> AssignmentId:
        """Land the escalation that another expert wrote, as another computer sends it.

        Args:
            holder: The person who receives the fields.
            *fields: The fields she receives, the first doubtful field when none is given.
            time_limit: A specialist's time limit, or None.

        Returns:
            The escalation's identifier.
        """
        record = self.escalation_record(holder, *fields, time_limit=time_limit)
        self.world.arrive(record)
        return AssignmentId(record.identifier)

    def close(self, assignment: AssignmentId, state: str) -> None:
        """Close an assignment as a hand-back, a reassignment or a cancellation would.

        Args:
            assignment: The assignment.
            state: The state that the closing gives it, such as Cancelled.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = ? WHERE id = ?", (state, str(assignment))
            )

    def value_answer(
        self,
        *,
        value: FieldValueId | None = None,
        rank: TaxonRank | None = None,
        comment: str | None = None,
        tracks: tuple[TrackEdit, ...] = (),
    ) -> Answer:
        """Give her answer that chooses a value of the list field.

        Args:
            value: The value she chooses; the first plain value when None.
            rank: The rank at which she names it, or None.
            comment: Her comment, or None.
            tracks: The boxes she fixed or drew.

        Returns:
            The answer.
        """
        return Answer(
            kind=AnswerKind.VALUE,
            value=str(value or self.values[0]),
            rank=rank,
            count=None,
            comment=comment,
            tracks=tracks,
        )

    def kind_answer(self, kind: AnswerKind, *, comment: str | None = None) -> Answer:
        """Give her answer that is not visible or unknown.

        Args:
            kind: Not visible or unknown.
            comment: Her comment, or None.

        Returns:
            The answer.
        """
        return Answer(kind=kind, value=None, rank=None, count=None, comment=comment, tracks=())

    def drawn(
        self,
        kind: TrackKind = TrackKind.ANIMAL,
        *,
        track: TrackId | None = None,
        media: tuple[MediaId, ...] | None = None,
    ) -> TrackEdit:
        """Give the edit of a track on which she placed one box on each medium.

        Args:
            kind: What the track shows.
            track: The track; the scene's own when None.
            media: The media that take a box; the two media of the scene when None.

        Returns:
            The edit.
        """
        return TrackEdit(
            track=track or self.track,
            kind=kind,
            boxes=tuple(
                BoxSummary(
                    media=medium,
                    bbox_x=0.2,
                    bbox_y=0.3,
                    bbox_width=0.4,
                    bbox_height=0.5,
                    origin=BoxOrigin.PLACED_BY_PERSON,
                )
                for medium in media or self.media
            ),
        )

    def rows_of_answers(self) -> list[tuple[object, ...]]:
        """Read the answers that this file derived, with the columns the tests compare."""
        return self.world.rows(
            "SELECT a.id, a.classified_by, o.field_of_a_sequence, a.assignment,"
            " o.classification_timestamp, a.answer_kind, o.number_value, a.comment, a.time_taken"
            " FROM answer a JOIN observation o ON o.id = a.id ORDER BY a.id"
        )

    def now(self) -> str:
        """Give the trusted time of the fake clock in the form that the file keeps."""
        return str(to_column(self.world.clock.now()))


_ROW_OF = "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?"


def _two_new_values() -> tuple[FieldValueId, FieldValueId]:
    return (FieldValueId(uuid.uuid4()), FieldValueId(uuid.uuid4()))


def _two_new_media() -> tuple[MediaId, MediaId]:
    return (MediaId(uuid.uuid4()), MediaId(uuid.uuid4()))
