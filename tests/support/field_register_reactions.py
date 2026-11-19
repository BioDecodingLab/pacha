"""Records of Media and Annotation that the Field register's reactions read, made by tests.

Each helper makes one record of another module's type, with the keys that the reaction reads and
a time of the test's choice, so that a test sets the order of the acts (D-371). The bodies hold
only invented identifiers.
"""

import contextlib
import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

from pydantic import JsonValue

from pacha.field_register.tables import DeploymentRow, StationRow
from pacha.shared_kernel.dtos import NewStation
from pacha.shared_kernel.enumerations import CardProblem, DeploymentState, FileState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import DeploymentId, StationId
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.values import Interval
from tests.support.bus import arrival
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


def sighting(
    world: RegisterWorld, sequence: int, minute: int, *, kind: str = "Answer", sensitive: int = 1
) -> Record:
    """Make an Answer or a Proposal on sequence «sequence», naming a sensitive species or not."""
    body: dict[str, JsonValue] = {
        "id": str(ident(5000 + minute)),
        "sequence": str(ident(sequence)),
        "names_sensitive_species": sensitive,
    }
    return record(world, kind, body, minute)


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
    """Two deployments at two stations, «ST22» and «ST23», in one world.

    Attributes:
        world: The world.
        first: The deployment at ST22.
        second: The deployment at ST23.
    """

    world: RegisterWorld
    first: DeploymentId
    second: DeploymentId

    @classmethod
    @contextlib.contextmanager
    def open(cls, folder: Path) -> Iterator["Scene"]:
        """Open a world with the two deployments; a with block closes it.

        Args:
            folder: A folder of the test's own.

        Yields:
            The scene.
        """
        with RegisterWorld.open(folder) as world:
            survey = frozenset({world.survey()})
            first = world.place(new_deployment(world.camera("CAM 207"), survey))
            ridge = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
            second = world.place(new_deployment(world.camera("CAM 216"), survey, place=ridge))
            yield cls(world, first, second)
