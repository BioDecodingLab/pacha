"""Invented data for the tests of the partition queries: sequences, fields, states and holds.

Every name maps to the same identifier in every test, so a scenario and a unit test that say
«KUY03» mean one station (D-1082: the names are invented). The builders write what Media and
the Field register would tell Annotation into the fake reads, and what Annotation itself keeps
into its own file, through the rows its subscriber derives or through its own commands.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Collection
from typing import Final

from pacha.annotation.domain import MediumFacts, SequenceFacts
from pacha.shared_kernel.dtos import PartitionFilters, PartitionRequest, PartitionScope, Period
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    AnswerKind,
    AnswerState,
    ConfidenceBand,
    FieldKind,
    FieldReaders,
    FieldState,
    FileState,
    LevelOfMeasurement,
    MembershipEnd,
    NotCountedReason,
    PartitionCriterion,
    ReviewReason,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    BatchId,
    CameraId,
    CardId,
    DeploymentId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import (
    REQUEST_SIZE,
    SEEDED_ARRIVAL,
    PartitionWorld,
    proposed_annotation,
    station_scope,
)
from tests.support.module_files import ModuleFiles

_NAMES: Final = uuid.UUID("5d0a6b7e-2f43-4c61-9b8a-0e1d2c3b4a59")
FIRST_DAY: Final = dt.datetime(2026, 3, 1, 8, 0, tzinfo=dt.UTC)
SURVEY: Final = SurveyId(uuid.UUID(int=26))


def named(kind: str, name: str) -> uuid.UUID:
    """Give an invented thing the same identifier in every test.

    Args:
        kind: What it is, such as ``station``, so that two kinds may share a name.
        name: Its name, such as ``KUY03``.

    Returns:
        A UUID that depends only on the kind and the name.
    """
    return uuid.uuid5(_NAMES, f"{kind}:{name}")


def person(name: str) -> PersonId:
    """Give the identifier of an invented person."""
    return PersonId(named("person", name))


def station(code: str) -> StationId:
    """Give the identifier of an invented station."""
    return StationId(named("station", code))


def deployment(code: str) -> DeploymentId:
    """Give the identifier of an invented deployment."""
    return DeploymentId(named("deployment", code))


def field_id(name: str) -> ObservationFieldId:
    """Give the identifier of an invented observation field."""
    return ObservationFieldId(named("field", name))


def add_card(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A card has these parts.
    world: PartitionWorld,
    *,
    card: str,
    station_code: str,
    deployment_code: str,
    count: int,
    camera: str = "A",
    first: dt.datetime = FIRST_DAY,
    per_day: int = 10,
    night: Collection[int] = (),
    unrecoverable: Collection[int] = (),
    confidence: float | None = None,
) -> list[SequenceId]:
    """Describe a card of sequences to the fake reads, in the order of the camera.

    Sequence number ``i`` has one available medium and falls on day ``i // per_day`` after the
    first day. A medium is a night medium when its number is in ``night`` and has no usable time
    when its number is in ``unrecoverable``.

    Args:
        world: The world whose fake reads learn the card.
        card: The card's label, such as ``KUY03_R1``.
        station_code: The station's code.
        deployment_code: The deployment's code.
        count: How many sequences the card holds.
        camera: The camera's letter.
        first: When the first sequence was taken.
        per_day: How many sequences each day holds.
        night: The numbers of the sequences whose medium is a night medium.
        unrecoverable: The numbers of the sequences whose medium has no recoverable time.
        confidence: The confidence of every sequence, or None when the model has not run.

    Returns:
        The card's sequences, in order.
    """
    made: list[SequenceId] = []
    for number in range(count):
        sequence = SequenceId(named("sequence", f"{card}:{number}"))
        is_night = None if number in set(unrecoverable) else number in set(night)
        world.reads.facts[sequence] = SequenceFacts(
            sequence=sequence,
            survey=SURVEY,
            station=station(station_code),
            station_code=station_code,
            deployment=deployment(deployment_code),
            camera=CameraId(named("camera", camera)),
            card=card,
            card_id=CardId(named("card", card)),
            captured_at=first + dt.timedelta(days=number // per_day, minutes=number % per_day),
            media=(MediumFacts(FileState.AVAILABLE, is_night),),
            withdrawn=False,
            confidence=confidence,
        )
        world.reads.by_station.setdefault(station(station_code), set()).add(sequence)
        world.reads.by_deployment.setdefault(deployment(deployment_code), set()).add(sequence)
        made.append(sequence)
    return made


def give_dependency(
    world: PartitionWorld, base: ObservationFieldId, dependent: ObservationFieldId
) -> None:
    """Make a field depend on another: the dependent brings the base wherever it is not Final.

    Args:
        world: The world.
        base: The field that the other depends on.
        dependent: The field that depends on it.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation_field_dependents (depends_on, dependents) VALUES (?, ?)",
            (str(base), str(dependent)),
        )


