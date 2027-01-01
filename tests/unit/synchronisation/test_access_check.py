"""The rule that decides each access, and the parts of the access check that no abuser test reaches.

The abuser tests of row RF-4 run each case of UC-10 E10; these tests hold the rule over every set
of roles, the coordinator-only run, the members' standing and the report of a member awaiting a
role (UC-44 E2). Every person and account is invented.
"""

import datetime as dt
import json
import logging
import uuid
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.bus import WaitingRecord
from pacha.shared_kernel.enumerations import (
    FolderKind,
    InterfaceLanguage,
    NoticeKind,
    PersonStatus,
    Role,
    RoleGrantState,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, StorageAccountId
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.access_check import (
    AccessVerdict,
    access_verdict,
    first_waiting_authors,
)
from pacha.synchronisation.ended_access import EndedAccess
from pacha.synchronisation.ports import CloudStoreFullError, FolderAccess, FolderAccessId
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
    PERSON,
    PERSON_REMOVAL,
    Audience,
    FolderAccessRemovalBody,
    PersonBody,
    PersonRemovalBody,
    RecordMaker,
    RemovedAccess,
    read_body,
)
from pacha.synchronisation.store import MembershipRows
from tests.support.clock import START, FakeClock
from tests.support.exchange_world import ORGANISATION, world_in
from tests.support.exchange_world import PERSON as GRETAS_PERSON
from tests.support.folder_access import (
    GRETA,
    LINK,
    AccessScene,
    access_scene,
    account,
    count_late,
    end_access,
    keep_record,
    member,
    person_record,
    removed_link,
)
from tests.support.membership import found, grant, person_of, put, sign_up
from tests.support.misplaced_copy import KINDS
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_room import KeptNotices, grant_role
from tests.support.synchronisation import FakeCloudStore

if TYPE_CHECKING:
    from pydantic import JsonValue

_FOLDER_READERS = {
    FolderKind.SHARED_FOLDER: frozenset(Role),
    FolderKind.THIRD_FOLDER: frozenset({Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST}),
    FolderKind.COORDINATORS_FOLDER: frozenset({Role.COORDINATOR}),
}
"""The roles that open each folder, written out from D-354 and D-955 apart from the code."""

_CARLA = PersonId(uuid.UUID("7d3f2a10-4b6c-4e8d-9f01-2c5a6b7e8d90"))
_IKER = "iker@example.org"
_IRIS = "iris@example.org"
_LENA = "lena@example.org"
_NADIA = "nadia@example.org"
_OLGA = "olga@example.org"
_STRANGER = "stranger@example.net"


def _unnamed(audience: Audience, *, owner: bool = False) -> FolderAccess:
    """Give an access whose account or group the storage gives without its address."""
    return FolderAccess(FolderAccessId("7"), audience, account=None, owner=owner)


@given(
    folder=st.sampled_from(FolderKind),
    roles=st.none() | st.frozensets(st.sampled_from(Role)),
    access_ended=st.booleans(),
)
def test_an_account_keeps_a_folder_exactly_when_its_roles_open_it_and_its_access_goes_on(
    folder: FolderKind, roles: frozenset[Role] | None, *, access_ended: bool
) -> None:
    verdict = access_verdict(folder, Audience.ACCOUNT, roles, access_ended=access_ended)

    if access_ended:
        expected = AccessVerdict.REMOVE
    elif roles is None:
        expected = (
            AccessVerdict.REPORT if folder is FolderKind.SHARED_FOLDER else AccessVerdict.REMOVE
        )
    elif folder is FolderKind.SHARED_FOLDER or roles & _FOLDER_READERS[folder]:
        expected = AccessVerdict.KEEP
    else:
        expected = AccessVerdict.REMOVE
    assert verdict is expected


@given(
    folder=st.sampled_from(FolderKind),
    roles=st.none() | st.frozensets(st.sampled_from(Role)),
    access_ended=st.booleans(),
)
def test_a_group_counts_as_no_member_and_a_link_always_leaves(
    folder: FolderKind, roles: frozenset[Role] | None, *, access_ended: bool
) -> None:
    group = access_verdict(folder, Audience.GROUP, roles, access_ended=access_ended)
    link = access_verdict(folder, Audience.ANYONE, roles, access_ended=access_ended)

    assert group is access_verdict(folder, Audience.ACCOUNT, None, access_ended=False)
    assert link is AccessVerdict.REMOVE


