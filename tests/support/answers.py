"""A batch that an annotator took, with one track and the fields she answers (UC-02).

The scene cuts a batch of one sequence that asks a list field, which takes several values, and a
number field. The annotator takes it, and the scene seeds the track, its two boxes, its fields of
the sequence and the values of the list field, among them a value whose Camtrap DP term is a
person. In PACHA her first answer to a field creates that field of the sequence, which
tests/unit/annotation/test_first_answers.py covers; a seeded row spares the other tests that act.
"""

import datetime as dt
import json
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Self

from pacha.annotation.domain import Answer, SequenceFacts
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.dtos import BehaviourSpanView, FieldAnswer, SequenceAnswer, TrackAnswer
from pacha.shared_kernel.enumerations import AnswerKind, AnswerOrigin, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    CameraId,
    CardId,
    DeploymentId,
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
    TrackId,
)
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld, wording_of
from tests.support.by_hand import RowsByHand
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
    def take(
        cls,
        world: PartitionWorld,
        *,
        sequences: int = 1,
        held: tuple[SequenceId, ...] = (),
        media: tuple[MediaId, MediaId] | None = None,
    ) -> Self:
        """Cut the batch, let the annotator take it and seed the rows her answers name.

        Args:
            world: A fresh world.
            sequences: How many sequences the batch holds; the first one carries the track.
            held: The first sequences of the batch, when Media's real world made them.
            media: The two media of the first sequence, when Media's real world made them.

        Returns:
            The scene.
        """
        scene = Scene(world)
        holder = scene.person("annotator", Role.ANNOTATOR)
        offer = scene.annotation_batch(sequences=sequences, fields=2, held=held)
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
            media or (MediaId(uuid.uuid4()), MediaId(uuid.uuid4())),
        )
        made.seed()
        return made

    def seed(self) -> None:
        """Seed the track, its boxes, its fields of the sequence, the values and the facts."""
        with self.world.by_hand() as rows:
            rows.execute(
                "UPDATE observation_field SET several_values = 1 WHERE id = ?", (str(self.listed),)
            )
            rows.execute(
                "UPDATE observation_field SET kind = 'number' WHERE id = ?", (str(self.number),)
            )
            rows.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'person', 'drawn', ?, NULL)",
                (str(self.track), str(self.sequence)),
            )
            write_value_list(rows, self.listed, self.values, self.person)
            for medium in self.media:
                rows.execute(
                    "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                    " track) VALUES (?, '[0.1,0.1,0.2,0.2]', 'drawn', NULL, NULL, ?, ?, ?)",
                    (str(uuid.uuid4()), str(medium), str(uuid.uuid4()), str(self.track)),
                )
        for asked in (self.listed, self.number):
            self.give_row(asked, self.track, self.sequence)
        give_facts(self.world, self.offer.sequences)

    def add_track(
        self,
        sequence: SequenceId | None = None,
        *,
        kind: str = "animal",
        fields: tuple[ObservationFieldId, ...] = (),
    ) -> TrackId:
        """Seed one more track on a sequence, with a row for each field the batch asks.

        Args:
            sequence: The sequence; None gives the scene's own.
            kind: The track's observation type.
            fields: The fields that the track's rows cover beside the list and number fields.

        Returns:
            The track.
        """
        on = sequence or self.sequence
        track = TrackId(uuid.uuid4())
        (count,) = self.world.rows("SELECT COUNT(*) FROM track WHERE sequence = ?", str(on))
        with self.world.by_hand() as rows:
            rows.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, ?, ?, 'drawn', ?, NULL)",
                (str(track), int(str(count[0])) + 1, kind, str(on)),
            )
        for asked in (self.listed, self.number, *fields):
            self.give_row(asked, track, on)
        return track

    def give_row(
        self,
        observation_field: ObservationFieldId,
        track: TrackId | None,
        sequence: SequenceId,
        *,
        state: str = "Open",
        needed: int = 1,
    ) -> None:
        """Seed the row of one field for one track, as an earlier answer to the field left it.

        Args:
            observation_field: The field.
            track: The track, or None for a field asked once per sequence (A83).
            sequence: The row's sequence.
            state: The row's state.
            needed: The answers that the row still needs.
        """
        insert_row(self.world, sequence, observation_field, track, state=state, needed=needed)

    def propose(
        self,
        value: FieldValueId,
        probability: float,
        model: ModelId,
        *,
        track: TrackId | None = None,
        on: ObservationFieldId | None = None,
    ) -> str:
        """Seed a model's proposal of a value of a field on a track (A80).

        Args:
            value: The value the model proposes.
            probability: How sure the model is, from 0 to 1.
            model: The model.
            track: The track the model proposes it for; None gives the scene's own.
            on: The observation field it proposes the value for; None gives the list field.

        Returns:
            The proposal's identifier.
        """
        return insert_proposal(
            self.world,
            self.sequence,
            self.row_of(on or self.listed, track=track),
            (value, probability, model),
        )

    def row_of(self, observation_field: ObservationFieldId, *, track: TrackId | None = None) -> str:
        """Give the identifier of the field of the sequence for a track.

        Args:
            observation_field: The observation field.
            track: The track; None gives the scene's own.

        Returns:
            The row's identifier.
        """
        found = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND track = ?",
            str(observation_field),
            str(track or self.track),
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

    def answer_tracks(
        self,
        given: Mapping[TrackId, tuple[FieldAnswer, ...]],
        *,
        sequence: SequenceId | None = None,
        comment: str | None = None,
        second_look_confirmed: bool = False,
    ) -> SequenceAnswer:
        """Write her answer to several tracks of a sequence.

        Args:
            given: Her field answers on each track.
            sequence: The sequence; None gives the scene's own.
            comment: Her comment, or None.
            second_look_confirmed: Whether she saves again after a warning (UC-02 E5.1).

        Returns:
            The answer.
        """
        return SequenceAnswer(
            sequence=sequence or self.sequence,
            track_answers=tuple(
                TrackAnswer(track=track, field_answers=answers, behaviour_spans=())
                for track, answers in given.items()
            ),
            blank=False,
            marked_camera_setup=False,
            raised_counts=(),
            comment=comment,
            time_on_screen=dt.timedelta(seconds=7),
            second_look_confirmed=second_look_confirmed,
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
        return flagged(self.listed, doubt)

    def record(
        self, answer: SequenceAnswer | None = None, *, sequence: SequenceId | None = None
    ) -> None:
        """Record her answer through the service.

        Args:
            answer: The answer; None records the plain one.
            sequence: The sequence that the call names; None gives the scene's own.
        """
        self.world.service.record_sequence_answers(
            self.holder, self.assignment, sequence or self.sequence, answer or self.answer()
        )


def write_value_list(
    rows: RowsByHand,
    field: ObservationFieldId,
    values: tuple[FieldValueId, FieldValueId],
    person: FieldValueId,
) -> None:
    """Write the values of a list field: two plain ones and one that shows a person.

    Args:
        rows: The rows of the scene, inside their transaction.
        field: The list field.
        values: The two plain values.
        person: The value that shows a person, which carries the export's term for people.
    """
    for position, (value, term) in enumerate(
        ((values[0], None), (values[1], None), (person, "human"))
    ):
        rows.execute(
            "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
            " added_at, retired, field, position)"
            " VALUES (?, ?, NULL, 0, ?, ?, 0, ?, ?)",
            (
                str(value),
                to_column(wording_of("an invented value")),
                term,
                START.isoformat(),
                str(field),
                position,
            ),
        )


def insert_row(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A row has these parts.
    world: PartitionWorld,
    sequence: SequenceId,
    observation_field: ObservationFieldId,
    track: TrackId | None,
    *,
    state: str = "Open",
    needed: int = 1,
) -> FieldOfASequenceId:
    """Seed the row of one field of a sequence, under the identifier that its record would give.

    Args:
        world: The wired module.
        sequence: The row's sequence.
        observation_field: The field.
        track: The track, or None for a field asked once per sequence (A83).
        state: The row's state.
        needed: The answers that the row still needs.

    Returns:
        The new row.
    """
    row = field_identifier(sequence, observation_field, track)
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
            " needs_another_expert, final_under_waiver, names_sensitive_species,"
            " disputed_blank, refused, arrived_at, sequence, shown_by, field, track)"
            " VALUES (?, ?, 0.0, ?, 0, 0, 0, 0, 0, ?, ?, '[]', ?, ?)",
            (
                str(row),
                state,
                needed,
                SEEDED_ARRIVAL,
                str(sequence),
                str(observation_field),
                None if track is None else str(track),
            ),
        )
    return row


