"""Records of Media and Annotation that the Field register's reactions read, made by tests.

Each helper makes one record of another module's type, with the keys that the reaction reads and
a time of the test's choice, so that a test sets the order of the acts (D-371). The bodies hold
only invented identifiers. The scene's organisation lists two species, and version 2 of its
consensus rule marks one of them, the paca, as sensitive from before the scene's first act.
"""

import contextlib
import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.field_register.tables import DeploymentRow, StationRow
from pacha.shared_kernel.dtos import NewStation
from pacha.shared_kernel.enumerations import CardProblem, DeploymentState, FileState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    ObservationFieldId,
    RecordId,
    SpeciesId,
    StationId,
)
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.values import Interval
from tests.support.bus import arrival
from tests.support.clock import START
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    NEAR,
    NOW,
    RegisterWorld,
    new_deployment,
)


def at(minute: int) -> dt.datetime:
    """Give an invented trusted time, a whole number of minutes after the world's clock."""
    return NOW + dt.timedelta(minutes=minute)


def ident(number: int) -> uuid.UUID:
    """Give an invented identifier, the same for the same number."""
    return uuid.UUID(int=0xF9 << 64 | number)


def record(world: RegisterWorld, kind: str, body: dict[str, JsonValue], minute: int) -> Record:
    """Make a record of another module's type at a chosen time.

    Args:
        world: The world, whose clock signs the record.
        kind: The record type, such as «CardMedium».
        body: The keys that the reaction reads.
        minute: The record's trusted time, in minutes after the world's clock.

    Returns:
        The record, waiting.
    """
    made = make_record(
        world.clock, record_type=kind, version=1, author=COORDINATOR, key=KEY, body=body
    )
    return made.model_copy(update={"time": at(minute)})


@dataclasses.dataclass(frozen=True)
class Placed:
    """Where a CardMedium record places a medium, and the state of its file.

    Attributes:
        deployment: The deployment.
        sequence: The number of its sequence, or None for a medium in no sequence yet.
        file_state: The state of its file.
    """

    deployment: DeploymentId
    sequence: int | None = None
    file_state: FileState = FileState.AVAILABLE


def medium(world: RegisterWorld, number: int, where: Placed, minute: int) -> Record:
    """Make a CardMedium record that places medium «number» where ``where`` says."""
    deployment, sequence, file_state = where.deployment, where.sequence, where.file_state
    body: dict[str, JsonValue] = {
        "id": str(ident(number)),
        "deployment": str(deployment),
        "sequence": None if sequence is None else str(ident(sequence)),
        "file_state": file_state.value,
        "file_name": f"IMG_{number:04d}.JPG",
    }
    return record(world, "CardMedium", body, minute)


def copy(world: RegisterWorld, number: int, place: int, minute: int, *, counts: int = 1) -> Record:
    """Make a VerifiedCopy record of medium «number» on backup place «place»."""
    body: dict[str, JsonValue] = {
        "id": str(ident(1000 * place + number)),
        "media": str(ident(number)),
        "backup_place": str(ident(place)),
        "counts_as_verified": counts,
        "verified_at": str(to_column(at(minute))),
    }
    return record(world, "VerifiedCopy", body, minute)


def place_lost(world: RegisterWorld, place: int, minute: int) -> Record:
    """Make the BackupPlace record of record_backup_place_lost for backup place «place»."""
    body: dict[str, JsonValue] = {
        "act": "record_backup_place_lost",
        "backup_place": str(ident(place)),
    }
    return record(world, "BackupPlace", body, minute)


PACA: Final = SpeciesId(uuid.UUID("0190f2a4-0000-7000-8000-000000008001"))
"""The species that version 2 of the scene's rule marks sensitive."""
DEER: Final = SpeciesId(uuid.UUID("0190f2a4-0000-7000-8000-000000008002"))
"""A species of the scene's list that no version marks."""
BEFORE_THE_ACTS: Final = -1000
"""The minute at which the scene's list and its version 2 arrive, before any act of a test."""

SPECIES_FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-0000-7000-8000-000000009101"))
"""The field that holds the species of the scene's list."""

MODEL: Final = uuid.UUID("0190f2a4-0000-7000-8000-000000009001")
"""The classifier that proposes the scenes' categories."""


def listed(world: RegisterWorld, species: SpeciesId, minute: int = BEFORE_THE_ACTS) -> Record:
    """Make the Species record that adds a species to the list; the two share one identifier."""
    body: dict[str, JsonValue] = {
        "value": str(species),
        "field": str(SPECIES_FIELD),
        "scientific_name": "Cuniculus inventus",
    }
    made = record(world, "Species", body, minute)
    return made.model_copy(update={"identifier": RecordId(species)})


