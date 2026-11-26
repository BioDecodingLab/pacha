"""A taken batch whose sequence holds an animal that the annotator boxed on three photos (UC-02).

The scene starts from the batch of tests/support/answers.py, gives the organisation its default
fields through its founding record, among them «Tipo de observación», and gives the scene's
track that field. The annotator then places her three boxes through place_box, so every later
command changes boxes that a real act made.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Final, Self

from pacha.annotation.domain import BoundingBox
from pacha.annotation.service import TYPE_FIELD_NAME
from pacha.shared_kernel.dtos import Box, BoxPlacement, FrameRef, TrackStretch
from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.identifiers import (
    BoundingBoxId,
    MediaId,
    ObservationFieldId,
    ObservationId,
    RecordId,
    TrackId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import AnswerScene

BOX: Final = Box(bbox_x=0.2, bbox_y=0.3, bbox_width=0.25, bbox_height=0.2)
"""The rectangle of every box the scene draws."""


@dataclass
class BoxScene:
    """The taken batch, the animal she boxed on three photos and the type field.

    Attributes:
        answers: The batch of the answers' scene, with its track.
        media: The sequence's three photos in the camera's order.
        type_field: The fixed field «Tipo de observación».
    """

    answers: AnswerScene
    media: tuple[MediaId, MediaId, MediaId]
    type_field: ObservationFieldId

    @classmethod
    def boxed(cls, world: PartitionWorld) -> Self:
        """Take the batch, give the type field, and box the animal on each photo.

        Args:
            world: A fresh world.

        Returns:
            The scene.
        """
        answers = AnswerScene.take(world)
        world.arrive(founding_record(world.clock))
        found = world.rows(
            "SELECT id FROM observation_field"
            " WHERE fixed = 1 AND json_extract(name, '$.original') = ?",
            TYPE_FIELD_NAME,
        )
        type_field = ObservationFieldId(uuid.UUID(str(found[0][0])))
        media = (*answers.media, MediaId(uuid.uuid4()))
        world.media.orders[answers.sequence] = media
        made = cls(answers, media, type_field)
        made.give_type_field(answers.track)
        for medium in media:
            made.place(answers.track, medium)
        return made

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.answers.world

    def give_type_field(self, track: TrackId) -> None:
        """Seed the type field of a track that the detector found, which no record gives yet.

        Args:
            track: The track.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
                " needs_another_expert, final_under_waiver, names_sensitive_species,"
                " disputed_blank, sequence, shown_by, field, track)"
                " VALUES (?, 'Unannotated', 0.0, 0, 0, 0, 0, 0, ?, '[]', ?, ?)",
                (
                    str(uuid.uuid4()),
                    str(self.answers.sequence),
                    str(self.type_field),
                    str(track),
                ),
            )

    def detected_track(self) -> TrackId:
        """Seed a second track that the detector found, with its type field and no answer.

        Returns:
            The track.
        """
        track = TrackId(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 2, 'animal', 'detected', ?, NULL)",
                (str(track), str(self.answers.sequence)),
            )
        self.give_type_field(track)
        return track

    def place(
        self, track: TrackId | None, medium: MediaId, instant: dt.timedelta | None = None
    ) -> None:
        """Place her box on one frame through the service.

        Args:
            track: The track, or None to start a new animal.
            medium: The frame's medium.
            instant: How far into a clip the frame lies, or None for a photo.
        """
        self.world.service.place_box(
            self.answers.holder,
            self.answers.sequence,
            BoxPlacement(track=track, frame=FrameRef(medium=medium, instant=instant), box=BOX),
        )

    def stretch(self, first: int, last: int, track: TrackId | None = None) -> TrackStretch:
        """Give a stretch of a track between two of the three photos.

        Args:
            first: The position of the first photo, from 0.
            last: The position of the last photo, from 0.
            track: The track; None gives the scene's track.

        Returns:
            The stretch.
        """
        return TrackStretch(
            track=self.answers.track if track is None else track,
            first=FrameRef(medium=self.media[first], instant=None),
            last=FrameRef(medium=self.media[last], instant=None),
        )

    def boxes_of(self, track: TrackId) -> list[tuple[str, str]]:
        """Read the medium and the answer of each of her boxes on a track that she still sees.

        A removal that waits hides its box from her through its removal_record row, and the
        boxes that the answers' scene seeds belong to no answer, so they stay out.

        Args:
            track: The track.

        Returns:
            One pair per box, by medium.
        """
        rows = self.world.rows(
            "SELECT b.medium, b.observation FROM bounding_box b"
            " JOIN answer a ON a.id = b.observation WHERE b.track = ? AND a.classified_by = ?"
            " AND b.id NOT IN (SELECT removed FROM removal_record) ORDER BY b.medium",
            str(track),
            str(self.answers.holder),
        )
        return [(str(medium), str(answer)) for medium, answer in rows]

    def type_answers_on(self, track: TrackId) -> list[str]:
        """Read her current answers on the type field of a track.

        Args:
            track: The track.

        Returns:
            The answers' identifiers.
        """
        rows = self.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE f.track = ? AND f.field = ? AND a.classified_by = ?"
            " AND a.id NOT IN (SELECT removed FROM removal_record)",
            str(track),
            str(self.type_field),
            str(self.answers.holder),
        )
        return [str(row[0]) for row in rows]

    def give_span(self, track: TrackId) -> str:
        """Seed a behaviour span on her type answer of a track, as record_sequence_answers keeps it.

        Args:
            track: The track, which holds her answer.

        Returns:
            The span's identifier.
        """
        span = str(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO behaviour_span (id, span, observation, value) VALUES (?, ?, ?, ?)",
                (span, "{}", self.type_answers_on(track)[0], str(uuid.uuid4())),
            )
        return span

    def filled_box(self, track: TrackId, frame: FrameRef, score: float) -> Record:
        """Make the record of a box that the filling model adds to her answer on a track.

        The reaction of Models and datasets writes this record once the worker returns the
        stretch's boxes (D-469, D-1058); the test lands it as that reaction will.

        Args:
            track: The track, which holds her answer.
            frame: The frame between the stretch's two ends.
            score: The filling model's score.

        Returns:
            The record, without a verdict.
        """
        made_at = self.world.clock.now()
        answers = self.answers
        box = BoundingBox(
            id=BoundingBoxId(new_record_id(made_at)),
            box=BOX,
            kind=BoxKind.FILLED,
            score=score,
            instant=frame.instant,
            medium=frame.medium,
            observation=ObservationId(uuid.UUID(self.type_answers_on(track)[0])),
            track=track,
            sequence=answers.sequence,
            author=answers.holder,
            assignment=answers.assignment,
        )
        return Record(
            identifier=RecordId(box.id),
            type=box.record_type,
            version=1,
            author=answers.holder,
            key=self.world.key,
            time=made_at,
            superseded_record=None,
            body=box.body(),
        )
