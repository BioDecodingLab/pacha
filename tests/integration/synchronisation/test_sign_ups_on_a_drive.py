"""A coordinator's computer on a network drive shows each person whose sign-up waits for its key.

The files wait in the computer's own database, as the exchange keeps them, and the event bus hands
the ``Person`` record of each sign-up on (UC-44 E2.4, D-1003). A drive proves no account, so a
member can write any person's identifier into a file of his own: the abuser tests check that such
a file never changes who a person is. The last test runs whole exchanges over a real record file
in the store.
"""

import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import (
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    PersonId,
    RecordId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.shared_kernel.values import UncountedAnswer
from pacha.shared_kernel.views import OwnerFile
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.guide import ChecklistStep
from pacha.synchronisation.key_trust import waiting_sign_ups
from pacha.synchronisation.pending_reads import MembershipFiles, OtherModules, PendingReads
from pacha.synchronisation.records import RecordMaker
from pacha.synchronisation.service import Synchronisation
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.waiting_keys import SignUpsToConfirm
from tests.support.exchange_world import SHARED, FakeStampChecker
from tests.support.founded_upload import founded_uploader
from tests.support.founding import DETAILS, PLACE, FoundingWorld, access, founding_world
from tests.support.key_registrations import keep_waiting_records
from tests.support.media_upload import FakeMediaFiles, InlineApart
from tests.support.people import (
    IRIS,
    SELMA,
    add_person,
    founder_of,
    grant_of,
    holds_coordinator_role,
    keep_arrived,
    land_waiting,
    no_changes,
    person_row,
)
from tests.support.storage_console import NETWORK_FOLDER
from tests.support.synchronisation import FakeCloudStore
from tests.support.waiting_sign_ups import MATEO, NADIA, SignUp, sign_up_of

_BIRDS: Final = TaxonomicGroupId(uuid.UUID("3d4e5f6a-7b8c-4d9e-8f0a-1b2c3d4e5f6a"))


@contextmanager
def _office(folder: Path, *, on_drive: bool = True) -> Iterator[tuple[FoundingWorld, PersonId]]:
    """Found an organisation on a computer that lists the sign-ups as the composed core does."""
    with founding_world(folder, stamps=FakeStampChecker()) as world:
        place = NETWORK_FOLDER.place if on_drive else PLACE
        world.service.found_organisation(access(with_client=not on_drive), place, DETAILS)
        yield world, founder_of(world)


def _receive(world: FoundingWorld, sign_up: SignUp, *minutes: int) -> None:
    sign_up.wait_in(world.own, *minutes)
    world.bus.catch_up()


def _receive_beside_his_registration(world: FoundingWorld, record: Record) -> None:
    """Receive a file in which Mateo signs up with a new key and writes one record as he likes."""
    key = ComputerKey.create(MATEO, clock=world.clock)
    registration = key.record_of(RecordMaker(world.clock, key.computer_key))
    keep_waiting_records(world.own, key, [registration, record], world.clock)
    world.bus.catch_up()


def _without_role(own: OwnFile, service: Synchronisation, coordinator: PersonId) -> set[str | None]:
    """Give the display name of each person whom «Personas» shows without a role."""
    listing = service.get_people_listing(coordinator, None, None)
    rows = MembershipRows(own.connection)
    shown = [rows.person(item.person) for item in listing.people if not item.roles]
    return {person.display_name for person in shown if person is not None}


def _keys(own: OwnFile) -> list[ComputerKeyId]:
    """Give the key of each sign-up that a coordinator can confirm on this computer."""
    return [found.key for found in waiting_sign_ups(own, FakeStampChecker())]


def _change(
    world: FoundingWorld, coordinator: PersonId, person: PersonId, **changes: object
) -> None:
    made = PersonChanges.model_validate({**no_changes(), **changes})
    world.service.update_person(coordinator, person, made)


def _on_the_home(world: FoundingWorld, coordinator: PersonId) -> list[tuple[str | None, object]]:
    """Give each member awaiting a role on the coordinator's home, with the days of her wait."""
    own, outbox = (
        OwnerFile.of(world.folder, Module.SYNCHRONISATION),
        OwnerFile(world.folder / OUTBOX_FILE),
    )
    with own.reading() as rows, outbox.reading() as waiting:
        files = MembershipFiles(rows, waiting)
        reads = PendingReads(files, coordinator, _NoOthers(), world.clock.now())
        return [(item.subject, item.waited_days) for item in reads.members_awaiting_role()]


class _NoOthers(OtherModules):
    """The other modules of a home whose items this file never reads."""

    def uncounted_answers(self) -> list[UncountedAnswer]:
        return []

    def steps_done(self) -> frozenset[ChecklistStep]:
        return frozenset()


@pytest.mark.parametrize("lands", [False, True], ids=["change waits", "change counts"])
def test_a_waiting_sign_up_awaits_a_role_until_a_coordinator_gives_her_one(
    tmp_path: Path, *, lands: bool
) -> None:
    sign_up = sign_up_of(MATEO)
    with _office(tmp_path) as (world, rut):
        _receive(world, sign_up)
        assert _without_role(world.own, world.service, rut) == {"Mateo R."}

        # A change that gives no role leaves her on the home, whether its record waits or counts,
        # and her key stays the one that a coordinator's computer may countersign.
        _change(world, rut, MATEO, specialty=frozenset({_BIRDS}))
        if lands:
            land_waiting(world, world.clock.now())
        assert _on_the_home(world, rut) == [("Mateo R.", None)]
        assert _keys(world.own) == [sign_up.key.computer_key]
        _change(world, rut, MATEO, roles_to_grant=(grant_of(Role.ANNOTATOR),))

        assert _on_the_home(world, rut) == []
        assert _without_role(world.own, world.service, rut) == set()
        # Her own record still has no arrival and no verdict here: her file waits for its key.
        kept = "SELECT COUNT(*) FROM record WHERE author = ?"
        assert world.own.connection.execute(kept, (to_column(MATEO),)).fetchone() == (0,)


def _hand_the_coordination_to_another_computer(world: FoundingWorld, rut: PersonId) -> None:
    """Make Rut an annotator here, while Selma coordinates with the key of her own computer."""
    selma = add_person(world, rut, SELMA)
    key = ComputerKey.create(selma, clock=world.clock)
    world.bus.hand_on_waiting([key.record_of(RecordMaker(world.clock, key.computer_key))])
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE role_grant SET role = ? WHERE person = ?",
            (to_column(Role.ANNOTATOR), to_column(rut)),
        )
    assert holds_coordinator_role(world, selma)


