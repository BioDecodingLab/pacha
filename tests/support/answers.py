"""A batch that an annotator took, with one track and the fields she answers (UC-02).

The scene cuts a batch of one sequence that asks a list field, which takes several values, and a
number field. The annotator takes it, and the scene seeds what no record gives yet: the track,
its two boxes, its fields of the sequence and the values of the list field, among them a value
whose Camtrap DP term is a person.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Final, Self

from pacha.annotation.domain import SequenceFacts
from pacha.shared_kernel.dtos import BehaviourSpanView, FieldAnswer, SequenceAnswer, TrackAnswer
from pacha.shared_kernel.enumerations import AnswerKind, AnswerOrigin, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    CameraId,
    CardId,
    DeploymentId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
    TrackId,
)
from tests.support.annotation import PartitionWorld
from tests.support.take import Offer, Scene

START: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
"""When the camera fired the sequence's first photo."""


@dataclass
class AnswerScene:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """The annotator's batch, taken, with what her answers name.

    Attributes:
        world: The wired module.
        holder: The annotator, who took the batch.
        offer: The batch.
        assignment: Her assignment.
        sequence: The batch's one sequence.
        track: The sequence's one track.
        listed: The list field, which takes several values.
        number: The number field.
        values: Two plain values of the list field.
        person: A value of the list field that shows a person.
        media: The two media on which the track has a box.
    """

    world: PartitionWorld
    holder: PersonId
    offer: Offer
    assignment: AssignmentId
    sequence: SequenceId
    track: TrackId
    listed: ObservationFieldId
    number: ObservationFieldId
    values: tuple[FieldValueId, FieldValueId]
    person: FieldValueId
    media: tuple[MediaId, MediaId]

    @classmethod
    def take(cls, world: PartitionWorld) -> Self:
        """Cut the batch, let the annotator take it and seed the rows her answers name.

        Args:
            world: A fresh world.

        Returns:
            The scene.
        """
        scene = Scene(world)
        holder = scene.person("annotator", Role.ANNOTATOR)
        offer = scene.annotation_batch(sequences=1, fields=2)
        world.media.sizes[offer.batch] = 1_000
        world.service.take_batch(holder, offer.batch)
        made = cls(
            world,
            holder,
            offer,
            AssignmentId(scene.written()[-1].identifier),
            offer.sequences[0],
            TrackId(uuid.uuid4()),
            offer.fields[0],
            offer.fields[1],
            (FieldValueId(uuid.uuid4()), FieldValueId(uuid.uuid4())),
            FieldValueId(uuid.uuid4()),
            (MediaId(uuid.uuid4()), MediaId(uuid.uuid4())),
        )
        made.seed()
        return made

    def seed(self) -> None:
        """Seed the track, its boxes, its fields of the sequence, the values and the facts."""
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET several_values = 1 WHERE id = ?", (str(self.listed),)
            )
            connection.execute(
                "UPDATE observation_field SET kind = 'number' WHERE id = ?", (str(self.number),)
            )
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'person', 'drawn', ?, NULL)",
                (str(self.track), str(self.sequence)),
            )
            for asked in (self.listed, self.number):
                connection.execute(
                    "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
                    " needs_another_expert, final_under_waiver, names_sensitive_species,"
                    " disputed_blank, sequence, shown_by, field, track)"
                    " VALUES (?, 'Open', 0.0, 1, 0, 0, 0, 0, ?, '[]', ?, ?)",
                    (str(uuid.uuid4()), str(self.sequence), str(asked), str(self.track)),
                )
            for position, (value, term) in enumerate(
                ((self.values[0], None), (self.values[1], None), (self.person, "human"))
            ):
                connection.execute(
                    "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                    " added_at, retired, field, position)"
                    " VALUES (?, 'an invented value', NULL, 0, ?, ?, 0, ?, ?)",
                    (str(value), term, START.isoformat(), str(self.listed), position),
                )
            for medium in self.media:
                connection.execute(
                    "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                    " track) VALUES (?, '[0.1,0.1,0.2,0.2]', 'drawn', NULL, NULL, ?, ?, ?)",
                    (str(uuid.uuid4()), str(medium), str(uuid.uuid4()), str(self.track)),
                )
        self.world.reads.facts[self.sequence] = SequenceFacts(
            sequence=self.sequence,
            survey=SurveyId(uuid.uuid4()),
            station=StationId(uuid.uuid4()),
            station_code="INV01",
            deployment=DeploymentId(uuid.uuid4()),
            camera=CameraId(uuid.uuid4()),
            card="INV01_R1",
            card_id=CardId(uuid.uuid4()),
            captured_at=START,
            media=(),
            withdrawn=False,
            confidence=None,
        )

    def row_of(self, observation_field: ObservationFieldId) -> str:
        """Give the identifier of the field of the sequence for the track.

        Args:
            observation_field: The observation field.

        Returns:
            The row's identifier.
        """
        found = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND track = ?",
            str(observation_field),
            str(self.track),
        )
        return str(found[0][0])

    def answer(
        self,
        *listed: FieldAnswer,
        number: str | None = "2",
        spans: tuple[BehaviourSpanView, ...] = (),
        comment: str | None = None,
    ) -> SequenceAnswer:
        """Write her answer to the sequence: the list field's answers and the number.

        Args:
            *listed: Her answers to the list field; none gives the first plain value.
            number: The count she gives, or None to leave the number field unanswered.
            spans: The behaviour spans she marks along the track.
            comment: Her comment, or None.

        Returns:
            The answer.
        """
        given = listed or (self.chose(self.values[0]),)
        if number is not None:
            given = (*given, given_value(self.number, number))
        return SequenceAnswer(
            sequence=self.sequence,
            track_answers=(
                TrackAnswer(track=self.track, field_answers=given, behaviour_spans=spans),
            ),
            blank=False,
            marked_camera_setup=False,
            raised_counts=(),
            comment=comment,
            time_on_screen=dt.timedelta(seconds=7),
            second_look_confirmed=False,
        )

    def chose(self, value: FieldValueId) -> FieldAnswer:
        """Give her choice of one value of the list field.

        Args:
            value: The value.

        Returns:
            The field answer.
        """
        return given_value(self.listed, str(value))

    def flag(self, doubt: str | None) -> FieldAnswer:
        """Give her flag on the list field, with her doubt.

        Args:
            doubt: Her words, or None for the ready text.

        Returns:
            The field answer.
        """
        return FieldAnswer(
            field=self.listed,
            kind=AnswerKind.UNKNOWN,
            value=None,
            doubt=doubt,
            origin=AnswerOrigin.CHOSEN_BY_ANNOTATOR,
            model=None,
        )

    def record(self, answer: SequenceAnswer | None = None) -> None:
        """Record her answer through the service.

        Args:
            answer: The answer; None records the plain one.
        """
        self.world.service.record_sequence_answers(
            self.holder, self.assignment, self.sequence, answer or self.answer()
        )


def unseen(observation_field: ObservationFieldId) -> FieldAnswer:
    """Give her answer «not visible» to a field, which counts as an answer (UC-02 main.3).

    Args:
        observation_field: The field.

    Returns:
        The field answer.
    """
    return FieldAnswer(
        field=observation_field,
        kind=AnswerKind.NOT_VISIBLE,
        value=None,
        doubt=None,
        origin=AnswerOrigin.CHOSEN_BY_ANNOTATOR,
        model=None,
    )


def given_value(observation_field: ObservationFieldId, value: str) -> FieldAnswer:
    """Give a value that the annotator chose herself.

    Args:
        observation_field: The field.
        value: The value's text: an identifier, or a number.

    Returns:
        The field answer.
    """
    return FieldAnswer(
        field=observation_field,
        kind=AnswerKind.VALUE,
        value=value,
        doubt=None,
        origin=AnswerOrigin.CHOSEN_BY_ANNOTATOR,
        model=None,
    )