def rule_version(
    world: RegisterWorld, replaces: int, *sensitive: SpeciesId, minute: int = BEFORE_THE_ACTS
) -> Record:
    """Make a version of the consensus rule that marks some species and lists the deer unmarked."""
    marks = [(each, True) for each in sensitive]
    if DEER not in sensitive:
        marks.append((DEER, False))
    species: list[JsonValue] = [
        {"species": str(each), "iucn": None, "national": None, "sensitive": marked}
        for each, marked in marks
    ]
    return record(world, "ConsensusRule", {"replaces": replaces, "species": species}, minute)


def setting(
    world: RegisterWorld, rule: RecordId, species: SpeciesId, minute: int, *, sensitive: bool = True
) -> Record:
    """Make the setting that a split or a merge gives a new species under a version of the rule."""
    body: dict[str, JsonValue] = {
        "rule": str(rule),
        "species": str(species),
        "sensitive": sensitive,
    }
    return record(world, "SpeciesConsensusSetting", body, minute)


def replaced(
    world: RegisterWorld,
    species: SpeciesId,
    *by: SpeciesId,
    minute: int,
    supersedes: RecordId | None = None,
    field: ObservationFieldId = SPECIES_FIELD,
) -> Record:
    """Make a FieldValue record that changes a value; ``by`` lists all that replaced it so far."""
    body: dict[str, JsonValue] = {
        "value": str(species),
        "field": str(field),
        "retired": bool(by),
    }
    if by:
        body["replaced_by"] = [str(each) for each in by]
    over = RecordId(species) if supersedes is None else supersedes
    made = record(world, "FieldValue", body, minute)
    return made.model_copy(update={"superseded_record": over})


def answer(
    world: RegisterWorld,
    sequence: int,
    minute: int,
    *values: uuid.UUID,
    field: ObservationFieldId = SPECIES_FIELD,
) -> Record:
    """Make an Answer that gives sequence «sequence» some values, as Annotation writes it."""
    body: dict[str, JsonValue] = {
        "sequence": str(ident(sequence)),
        "field": str(field),
        "answer_kind": "value",
        "values": [str(value) for value in values],
    }
    return record(world, "Answer", body, minute)


def guess(
    world: RegisterWorld, sequence: int, minute: int, value: uuid.UUID | None, *, flagged: int = 0
) -> Record:
    """Make a Proposal that gives sequence «sequence» a value, flagged as sensitive or not."""
    body: dict[str, JsonValue] = {
        "id": str(ident(5000 + minute)),
        "sequence": str(ident(sequence)),
        "field": str(SPECIES_FIELD),
        "value": None if value is None else str(value),
        "names_sensitive_species": flagged,
    }
    return record(world, "Proposal", body, minute)


def guessed_by(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test sets any part.
    world: RegisterWorld,
    sequence: int,
    minute: int,
    category: str,
    *,
    value: uuid.UUID | None = None,
    model: uuid.UUID = MODEL,
) -> Record:
    """Make a Proposal of one of the model's categories, as an inference run writes it."""
    body: dict[str, JsonValue] = {
        "id": str(ident(5000 + minute)),
        "sequence": str(ident(sequence)),
        "field": str(SPECIES_FIELD),
        "value": None if value is None else str(value),
        "model_category": category,
        "proposed_by": str(model),
        "names_sensitive_species": 0,
    }
    return record(world, "Proposal", body, minute)


def mapped(
    world: RegisterWorld, mapping: Mapping[str, uuid.UUID], minute: int, *, model: uuid.UUID = MODEL
) -> Record:
    """Make a Model record that maps each category of a model to a value of its job."""
    values: dict[str, JsonValue] = {category: str(value) for category, value in mapping.items()}
    return record(world, "Model", {"id": str(model), "mapped_value": values}, minute)


def sighting(world: RegisterWorld, sequence: int, minute: int, *, kind: str = "Answer") -> Record:
    """Make an answer or a guess that names the paca, which version 2 of the rule marks."""
    if kind == "Proposal":
        return guess(world, sequence, minute, PACA)
    return answer(world, sequence, minute, PACA)


def card(
    world: RegisterWorld, number: int, deployment: DeploymentId, period: Interval[dt.datetime]
) -> Record:
    """Make a Card record of card «number» in a deployment, with its period."""
    body: dict[str, JsonValue] = {
        "id": str(ident(number)),
        "deployment": str(deployment),
        "period": str(to_column(period)),
        "label": f"CARD{number:02d}",
    }
    return record(world, "Card", body, 0)