def give_state(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A row has these parts.
    world: PartitionWorld,
    sequence: SequenceId,
    field: ObservationFieldId,
    state: FieldState,
    *,
    waiting: bool = False,
    still_needed: int = 1,
    entered: dt.datetime = FIRST_DAY,
) -> str:
    """Write the row of a field of a sequence, and its place in the review queue if it waits.

    Args:
        world: The world.
        sequence: The sequence.
        field: The field; it exists.
        state: The state of the field in the sequence.
        waiting: Whether the field waits in the review queue for the experts.
        still_needed: How many agreeing answers it still needs.
        entered: When the field entered the queue, if it waits.

    Returns:
        The identifier of the field's row.
    """
    identifier = str(uuid.uuid4())
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_of_a_sequence (id, state, final_kind, final_number, lead,"
            " answers_still_needed, needs_another_expert, final_under_waiver,"
            " names_sensitive_species, disputed_blank, refused, arrived_at, sequence, shown_by,"
            " field, track)"
            " VALUES (?, ?, NULL, NULL, 0.0, ?, 0, 0, 0, 0, 0, ?, ?, '[]', ?, NULL)",
            (identifier, state.value, still_needed, SEEDED_ARRIVAL, str(sequence), str(field)),
        )
        if waiting:
            connection.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
                " field_of_a_sequence) VALUES (?, ?, ?, 1, NULL, ?)",
                (
                    str(uuid.uuid4()),
                    ReviewReason.FLAG.value,
                    entered.astimezone(dt.UTC).isoformat(timespec="microseconds"),
                    identifier,
                ),
            )
    return identifier


def write_observation(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One row's columns.
    connection: sqlite3.Connection,
    answer: str,
    *,
    at: dt.datetime,
    sequence: SequenceId,
    row: str,
    named: str | None = None,
) -> None:
    """Write the observation row of a person's answer, which its answer row then completes.

    Args:
        connection: Annotation's file, inside a transaction.
        answer: The answer's identifier.
        at: When the person classified.
        sequence: The sequence of the field.
        row: The identifier of the field's row.
        named: The individual that the answer names, or None.
    """
    connection.execute(
        "INSERT INTO observation (id, classification_method, classification_timestamp,"
        " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
        " VALUES (?, 'human', ?, NULL, NULL, ?, ?, ?)",
        (answer, at.isoformat(), str(sequence), row, named),
    )


def give_discarded_answer(world: PartitionWorld, sequence: SequenceId, row: str) -> None:
    """Write an answer that a coordinator discarded, on the row of a field of a sequence.

    Args:
        world: The world.
        sequence: The sequence of the field.
        row: The identifier of the field's row, which ``give_state`` returned.
    """
    answer = str(uuid.uuid4())
    with world.own.transaction() as connection:
        write_observation(connection, answer, at=FIRST_DAY, sequence=sequence, row=row)
        connection.execute(
            "INSERT INTO answer (id, answer_kind, flagged, comment, time_taken, time_estimated,"
            " author_role, not_counted_reason, counted_later_at, counted, accepted_proposal,"
            " reply_opened_at, locked, not_blind, blanked, state, classified_by, picked_views,"
            " assignment, accepted_from) VALUES (?, ?, 0, NULL, NULL, 0, NULL, ?, NULL, 0, 0, NULL,"
            " 0, 0, 0, ?, ?, '[]', NULL, '[]')",
            (
                answer,
                next(iter(AnswerKind)).value,
                NotCountedReason.DISCARDED_BY_A_COORDINATOR.value,
                next(iter(AnswerState)).value,
                str(uuid.uuid4()),
            ),
        )