def test_a_computer_whose_person_is_no_coordinator_checks_nothing(tmp_path: Path) -> None:
    with access_scene(tmp_path, coordinator=False) as scene:
        scene.script.accesses["coordinators"].append(LINK)
        scene.script.editors_can_share.add("shared")

        scene.synchronise()

        assert LINK in scene.remaining("coordinators")
        assert scene.script.editors_can_share == {"shared"}
        assert not scene.notices.told


@pytest.mark.parametrize("verdict", [None, Verdict.NOT_COUNTED])
def test_an_inactive_status_that_does_not_count_yet_withdraws_no_folder(
    tmp_path: Path, verdict: Verdict | None
) -> None:
    # Greta's computer shows Iker inactive as soon as she writes the act, which the arrival check
    # may still refuse (D-370). None leaves the act waiting, with no arrived record. Nadia's later
    # status counts, and it ends the access of nobody else.
    with access_scene(tmp_path) as scene:
        nadia = member(scene.greta.own, _NADIA, status=PersonStatus.INACTIVE)
        person_record(scene.greta.own, about=nadia, status=PersonStatus.INACTIVE, minute=3)
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        person_record(scene.greta.own, about=iker, status=PersonStatus.ACTIVE, minute=1)
        member(scene.greta.own, _IKER, status=PersonStatus.INACTIVE)
        if verdict is not None:
            person_record(
                scene.greta.own, about=iker, status=PersonStatus.INACTIVE, minute=2, verdict=verdict
            )
        scene.script.accesses["shared"].append(account(_IKER))

        scene.synchronise()

        assert _IKER in _accounts(scene, "shared")
        assert not scene.notices.told


def test_a_later_act_that_sets_her_active_again_keeps_her_folder(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        # The later act has the earlier identifier, so only the arrivals give this order.
        for minute, status in ((1, PersonStatus.INACTIVE), (2, PersonStatus.ACTIVE)):
            person_record(
                scene.greta.own,
                about=iker,
                status=status,
                minute=minute,
                identifier=uuid.UUID(int=3 - minute),
            )
        # A second act that sets her inactive waits, so her row already says so.
        member(scene.greta.own, _IKER, status=PersonStatus.INACTIVE)
        scene.script.accesses["shared"].append(account(_IKER))

        scene.synchronise()

        assert _IKER in _accounts(scene, "shared")


@pytest.mark.parametrize("stored", [(1, 2), (2, 1)])
def test_of_two_acts_that_share_a_stamp_the_later_identifier_decides(
    tmp_path: Path, stored: tuple[int, int]
) -> None:
    # Greta set Iker active and then inactive offline, so one record file carries both acts and
    # its stamp dates both. Every computer orders them by identifier, in whatever order its own
    # file stores them (D-1091).
    statuses = {1: PersonStatus.ACTIVE, 2: PersonStatus.INACTIVE}
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR, status=PersonStatus.INACTIVE)
        for number in stored:
            person_record(
                scene.greta.own,
                about=iker,
                status=statuses[number],
                identifier=uuid.UUID(int=number),
            )
        scene.script.accesses["shared"].append(account(_IKER))

        scene.synchronise()

        assert _accounts(scene, "shared") == {GRETA}


@pytest.mark.parametrize(("active_again", "keeps"), [(2, False), (4, True)])
def test_a_late_act_ends_her_access_from_the_decision_that_counts_it(
    tmp_path: Path, active_again: int, *, keeps: bool
) -> None:
    # Bea set Iker inactive, and her act arrived at minute 1, after her coordinator role had ended.
    # Greta counted the act at minute 3 (CE-7). Greta's own act, which set him active, arrived
    # before that decision or after it. Either way his row says inactive, in the second case
    # because one more act of Greta's still waits.
    beas_act = uuid.UUID(int=1)
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR, status=PersonStatus.INACTIVE)
        person_record(
            scene.greta.own, about=iker, status=PersonStatus.INACTIVE, identifier=beas_act
        )
        person_record(
            scene.greta.own,
            about=iker,
            status=PersonStatus.ACTIVE,
            minute=active_again,
            identifier=uuid.UUID(int=2),
        )
        count_late(scene.greta.own, beas_act, minute=3)
        scene.script.accesses["shared"].append(account(_IKER))

        scene.synchronise()

        assert _accounts(scene, "shared") == ({GRETA, _IKER} if keeps else {GRETA})