def answer_on(sequence: SequenceId, track: TrackId, *given: FieldAnswer) -> SequenceAnswer:
    """Write an answer to one track of a sequence, with no span, raised count or comment.

    Args:
        sequence: The sequence.
        track: The track.
        *given: The answers to the track's fields.

    Returns:
        The answer.
    """
    return SequenceAnswer(
        sequence=sequence,
        track_answers=(TrackAnswer(track=track, field_answers=given, behaviour_spans=()),),
        blank=False,
        marked_camera_setup=False,
        raised_counts=(),
        comment=None,
        time_on_screen=dt.timedelta(seconds=5),
        second_look_confirmed=False,
    )


def blank_answer(sequence: SequenceId, *, setup: bool = False) -> SequenceAnswer:
    """Write an answer that says that a sequence shows nothing, which names no track (UC-02 V6).

    Args:
        sequence: The sequence.
        setup: Whether she also marks it as the setup of its camera (UC-02 V8.2).

    Returns:
        The answer.
    """
    return SequenceAnswer(
        sequence=sequence,
        track_answers=(),
        blank=True,
        marked_camera_setup=setup,
        raised_counts=(),
        comment=None,
        time_on_screen=dt.timedelta(seconds=5),
        second_look_confirmed=False,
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


def flagged(observation_field: ObservationFieldId, doubt: str | None) -> FieldAnswer:
    """Give her flag on a field, which sends it to the experts with her doubt (UC-02 V3).

    Args:
        observation_field: The field.
        doubt: Her words, or None for the ready text.

    Returns:
        The field answer.
    """
    return FieldAnswer(
        field=observation_field,
        kind=AnswerKind.UNKNOWN,
        value=None,
        doubt=doubt,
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


def accepted_value(
    observation_field: ObservationFieldId, value: str, model: ModelId
) -> FieldAnswer:
    """Give a value that the annotator accepted from a model's proposal, as her screen saves it.

    Args:
        observation_field: The field.
        value: The value's text: an identifier.
        model: The model whose proposal she accepted.

    Returns:
        The field answer, which names the model and no proposal.
    """
    return FieldAnswer(
        field=observation_field,
        kind=AnswerKind.VALUE,
        value=value,
        doubt=None,
        origin=AnswerOrigin.ACCEPTED_PROPOSAL,
        model=model,
    )


def written_at(made_at: dt.datetime, *, number: int) -> Answer:
    """Give one answer of hers on one field, written at a given time, for the tests of the domain.

    Args:
        made_at: The time the answer was written.
        number: Tells two answers apart, since it is the last part of the answer's identifier.

    Returns:
        The answer, a plain value with no proposal and no mark.
    """
    return Answer(
        id=ObservationId(uuid.UUID(int=number)),
        sequence=SequenceId(uuid.UUID(int=1)),
        field_of_a_sequence=FieldOfASequenceId(uuid.UUID(int=2)),
        field=ObservationFieldId(uuid.UUID(int=3)),
        track=None,
        classified_by=PersonId(uuid.UUID(int=4)),
        assignment=AssignmentId(uuid.UUID(int=5)),
        classification_timestamp=made_at,
        answer_kind=AnswerKind.NOT_VISIBLE,
        values=frozenset(),
        number_value=None,
        comment="invented",
        time_taken=dt.timedelta(seconds=3),
        accepted_from=frozenset(),
        holds_people=False,
    )


def give_field_record(world: PartitionWorld, field: ObservationFieldId) -> None:
    """Give a seeded field the version that created it, which every member reads.

    A field of an organisation comes from a record of its own, which a restriction supersedes
    (D-265, D-580), and the version's arrival tells which readers the field had when.

    Args:
        world: The wired module, which holds the seeded field.
        field: The field.
    """
    with world.by_hand() as rows:
        seeded = FieldReads(world.own.connection).find(field)
        assert seeded is not None, "the field is seeded before its record"
        rows.execute(
            "INSERT INTO field_version (id, entity, record_type, number, supersedes, author, body,"
            " arrived_stamp, counts) VALUES (?, ?, 'ObservationField', 1, NULL, 'its author',"
            " ?, ?, 1)",
            (str(new_record_id(START)), str(field), json.dumps(seeded.body()), SEEDED_ARRIVAL),
        )


def give_facts(world: PartitionWorld, sequences: Sequence[SequenceId]) -> None:
    """Describe each sequence as one invented station's, each a minute after the one before.

    The camera's order is then the order of the sequences (UC-02 main.2).

    Args:
        world: The wired module.
        sequences: The sequences in the order they were taken.
    """
    for minute, sequence in enumerate(sequences):
        world.reads.facts[sequence] = SequenceFacts(
            sequence=sequence,
            survey=SurveyId(uuid.uuid4()),
            station=StationId(uuid.uuid4()),
            station_code="INV01",
            deployment=DeploymentId(uuid.uuid4()),
            camera=CameraId(uuid.uuid4()),
            card="INV01_R1",
            card_id=CardId(uuid.uuid4()),
            captured_at=START + dt.timedelta(minutes=minute),
            media=(),
            withdrawn=False,
            confidence=None,
        )


def insert_proposal(
    world: PartitionWorld,
    sequence: SequenceId,
    row: str,
    proposed: tuple[FieldValueId | None, float | None, ModelId],
    *,
    run: InferenceRunId | None = None,
) -> str:
    """Seed a model's proposal of a value on one row of a field of a sequence (A80).

    Args:
        world: The wired module.
        sequence: The sequence.
        row: The identifier of the row of the field, as the file keeps it.
        proposed: The value the model proposes, or None for a category that no value stands for,
            how sure it is, or None, and the model.
        run: The inference run that made it, or None for a run of its own.

    Returns:
        The proposal's identifier.
    """
    value, probability, model = proposed
    proposal = str(uuid.uuid4())
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO observation (id, classification_method, classification_timestamp,"
            " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
            " VALUES (?, 'machine', ?, NULL, NULL, ?, ?, NULL)",
            (proposal, START.isoformat(), str(sequence), row),
        )
        rows.execute(
            "INSERT INTO proposal (id, classification_probability, model_category,"
            " proposed_by, inference_run) VALUES (?, ?, NULL, ?, ?)",
            (proposal, probability, str(model), str(run or uuid.uuid4())),
        )
        if value is not None:
            rows.execute(
                "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
                (proposal, str(value)),
            )
    return proposal
