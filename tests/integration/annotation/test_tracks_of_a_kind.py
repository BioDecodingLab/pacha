"""The tracks that count as a person's or a vehicle's over Annotation's real file (D-966).

The scenario of UC-18 V7 corrects an animal to a person. These tests arrange the state after it,
in which the field reaches a value of its own, and the same rule for a vehicle.
"""

import datetime as dt
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.review_reads import ReviewReads
from pacha.shared_kernel.enumerations import AnswerState, TrackKind
from pacha.shared_kernel.identifiers import ObservationFieldId, SequenceId, TrackId
from tests.support.annotation import PartitionWorld
from tests.support.answers import insert_row
from tests.support.partition_data import write_observation

_AT = dt.datetime(2030, 1, 5, tzinfo=dt.UTC)


@dataclass(frozen=True)
class _NamedTrack:
    """An animal's track whose species field holds one answer that names a kind of thing."""

    sequence: SequenceId
    track: TrackId
    field: ObservationFieldId
    named: str

    @classmethod
    def seed(cls, connection: sqlite3.Connection, term: str) -> "_NamedTrack":
        """Write the field, its value with the term of Camtrap DP, and the track."""
        made = cls(
            SequenceId(uuid.uuid4()),
            TrackId(uuid.uuid4()),
            ObservationFieldId(uuid.uuid4()),
            str(uuid.uuid4()),
        )
        connection.execute(
            "INSERT INTO observation_field (id, name, kind, several_values,"
            " answer_granularity, level_of_measurement, fixed, retired, readers, model_on,"
            " has_standard_column, models, organisation) VALUES"
            " (?, '{}', 'species', 0, 'Track', 'Nominal', 1, 0, 'Everyone', 0, 0, '[]', ?)",
            (str(made.field), str(uuid.uuid4())),
        )
        connection.execute(
            "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
            " added_at, retired, field, position) VALUES (?, '{}', NULL, 0, ?, ?, 0, ?, 0)",
            (made.named, term, _AT.isoformat(), str(made.field)),
        )
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 1, 'animal', 'drawn', ?, NULL)",
            (str(made.track), str(made.sequence)),
        )
        return made

    def answer(
        self, connection: sqlite3.Connection, row: str, *, counts: bool, state: AnswerState
    ) -> None:
        """Write the one answer that names the kind."""
        answer = str(uuid.uuid4())
        write_observation(connection, answer, at=_AT, sequence=self.sequence, row=row)
        connection.execute(
            "INSERT INTO answer (id, answer_kind, flagged, time_estimated, counted,"
            " accepted_proposal, locked, not_blind, blanked, state, classified_by,"
            " picked_views, accepted_from)"
            " VALUES (?, 'value', 0, 0, ?, 0, 0, 0, 0, ?, ?, '[]', '[]')",
            (answer, counts, state.value, str(uuid.uuid4())),
        )
        connection.execute(
            "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
            (answer, self.named),
        )


@pytest.mark.parametrize(
    ("kind", "term", "final_on", "counted"),
    [
        (TrackKind.PERSON, "human", None, 1),
        (TrackKind.PERSON, "human", "the named value", 1),
        (TrackKind.PERSON, "human", "another value", 0),
        (TrackKind.VEHICLE, "vehicle", None, 1),
    ],
    ids=["open", "final as a person", "final as something else", "a vehicle"],
)
def test_an_animals_track_counts_as_what_a_current_answer_names(
    tmp_path: Path, kind: TrackKind, term: str, final_on: str | None, counted: int
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        with world.own.transaction() as connection:
            seeded = _NamedTrack.seed(connection, term)
        state = "Open" if final_on is None else "Final"
        row = str(insert_row(world, seeded.sequence, seeded.field, seeded.track, state=state))
        with world.own.transaction() as connection:
            seeded.answer(connection, row, counts=True, state=AnswerState.CURRENT)
            if final_on is not None:
                connection.execute(
                    "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence,"
                    " field_value) VALUES (?, ?)",
                    (row, seeded.named if final_on == "the named value" else str(uuid.uuid4())),
                )

            found = ReviewReads(connection).count_tracks(seeded.sequence, kind)

        assert found == counted


@pytest.mark.parametrize(
    ("counts", "state"),
    [(False, AnswerState.CURRENT), (True, AnswerState.SUPERSEDED)],
    ids=["an answer that does not count", "an answer that its author replaced"],
)
def test_a_track_is_no_persons_for_an_answer_that_gives_no_vote(
    tmp_path: Path, *, counts: bool, state: AnswerState
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        with world.own.transaction() as connection:
            seeded = _NamedTrack.seed(connection, "human")
        row = str(insert_row(world, seeded.sequence, seeded.field, seeded.track, state="Open"))
        with world.own.transaction() as connection:
            seeded.answer(connection, row, counts=counts, state=state)

            found = ReviewReads(connection).count_tracks(seeded.sequence, TrackKind.PERSON)

        assert found == 0


@pytest.mark.parametrize("why", ["the answer names an animal", "the track was removed"])
def test_a_track_that_names_nobody_or_was_removed_is_no_persons(tmp_path: Path, why: str) -> None:
    with PartitionWorld.open(tmp_path) as world:
        removed = why == "the track was removed"
        with world.own.transaction() as connection:
            seeded = _NamedTrack.seed(connection, "human" if removed else "animal")
        row = str(insert_row(world, seeded.sequence, seeded.field, seeded.track, state="Open"))
        with world.own.transaction() as connection:
            seeded.answer(connection, row, counts=True, state=AnswerState.CURRENT)
            if removed:
                connection.execute(
                    "INSERT INTO removal_record (id, removed) VALUES (?, ?)",
                    (str(uuid.uuid4()), str(seeded.track)),
                )

            found = ReviewReads(connection).count_tracks(seeded.sequence, TrackKind.PERSON)

        assert found == 0