def hold(
    world: PartitionWorld,
    coordinator: PersonId,
    sequences: tuple[SequenceId, ...],
    fields: frozenset[ObservationFieldId],
    *,
    name: str,
) -> BatchId:
    """Open an annotation batch over some sequences, as a coordinator's partition makes it.

    The coordinator locks a level that covers exactly those sequences, accepts one batch and
    so ends her lock, which leaves an open batch that holds the sequences (UC-06 E2).

    Args:
        world: The world.
        coordinator: The coordinator who partitions.
        sequences: The sequences the batch holds, at least one.
        fields: The fields the batch asks.
        name: A name for the level and the proposal, so that two holds stay apart.

    Returns:
        The identifier of the batch that the partition made.
    """
    scope = station_scope(station(f"hold {name}"))
    world.cover(scope, *sequences)
    lock = PartitionLockId(new_record_id(world.clock.now()))
    world.service.lock_partition(coordinator, lock, scope)
    world.service.accept_partition(
        coordinator, lock, [proposed_annotation(sequences, fields, key=name)], REQUEST_SIZE
    )
    rows = world.rows("SELECT id FROM batch WHERE code LIKE ? ORDER BY rowid DESC", "%")
    return BatchId(uuid.UUID(str(rows[0][0])))


def end_membership(
    world: PartitionWorld, batch: BatchId, sequence: SequenceId, because: MembershipEnd
) -> None:
    """End the membership of a sequence in a batch, as the batch frees it.

    Args:
        world: The world.
        batch: The batch that held the sequence.
        sequence: The sequence that leaves.
        because: Why the membership ends, such as the sequence becoming complete.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch_membership SET held = 0, freed_because = ?"
            " WHERE batch = ? AND sequence = ?",
            (because.value, str(batch), str(sequence)),
        )


def give_restricted_and_open_fields(world: PartitionWorld) -> tuple[ObservationFieldId, ...]:
    """Add the invented fields that the tests ask: an open species field and a restricted one.

    Args:
        world: The world.

    Returns:
        The species field and the restricted field «Nido», in that order.
    """
    species, nest = field_id("Especie"), field_id("Nido")
    world.give_field(species, FieldReaders.EVERY_MEMBER)
    world.give_field(nest, FieldReaders.COORDINATORS_ONLY)
    return species, nest


def filters_of(
    *,
    species: str | None = None,
    band: ConfidenceBand | None = None,
    individually: bool | None = None,
) -> PartitionFilters:
    """Make the filters of a request, with only the ones a test sets.

    Args:
        species: The species filter, which the partition cannot judge yet.
        band: The confidence band.
        individually: Whether the species is identified individually.

    Returns:
        The filters, every other one unset.
    """
    return PartitionFilters(
        camera=None,
        species=species,
        observation_type=None,
        species_basis=None,
        field_state=None,
        day_or_night=None,
        difficulty=None,
        confidence_band=band,
        individually_identified=individually,
    )


def arrange_species_field(files: ModuleFiles, field: ObservationFieldId) -> None:
    """Keep the one observation field that a test of the running core asks in a partition.

    The founding record gives an organisation its fields, which these tests do not write.

    Args:
        files: The module files of the test's data folder.
        field: The field's identifier.
    """
    files.arrange(
        Module.ANNOTATION,
        "observation_field",
        {
            "id": field,
            "name": "Especie",
            "kind": FieldKind.LIST_OF_VALUES,
            "answer_granularity": AnswerGranularity.ONE_ANSWER_PER_ANIMAL,
            "level_of_measurement": LevelOfMeasurement.NOMINAL,
            "readers": FieldReaders.EVERY_MEMBER,
            "models": "[]",
            "organisation": uuid.UUID(int=3),
        },
    )


def request_of(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A request has these parts.
    scope: PartitionScope,
    fields: frozenset[ObservationFieldId],
    *,
    size: int = 4,
    criterion: PartitionCriterion = PartitionCriterion.BY_CARD,
    blind: bool = False,
    period: Period | None = None,
    filters: PartitionFilters | None = None,
) -> PartitionRequest:
    """Make the request of a partition, with only the parts a test sets.

    Args:
        scope: The level she asks for.
        fields: The fields the batches ask.
        size: The batch size.
        criterion: How the request cuts.
        blind: Whether she marked the batches blind.
        period: The period that narrows the scope.
        filters: The filters.

    Returns:
        The request.
    """
    return PartitionRequest(
        scope=scope,
        period=period,
        filters=filters,
        criterion=criterion,
        fields=fields,
        doubt_reasons=frozenset(),
        batch_size=size,
        blind=blind,
    )