def failure(world: RegisterWorld, number: int, kind: CardProblem) -> Record:
    """Make the CardFailure record of card «number»."""
    body: dict[str, JsonValue] = {
        "id": str(ident(9000 + number)),
        "card": str(ident(number)),
        "kind": kind.value,
        "reason": "The card fell into a stream.",
    }
    return record(world, "CardFailure", body, 0)


def _latest_body(world: RegisterWorld, deployment: DeploymentId) -> dict[str, JsonValue]:
    """Give the body of the latest Deployment record that this computer made of a deployment."""
    latest = [
        r
        for r in world.outbox.waiting.made
        if r.type == "Deployment" and r.body["id"] == str(deployment)
    ][-1]
    return dict(latest.body)


def ingested(world: RegisterWorld, deployment: DeploymentId, minute: int = 0) -> Record:
    """Make a Deployment record that leaves a deployment Ingested, as a retrieval's import does."""
    body = {**_latest_body(world, deployment), "state": DeploymentState.INGESTED.value}
    return record(world, "Deployment", body, minute)


def station_corrected(
    world: RegisterWorld, deployment: DeploymentId, station: StationId, minute: int
) -> Record:
    """Make a Deployment record that corrects a deployment's station, as update_deployment does."""
    body = {**_latest_body(world, deployment), "station": str(station)}
    return record(world, "Deployment", body, minute)


def hand(world: RegisterWorld, *records: Record) -> None:
    """Hand records to the subscriber as waiting records of this computer."""
    world.outbox.append(*records)


def land(world: RegisterWorld, *records: Record, first_minute: int = 0) -> None:
    """Land records as arrivals, one minute apart in the given order, and catch the bus up."""
    world.outbox.waiting.history.land(
        *[arrival(r, first_minute + m) for m, r in enumerate(records)]
    )
    world.outbox.bus.catch_up()


def arrive(
    world: RegisterWorld, *records: Record, minute: int, verdict: Verdict = Verdict.COUNTS
) -> None:
    """Land records as one file whose stamp is a minute of the test's own acts, then catch up."""
    # ``arrival`` counts from the start of the bus's fake clock, so the minute moves to that scale.
    offset = (NOW - START) // dt.timedelta(minutes=1)
    world.outbox.waiting.history.land(*[arrival(r, offset + minute, verdict) for r in records])
    world.outbox.bus.catch_up()


def arrive_waiting(world: RegisterWorld, *, minute: int) -> None:
    """Land every record that this computer made and that still waits, as one file.

    In a running PACHA, the stations, the deployments and the photos arrived long before the acts
    that a test lands. The bus hands each waiting record again after every catch-up, and a waiting
    Station record derives its protection again. A scene that leaves it waiting therefore hides an
    act that should derive the protection itself and does not.
    """
    arrive(world, *world.outbox.waiting.records(), minute=minute)


def marked_list(world: RegisterWorld) -> tuple[Record, ...]:
    """Make the records of the scene's two species and of the version that marks the paca."""
    return listed(world, PACA), listed(world, DEER), rule_version(world, 1, PACA)


def state_of(world: RegisterWorld, deployment: DeploymentId) -> DeploymentState:
    """Give a deployment's state as its row keeps it."""
    (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(deployment))
    return DeploymentState(row.state)


def protected_since(world: RegisterWorld, station: StationId) -> dt.datetime | None:
    """Give the moment from which a station counts as protected, or None."""
    (row,) = world.rows(StationRow, StationRow.id == str(station))
    return None if row.protected_since is None else dt.datetime.fromisoformat(row.protected_since)


@dataclasses.dataclass(frozen=True)
class Scene:
    """Two deployments at two stations, «ST22» and «ST23», in one world whose rule marks the paca.

    Attributes:
        world: The world.
        first: The deployment at ST22.
        second: The deployment at ST23.
        marks: The records of the two species and of version 2 of the rule, which arrived before
            any act of a test, so that a reader of the same history lands them too.
    """

    world: RegisterWorld
    first: DeploymentId
    second: DeploymentId
    marks: tuple[Record, ...]

    @classmethod
    @contextlib.contextmanager
    def open(cls, folder: Path, *, marked: bool = True) -> Iterator["Scene"]:
        """Open a world with the two deployments; a with block closes it.

        Args:
            folder: A folder of the test's own.
            marked: Whether version 2 of the rule arrived; without it, version 1 still rules.

        Yields:
            The scene.
        """
        with RegisterWorld.open(folder) as world:
            survey = frozenset({world.survey()})
            first = world.place(new_deployment(world.camera("CAM 207"), survey))
            ridge = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
            second = world.place(new_deployment(world.camera("CAM 216"), survey, place=ridge))
            marks = marked_list(world) if marked else marked_list(world)[:2]
            arrive(world, *marks, minute=BEFORE_THE_ACTS)
            yield cls(world, first, second, marks)
