"""The sightings, answers and fields that a test of the catalogue's queries arranges (UC-49).

The judge names the track of a Final individual field, and the views of Media and of the Field
register describe the sighting's sequence. A test of one query arranges those rows and those
reads directly, since it tests the read and no rule of the vote. Every station, species and file
here is invented (D-1082, C32 of D-1070).
"""

import datetime as dt
import uuid
from typing import Final

from pacha.annotation.consulting import MediumDescription, SequenceDescription
from pacha.shared_kernel.dtos import HeightBand
from pacha.shared_kernel.enumerations import FieldKind, FieldState, FileState, NotCountedReason
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    IndividualId,
    MediaId,
    PersonId,
    SequenceId,
    SpeciesId,
    StationId,
    TrackId,
)
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.partition_data import write_observation

SEEN_AT: Final = dt.datetime(2026, 5, 4, 9, 30, tzinfo=dt.UTC)
BAND: Final = HeightBand(from_metres=3000, to_metres=3500)


def sighting(
    world: PartitionWorld,
    individual: IndividualId,
    *,
    station: str = "EST07",
    seen_at: dt.datetime = SEEN_AT,
    media: int = 1,
) -> tuple[TrackId, SequenceId]:
    """Arrange a track that names the individual, with the reads that describe its sequence.

    Args:
        world: The wired module.
        individual: The individual seen.
        station: The code of the station where the camera stood.
        seen_at: When the camera fired.
        media: How many media the sequence holds, each available and on this computer.

    Returns:
        The track and its sequence.
    """
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    on_track(world, individual, track, sequence)
    describe(world, sequence, station=station, seen_at=seen_at, media=media)
    return track, sequence


