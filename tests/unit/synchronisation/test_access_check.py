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
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, StorageAccountId
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.access_check import (
    AccessVerdict,
    access_verdict,
    first_waiting_authors,
)
from pacha.synchronisation.ports import CloudStoreFullError
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
    PERSON,
    Audience,
    FolderAccessRemovalBody,
    PersonBody,
    RecordMaker,
    RemovedAccess,
    read_body,
)
from pacha.synchronisation.store import MembershipRows
from tests.support.clock import START, FakeClock
from tests.support.exchange_world import ORGANISATION
from tests.support.exchange_world import PERSON as GRETAS_PERSON
from tests.support.folder_access import (
    GRETA,
    LINK,
    AccessScene,
    access_scene,
    account,
    member,
    removed_link,
)
from tests.support.store_room import grant_role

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


@given(
    folder=st.sampled_from(FolderKind),
    roles=st.none() | st.frozensets(st.sampled_from(Role)),
)
def test_an_account_keeps_a_folder_exactly_when_its_roles_open_it(
    folder: FolderKind, roles: frozenset[Role] | None
) -> None:
    verdict = access_verdict(folder, Audience.ACCOUNT, roles)

    if roles is None:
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
)
def test_a_group_counts_as_no_member_and_a_link_always_leaves(
    folder: FolderKind, roles: frozenset[Role] | None
) -> None:
    group = access_verdict(folder, Audience.GROUP, roles)
    link = access_verdict(folder, Audience.ANYONE, roles)

    assert group is access_verdict(folder, Audience.ACCOUNT, None)
    assert link is AccessVerdict.REMOVE


def test_a_computer_whose_person_is_no_coordinator_checks_nothing(tmp_path: Path) -> None:
    with access_scene(tmp_path, coordinator=False) as scene:
        scene.script.accesses["coordinators"].append(LINK)
        scene.script.editors_can_share.add("shared")

        scene.synchronise()

        assert LINK in scene.remaining("coordinators")
        assert scene.script.editors_can_share == {"shared"}
        assert not scene.notices.told


def test_an_inactive_members_access_to_the_shared_folder_is_reported(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        iker = member(scene.greta.own, _IKER, Role.ANNOTATOR, status=PersonStatus.INACTIVE)
        scene.script.accesses["shared"].append(account(_IKER))

        scene.synchronise()

        assert _IKER in _accounts(scene, "shared")
        assert [(each["holder"], each["removed"]) for each in _accesses(scene)] == [
            (str(iker), False)
        ]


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
        _person_record(scene.greta.own, about=lena, author=GRETAS_PERSON)
        scene.script.accesses["shared"].append(account(_LENA))

        scene.synchronise()

        assert _LENA in _accounts(scene, "shared")
        assert not scene.notices.told


def test_a_person_that_a_coordinator_recorded_awaits_no_role_in_the_report(tmp_path: Path) -> None:
    with access_scene(tmp_path) as scene:
        recorded = member(scene.greta.own, "olga@example.org")
        signed_up = member(scene.greta.own, "nadia@example.org")
        _person_record(scene.greta.own, about=recorded, author=GRETAS_PERSON)
        _person_record(scene.greta.own, about=signed_up, author=signed_up)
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
        _person_record(scene.greta.own, about=nadia, author=iker, verdict=Verdict.NOT_COUNTED)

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
        _person_record(scene.greta.own, about=nadia, author=nadia, minute=1)
        if change == "waiting":
            _waiting_person_record(scene, about=nadia)
            scene.world.silence_notaries()
        else:
            _person_record(scene.greta.own, about=nadia, author=GRETAS_PERSON, minute=2)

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


def test_a_storage_that_does_not_answer_leaves_the_check_for_the_next_exchange(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.accesses["coordinators"].append(LINK)
        scene.script.storage_answers = False

        with caplog.at_level(logging.WARNING, logger="pacha.synchronisation.access_check"):
            scene.synchronise()
        scene.script.storage_answers = True
        scene.synchronise()

        assert len(caplog.records) == 3
        assert LINK not in scene.remaining("coordinators")
        assert len(scene.notices.told) == 1
        assert GRETA in {each.account for each in scene.remaining("coordinators")}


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


def test_a_storage_silent_on_a_folders_setting_keeps_the_removals_in_the_alert(
    tmp_path: Path,
) -> None:
    with access_scene(tmp_path) as scene:
        scene.script.accesses["coordinators"].append(LINK)
        scene.script.editors_can_share.add("coordinators")
        scene.script.silent_on.add("coordinators")

        scene.synchronise()

        assert LINK not in scene.remaining("coordinators")
        assert [(each["audience"], each["removed"]) for each in _accesses(scene)] == [
            ("Anyone", True)
        ]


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


def _person_record(
    own: OwnFile,
    *,
    about: PersonId,
    author: PersonId,
    minute: int = 1,
    verdict: Verdict = Verdict.COUNTS,
) -> None:
    """Keep a Person record about a person, as its arrival leaves it, a minute after the start."""
    identifier = str(uuid.uuid4())
    arrived = to_column(START + dt.timedelta(minutes=minute))
    with own.transaction() as connection:
        connection.execute(
            'INSERT INTO "record" ("id", "identifier", "type", "version", "author", "key", "time",'
            ' "body", "verdict", "arrived_at", "file", "line")'
            " VALUES (?, ?, ?, 1, ?, 'key', ?, ?, ?, ?, 'file', 'line')",
            (
                identifier,
                identifier,
                PERSON,
                str(author),
                arrived,
                json.dumps({"person": str(about), "language": InterfaceLanguage.SPANISH}),
                verdict.value,
                arrived,
            ),
        )
