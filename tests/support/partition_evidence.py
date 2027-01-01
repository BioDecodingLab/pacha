"""Seed the answers and proposals that the filters of a partition read, with invented data.

The rows go into Annotation's own file as its subscriber derives them: a species field and an
observation type with its blank, the Final values of a field's row, a model's proposals and a
detector's boxes. ``arrange_filter_fields`` makes one model current for each field through
``world.reads.current`` (D-1057, D-1082).
"""

import uuid
from typing import Final

from pacha.shared_kernel.enumerations import FieldKind, FieldReaders, FieldState
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    SequenceId,
)
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.answers import insert_proposal
from tests.support.clock import START
from tests.support.partition_data import field_id, named

SPECIES: Final = field_id("Especie")
TYPE: Final = field_id("Tipo de observación")
DEER: Final = FieldValueId(named("value", "Venado"))
TAPIR: Final = FieldValueId(named("value", "Tapir"))
ANIMAL: Final = FieldValueId(named("value", "Animal"))
PERSON: Final = FieldValueId(named("value", "Persona"))
BLANK: Final = FieldValueId(named("value", "Vacía"))
VEHICLE: Final = FieldValueId(named("value", "Vehículo"))
SPECIES_MODEL: Final = ModelId(named("model", "species"))
TYPE_MODEL: Final = ModelId(named("model", "detector"))
EARLIER_MODEL: Final = ModelId(named("model", "earlier"))

_TERMS: Final = ((ANIMAL, "animal"), (PERSON, "human"), (VEHICLE, "vehicle"), (BLANK, "blank"))


def arrange_filter_fields(world: PartitionWorld) -> None:
    """Make the species field, the observation type with its terms and both current models.

    Args:
        world: The wired module, whose species field «Especie» exists already.
    """
    world.give_field(TYPE, FieldReaders.EVERY_MEMBER)
    with world.by_hand() as rows:
        rows.execute(
            "UPDATE observation_field SET kind = ? WHERE id = ?",
            (FieldKind.SPECIES.value, str(SPECIES)),
        )
        for value, field, term in (
            (DEER, SPECIES, None),
            (TAPIR, SPECIES, None),
            *((value, TYPE, term) for value, term in _TERMS),
        ):
            rows.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position)"
                " VALUES (?, 'an invented value', NULL, 0, ?, ?, 0, ?, 0)",
                (str(value), term, START.isoformat(), str(field)),
            )
    world.reads.current = {SPECIES: SPECIES_MODEL, TYPE: TYPE_MODEL}


def give_row(
    world: PartitionWorld,
    sequence: SequenceId,
    field: ObservationFieldId,
    *,
    final: FieldValueId | None = None,
    track: str | None = None,
) -> str:
    """Write the row of a field of a sequence, Final with a value when the test gives one.

    Args:
        world: The wired module.
        sequence: The sequence.
        field: The field.
        final: The value the field is Final with, or None for a field that is not Final.
        track: The track of the row's animal, or None for a row of the whole sequence.

    Returns:
        The row's identifier.
    """
    row = str(uuid.uuid4())
    state = FieldState.OPEN if final is None else FieldState.FINAL
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO field_of_a_sequence (id, state, final_kind, final_number, lead,"
            " answers_still_needed, needs_another_expert, final_under_waiver,"
            " names_sensitive_species, disputed_blank, refused, arrived_at, sequence, shown_by,"
            " field, track)"
            " VALUES (?, ?, NULL, NULL, 0.0, 1, 0, 0, 0, 0, 0, ?, ?, '[]', ?, ?)",
            (row, state.value, SEEDED_ARRIVAL, str(sequence), str(field), track),
        )
        if final is not None:
            rows.execute(
                "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
                " VALUES (?, ?)",
                (row, str(final)),
            )
    return row


def give_proposal(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A proposal has these parts.
    world: PartitionWorld,
    sequence: SequenceId,
    row: str,
    value: FieldValueId | None,
    *,
    probability: float | None = 0.9,
    model: ModelId = SPECIES_MODEL,
) -> InferenceRunId:
    """Write one model's proposal on the row of a field.

    Args:
        world: The wired module.
        sequence: The sequence.
        row: The row of the field.
        value: The value proposed, or None for a category that no value stands for.
        probability: How sure the model was, or None.
        model: The model that proposed.

    Returns:
        The inference run that the proposal names.
    """
    run = InferenceRunId(uuid.uuid4())
    insert_proposal(world, sequence, row, (value, probability, model), run=run)
    return run


def give_detection(  # pylint: disable=too-many-arguments  # A detection has these parts.
    world: PartitionWorld,
    sequence: SequenceId,
    row: str,
    track: str,
    *,
    score: float,
) -> InferenceRunId:
    """Write the detector's proposal of an animal on a track, with the track and its box.

    Args:
        world: The wired module.
        sequence: The sequence.
        row: The row of the observation type on the track.
        track: The animal's track, which the file does not hold yet.
        score: How sure the detector was, of the box and so of the proposal.

    Returns:
        The inference run that the proposal names.
    """
    run = InferenceRunId(uuid.uuid4())
    proposal = insert_proposal(world, sequence, row, (ANIMAL, score, TYPE_MODEL), run=run)
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 1, 'animal', 'detected', ?, NULL)",
            (track, str(sequence)),
        )
        rows.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
            " VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', ?, NULL, ?, ?, ?)",
            (str(uuid.uuid4()), score, str(uuid.uuid4()), proposal, track),
        )
    return run


def remove_track(world: PartitionWorld, track: str) -> None:
    """Keep the record of a person's removal of an animal, which counts on no other track.

    Args:
        world: The wired module.
        track: The animal's track.
    """
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO removal_record (id, removed, arrived_at, counts_on)"
            " VALUES (?, ?, NULL, NULL)",
            (str(uuid.uuid4()), track),
        )


def join_track(world: PartitionWorld, track: str) -> None:
    """Keep the record of a track that a counted removal joined to another.

    Args:
        world: The wired module.
        track: The track that joined.
    """
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO removal_record (id, removed, arrived_at, counts_on)"
            " VALUES (?, ?, NULL, ?)",
            (str(uuid.uuid4()), track, str(uuid.uuid4())),
        )