def on_track(
    world: PartitionWorld, individual: IndividualId, track: TrackId, sequence: SequenceId
) -> None:
    """Arrange a track of a sequence that names the individual, as the judge leaves it.

    Args:
        world: The wired module.
        individual: The individual seen.
        track: The track.
        sequence: Its sequence.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 1, 'Animal', 'Annotator', ?, ?)",
            (str(track), str(sequence), str(individual)),
        )


def describe(
    world: PartitionWorld,
    sequence: SequenceId,
    *,
    station: str,
    seen_at: dt.datetime = SEEN_AT,
    media: int = 1,
) -> tuple[MediaId, ...]:
    """Arrange what the views of Media and of the Field register read of a sequence.

    Args:
        world: The wired module.
        sequence: The sequence.
        station: The code of the station where the camera stood.
        seen_at: When the camera fired.
        media: How many media the sequence holds, each available and on this computer.

    Returns:
        The media, in the camera's order.
    """
    deployment = DeploymentId(uuid.uuid4())
    held = tuple(MediaId(uuid.uuid4()) for _ in range(media))
    world.consult.descriptions[sequence] = SequenceDescription(
        sequence=sequence,
        code=f"{station}_R1-0001",
        station=StationId(uuid.uuid4()),
        camera=CameraId(uuid.uuid4()),
        deployment=deployment,
        card=CardId(uuid.uuid4()),
        captured_at=seen_at,
        media=tuple(MediumDescription(each, FileState.AVAILABLE, is_night=False) for each in held),
        confidence=None,
        imported_at=seen_at,
        imported_by=PersonId(uuid.uuid4()),
    )
    world.media.orders[sequence] = held
    world.reads.stations[deployment] = station
    world.reads.bands[deployment] = BAND
    return held


def answered(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One answer has these parts.
    world: PartitionWorld,
    individual: IndividualId,
    *,
    track: TrackId | None = None,
    sequence: SequenceId | None = None,
    state: FieldState = FieldState.OPEN,
    counted: bool = True,
) -> SequenceId:
    """Arrange an individual field with one answer that names the individual.

    Args:
        world: The wired module.
        individual: The individual that the answer names.
        track: The animal's track; a new one when None.
        sequence: The animal's sequence; a new one when None.
        state: The state of the individual field.
        counted: Whether the answer still counts (D-286).

    Returns:
        The sequence.
    """
    seen = sequence or SequenceId(uuid.uuid4())
    field = _field(world, seen, track or TrackId(uuid.uuid4()), FieldKind.INDIVIDUAL, state)
    answer = str(uuid.uuid4())
    with world.own.transaction() as connection:
        write_observation(
            connection, answer, at=SEEN_AT, sequence=seen, row=field, named=str(individual)
        )
        connection.execute(
            "INSERT INTO answer (id, answer_kind, flagged, time_estimated, counted,"
            " accepted_proposal, locked, not_blind, blanked, state, classified_by, picked_views,"
            " accepted_from) VALUES (?, 'value', 0, 0, ?, 0, 0, 0, 0, 'Current', ?, '[]', '[]')",
            (answer, int(counted), str(uuid.uuid4())),
        )
    return seen


def final_species(
    world: PartitionWorld, track: TrackId, sequence: SequenceId, species: str
) -> None:
    """Arrange the species field of an animal, Final on a species.

    Args:
        world: The wired module.
        track: The animal's track.
        sequence: Its sequence.
        species: The identifier of the species that the field reached.
    """
    final_field(world, track, sequence, species, FieldKind.SPECIES)


def final_field(
    world: PartitionWorld, track: TrackId, sequence: SequenceId, value: str, kind: FieldKind
) -> None:
    """Arrange a field of an animal, Final on a value.

    Args:
        world: The wired module.
        track: The animal's track.
        sequence: Its sequence.
        value: The identifier of the value that the field reached.
        kind: The kind of the observation field.
    """
    field = _field(world, sequence, track, kind, FieldState.FINAL)
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
            " VALUES (?, ?)",
            (field, value),
        )


def _field(
    world: PartitionWorld,
    sequence: SequenceId,
    track: TrackId,
    kind: FieldKind,
    state: FieldState,
) -> str:
    # The observation field of each kind is made once, then each animal takes a row of it.
    found = world.rows("SELECT id FROM observation_field WHERE kind = ?", kind.value)
    observation_field = str(found[0][0]) if found else str(uuid.uuid4())
    field = str(uuid.uuid4())
    with world.own.transaction() as connection:
        if not found:
            connection.execute(
                "INSERT INTO observation_field (id, name, kind, several_values,"
                " answer_granularity, level_of_measurement, fixed, retired, readers, model_on,"
                " has_standard_column, models, organisation)"
                " VALUES (?, '{}', ?, 0, 'Track', 'Nominal', 1, 0, 'Everyone', 0, 0, '[]', ?)",
                (observation_field, kind.value, str(uuid.uuid4())),
            )
        connection.execute(
            "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
            " needs_another_expert, final_under_waiver, names_sensitive_species, disputed_blank,"
            " refused, arrived_at, sequence, shown_by, field, track)"
            " VALUES (?, ?, 0, 0, 0, 0, 0, 0, 0, ?, ?, '[]', ?, ?)",
            (field, state.value, SEEDED_ARRIVAL, str(sequence), observation_field, str(track)),
        )
    return field


def correct_species(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One answer has these parts.
    world: PartitionWorld,
    sequence: SequenceId,
    *,
    assignment: str | None = None,
    counted: bool = True,
    arrived: bool = True,
    named: SpeciesId | None = None,
) -> None:
    """Reopen the one Final field of the file with an answer, as an expert's correction does.

    A correction is an answer that no assignment holds, that counts and that has arrived (D-865).

    Args:
        world: The wired module, whose one Final field is an animal's species.
        sequence: The sequence of that animal.
        assignment: The assignment that holds the answer, which then is no correction.
        counted: Whether the answer counts.
        arrived: Whether its record arrived.
        named: The species that the answer names; another one than the field held when None.
    """
    answer = str(uuid.uuid4())
    with world.own.transaction() as connection:
        ((row,),) = connection.execute(
            "SELECT field_of_a_sequence FROM field_of_a_sequence_final_values"
        ).fetchall()
        connection.execute("DELETE FROM field_of_a_sequence_final_values")
        connection.execute(
            "UPDATE field_of_a_sequence SET state = ? WHERE id = ?", (FieldState.OPEN.value, row)
        )
        write_observation(connection, answer, at=SEEN_AT, sequence=sequence, row=row)
        connection.execute(
            "UPDATE observation SET arrived_at = ? WHERE id = ?",
            (SEEN_AT.isoformat() if arrived else None, answer),
        )
        connection.execute(
            "INSERT INTO answer (id, answer_kind, flagged, time_estimated, counted,"
            " accepted_proposal, locked, not_blind, blanked, state, classified_by, picked_views,"
            " accepted_from, assignment)"
            " VALUES (?, 'value', 0, 0, ?, 0, 0, 0, 0, 'Current', ?, '[]', '[]', ?)",
            (answer, counted, str(uuid.uuid4()), assignment),
        )
        connection.execute(
            "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
            (answer, str(named or uuid.uuid4())),
        )


def species_stops(world: PartitionWorld, individual: IndividualId) -> None:
    """Mark the answers that name an individual as the judge marks them on another species.

    Args:
        world: The world whose file holds rows written by hand, which no judge marked.
        individual: The individual whose species the animals left (UC-48 E2).
    """
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET counted = 0, stopped_by_species = 1, not_counted_reason = ?"
            " WHERE id IN (SELECT id FROM observation WHERE named_individual = ?)",
            (
                NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value,
                str(individual),
            ),
        )
