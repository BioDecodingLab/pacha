"""get_signed_in_person over the real SQLite file and the fakes behind it.

Each test arranges one computer, or a founder's computer and one or two guests' computers that
share one fake cloud store, and asks each computer's service who uses PACHA there. The expected
answer comes from the rows and the fake secure store, never from the operation (D-1047, D-1119).
"""

from pathlib import Path

from pacha.shared_kernel.dtos import SignedInPerson
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.synchronisation.store import MembershipRows
from tests.support.founding import DETAILS, PLACE, FoundingWorld, access, founding_world
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    LENA_ACCOUNT,
    add_person,
    deliver,
    founded_world,
    founder_of,
    joining_world,
    organisation_of,
    person_ids,
    set_inactive,
    sign_up_request,
)


def _two_computers(tmp_path: Path) -> tuple[Path, Path]:
    founder, guest = tmp_path / "founder", tmp_path / "guest"
    founder.mkdir()
    guest.mkdir()
    return founder, guest


def _key_held(world: FoundingWorld, person: PersonId) -> ComputerKeyId:
    """Read the one key of a person whose private part the computer's secure store keeps."""
    with world.own.transaction() as connection:
        keys = MembershipRows(connection).keys_of(person)
    (held,) = [key for key in keys if key in world.secrets.private_keys]
    return held


def _expected(
    world: FoundingWorld, person: PersonId, display_name: str, roles: frozenset[Role]
) -> SignedInPerson:
    return SignedInPerson(
        organisation=organisation_of(world),
        organisation_name=DETAILS.organisation_name,
        person=person,
        display_name=display_name,
        roles=roles,
        this_computer=_key_held(world, person),
    )


def test_nobody_uses_pacha_on_a_computer_before_a_founding_or_a_sign_up(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        signed_in = world.service.get_signed_in_person()

    assert signed_in is None


def test_the_founder_uses_pacha_on_the_computer_that_founded(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        signed_in = world.service.get_signed_in_person()

        assert signed_in == _expected(
            world, founder, DETAILS.display_name, frozenset({Role.COORDINATOR})
        )


def test_the_founder_on_a_network_drive_is_the_one_person_whose_key_the_login_holds(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        # A network drive has no accounts, so the login keeps none (D-812).
        world.service.found_organisation(access(with_client=False), PLACE, DETAILS)
        founder = founder_of(world)

        signed_in = world.service.get_signed_in_person()

        assert world.secrets.login_account() is None
        assert signed_in == _expected(
            world, founder, DETAILS.display_name, frozenset({Role.COORDINATOR})
        )


def test_a_member_uses_pacha_on_her_computer_after_her_sign_up_with_her_roles(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _two_computers(tmp_path)
    with founded_world(founder_folder) as (founder, coordinator):
        iris = add_person(founder, coordinator, IRIS)
        with joining_world(guest_folder, founder) as guest:
            guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(guest)))

            signed_in = guest.service.get_signed_in_person()

            assert signed_in == _expected(guest, iris, "Iris C.", IRIS.roles)


def test_a_member_with_a_key_on_two_computers_gets_on_each_the_key_its_secure_store_holds(
    tmp_path: Path,
) -> None:
    founder_folder, laptop_folder = _two_computers(tmp_path)
    desk_folder = tmp_path / "desk"
    desk_folder.mkdir()
    with founded_world(founder_folder) as (founder, coordinator):
        iris = add_person(founder, coordinator, IRIS)
        with (
            joining_world(laptop_folder, founder) as laptop,
            joining_world(desk_folder, founder) as desk,
        ):
            # A person keeps one key on each of her computers (D-885, UC-44), and each computer's
            # rows list both keys once the records of the other computer arrive.
            laptop.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(laptop)))
            deliver(laptop, desk)
            desk.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(desk)))
            deliver(desk, laptop)

            on_laptop = laptop.service.get_signed_in_person()
            on_desk = desk.service.get_signed_in_person()

            with laptop.own.transaction() as connection:
                assert len(MembershipRows(connection).keys_of(iris)) == 2
            assert _key_held(laptop, iris) != _key_held(desk, iris)
            assert on_laptop == _expected(laptop, iris, "Iris C.", IRIS.roles)
            assert on_desk == _expected(desk, iris, "Iris C.", IRIS.roles)


def test_a_member_awaiting_a_role_uses_pacha_with_no_role(tmp_path: Path) -> None:
    founder_folder, guest_folder = _two_computers(tmp_path)
    with (
        founded_world(founder_folder) as (founder, coordinator),
        joining_world(guest_folder, founder) as guest,
    ):
        request = sign_up_request(
            organisation_of(guest), full_name="Lena Arce", display_name="Lena A."
        )
        guest.service.sign_up(LENA_ACCOUNT, request)
        (lena,) = [person for person in person_ids(guest) if person != coordinator]

        signed_in = guest.service.get_signed_in_person()

        assert signed_in == _expected(guest, lena, "Lena A.", frozenset())


def test_a_login_whose_account_names_nobody_in_the_organisation_has_no_person(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _two_computers(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _coordinator),
        joining_world(guest_folder, founder) as guest,
    ):
        # The guest's computer holds the organisation's records and an account from another
        # organisation, and she has not signed up here yet (UC-44 main.2).
        guest.secrets.keep_login_account(LENA_ACCOUNT)

        signed_in = guest.service.get_signed_in_person()

    assert signed_in is None


def test_a_login_whose_account_names_someone_without_a_key_here_has_no_person(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        # The founder typed the contact of a person she recorded, so this computer's rows match
        # that account, while the secure store holds only the founder's key.
        add_person(world, coordinator, IRIS)
        world.secrets.keep_login_account(IRIS_ACCOUNT)

        signed_in = world.service.get_signed_in_person()

    assert signed_in is None


def test_a_storage_sign_in_that_lapses_leaves_the_person_who_uses_pacha(tmp_path: Path) -> None:
    founder_folder, guest_folder = _two_computers(tmp_path)
    with founded_world(founder_folder) as (founder, coordinator):
        iris = add_person(founder, coordinator, IRIS)
        with joining_world(guest_folder, founder) as guest:
            guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(guest)))
            # The storage ends a sign-in left unused, and then answers no call of this login
            # (UC-44 post, D-933).
            guest.cloud.unreachable = True
            guest.console.storage_answers = False

            signed_in = guest.service.get_signed_in_person()

            assert signed_in == _expected(guest, iris, "Iris C.", IRIS.roles)


def test_a_member_whom_a_coordinator_anonymised_no_longer_uses_pacha(tmp_path: Path) -> None:
    founder_folder, guest_folder = _two_computers(tmp_path)
    with founded_world(founder_folder) as (founder, coordinator):
        iris = add_person(founder, coordinator, IRIS)
        with joining_world(guest_folder, founder) as guest:
            guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(guest)))
            set_inactive(founder, coordinator, iris)
            founder.service.anonymise_person(coordinator, iris)
            deliver(founder, guest)

            signed_in = guest.service.get_signed_in_person()

    assert signed_in is None