@pytest.mark.parametrize("on_drive", [True, False], ids=["annotator on a drive", "web storage"])
def test_no_other_computer_lists_a_sign_up_that_waits(tmp_path: Path, *, on_drive: bool) -> None:
    with _office(tmp_path, on_drive=on_drive) as (world, rut):
        if on_drive:
            _hand_the_coordination_to_another_computer(world, rut)

        _receive(world, sign_up_of(MATEO))

        assert person_row(world, MATEO) is None
        assert person_row(world, rut) is not None


def test_a_sign_up_that_waits_takes_no_display_name_from_a_coordinator_whose_record_waits(
    tmp_path: Path,
) -> None:
    # A forged file can give its record any identifier of version 7, such as one that sorts before
    # every other. Neither record has a place in the record series yet, so neither comes first
    # (UC-44 E13.1).
    before_every_other = RecordId(uuid.UUID("00000000-0000-7000-8000-000000000001"))
    forged = sign_up_of(MATEO, display_name=DETAILS.display_name).record.model_copy(
        update={"identifier": before_every_other}
    )
    with _office(tmp_path) as (world, rut):
        _receive_beside_his_registration(world, forged)
        assert _without_role(world.own, world.service, rut) == {DETAILS.display_name}

        assert world.service.get_display_name_conflict(rut) is None


def test_a_member_who_signs_up_as_a_recorded_person_changes_no_row_and_gets_no_key_of_hers(
    tmp_path: Path,
) -> None:
    with _office(tmp_path) as (world, rut):
        iris = add_person(world, rut, IRIS.model_copy(update={"roles": frozenset()}))
        land_waiting(world, world.clock.now())
        before = person_row(world, iris)

        _receive(world, sign_up_of(iris, display_name="Iris the second"), 1, 1)

        assert person_row(world, iris) == before
        _change(world, rut, iris, roles_to_grant=(grant_of(Role.ANNOTATOR),))
        world.bus.catch_up()
        assert _keys(world.own) == []


@pytest.mark.parametrize("signs_as_iris", [False, True], ids=["as himself", "as Iris"])
def test_a_new_member_who_writes_a_record_about_a_recorded_person_changes_no_row(
    tmp_path: Path, *, signs_as_iris: bool
) -> None:
    with _office(tmp_path) as (world, rut):
        iris = add_person(world, rut, IRIS)
        before = person_row(world, iris)
        renamed = sign_up_of(iris, display_name="Iris the second").record.model_copy(
            update={"author": iris if signs_as_iris else MATEO}
        )

        # His registration names nobody known, so only the record beside it reaches for her row.
        _receive_beside_his_registration(world, renamed)

        assert person_row(world, iris) == before
        assert _keys(world.own) == []


