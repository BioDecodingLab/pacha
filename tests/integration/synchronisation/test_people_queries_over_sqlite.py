"""The people queries read the module's real SQLite file, with records that the test arranges."""

import datetime as dt
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import PersonChanges, PersonData
from pacha.shared_kernel.enumerations import (
    FolderKind,
    InterfaceLanguage,
    PersonStatus,
    Role,
    SecurityAct,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.record_files import FORMAT_VERSION, FirstLine, write_record_file
from pacha.shared_kernel.records import Record, Verdict, encode_record
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.records import (
    COMPUTER_KEY_REVOCATION,
    PERSON,
    PERSON_REMOVAL,
    ROLE_GRANT,
    ComputerKeyRevocationBody,
    PersonRemovalBody,
)
from tests.support.computers import computer_of, sign_up_lena
from tests.support.exchange_world import waiting_file
from tests.support.founding import DETAILS, SHARED, FoundingWorld, waiting_records
from tests.support.people import (
    BIRDS,
    NUNO,
    add_person,
    founded_world,
    grant_of,
    joining_world,
    keep_arrived,
    key_of,
    maker_of,
    no_changes,
    organisation_of,
    record_by,
    set_inactive,
    waiting_of,
)

_FOUNDER: Final = DETAILS.display_name
"""The name that the screens show for the founder, the author of every act the tests arrange."""

_ALBA: Final = PersonData(
    full_name="Alba Reyes",
    contact="alba.reyes@example.org",
    roles=frozenset({Role.ANNOTATOR}),
    specialty=frozenset(),
)
"""An invented annotator whom the founder makes a specialist for one day (UC-36 V2)."""

_NO_ROLE: Final = "its author held no role that allows it when it arrived"
"""The reason that the arrival check keeps for an act that its author's roles do not allow."""


def _send_unstamped(world: FoundingWorld, founder: PersonId) -> None:
    """Move the outbox's records into a sent file that waits for its stamps (UC-10 E11, D-597).

    The exchange sends the file and takes its records out of the outbox, and the receive notes
    the file as waiting until both notaries answer, without keeping any of its records.
    """
    key = key_of(world, founder).computer_key
    records = world.outbox.records_for(SHARED)
    first = FirstLine(
        format=FORMAT_VERSION,
        organisation=organisation_of(world),
        folder=SHARED.folder,
        key=key,
        number=1,
        previous=None,
    )
    lines = [encode_record(record) for record in records]
    written = write_record_file(first, lines, world.secrets.signer_of(key))
    file = replace(
        waiting_file("unstamped", written.fingerprint),
        key=key,
        folder=SHARED.folder,
        number=1,
        content=written.content,
    )
    ExchangeStore(world.own).note_file(file)
    world.outbox.remove(records)


def _grants_of(world: FoundingWorld, person: PersonId) -> list[Record]:
    """List the RoleGrant records of a person that wait in the outbox."""
    return [r for r in waiting_of(world, ROLE_GRANT) if r.body["person"] == str(person)]


def _refused(record: Record) -> Record:
    """Mark a record as the arrival check marks an act that its author was not allowed to make.

    The record stays in the history, marked not counted with its reason (D-370, UC-10 E23).
    """
    return record.model_copy(update={"verdict": Verdict.NOT_COUNTED, "reason": _NO_ROLE})


def _remove_role(world: FoundingWorld, coordinator: PersonId, person: PersonId, role: Role) -> None:
    changes = PersonChanges.model_validate({**no_changes(), "roles_to_remove": frozenset({role})})
    world.service.update_person(coordinator, person, changes)


def test_devices_show_the_last_arrival_and_the_revocation_that_arrived(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        key = key_of(world, founder)
        made = world.clock.now()
        world.clock.advance(dt.timedelta(hours=1))
        revocation = maker_of(world, founder).make(
            COMPUTER_KEY_REVOCATION,
            ComputerKeyRevocationBody(computer_key=key.computer_key),
            author=founder,
        )
        # The founding record was made first and arrives last, so each column gives another
        # answer: the arrivals and the record times run in opposite orders.
        founding = waiting_records(world)["FoundingRecord"]
        keep_arrived(world.own, revocation, arrived_at=made + dt.timedelta(hours=5))
        keep_arrived(world.own, founding, arrived_at=made + dt.timedelta(hours=7))

        (device,) = world.service.list_connected_devices(founder, key.computer_key)
        act = world.service.get_latest_security_act(founder, founder)

    assert device.last_synchronised == made + dt.timedelta(hours=7)
    assert device.revoked
    assert (device.revoked_by, device.revoked_at) == (_FOUNDER, made + dt.timedelta(hours=5))
    assert act.act is SecurityAct.COMPUTER_KEY_REVOKED
    assert act.counts_from == made + dt.timedelta(hours=5)


def test_a_revoked_key_shows_revoked_by_its_author_before_the_revocation_arrives(
    tmp_path: Path,
) -> None:
    office, laptop_folder = tmp_path / "office", tmp_path / "laptop"
    office.mkdir()
    laptop_folder.mkdir()
    with (
        founded_world(office) as (world, founder),
        joining_world(laptop_folder, world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        computer = computer_of(laptop, lena)
        here = key_of(world, founder).computer_key
        world.service.revoke_computer_key(founder, lena, computer)

        one = world.service.get_connected_device(founder, lena, computer, here)
        (listed,) = world.service.list_connected_devices(lena, here)
        shown = world.service.get_person(founder, lena)

    for device in (one, listed, *shown.devices):
        assert device.revoked
        assert (device.revoked_by, device.revoked_at) == (_FOUNDER, None)
        assert not device.in_use


def test_the_latest_access_act_is_the_last_to_arrive(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        with pytest.raises(UnknownIdentifierError):
            world.service.get_latest_security_act(founder, nuno)
        annotator = next(
            r for r in _grants_of(world, nuno) if r.body["role"] == Role.ANNOTATOR.value
        )
        _remove_role(world, founder, nuno, Role.EXPERT)
        (removal,) = [r for r in _grants_of(world, nuno) if r.body.get("removed_at")]
        world.clock.advance(dt.timedelta(minutes=1))
        set_inactive(world, founder, nuno)
        (inactive,) = [
            r
            for r in world.outbox.records_for(SHARED)
            if r.body.get("status") == PersonStatus.INACTIVE.value
        ]
        start = world.clock.now()
        # The removal was made before the inactive status but arrives after it, and the grant
        # that gives the annotator role arrives last of all, though it changes no access.
        keep_arrived(world.own, inactive, arrived_at=start + dt.timedelta(hours=1))
        keep_arrived(world.own, removal, arrived_at=start + dt.timedelta(hours=2))
        keep_arrived(world.own, annotator, arrived_at=start + dt.timedelta(hours=3))

        act = world.service.get_latest_security_act(founder, nuno)
        listing = world.service.get_people_listing(founder, None, PersonStatus.INACTIVE)
        language = world.service.get_language(nuno)

    assert removal.time < inactive.time
    assert act.act is SecurityAct.ROLE_REMOVED
    assert act.made_by == _FOUNDER
    assert act.counts_from == start + dt.timedelta(hours=2)
    assert [item.person for item in listing.people] == [nuno]
    assert listing.people[0].roles == {Role.ANNOTATOR}
    assert language is InterfaceLanguage.ENGLISH


def test_a_revocation_refused_at_arrival_changes_no_access(tmp_path: Path) -> None:
    office, laptop_folder = tmp_path / "office", tmp_path / "laptop"
    office.mkdir()
    laptop_folder.mkdir()
    with (
        founded_world(office) as (world, founder),
        joining_world(laptop_folder, world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        computer = computer_of(laptop, lena)
        nuno = add_person(world, founder, NUNO)
        set_inactive(world, founder, lena)
        (inactive,) = [r for r in waiting_of(world, PERSON) if r.body["person"] == str(lena)]
        # Nuno, an annotator and expert, revoked Lena's key on his own computer. His roles do
        # not allow it, so the record arrives after her inactive status and does not count.
        body = ComputerKeyRevocationBody(computer_key=key_of(laptop, lena).computer_key)
        revocation = record_by(world, nuno, COMPUTER_KEY_REVOCATION, body.model_dump(mode="json"))
        start = world.clock.now()
        keep_arrived(world.own, inactive, arrived_at=start + dt.timedelta(hours=1))
        keep_arrived(world.own, _refused(revocation), arrived_at=start + dt.timedelta(hours=2))

        act = world.service.get_latest_security_act(founder, lena)
        device = world.service.get_connected_device(
            founder, lena, computer, key_of(world, founder).computer_key
        )

    assert act.act is SecurityAct.PERSON_SET_INACTIVE
    assert (act.made_by, act.counts_from) == (_FOUNDER, start + dt.timedelta(hours=1))
    assert not device.revoked
    assert (device.revoked_by, device.revoked_at) == (None, None)


def test_a_grant_whose_record_went_up_unstamped_shows_its_author(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        made = {record.body["role"]: record.time for record in _grants_of(world, nuno)}
        _send_unstamped(world, founder)

        detail = world.service.get_person(founder, nuno)

    shown = {(held.role.value, held.granted_by, held.granted_at) for held in detail.roles}
    assert shown == {(role, _FOUNDER, time) for role, time in made.items()}


def test_a_grant_whose_record_left_the_outbox_before_it_arrived_still_shows(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        grants = _grants_of(world, nuno)
        # The exchange uploaded the file and took its records out of the outbox, and the receive
        # that would read it back failed, so this computer holds no copy of either record.
        world.outbox.remove(grants)

        detail = world.service.get_person(founder, nuno)

    shown = {(held.role.value, held.granted_by, held.granted_at) for held in detail.roles}
    assert shown == {
        (r.body["role"], "", dt.datetime.fromisoformat(str(r.body["valid_from"]))) for r in grants
    }


def test_a_removal_names_the_folders_of_the_roles_held_when_deleted(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        with pytest.raises(UnknownIdentifierError):
            world.service.get_person_removal(founder, nuno)
        world.service.delete_person(founder, nuno)

        removal = world.service.get_person_removal(founder, nuno)

    assert removal.person == nuno
    assert removal.withdrawn_folders == {FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER}


def _alba_with_a_specialist_role(world: FoundingWorld, founder: PersonId) -> PersonId:
    """Record Alba Reyes as an annotator who is a specialist until the next day (UC-36 V2)."""
    alba = add_person(world, founder, _ALBA)
    ends_on = world.clock.now().date() + dt.timedelta(days=1)
    specialist = grant_of(
        Role.SPECIALIST,
        ends_on=ends_on,
        specialty=frozenset({BIRDS}),
        escalation_days=3,
        review_batch_days=14,
    )
    changes = PersonChanges.model_validate({**no_changes(), "roles_to_grant": (specialist,)})
    world.service.update_person(founder, alba, changes)
    return alba


def test_a_specialist_role_that_ended_before_the_deletion_withdraws_no_folder(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        alba = _alba_with_a_specialist_role(world, founder)
        world.clock.advance(dt.timedelta(days=3))
        world.service.delete_person(founder, alba)

        removal = world.service.get_person_removal(founder, alba)

    assert removal.withdrawn_folders == {FolderKind.SHARED_FOLDER}


@pytest.mark.parametrize("arrived", [False, True], ids=["waiting here", "arrived"])
def test_a_specialist_role_that_ended_after_the_deletion_was_withdrawn_by_it(
    tmp_path: Path, *, arrived: bool
) -> None:
    with founded_world(tmp_path) as (world, founder):
        alba = _alba_with_a_specialist_role(world, founder)
        world.service.delete_person(founder, alba)
        (deletion,) = waiting_of(world, PERSON_REMOVAL)
        world.clock.advance(dt.timedelta(days=3))
        if arrived:
            # The removal arrives after her specialist role ended, and its envelope's time,
            # not its arrival, tells which roles she held when she was deleted.
            world.outbox.remove([deletion])
            keep_arrived(world.own, deletion, arrived_at=world.clock.now())

        removal = world.service.get_person_removal(founder, alba)

    assert removal.withdrawn_folders == {FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER}


def test_a_removal_refused_at_arrival_leaves_the_roles_to_the_deletion_that_counts(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        alba = _alba_with_a_specialist_role(world, founder)
        nuno = add_person(world, founder, NUNO)
        # Nuno deleted Alba while her specialist role was in force, and the record arrived
        # refused. The founder deleted her after the role ended, and that deletion waits here.
        body = PersonRemovalBody(person=alba, organisation=organisation_of(world))
        refused = record_by(world, nuno, PERSON_REMOVAL, body.model_dump(mode="json"))
        keep_arrived(world.own, _refused(refused), arrived_at=world.clock.now())
        world.clock.advance(dt.timedelta(days=3))
        world.service.delete_person(founder, alba)

        removal = world.service.get_person_removal(founder, alba)

    assert removal.withdrawn_folders == {FolderKind.SHARED_FOLDER}
