"""The contract binding of sign_up: it arranges the founder's computer and the computer of a guest.

The binding opens two computers of one organisation over one fake cloud store: the founder's, and
a second one that holds the founder's records, as the computer of a person who signs up does. A
clause that needs a recorded person has the founder record her first, and a clause for a login in
use signs up on the founder's own computer. The binding never calls the operation: the contract
test does (D-1047).
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.dtos import SignUpRequest
from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, StorageAccountId
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import DETAILS, FoundingWorld
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    add_person,
    deliver,
    founded_world,
    joining_world,
    sign_up_request,
)

type Reading = Callable[["_SigningUp", SignUpRequest, PersonId], bool]

_NEW_ACCOUNT = StorageAccountId("lena.arce@example.org")
_CHOSEN = InterfaceLanguage.SPANISH


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer and the computer of a guest, for one arranged state.

    Args:
        folder: The folder of the state; each computer's folder lies inside it.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    for name in ("founder", "guest"):
        (folder / name).mkdir(parents=True, exist_ok=True)
    with (
        founded_world(folder / "founder") as (founder, coordinator),
        joining_world(folder / "guest", founder) as guest,
    ):
        yield _SigningUp(founder, coordinator, guest)


class _SigningUp:
    """The world of one guest who signs up, as the contract test reads it."""

    def __init__(self, founder: FoundingWorld, coordinator: PersonId, guest: FoundingWorld) -> None:
        self._founder = founder
        self._coordinator = coordinator
        self._guest = guest
        self._recorded: PersonId | None = None

    def arrange(self, clause: Clause) -> Call:
        """Give the call that realises the clause, after the state that the clause needs."""
        organisation = _organisation(self._guest)
        match clause.identifier:
            case "Q5" | "Q6":
                # A coordinator recorded her first, so her own computer finds her by the
                # fingerprint in her file (D-770).
                self._recorded = add_person(self._founder, self._coordinator, IRIS)
                deliver(self._founder, self._guest)
                call = (self._guest.service, IRIS_ACCOUNT, sign_up_request(organisation))
            case "X1":
                taken = sign_up_request(organisation, display_name=DETAILS.display_name)
                call = (self._guest.service, _NEW_ACCOUNT, taken)
            case "X2":
                # The founder's computer holds her key, so another person cannot use its login. The
                # login holds the account that signs up, so only the people half of UC-44 E7 can
                # refuse; the unit tests of sign_up test the account half on its own.
                self._founder.secrets.keep_login_account(_NEW_ACCOUNT)
                request = sign_up_request(
                    organisation, full_name="Lena Arce", display_name="Lena A."
                )
                call = (self._founder.service, _NEW_ACCOUNT, request)
            case _:
                request = sign_up_request(
                    organisation, full_name="Lena Arce", display_name="Lena A."
                )
                call = (self._guest.service, _NEW_ACCOUNT, request)
        service, account, request = call
        return Call(service, {"storage_account": account, "request": request})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        request = call.arguments["request"]
        assert isinstance(request, SignUpRequest)
        match precondition.identifier:
            case "P1":
                return True  # The storage confirmed the account before step 2 (UC-44 main.2).
            case "P2":
                return request.organisation == _organisation(self._guest)
            case "P3":
                names = bool(request.full_name) and bool(request.display_name)
                return names and request.commitment_accepted
        message = f"sign_up has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition in the state after the call, from the guest's own rows."""
        del result  # The operation returns nothing, and the world holds what it did.
        request = call.arguments["request"]
        assert isinstance(request, SignUpRequest)
        person = self._signed_up_person(request)
        return person is not None and _POSTCONDITIONS[clause.identifier](self, request, person)

    def snapshot(self) -> bytes:
        """Digest the guest's file, the waiting records, the cloud store and the secure store."""
        return self._guest.snapshot() + self._founder.snapshot()

    def _signed_up_person(self, request: SignUpRequest) -> PersonId | None:
        """Find the person whose display name is the one that the request wrote."""
        row = self._guest.own.connection.execute(
            'SELECT "id" FROM "person" WHERE "display_name" = ?', (request.display_name,)
        ).fetchone()
        return None if row is None else PersonId(UUID(row[0]))

    def column(self, person: PersonId, column: str) -> object:
        """Read one column of a person's row in the guest's file."""
        # The column names come from this file, never from outside.
        sql = f'SELECT "{column}" FROM "person" WHERE "id" = ?'  # noqa: S608  # nosec B608  # Fixed names only.
        return self._guest.own.connection.execute(sql, (str(person),)).fetchone()[0]

    def key_rows(self, person: PersonId) -> list[tuple[str]]:
        """List the computer keys registered under a person in the guest's file."""
        rows = self._guest.own.connection.execute(
            'SELECT "computer_key" FROM "computer_key" WHERE "person" = ?', (str(person),)
        ).fetchall()
        return [(row[0],) for row in rows]

    def holds_key_of(self, key: str) -> bool:
        """Tell whether the guest's secure store holds a key."""
        return key in self._guest.secrets.private_keys


def _organisation(world: FoundingWorld) -> OrganisationId:
    with world.own.transaction() as connection:
        found = MembershipRows(connection).organisation()
    assert found is not None
    return OrganisationId(found.id)


def _is_a_new_person_with_her_full_name(
    world: _SigningUp, request: SignUpRequest, person: PersonId
) -> bool:
    return (
        person != world._coordinator  # noqa: SLF001  # pylint: disable=protected-access  # The binding reads its own world.
        and world.column(person, "full_name") == request.full_name
    )


def _belongs_to_the_organisation(
    world: _SigningUp, request: SignUpRequest, person: PersonId
) -> bool:
    return world.column(person, "organisation") == str(request.organisation)


def _has_registered_a_key_of_this_computer(
    world: _SigningUp, request: SignUpRequest, person: PersonId
) -> bool:
    del request
    keys = world.key_rows(person)
    return len(keys) == 1 and world.holds_key_of(keys[0][0])


def _speaks_the_language_she_chose(
    world: _SigningUp, request: SignUpRequest, person: PersonId
) -> bool:
    return world.column(person, "language") == request.language.value == _CHOSEN.value


def _has_the_display_name_she_wrote(
    world: _SigningUp, request: SignUpRequest, person: PersonId
) -> bool:
    return world.column(person, "display_name") == request.display_name


_POSTCONDITIONS: dict[str, Reading] = {
    "Q1": _is_a_new_person_with_her_full_name,
    "Q2": _is_a_new_person_with_her_full_name,
    "Q3": _speaks_the_language_she_chose,
    "Q4": _belongs_to_the_organisation,
    "Q5": _has_the_display_name_she_wrote,
    "Q6": _speaks_the_language_she_chose,
    "Q7": _has_registered_a_key_of_this_computer,
}
