"""The scene that the contract bindings of the people queries share (UC-36).

The founder, a coordinator, records Nuno Paredes as an annotator and an expert, sets him inactive,
and records Selma Ortiz, whom she then deletes. The founding record and Nuno's inactive status
arrived, so the founder's computer synchronised once and Nuno's access changed once. Each
binding names its arguments, the readings of its preconditions and the reading of its result
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share this scene.

import datetime as dt
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from uuid import UUID

from pacha.shared_kernel.dtos import BackupHeld
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.identifiers import BackupPlaceId, ComputerId, ComputerKeyId, PersonId
from pacha.synchronisation.records import FOUNDING_RECORD
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import SHARED, FoundingWorld, waiting_records
from tests.support.people import (
    NUNO,
    SELMA,
    add_person,
    founded_world,
    keep_arrived,
    key_of,
    person_row,
    set_inactive,
)

BACKUP: Final = BackupHeld(
    backup=BackupPlaceId(UUID("0193a5f0-7c11-7000-8000-00000000b4c1")),
    place="DISCO-B",
    holds="photos and person files",
    backed_up_on=dt.date(2026, 10, 21),
)
"""An invented backup disk that still holds Nuno's person files (D-958)."""


@dataclass(frozen=True)
class Scene:
    """The people and the computer of the scene.

    Attributes:
        founder: The coordinator who acts.
        nuno: An inactive annotator and expert, whose inactive status arrived.
        selma: A person whom the founder deleted.
        computer: The founder's computer.
        key: The key of the founder's computer.
    """

    founder: PersonId
    nuno: PersonId
    selma: PersonId
    computer: ComputerId
    key: ComputerKeyId


type Arguments = Callable[[Scene], Mapping[str, object]]
type Reading = Callable[[FoundingWorld, Scene, Mapping[str, object]], bool]
type ResultReading = Callable[[FoundingWorld, Scene, Mapping[str, object], object], bool]


def arrange(world: FoundingWorld, founder: PersonId) -> Scene:
    """Arrange the scene on the founder's computer.

    Args:
        world: The founder's computer, with the organisation founded.
        founder: The founder.

    Returns:
        The scene.
    """
    keep_arrived(world.own, waiting_records(world)[FOUNDING_RECORD])
    nuno = add_person(world, founder, NUNO)
    set_inactive(world, founder, nuno)
    (inactive,) = [
        record
        for record in world.outbox.records_for(SHARED)
        if record.body.get("status") == PersonStatus.INACTIVE.value
    ]
    keep_arrived(world.own, inactive)
    world.activity.backups[nuno] = [BACKUP]
    selma = add_person(world, founder, SELMA)
    world.service.delete_person(founder, selma)
    key = key_of(world, founder)
    return Scene(founder, nuno, selma, key.computer, key.computer_key)


def exists(parameter: str) -> Reading:
    """Read that the person an argument names has a row of her own."""
    return lambda world, _scene, arguments: (
        person_row(world, PersonId(UUID(str(arguments[parameter])))) is not None
    )


def coordinator(parameter: str) -> Reading:
    """Read that the person an argument names holds the coordinator role in force."""

    def reading(world: FoundingWorld, _scene: Scene, arguments: Mapping[str, object]) -> bool:
        person = PersonId(UUID(str(arguments[parameter])))
        with world.own.transaction() as connection:
            roles = MembershipRows(connection).roles_in_force(person, world.clock.now())
        return Role.COORDINATOR in roles

    return reading


def key_registered(parameter: str) -> Reading:
    """Read that the key an argument names is registered in the module's file."""

    def reading(world: FoundingWorld, _scene: Scene, arguments: Mapping[str, object]) -> bool:
        row = world.own.connection.execute(
            'SELECT 1 FROM "computer_key" WHERE "computer_key" = ?', (arguments[parameter],)
        ).fetchone()
        return row is not None

    return reading


@contextmanager
def open_people_world(
    folder: Path,
    arguments: Arguments,
    preconditions: Mapping[str, Reading],
    result: ResultReading,
) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene, for one query's contract test.

    Args:
        folder: The folder of the state.
        arguments: Gives the arguments of the call from the scene.
        preconditions: Reads each precondition by its code.
        result: Reads the result.

    Yields:
        The world.
    """
    with founded_world(folder) as (world, founder):
        yield _PeopleWorld(world, arrange(world, founder), arguments, preconditions, result)


class _PeopleWorld:
    """One computer with the scene, as the contract test of one query reads it."""

    def __init__(
        self,
        world: FoundingWorld,
        scene: Scene,
        arguments: Arguments,
        preconditions: Mapping[str, Reading],
        result: ResultReading,
    ) -> None:
        self._world = world
        self._scene = scene
        self._arguments = arguments
        self._preconditions = preconditions
        self._result = result

    def arrange(self, clause: Clause) -> Call:
        """Give the call; a query's clauses all take the scene as it is."""
        del clause  # The scene holds every precondition of the people queries.
        return Call(self._world.service, self._arguments(self._scene))

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the scene, before the call."""
        reading = self._preconditions[precondition.identifier]
        return reading(self._world, self._scene, call.arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result clause after the call."""
        assert clause.identifier == "R", f"a query has no postcondition {clause.identifier}"
        return self._result(self._world, self._scene, call.arguments, result)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()
