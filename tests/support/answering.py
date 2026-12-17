"""Answers that annotators give through the service, for the scenarios of UC-07 (D-1047).

A scenario of UC-07 states what people answered, and the queries of the coordinator read what the
module made of those answers. So the scenario's Given steps record each answer through
``record_sequence_answers`` and land its records through the bus, as an annotator's computer does,
and no row is written by hand. The helper seeds only what the preparation of a batch will write
once a later task builds it: the track of each sequence and the row of each field for that track
(D-235).
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import Final

from pacha.shared_kernel.dtos import FieldAnswer, SequenceAnswer, TrackAnswer
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.support.annotation import PartitionWorld
from tests.support.answers import given_value, insert_row
from tests.support.take import Scene

TIME_ON_SCREEN: Final = dt.timedelta(seconds=7)
"""How long each answered sequence stays on the screen of the person who answers it."""


def chose(observation_field: ObservationFieldId, value: FieldValueId) -> FieldAnswer:
    """Give an annotator's choice of one value of a list field.

    Args:
        observation_field: The field.
        value: The value she chose.

    Returns:
        The field answer.
    """
    return given_value(observation_field, str(value))


@dataclass
class Answering:
    """Records answers through the service and lands their records, one track for each sequence.

    Attributes:
        scene: The wired module with the people it made.
        tracks: The track that the helper seeded on each sequence it has answered.
    """

    scene: Scene
    tracks: dict[SequenceId, TrackId] = field(default_factory=dict)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def answer(
        self,
        person: PersonId,
        assignment: AssignmentId,
        sequence: SequenceId,
        *given: FieldAnswer,
        land: bool = True,
        check_rules: bool = False,
    ) -> None:
        """Record her answers to the fields of one sequence, and land the records.

        Args:
            person: Who answers.
            assignment: The assignment she answers through.
            sequence: The sequence.
            *given: Her answer to each field that the batch asks.
            land: Whether the records arrive now; a scene that records many answers lands them
                once with ``land_all``.
            check_rules: Whether her screen first asks which consistency rules the answer
                breaks, as it does before each save (UC-02 main.3).
        """
        track = self._track(sequence, given)
        answer = SequenceAnswer(
            sequence=sequence,
            track_answers=(
                TrackAnswer(track=track, field_answers=tuple(given), behaviour_spans=()),
            ),
            blank=False,
            marked_camera_setup=False,
            raised_counts=(),
            comment=None,
            time_on_screen=TIME_ON_SCREEN,
            second_look_confirmed=False,
        )
        if check_rules:
            self.world.service.list_rule_violations(person, sequence, answer)
        self.world.service.record_sequence_answers(person, assignment, sequence, answer)
        if land:
            self.land_all()

    def land_all(self) -> None:
        """Land every written record that has not arrived yet, in the order written."""
        landed = {item.record.identifier for item in self.world.history.arrivals.values()}
        self.world.arrive(*(r for r in self.scene.written() if r.identifier not in landed))

    def _track(self, sequence: SequenceId, given: tuple[FieldAnswer, ...]) -> TrackId:
        # The track and the rows of its fields come with the preparation of a batch, which no
        # merged task writes yet (D-235), so the helper seeds them once for each sequence.
        track = self.tracks.get(sequence)
        if track is None:
            track = TrackId(uuid.uuid4())
            self.tracks[sequence] = track
            with self.world.own.transaction() as connection:
                connection.execute(
                    "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                    " VALUES (?, 1, 'animal', 'drawn', ?, NULL)",
                    (str(track), str(sequence)),
                )
        for each in given:
            self._row(sequence, each.field, track)
        return track

    def _row(
        self, sequence: SequenceId, observation_field: ObservationFieldId, track: TrackId
    ) -> None:
        found = self.world.rows(
            "SELECT 1 FROM field_of_a_sequence WHERE sequence = ? AND field = ? AND track = ?",
            str(sequence),
            str(observation_field),
            str(track),
        )
        if found:
            return
        insert_row(self.world, sequence, observation_field, track)
