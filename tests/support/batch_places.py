"""Helpers of the tests of a batch's places: who takes it, who answers it and who is allowed yet."""

import uuid
from typing import Final

from pacha.shared_kernel.enumerations import BatchKind, BatchState, FieldKind, FieldReaders, Role
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.answers import insert_row
from tests.support.consensus import FoundedBatch, Voter, open_track
from tests.support.take import Offer, Scene

THREE_NAMES: Final = ("Animal", "Persona", "Vehículo")
"""Three names for one animal, which leave its observation type open under the founding's rule."""


def newcomers(world: PartitionWorld, offer: Offer, number: int) -> list[Record]:
    """Make the takes of new people on other computers, in the order of their arrivals.

    Each one holds the role that the kind of the batch needs, so only the places judge her take.

    Args:
        world: The wired module.
        offer: The batch that they take.
        number: How many of them take it.

    Returns:
        The record of each take, which the test lands.
    """
    scene = Scene(world)
    role = Role.EXPERT if offer.kind is BatchKind.REVIEW else Role.ANNOTATOR
    people = [world.people.give(PersonId(uuid.uuid4()), role) for _ in range(number)]
    return [scene.foreign_take(person, offer) for person in people]


def counted(world: PartitionWorld, takes: list[Record]) -> list[bool]:
    """Tell which takes counted once they arrived.

    Args:
        world: The wired module.
        takes: The records of the takes.

    Returns:
        For each take, whether the file keeps its assignment.
    """
    kept = {str(row[0]) for row in world.rows("SELECT id FROM assignment")}
    return [str(take.identifier) in kept for take in takes]


def coordinator(world: PartitionWorld) -> PersonId:
    """Make an active coordinator.

    Args:
        world: The wired module.

    Returns:
        Her identifier.
    """
    return world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)


def still_allowed_on(world: PartitionWorld, offer: Offer) -> int:
    """Read how many more people a batch still takes, as the coordinator's list shows it.

    Args:
        world: The wired module.
        offer: The batch.

    Returns:
        The number that ``list_batch_needs`` gives; 0 for a Complete batch, which that list leaves
        out.
    """
    needs = world.service.list_batch_needs(coordinator(world), {offer.batch})
    if not needs:
        state = world.rows("SELECT state FROM batch WHERE id = ?", str(offer.batch))
        assert state == [(BatchState.COMPLETE.value,)]
        return 0
    (need,) = needs
    return need.more_people_allowed


def hold_the_sequences(world: PartitionWorld, offer: Offer) -> None:
    """Keep the batch's sequences in it, also once the fields that its people answered are Final.

    The batch asks one more field here, whose creation has not arrived. That field is not Final, so
    no sequence is complete, and it takes nobody, so it adds no place (D-904). A scene calls this
    after its people answered, since PACHA would ask them for the field too, and before their
    answers arrive.

    Args:
        world: The wired module.
        offer: The batch.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO annotation_batch_asked_fields (annotation_batch, observation_field)"
            " VALUES (?, ?)",
            (str(offer.batch), str(uuid.uuid4())),
        )


def people_still_allowed(batch: FoundedBatch) -> int:
    """Read how many more people the founded batch still takes.

    Args:
        batch: The founded batch.

    Returns:
        The number that ``list_batch_needs`` gives.
    """
    return still_allowed_on(batch.world, batch.offer)


def three_people(batch: FoundedBatch) -> list[Voter]:
    """Let three annotators take the founded batch, and land their takes.

    Args:
        batch: The founded batch.

    Returns:
        The three, in the order of their takes.
    """
    voters = [batch.take() for _ in range(3)]
    batch.arrive_waiting()
    return voters


def answered_by_three(
    batch: FoundedBatch, *kinds: str, finish: bool = True, holds: bool = False
) -> list[Voter]:
    """Let three annotators answer the one animal of the founded batch, and land their records.

    Args:
        batch: The founded batch.
        *kinds: The Spanish name of the observation type that each of them gives.
        finish: Whether each of them ends the batch as well.
        holds: Whether the batch keeps the sequence when the three make its fields Final.

    Returns:
        The three, in the order of their takes.
    """
    voters = three_people(batch)
    for voter, kind in zip(voters, kinds, strict=True):
        batch.answer(voter, kind, "Camina")
        if finish:
            batch.world.service.end_batch(voter.person, voter.assignment)
    if holds:
        hold_the_sequences(batch.world, batch.offer)
    batch.arrive_waiting()
    return voters


def add_animal(
    world: PartitionWorld, sequence: SequenceId, fields: tuple[ObservationFieldId, ...]
) -> TrackId:
    """Seed an animal of a sequence with fields that nobody answered yet.

    Args:
        world: The wired module.
        sequence: The sequence.
        fields: The fields that ask for an answer on the animal.

    Returns:
        The track of the animal.
    """
    track = open_track(world, sequence)
    for field in fields:
        insert_row(world, sequence, field, track, state="Unannotated", needed=3)
    return track


def give_field(world: PartitionWorld, kind: FieldKind) -> ObservationFieldId:
    """Seed an observation field that every member may read and answer.

    Args:
        world: The wired module.
        kind: The field's kind.

    Returns:
        The field.
    """
    field = ObservationFieldId(uuid.uuid4())
    world.give_field(field, FieldReaders.EVERY_MEMBER)
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET kind = ? WHERE id = ?", (kind.value, str(field))
        )
    return field


def ask_another_field(batch: FoundedBatch) -> None:
    """Let the founded batch start to ask a field that nobody answered (UC-43 Update).

    Args:
        batch: The founded batch.
    """
    field = give_field(batch.world, FieldKind.LIST_OF_VALUES)
    with batch.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO annotation_batch_asked_fields (annotation_batch, observation_field)"
            " VALUES (?, ?)",
            (str(batch.offer.batch), str(field)),
        )