def test_an_act_that_sets_her_active_again_keeps_her_folder_while_it_waits(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        person_record(scene.greta.own, about=iker, status=PersonStatus.INACTIVE)
        scene.script.accesses["shared"].append(account(_IKER))

        scene.synchronise()

        assert _IKER in _accounts(scene, "shared")


@pytest.mark.parametrize("refused", [True, False])
@pytest.mark.parametrize("roles", [(Role.EXPERT,), ()])
def test_a_deletion_that_does_not_count_withdraws_no_folder(
    tmp_path: Path, roles: tuple[Role, ...], *, refused: bool
) -> None:
    # Two records count here, Olga's own sign-up and the deletion of Lena, and neither ends the
    # access of Olga.
    with access_scene(tmp_path) as scene:
        end_access(scene.greta.own, member(scene.greta.own, _LENA), deleted=True)
        olga = member(scene.greta.own, _OLGA, *roles)
        person_record(scene.greta.own, about=olga, author=olga)
        scene.script.accesses["shared"].append(account(_OLGA))
        _delete(scene, olga)
        if refused:
            keep_record(
                scene.greta.own, PERSON_REMOVAL, {"person": str(olga)}, verdict=Verdict.NOT_COUNTED
            )

        scene.synchronise()

        assert _OLGA in _accounts(scene, "shared")
        assert not scene.notices.told
        assert _kept(scene) == {olga: _OLGA}


@pytest.mark.parametrize("returned", [uuid.UUID(int=1), uuid.UUID(int=2**128 - 1)])
@pytest.mark.parametrize("deleted", [True, False])
def test_a_person_who_signed_up_again_with_her_account_keeps_the_shared_folder(
    tmp_path: Path, returned: uuid.UUID, *, deleted: bool
) -> None:
    # Lena left and came back under a new record with the same account (UC-36 E13). The new
    # identifier sorts before the old one or after it, and the account counts as hers either way.
    with access_scene(tmp_path) as scene:
        end_access(scene.greta.own, member(scene.greta.own, _LENA, Role.ANNOTATOR), deleted=deleted)
        member(scene.greta.own, _LENA, Role.ANNOTATOR, person=PersonId(returned))
        scene.script.accesses["shared"].append(account(_LENA))

        scene.synchronise()

        assert _LENA in _accounts(scene, "shared")
        assert not scene.notices.told


@pytest.mark.parametrize("anonymised", [True, False])
def test_an_erased_contact_stays_only_until_her_last_access_is_withdrawn(
    tmp_path: Path, *, anonymised: bool
) -> None:
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        end_access(scene.greta.own, iker, deleted=not anonymised)
        if anonymised:
            _anonymise(scene, iker)
        scene.script.accesses["shared"].append(account(_IKER))
        scene.script.kept.add(f"permission-{_IKER}")

        scene.synchronise()
        kept_while_open = _kept(scene)
        scene.script.kept.clear()
        scene.synchronise()

        assert kept_while_open == {iker: _IKER}
        assert _IKER not in _accounts(scene, "shared")
        assert not _kept(scene)


def test_one_folder_that_could_not_be_read_keeps_the_erased_contact(tmp_path: Path) -> None:
    # The third folder alone stays silent. Olga's access to it needs her account at the next
    # exchange, or the check would take her for a stranger and record her address (D-770). Nadia,
    # who is inactive, still has her contact in her row, so no second copy of it is kept.
    with access_scene(tmp_path) as scene:
        end_access(scene.greta.own, member(scene.greta.own, _NADIA), deleted=False)
        olga = member(scene.greta.own, _OLGA, Role.EXPERT)
        end_access(scene.greta.own, olga, deleted=True)
        for folder in ("shared", "third"):
            scene.script.accesses[folder].append(account(_OLGA))
        scene.script.unread.add("third")

        scene.synchronise()
        kept_while_unread = _kept(scene)
        scene.script.unread.clear()
        scene.synchronise()

        assert kept_while_unread == {olga: _OLGA}
        assert _accounts(scene, "shared") == _accounts(scene, "third") == {GRETA}
        (access,) = _removal(scene).accesses
        assert (access.folder, access.holder, access.account) == (
            FolderKind.THIRD_FOLDER,
            olga,
            None,
        )
        assert not _kept(scene)


@pytest.mark.parametrize(
    ("unnamed", "kept"),
    [
        (_unnamed(Audience.ACCOUNT), True),
        # No storage removes the owner's own entry, so it would keep the contact for good.
        (_unnamed(Audience.ACCOUNT, owner=True), False),
        (_unnamed(Audience.GROUP), False),
        # A link open to anyone has no address either, and it hides nobody's account.
        (LINK, False),
    ],
    ids=["account", "owner", "group", "link"],
)
def test_an_erased_contact_stays_while_a_folder_hides_whose_an_account_is(
    tmp_path: Path, unnamed: FolderAccess, *, kept: bool
) -> None:
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        end_access(scene.greta.own, iker, deleted=True)
        scene.script.accesses["shared"].append(unnamed)

        scene.synchronise()

        assert _kept(scene) == ({iker: _IKER} if kept else {})


def test_a_replay_keeps_the_erased_contact_that_no_record_gives_back(tmp_path: Path) -> None:
    # Greta deletes Iker while the storage does not say who opens the folder. A file of Nadia's
    # that was stamped before the deletion then reaches Greta's computer after it, so the module
    # clears the rows that records give and replays every record (D-1091).
    store = FakeCloudStore()
    with world_in(tmp_path, store) as world:
        script = ConsoleScript(accesses={"shared": [account(_IKER)]}, unread={"shared"})
        greta = world.computer(
            "greta",
            reacts=True,
            kinds=KINDS,
            notices=KeptNotices(),
            sharing=ScriptedStorage(store, script),
        )
        found(greta)
        grant(greta, greta.author, Role.COORDINATOR, START)
        about_iker: dict[str, JsonValue] = {
            "person": str(person_of("iker")),
            "organisation": str(ORGANISATION),
        }
        put(greta, PERSON, {**about_iker, "display_name": "Iker"})
        greta.synchronise()
        with greta.own.transaction() as connection:
            MembershipRows(connection).put_person_names(person_of("iker"), None, _IKER)
        nadia = world.computer("nadia", author=person_of("nadia"))
        sign_up(nadia)
        world.advance()
        before = set(store.files)
        nadia.synchronise()
        (late,) = set(store.files) - before
        held_back = store.files.pop(late)
        put(greta, PERSON_REMOVAL, about_iker)
        world.advance()
        greta.synchronise()
        store.files[late] = held_back
        script.unread.clear()

        world.advance()
        greta.synchronise()

        assert not script.accesses["shared"]


@pytest.mark.parametrize("deleted_since", [True, False])
def test_a_contact_that_came_back_replaces_the_kept_one(
    tmp_path: Path, *, deleted_since: bool
) -> None:
    # The arrival check refused the act that anonymised Iker, and the exchange read her contact
    # again from her person file, where a coordinator had written her new account (D-370).
    new = "iker.r@example.org"
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        _anonymise(scene, iker, verdict=Verdict.NOT_COUNTED)
        with scene.greta.own.transaction() as connection:
            MembershipRows(connection).put_person_names(iker, None, new)
        if deleted_since:
            end_access(scene.greta.own, iker, deleted=True)
        scene.script.accesses["shared"].append(account(new))

        scene.synchronise()

        assert (new in _accounts(scene, "shared")) is not deleted_since
        assert bool(scene.notices.told) is deleted_since
        assert not _kept(scene)


def test_a_computer_whose_person_is_no_coordinator_keeps_no_erased_contact(tmp_path: Path) -> None:
    with access_scene(tmp_path, coordinator=False) as scene:
        end_access(scene.greta.own, member(scene.greta.own, _IKER, Role.ANNOTATOR), deleted=True)

        scene.synchronise()

        assert not _kept(scene)


def test_a_members_contact_matches_her_account_without_case(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        member(scene.greta.own, "Olga@Example.org", Role.EXPERT)
        scene.script.accesses["third"].append(account("OLGA@example.org"))

        scene.synchronise()

        assert "OLGA@example.org" in _accounts(scene, "third")
        assert not scene.notices.told


def test_a_member_whose_roles_all_ended_is_reported_on_the_shared_folder_and_leaves_the_third(
    tmp_path: Path,
) -> None:
    # Olga's expert grant was withdrawn, so she holds no folder, and she awaits no role either,
    # since a coordinator once granted her one (UC-36 V2, UC-10 E10.2).
    with access_scene(tmp_path) as scene:
        olga = member(scene.greta.own, _OLGA)
        grant_role(scene.greta.own, olga, Role.EXPERT, RoleGrantState.WITHDRAWN)
        scene.script.accesses["shared"].append(account(_OLGA))
        scene.script.accesses["third"].append(account(_OLGA))

        scene.synchronise()

        assert _accounts(scene, "shared") == {GRETA, _OLGA}
        assert _accounts(scene, "third") == {GRETA}
        assert sorted((each["folder"], each["removed"]) for each in _accesses(scene)) == [
            ("SharedFolder", False),
            ("ThirdFolder", True),
        ]


def test_a_person_whose_contact_this_computer_lacks_stops_no_removal(tmp_path: Path) -> None:
    # Bea recorded Carla on her own computer, so Greta's computer holds Carla's Person record
    # without her contact, which stays in the coordinators' folder (D-770).
    with access_scene(tmp_path) as scene:
        with scene.greta.own.transaction() as connection:
            MembershipRows(connection).put_person(
                PersonBody(person=_CARLA, organisation=ORGANISATION, display_name="Carla")
            )
        scene.script.accesses["coordinators"].append(LINK)

        scene.synchronise()

        assert LINK not in scene.remaining("coordinators")


def test_a_member_awaiting_a_role_is_reported_at_every_exchange_until_she_has_one(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        nadia = member(scene.greta.own, "nadia@example.org")

        scene.synchronise()
        scene.synchronise()
        grant_role(scene.greta.own, nadia, Role.ANNOTATOR)
        scene.synchronise()

        reports = sorted(
            (occasion, json.loads(text or "{}"))
            for (_, kind, occasion), text in scene.notices.told.items()
            if kind is NoticeKind.MEMBER_AWAITING_ROLE
        )
        assert [report for _, report in reports] == [{"members": [str(nadia)]}] * 2


def test_a_member_whom_no_grant_names_keeps_the_shared_folder_with_no_alert(
    tmp_path: Path,
) -> None:
    # Greta recorded Lena with no role, since a specialist's role is granted apart with its end
    # date, and her invitation shared the shared folder with her (UC-36 main-create, V2).
    with access_scene(tmp_path) as scene:
        lena = member(scene.greta.own, _LENA)
        person_record(scene.greta.own, about=lena, author=GRETAS_PERSON)
        scene.script.accesses["shared"].append(account(_LENA))

        scene.synchronise()

        assert _LENA in _accounts(scene, "shared")
        assert not scene.notices.told


def test_a_person_that_a_coordinator_recorded_awaits_no_role_in_the_report(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        recorded = member(scene.greta.own, "olga@example.org")
        signed_up = member(scene.greta.own, "nadia@example.org")
        person_record(scene.greta.own, about=recorded, author=GRETAS_PERSON)
        person_record(scene.greta.own, about=signed_up, author=signed_up)
        member(scene.greta.own, "iker@example.org", status=PersonStatus.INACTIVE)

        scene.synchronise()

        texts = list(scene.notices.told.values())
        assert [json.loads(text or "{}") for text in texts] == [{"members": [str(signed_up)]}]


def test_a_person_record_about_her_that_does_not_count_keeps_her_in_the_report(
    tmp_path: Path,
) -> None:
    # Iker, an annotator, holds no right to record a person, so his record changes nothing
    # (D-370, UC-10 E23), and Nadia still awaits a role.
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        nadia = member(scene.greta.own, _NADIA)
        person_record(scene.greta.own, about=nadia, author=iker, verdict=Verdict.NOT_COUNTED)

        scene.synchronise()

        assert _awaiting(scene) == [{"members": [str(nadia)]}]


def test_a_person_whom_greta_recorded_stays_out_of_the_report_while_her_record_waits(
    tmp_path: Path,
) -> None:
    # Greta recorded Iris with no role while no notary answers, so Iris's Person record waits
    # for its stamps, while her row already exists on Greta's computer (UC-44 E2, D-597).
    with access_scene(tmp_path) as scene:
        iris = member(scene.greta.own, _IRIS)
        recorded = _waiting_person_record(scene, about=iris)
        scene.world.silence_notaries()

        scene.synchronise()
        scene.synchronise()

        assert recorded in scene.greta.waiting()
        assert not _awaiting(scene)


@pytest.mark.parametrize("change", ["counted", "waiting"])
def test_a_coordinators_later_change_of_her_details_keeps_her_in_the_report(
    tmp_path: Path, change: str
) -> None:
    # Nadia signed up herself; Greta later changed only her details, which gives her no role,
    # whether that change arrived or still waits on Greta's computer.
    with access_scene(tmp_path) as scene:
        nadia = member(scene.greta.own, _NADIA)
        person_record(scene.greta.own, about=nadia, author=nadia, minute=1)
        if change == "waiting":
            _waiting_person_record(scene, about=nadia)
            scene.world.silence_notaries()
        else:
            person_record(scene.greta.own, about=nadia, author=GRETAS_PERSON, minute=2)

        scene.synchronise()

        assert _awaiting(scene) == [{"members": [str(nadia)]}]


def test_the_first_waiting_record_with_a_language_names_who_made_a_person_known() -> None:
    # Greta records Nadia, who later changes the language of her screens in a record of her own.
    maker = RecordMaker(FakeClock(), ComputerKeyId("5a" * 32))
    nadia = PersonId(uuid.uuid4())
    body = PersonBody(person=nadia, organisation=ORGANISATION, language=InterfaceLanguage.SPANISH)
    waiting = [
        WaitingRecord.stored(maker.make(PERSON, body, author=author))
        for author in (GRETAS_PERSON, nadia)
    ]

    assert first_waiting_authors(waiting) == {nadia: GRETAS_PERSON}


def test_a_silent_storage_is_asked_for_one_folder_and_the_next_exchange_checks_every_folder(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.accesses["coordinators"].append(LINK)
        scene.script.storage_answers = False

        with caplog.at_level(logging.WARNING, logger="pacha.synchronisation.access_check"):
            scene.synchronise()
        scene.script.storage_answers = True
        scene.synchronise()

        # The window waits for each question to a silent storage (UC-10 V1.2, D-379).
        assert len(caplog.records) == 1
        assert LINK not in scene.remaining("coordinators")
        assert len(scene.notices.told) == 1
        assert GRETA in {each.account for each in scene.remaining("coordinators")}


def test_a_folder_that_the_storage_does_not_find_leaves_the_others_checked(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        # The check reads the coordinators' folder before the third, in the order of the names.
        scene.script.absent.add("coordinators")
        scene.script.accesses["third"].append(LINK)

        scene.synchronise()

        assert LINK not in scene.remaining("third")


def test_a_removal_made_before_the_storage_fell_silent_stays_in_the_alert_and_its_record(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        nadia = member(scene.greta.own, _NADIA, Role.ANNOTATOR)
        scene.script.accesses["coordinators"] += [account(_IKER), account(_NADIA)]
        scene.script.silent_on.add(f"permission-{_NADIA}")

        scene.synchronise()

        assert _accounts(scene, "coordinators") == {GRETA, _NADIA}
        assert [(each["holder"], each["removed"]) for each in _accesses(scene)] == [
            (str(iker), True),
            (str(nadia), False),
        ]
        assert [access.holder for access in _removal(scene).accesses] == [iker]


def test_a_storage_that_falls_silent_on_a_removal_is_asked_for_no_other_change(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # The window waits for each question to a silent storage (D-379). The script falls silent on
    # Nadia alone, so whatever stays besides was never asked for.
    with access_scene(tmp_path) as scene:
        nadia = member(scene.greta.own, _NADIA, Role.ANNOTATOR)
        scene.script.accesses["coordinators"] += [account(_NADIA), LINK]
        scene.script.accesses["third"].append(LINK)
        scene.script.editors_can_share.add("shared")
        scene.script.silent_on.add(f"permission-{_NADIA}")

        with caplog.at_level(logging.WARNING, logger="pacha.synchronisation.access_check"):
            scene.synchronise()
        alert = _accesses(scene)
        link_stays = [LINK in scene.remaining(folder) for folder in ("coordinators", "third")]
        setting_on = set(scene.script.editors_can_share)
        scene.script.silent_on.clear()
        scene.synchronise()

        assert (link_stays, setting_on) == ([True, True], {"shared"})
        assert [(each["folder"], each["holder"], each["removed"]) for each in alert] == [
            ("CoordinatorsFolder", str(nadia), False),
            ("CoordinatorsFolder", None, False),
            ("ThirdFolder", None, False),
        ]
        assert len(caplog.records) == 1
        # The next exchange makes every change that waited.
        assert _accounts(scene, "coordinators") == _accounts(scene, "third") == {GRETA}
        assert not scene.script.editors_can_share


def test_a_storage_silent_on_a_drives_member_leaves_her_for_the_next_exchange(
    tmp_path: Path,
) -> None:
    # Iker and Nadia are inactive members of the shared drive that holds the three folders. The
    # storage takes Iker out of the drive and stops answering on Nadia, so the check asks it for
    # nothing more. Iker's two other folders left with the drive, which this check cannot know.
    with access_scene(tmp_path) as scene:
        iker, nadia = (member(scene.greta.own, who, Role.ANNOTATOR) for who in (_IKER, _NADIA))
        for person in (iker, nadia):
            end_access(scene.greta.own, person, deleted=False)
        scene.script.drive_members |= {StorageAccountId(_IKER), StorageAccountId(_NADIA)}
        scene.script.silent_on.add(f"member-{_NADIA}")

        scene.synchronise()
        alert, removal = _accesses(scene), _removal(scene)
        members_after = set(scene.script.drive_members)
        scene.script.silent_on.clear()
        scene.synchronise()

        folders = ("CoordinatorsFolder", "SharedFolder", "ThirdFolder")
        assert [(each["folder"], each["holder"]) for each in alert] == [
            (folder, str(person)) for folder in folders for person in (iker, nadia)
        ]
        assert [each["removed"] for each in alert] == [True, False, False, False, False, False]
        assert [(access.folder, access.holder) for access in removal.accesses] == [
            (FolderKind.COORDINATORS_FOLDER, iker)
        ]
        assert members_after == {_NADIA}
        assert not scene.script.drive_members


def test_a_storage_silent_on_a_folders_setting_holds_back_no_removal(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        for folder in ("coordinators", "third"):
            scene.script.accesses[folder].append(LINK)
            scene.script.editors_can_share.add(folder)
        scene.script.silent_on.add("coordinators")

        scene.synchronise()

        assert LINK not in scene.remaining("coordinators") + scene.remaining("third")
        assert [(each["folder"], each["removed"]) for each in _accesses(scene)] == [
            ("CoordinatorsFolder", True),
            ("ThirdFolder", True),
        ]
        # The check asked for no other setting after the silence.
        assert scene.script.editors_can_share == {"coordinators", "third"}


def test_a_setting_that_the_storage_keeps_on_leaves_the_others_to_turn_off(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.editors_can_share |= {"coordinators", "third"}
        scene.script.kept.add("coordinators")

        scene.synchronise()

        assert _removal(scene).sharing_turned_off == (FolderKind.THIRD_FOLDER,)


def test_a_check_that_removes_an_access_records_what_it_removed_and_turned_off(
    tmp_path: Path,
) -> None:
    # The record tells every other coordinator, whose computer finds the access gone (D-877).
    with access_scene(tmp_path) as scene:
        scene.script.accesses["coordinators"].append(LINK)
        scene.script.accesses["shared"].append(account(_STRANGER))
        scene.script.editors_can_share.add("shared")

        scene.synchronise()

        assert _removal(scene) == FolderAccessRemovalBody(
            accesses=(removed_link(FolderKind.COORDINATORS_FOLDER),),
            sharing_turned_off=(FolderKind.SHARED_FOLDER,),
        )


def test_the_record_names_a_member_by_her_identifier_and_holds_no_account_of_hers(
    tmp_path: Path,
) -> None:
    # Anonymising Iker later erases his contact, and an uploaded record never changes, so the
    # record names him and Greta, who gave the access, by identifier only (D-770, TC-15).
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        scene.script.accesses["coordinators"].append(account(_IKER))

        scene.synchronise()

        (record,) = _removal_records(scene)
        assert read_body(FolderAccessRemovalBody, record).accesses == (
            RemovedAccess(
                folder=FolderKind.COORDINATORS_FOLDER,
                audience=Audience.ACCOUNT,
                holder=iker,
                account=None,
                granter=GRETAS_PERSON,
                granted_by=None,
                granted_at=dt.datetime(2030, 1, 6, 16, 30, tzinfo=dt.UTC),
            ),
        )
        assert not {_IKER, GRETA} & set(json.dumps(record.body).split('"'))


def test_the_record_keeps_the_accounts_of_an_access_that_names_no_person(tmp_path: Path) -> None:
    # A stranger's account and a helper's account are the contact of no person of PACHA, so no
    # anonymising ever needs to erase them from the record (D-770).
    with access_scene(tmp_path) as scene:
        helper = StorageAccountId("helper@example.net")
        scene.script.accesses["coordinators"].append(replace(account(_STRANGER), granted_by=helper))

        scene.synchronise()

        ((holder, kept, granter, granted_by),) = [
            (each.holder, each.account, each.granter, each.granted_by)
            for each in _removal(scene).accesses
        ]
        assert (holder, kept, granter, granted_by) == (None, _STRANGER, None, helper)


def test_a_check_that_only_turns_a_setting_off_records_it(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.editors_can_share.add("coordinators")

        scene.synchronise()

        assert _removal(scene) == FolderAccessRemovalBody(
            accesses=(), sharing_turned_off=(FolderKind.COORDINATORS_FOLDER,)
        )


def test_a_check_that_only_reports_an_access_writes_no_record(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.accesses["shared"].append(account(_STRANGER))

        scene.synchronise()

        assert _accesses(scene)
        assert not _removal_records(scene)


def test_the_check_runs_after_an_exchange_that_the_store_refused(tmp_path: Path) -> None:
    # An extra access must leave at once, so a store full of answers stops no removal (D-877).
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR)
        scene.script.accesses["coordinators"].append(account(_IKER))
        scene.greta.append(1)
        scene.world.store.refuse = _full

        scene.synchronise()

        assert _accounts(scene, "coordinators") == {GRETA}
        assert [(each["holder"], each["removed"]) for each in _accesses(scene)] == [
            (str(iker), True)
        ]


def _full() -> Exception:
    return CloudStoreFullError("the store refuses every write")


def _anonymise(scene: AccessScene, person: PersonId, *, verdict: Verdict = Verdict.COUNTS) -> None:
    """Erase a person's names from Greta's file, and keep the record that anonymises her.

    The record arrived two minutes after the start, so it is her latest Person record, and it
    names no status.
    """
    body = PersonBody(person=person, organisation=ORGANISATION, anonymised=True)
    with scene.greta.own.transaction() as connection:
        MembershipRows(connection).put_person(body)
    kept = body.model_dump(mode="json", exclude_none=True)
    keep_record(scene.greta.own, PERSON, kept, minute=2, verdict=verdict)


def _delete(scene: AccessScene, person: PersonId) -> None:
    """Take a person's row from Greta's file, as a deletion that still waits does."""
    body = PersonRemovalBody(person=person, organisation=ORGANISATION)
    with scene.greta.own.transaction() as connection:
        MembershipRows(connection).put_person_removal(body)


def _kept(scene: AccessScene) -> dict[PersonId, StorageAccountId]:
    """Read the accounts that Greta's file keeps for people whose contact an act erased."""
    return EndedAccess(scene.greta.own.connection).kept_accounts()


def _accounts(scene: AccessScene, folder: str) -> set[str | None]:
    return {access.account for access in scene.remaining(folder)}


def _accesses(scene: AccessScene) -> list[dict[str, object]]:
    """Read the accesses of Greta's one FolderAccess notice."""
    (text,) = [
        text
        for (_, kind, _), text in scene.notices.told.items()
        if kind is NoticeKind.FOLDER_ACCESS
    ]
    return list(json.loads(text or "{}")["accesses"])


def _awaiting(scene: AccessScene) -> list[dict[str, object]]:
    return [
        json.loads(text or "{}")
        for (_, kind, _), text in scene.notices.told.items()
        if kind is NoticeKind.MEMBER_AWAITING_ROLE
    ]


def _removal_records(scene: AccessScene) -> list[Record]:
    """List the FolderAccessRemoval records that wait in Greta's outbox."""
    return [record for record in scene.greta.waiting() if record.type == FOLDER_ACCESS_REMOVAL]


def _removal(scene: AccessScene) -> FolderAccessRemovalBody:
    """Read the body of the one FolderAccessRemoval record that waits in Greta's outbox."""
    (record,) = _removal_records(scene)
    return read_body(FolderAccessRemovalBody, record)


def _waiting_person_record(scene: AccessScene, *, about: PersonId) -> Record:
    """Put a Person record of Greta's about a person in her outbox, as ``create_person`` does."""
    # The command writes the language of the computer, which makes the person known (UC-36 V8).
    body = PersonBody(person=about, organisation=ORGANISATION, language=InterfaceLanguage.SPANISH)
    record = scene.greta.record(PERSON, **body.model_dump(mode="json", exclude_none=True))
    scene.greta.outbox.append(record)
    return record
