"""The acts and the reading that the tests of the draw for the experts share (D-721, D-1085)."""

import uuid

from pacha.annotation.consensus.review_queue import ReviewQueue
from pacha.shared_kernel.identifiers import FieldOfASequenceId, RecordId, TrackId
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.consensus import Voter, VoteScene


def open_animal(scene: VoteScene, number: int = 2) -> TrackId:
    """Add an animal to the scene's sequence, whose list and count nobody answers.

    Args:
        scene: The vote's scene.
        number: The animal's number in its sequence.

    Returns:
        The animal's track.
    """
    track = TrackId(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, ?, 'animal', 'drawn', ?, NULL)",
            (str(track), number, str(scene.answers.sequence)),
        )
    for observation_field in (scene.answers.listed, scene.answers.number):
        scene.answers.give_row(observation_field, track, scene.answers.sequence)
    return track


def removal_of(world: PartitionWorld, track: TrackId, voter: Voter) -> Record:
    """Write the removal that a give leaves for an animal without boxes (UC-02 V7.4).

    Args:
        world: The world whose clock and key the record carries.
        track: The track that ends.
        voter: Who removes it, through her assignment.

    Returns:
        The record, which neither waits nor has arrived yet.
    """
    made = world.clock.now()
    return Record(
        identifier=RecordId(new_record_id(made)),
        type="RemovalRecord",
        version=1,
        author=voter.person,
        key=world.key,
        time=made,
        superseded_record=None,
        body={"removed": str(track), "removes": "Track", "assignment": str(voter.assignment)},
    )


def draw_again(scene: VoteScene) -> None:
    """Draw the scene's sequence again, as the record of any of its fields does.

    Args:
        scene: The vote's scene.
    """
    rows = scene.world.rows("SELECT id FROM field_of_a_sequence")
    with scene.world.own.transaction() as connection:
        fields = [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows]
        ReviewQueue(connection).draw_sequences_of(fields)
