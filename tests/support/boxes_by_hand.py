"""Boxes that people drew on one animal, written by hand where a test needs no record of them.

Each box reaches from a left side of its own to the right edge of the photo and covers its whole
height, so a test reads the median and the overlap of two boxes from its own numbers.
"""

import json
import uuid
from collections.abc import Mapping
from typing import Final

from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.support.annotation import PartitionWorld
from tests.support.by_hand import RowsByHand

ARRIVED: Final = "2029-12-01T00:00:{:02}.000000+00:00"
"""The stamp of a row written by hand, by its second."""


def track_by_hand(rows: RowsByHand, sequence: SequenceId, field: FieldOfASequenceId) -> TrackId:
    """Start a drawn animal in a sequence, which a field of the sequence then describes.

    Args:
        rows: The rows that the test writes by hand.
        sequence: The sequence.
        field: The field, which describes no animal yet.

    Returns:
        The animal's track.
    """
    track = TrackId(uuid.uuid4())
    rows.execute(
        "INSERT INTO track (id, number, kind, origin, sequence, arrived_at)"
        " VALUES (?, 1, 'animal', 'drawn', ?, ?)",
        (str(track), str(sequence), ARRIVED.format(0)),
    )
    rows.execute("UPDATE field_of_a_sequence SET track = ? WHERE id = ?", (str(track), str(field)))
    return track


def boxes_by_hand(
    rows: RowsByHand, track: TrackId, lefts: Mapping[ObservationId, float], photos: int = 1
) -> None:
    """Let the author of each answer box an animal on the same photos.

    Args:
        rows: The rows that the test writes by hand.
        track: The animal's track.
        lefts: The left side of the boxes of each answer's author.
        photos: On how many photos they box the animal.
    """
    for photo in [str(uuid.uuid4()) for _ in range(photos)]:
        for answer, left in lefts.items():
            box = json.dumps([left, 0.0, 1.0 - left, 1.0])
            rows.execute(
                "INSERT INTO bounding_box (id, box, kind, medium, observation, track, arrived_at)"
                " VALUES (?, ?, 'drawn', ?, ?, ?, ?)",
                (str(uuid.uuid4()), box, photo, str(answer), str(track), ARRIVED.format(0)),
            )


def span_by_hand(
    rows: RowsByHand, answer: ObservationId, behaviour: FieldValueId, start: int
) -> None:
    """Let the author of an answer mark a behaviour until the minute's end.

    Args:
        rows: The rows that the test writes by hand.
        answer: The answer that holds the span.
        behaviour: The behaviour.
        start: The second of the minute at which the span starts.
    """
    span = {"start": ARRIVED.format(start), "end": "2029-12-01T00:01:00.000000+00:00"}
    rows.execute(
        "INSERT INTO behaviour_span (id, span, observation, value, arrived_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), json.dumps(span), str(answer), str(behaviour), ARRIVED.format(0)),
    )


def answers_to(world: PartitionWorld, field: FieldOfASequenceId) -> dict[PersonId, ObservationId]:
    """Read who answered a field, each with the identifier of the answer.

    Args:
        world: The wired module.
        field: The field of a sequence.

    Returns:
        The answer of each person.
    """
    return {
        PersonId(uuid.UUID(str(person))): ObservationId(uuid.UUID(str(answer)))
        for person, answer in world.rows(
            "SELECT a.classified_by, a.id FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence = ?",
            str(field),
        )
    }
