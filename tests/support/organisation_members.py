"""People of an invented organisation, each at a running core of their own.

A test of several computers needs the same start: a coordinator founds the organisation on the
network drive, and members sign up on computers of their own and receive a role each. Every act
goes through the local API, and every record travels through the shared folder with two notary
stamps, so no helper writes a record itself (UC-44, UC-36, UC-10, D-1047).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

from pacha.shared_kernel import dtos, enumerations
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.domain import folder_name_of
from tests.support.journey_core import PLACE_NAME
from tests.support.network_drive import PASSWORD
from tests.support.running_cores import Computer, Computers

ORGANISATION_NAME: Final = "Ridge Trust"
"""The invented organisation that the founder's computer founds."""

NOTARY_LISTINGS: Final = 40
"""How often a test lists each notary for ``playing``.

A core rests a listed notary for 15 s after it asks it. A journey sends files faster, because each
act that needs the cloud store goes up in a file of its own (UC-01 E6).
"""


def organisation_folder(folder: Path, organisation: str = ORGANISATION_NAME) -> Path:
    """Give the organisation's folder on the drive, which holds its shared folder and the others.

    Args:
        folder: The test's own folder, which ``playing`` took.
        organisation: The name under which the organisation was founded.

    Returns:
        The folder.
    """
    return folder / "drive" / PLACE_NAME / folder_name_of(organisation)


class Caller(Protocol):
    """A person signed in on a core, whichever way their calls reach its local API.

    A step that only calls operations takes a ``Caller``, so a test also walks the step on a core
    of its own process, which has no port.
    """

    @property
    def person(self) -> PersonId:
        """The person."""

    def call(self, operation: str, **arguments: object) -> object:
        """Call an operation as this person.

        Args:
            operation: The catalog's name of the operation.
            **arguments: Each parameter of the operation, as the service's own type.

        Returns:
            The operation's result, or None for a command.
        """


@dataclass(frozen=True, slots=True)
class Member:
    """A person of the organisation, at their own computer.

    Attributes:
        computer: The running core that the person signed in on.
        person: The person.
    """

    computer: Computer
    person: PersonId

    def call(self, operation: str, **arguments: object) -> object:
        """Call an operation on this person's computer.

        Args:
            operation: The catalog's name of the operation.
            **arguments: Each parameter of the operation, as the service's own type.

        Returns:
            The operation's result, or None for a command.
        """
        return self.computer.call(operation, **arguments)

    def synchronise(self) -> None:
        """Send this computer's waiting records and receive the others' (UC-10)."""
        self.call(
            "synchronise",
            member=self.person,
            trigger=enumerations.SynchronisationTrigger.CONNECTION_RETURNED,
            scope=enumerations.SynchronisationScope.RECORDS_AND_MEDIA,
        )


def found_organisation(computers: Computers) -> Member:
    """Found the organisation on the network drive and send its founding record (UC-44 V1).

    Args:
        computers: The test's computers, to which this adds ``office``.

    Returns:
        The founder, a coordinator, at ``office``.
    """
    return found_at(computers.start("office"))


def found_at(office: Computer) -> Member:
    """Found the organisation at a core that runs already, and send its founding record.

    Args:
        office: The founder's computer, which belongs to no organisation yet.

    Returns:
        The founder, a coordinator, at that computer.
    """
    access = dtos.StorageAccess(
        storage=enumerations.StorageKind.NETWORK_DRIVE,
        client=None,
        account=None,
        login=dtos.NetworkDriveLogin(user_name="oficina", password=PASSWORD),
    )
    places = office.call("list_storage_places", access=access)
    assert isinstance(places, list)
    place = next(found.place for found in places if Path(found.name).name == PLACE_NAME)
    office.call(
        "found_organisation",
        founder=access,
        place=place,
        details=dtos.FoundingDetails(
            organisation_name=ORGANISATION_NAME,
            full_name="Greta Invented",
            display_name="Greta I.",
            contact="greta@example.org",
        ),
    )
    signed_in = office.call("get_signed_in_person")
    assert isinstance(signed_in, dtos.SignedInPerson)
    founder = Member(office, signed_in.person)
    founder.synchronise()
    return founder


def sign_up_members(
    computers: Computers,
    founder: Member,
    folder: Path,
    roles: Mapping[str, enumerations.Role],
    *,
    organisation: str = ORGANISATION_NAME,
) -> dict[str, Member]:
    """Sign up each member on a computer of their own and give each a role (UC-44, UC-36).

    Args:
        computers: The test's computers, to which this adds one for each member.
        founder: The coordinator who countersigns each key and grants each role.
        folder: The test's own folder, which ``playing`` took.
        roles: The role of each member, by the name of the member's computer.
        organisation: The name under which the organisation was founded.

    Returns:
        Each member by that name, whose computer holds the role already.
    """
    shared = organisation_folder(folder, organisation)
    members = {
        name: sign_up(computers.start(name), f"{name.title()} Invented", shared) for name in roles
    }
    founder.synchronise()
    office = founder.call("get_signed_in_person")
    assert isinstance(office, dtos.SignedInPerson)
    for member in members.values():
        signed_in = member.call("get_signed_in_person")
        assert isinstance(signed_in, dtos.SignedInPerson)
        founder.call(
            "countersign_key_registration",
            coordinator_computer=office.this_computer,
            computer_key=signed_in.this_computer,
        )
    founder.synchronise()
    for name, member in members.items():
        grant_roles(founder, member.person, (roles[name],))
    founder.synchronise()
    for name, member in members.items():
        member.synchronise()
        signed_in = member.call("get_signed_in_person")
        assert isinstance(signed_in, dtos.SignedInPerson)
        assert signed_in.roles == {roles[name]}
    return members


def grant_roles(founder: Caller, person: PersonId, roles: Sequence[enumerations.Role]) -> None:
    """Give a person roles that end on no date (UC-36).

    Args:
        founder: The coordinator who grants them, on a computer that already knows the person.
        person: The person who receives the roles.
        roles: The roles.
    """
    founder.call(
        "update_person",
        coordinator=founder.person,
        person=person,
        changes=dtos.PersonChanges(
            roles_to_grant=tuple(
                dtos.RoleGrantData(
                    role=role,
                    ends_on=None,
                    specialty=frozenset(),
                    escalation_days=None,
                    review_batch_days=None,
                )
                for role in roles
            ),
            roles_to_remove=frozenset(),
            specialty=None,
            status=None,
        ),
    )


def sign_up(computer: Computer, full_name: str, shared: Path) -> Member:
    """Sign a person up with the folder of the organisation on the drive (UC-44 V4).

    Args:
        computer: Her own computer, on which nobody signed up yet.
        full_name: The full name that she writes; her display name is its first word and «I.».
        shared: The organisation's folder, as ``organisation_folder`` gives it.

    Returns:
        The person, who awaits a role.
    """
    found = computer.call("get_organisation_in_folder", drive_folder=shared.as_posix())
    assert isinstance(found, dtos.OrganisationFound)
    computer.call(
        "sign_up",
        storage_account=None,
        request=dtos.SignUpRequest(
            organisation=found.organisation,
            full_name=full_name,
            display_name=f"{full_name.split(maxsplit=1)[0]} I.",
            language=enumerations.InterfaceLanguage.SPANISH,
            commitment_accepted=True,
            credentials=None,
        ),
    )
    signed_in = computer.call("get_signed_in_person")
    assert isinstance(signed_in, dtos.SignedInPerson)
    return Member(computer, signed_in.person)