def test_a_member_who_signs_up_as_a_newcomer_never_gets_his_key_confirmed(tmp_path: Path) -> None:
    newcomer = sign_up_of(MATEO)
    with _office(tmp_path) as (world, rut):
        _receive(world, newcomer, 1, 2)
        _receive(world, sign_up_of(MATEO, display_name="Not Mateo"), 2, 3)
        assert _keys(world.own) == [newcomer.key.computer_key]
        assert _without_role(world.own, world.service, rut) == {"Mateo R."}

        _change(world, rut, MATEO, roles_to_grant=(grant_of(Role.ANNOTATOR),))
        assert _keys(world.own) == [newcomer.key.computer_key]
        # Her own record counts once a countersignature makes her key trusted.
        keep_arrived(world.own, newcomer.record)
        assert _keys(world.own) == []


def test_neither_a_standing_sign_up_nor_a_removed_person_makes_a_module_replay(
    tmp_path: Path,
) -> None:
    with _office(tmp_path) as (world, rut):
        _receive(world, sign_up_of(MATEO))
        # Each record that ``lapsed`` gives makes each module that applied it replay all its
        # records.
        sign_ups = SignUpsToConfirm(world.own, world.outbox, world.clock, FakeStampChecker())
        assert sign_ups.lapsed() == []

        world.service.delete_person(rut, MATEO)

        # The removal took her row already, and her key can no longer be confirmed, although the
        # removal itself still waits in the outbox.
        assert sign_ups.lapsed() == []
        assert _keys(world.own) == []
        assert person_row(world, MATEO) is None


def test_a_replay_keeps_a_sign_up_while_the_coordinators_own_role_waits(tmp_path: Path) -> None:
    # No exchange ran yet, so the founding records that make her a coordinator wait in the outbox,
    # as they do while no notary answers (D-597).
    with founded_uploader(
        tmp_path, FakeMediaFiles(), InlineApart(), FakeCloudStore(), on_drive=True
    ) as founder:
        rut = founder.person()
        sign_up_of(MATEO).wait_in(founder.own, 1, 2)
        sign_up_of(NADIA, display_name="Nadia S.").wait_in(founder.own, 1, 2)
        founder.bus.catch_up()
        assert _without_role(founder.own, founder.service, rut) == {"Mateo R.", "Nadia S."}

        sign_up_of(MATEO, display_name="Not Mateo").wait_in(founder.own)
        sign_ups = SignUpsToConfirm(founder.own, founder.outbox, founder.clock, FakeStampChecker())
        founder.bus.take_back(sign_ups.lapsed())

        assert _without_role(founder.own, founder.service, rut) == {"Nadia S."}


def test_a_rival_file_takes_one_sign_up_back_and_the_replay_keeps_the_others(
    tmp_path: Path,
) -> None:
    store = FakeCloudStore()
    removed = PersonId(uuid.UUID("5c2e1d3f-8a4b-4c7d-9e0f-2a3b4c5d6e7f"))
    with founded_uploader(
        tmp_path, FakeMediaFiles(), InlineApart(), store, on_drive=True
    ) as founder:
        rut = founder.person()
        shown = MembershipRows(founder.own.connection).organisation()
        assert shown is not None
        organisation = shown.id

        def exchange_with(named: Mapping[str, PersonId], *minutes: int) -> set[str | None]:
            for display_name, person in named.items():
                sign_up = sign_up_of(
                    person,
                    display_name=display_name,
                    organisation=organisation,
                    folder=SHARED.folder,
                )
                file = sign_up.stamped(*minutes)
                name = f"093100-{sign_up.key.computer_key[:16]}-0001.jsonl"
                store.write_file(f"{SHARED.folder}/records/2030-01-07/{name}", file.content)
            founder.service.synchronise(
                rut, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
            )
            return _without_role(founder.own, founder.service, rut)

        named = {"Mateo R.": MATEO, "Nadia S.": NADIA, "Iker T.": removed}
        assert exchange_with(named, 1, 2) == named.keys()
        founder.service.delete_person(rut, removed)

        # Nobody can tell which file came first while one lacks its stamps, so his row goes. The
        # bus then replays every record, as at a computer that never showed him (D-694).
        assert exchange_with({"Not Mateo": MATEO}) == {"Nadia S."}
