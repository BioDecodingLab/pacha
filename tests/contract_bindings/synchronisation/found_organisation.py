"""The contract binding of found_organisation: it arranges a founding and reads each clause.

The binding composes the service over the fakes of tests/support/founding.py and reads the real
rows of the module's file, the waiting records and the fake cloud store. The binding never calls
the operation: the contract test does (D-1047).
"""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.dtos import FoundingDetails, StorageAccess, StoragePlace
from pacha.shared_kernel.enumerations import InterfaceLanguage, PlaceKind, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.synchronisation.domain import Organisation, folder_name_of
from pacha.synchronisation.records import FOUNDING_RECORD, FoundingBody, read_body
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import DETAILS, PLACE, SHARED, FoundingWorld, access, founding_world

type Row = tuple[object, ...]
type Reading = Callable[[FoundingWorld], bool]


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer that has founded nothing yet, in the folder of one arranged state.

    Args:
        folder: The folder of the state; it holds the module's file and the outbox's file.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founding_world(folder) as world:
        yield _Founding(world)


class _Founding:
    """The world of one founding, as the contract test reads it."""

    def __init__(self, world: FoundingWorld) -> None:
        self._world = world
        # The storage's confirmed accounts and offered places, which P1 and P2 name; the fake
        # storage keeps neither, so the world states them.
        self._founder = access()
        self._places = [StoragePlace(place=PLACE, name="Mi unidad", kind=PlaceKind.OWN_DRIVE)]

    def arrange(self, clause: Clause) -> Call:
        """Give the call of a founder who brought a client, which every guard admits."""
        del clause  # With a client, every guard holds, and the contract has no exception.
        arguments = {"founder": self._founder, "place": PLACE, "details": DETAILS}
        return Call(self._world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        founder = call.arguments["founder"]
        details = call.arguments["details"]
        assert isinstance(founder, StorageAccess)
        assert isinstance(details, FoundingDetails)
        match precondition.identifier:
            case "P1":
                return founder.account is None or founder.account == self._founder.account
            case "P2":
                return any(place.place == call.arguments["place"] for place in self._places)
            case "P3":
                names = (details.organisation_name, details.full_name, details.display_name)
                return all(names)
            case "P4":
                folder = f"{call.arguments['place']}/{folder_name_of(details.organisation_name)}"
                return folder not in self._world.cloud.folders
        message = f"found_organisation has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition in the state after the call, from the module's own rows."""
        del call, result  # The operation returns nothing, and the world holds what it did.
        return _POSTCONDITIONS[clause.identifier](self._world)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()


def _row(world: FoundingWorld, sql: str) -> Row | None:
    row: Row | None = world.own.connection.execute(sql).fetchone()
    return row


def _organisation(world: FoundingWorld) -> Row | None:
    return _row(world, 'SELECT "id", "name" FROM "organisation"')


def _person(world: FoundingWorld) -> Row | None:
    # Columns: id, full name, contact, display name, language, organisation.
    return _row(
        world,
        'SELECT "id", "full_name", "contact", "display_name", "language", "organisation"'
        ' FROM "person"',
    )


def _grant(world: FoundingWorld) -> Row | None:
    return _row(world, 'SELECT "role", "validity", "person" FROM "role_grant"')


def _founding_body(world: FoundingWorld) -> FoundingBody | None:
    for record in world.outbox.records_for(SHARED):
        if record.type == FOUNDING_RECORD:
            return read_body(FoundingBody, record)
    return None


def _starts_with_its_settings(world: FoundingWorld) -> bool:
    row = _row(world, 'SELECT * FROM "organisation"')
    if row is None:
        return False
    names = [
        column[1] for column in world.own.connection.execute('PRAGMA table_info("organisation")')
    ]
    stored = dict(zip(names, row, strict=True))
    fresh = Organisation(OrganisationId(UUID(str(stored["id"]))), DETAILS.organisation_name)
    return all(stored[name] == to_column(getattr(fresh, name)) for name in names if name != "id")


def _is_named(world: FoundingWorld) -> bool:
    row = _organisation(world)
    folder = f"{PLACE}/{folder_name_of(DETAILS.organisation_name)}"
    return row is not None and row[1] == DETAILS.organisation_name and folder in world.cloud.folders


def _person_has(index: int, attribute: str) -> Reading:
    def reading(world: FoundingWorld) -> bool:
        row = _person(world)
        return row is not None and row[index] == getattr(DETAILS, attribute)

    return reading


def _speaks_the_computers_language(world: FoundingWorld) -> bool:
    row = _person(world)
    return row is not None and row[4] == InterfaceLanguage.ENGLISH.value


def _belongs_to_the_organisation(world: FoundingWorld) -> bool:
    person, organisation = _person(world), _organisation(world)
    return person is not None and organisation is not None and person[5] == organisation[0]


def _is_coordinator(world: FoundingWorld) -> bool:
    grant = _grant(world)
    return grant is not None and grant[0] == Role.COORDINATOR.value


def _is_valid_from_now_with_no_end(world: FoundingWorld) -> bool:
    grant = _grant(world)
    start = world.clock.current.isoformat(timespec="microseconds")
    return grant is not None and json.loads(str(grant[1])) == {"end": None, "start": start}


def _belongs_to_the_founder(world: FoundingWorld) -> bool:
    grant, person = _grant(world), _person(world)
    return grant is not None and person is not None and grant[2] == person[0]


def _key_is_registered(world: FoundingWorld) -> bool:
    key = _row(world, 'SELECT "person", "computer_key" FROM "computer_key"')
    person, body = _person(world), _founding_body(world)
    return (
        key is not None
        and person is not None
        and body is not None
        and key[0] == person[0]
        and key[1] == body.computer_key
        and body.computer_key in world.secrets.private_keys
    )


def _spare_key_exists(world: FoundingWorld) -> bool:
    spare, person = _row(world, 'SELECT "person" FROM "spare_key"'), _person(world)
    return spare is not None and person is not None and spare[0] == person[0]


def _founding_record_names_her_by_identifier(world: FoundingWorld) -> bool:
    founding = _row(world, 'SELECT "organisation", "computer_key" FROM "founding_record"')
    organisation, person, body = _organisation(world), _person(world), _founding_body(world)
    return (
        founding is not None
        and organisation is not None
        and person is not None
        and body is not None
        and founding[0] == organisation[0] == str(body.organisation)
        and founding[1] == body.computer_key
        and str(body.coordinator) == person[0]
    )


def _founding_record_carries_the_client(world: FoundingWorld) -> bool:
    founding = _row(world, 'SELECT "client" FROM "founding_record"')
    client = _row(world, 'SELECT "client_id" FROM "storage_client"')
    brought = access().client
    assert brought is not None
    return (
        founding is not None
        and client is not None
        and founding[0] == client[0] == brought.client_id
    )


def _join_code_exists(world: FoundingWorld) -> bool:
    code, organisation = _row(world, 'SELECT "organisation" FROM "join_code"'), _organisation(world)
    return code is not None and organisation is not None and code[0] == organisation[0]


_POSTCONDITIONS: dict[str, Reading] = {
    "Q1": _starts_with_its_settings,
    "Q2": _is_named,
    "Q5": lambda world: _person(world) is not None,
    "Q6": _person_has(1, "full_name"),
    "Q7": _person_has(2, "contact"),
    "Q8": _person_has(3, "display_name"),
    "Q9": _speaks_the_computers_language,
    "Q10": _belongs_to_the_organisation,
    "Q11": lambda world: _grant(world) is not None,
    "Q12": _is_coordinator,
    "Q13": _is_valid_from_now_with_no_end,
    "Q14": _belongs_to_the_founder,
    "Q15": _key_is_registered,
    "Q16": _spare_key_exists,
    "Q17": _founding_record_names_her_by_identifier,
    "Q18": _founding_record_carries_the_client,
    "Q19": _join_code_exists,
}
