"""Integration tests of the person files that each exchange reads, over a store of files.

Beatriz and Greta coordinate, and Mía annotates. Beatriz records Félix as a third coordinator, so
his full name and his contact travel in his two person files alone (D-770, D-933). The people and
their accounts are invented.
"""

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

import pytest
from pydantic import JsonValue

from pacha.shared_kernel.enumerations import (
    FolderKind,
    NoticeKind,
    PersonStatus,
    Role,
    SynchronisationScope,
)
from pacha.shared_kernel.enumerations import SynchronisationTrigger as Trigger
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.folder_paths import LoneFolders
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    FolderItems,
    PersonFiles,
)
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
    PERSON,
    PERSON_FILE_ERASURE,
    Audience,
)
from pacha.synchronisation.records import ORGANISATION as ORGANISATION_RECORD
from pacha.synchronisation.store import MembershipRows
from tests.support.exchange_world import (
    ORGANISATION,
    SHARED,
    Computer,
    HalfWritingStore,
    World,
    world_in,
)
from tests.support.folder_access import LINK, account
from tests.support.membership import found, grant, person_of, put, set_status, sign_up
from tests.support.misplaced_copy import COORDINATORS, THIRD
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_changes import NetworkListing
from tests.support.store_room import KeptNotices
from tests.support.synchronisation import FakeCloudStore

_KINDS: Final = {
    SHARED.folder: FolderKind.SHARED_FOLDER,
    COORDINATORS.folder: FolderKind.COORDINATORS_FOLDER,
}
_FELIX: Final = person_of("felix")
_NAME: Final = "Félix Navas"
_CONTACT: Final = "felix@example.org"
_STRANGER: Final = "stranger@example.org"
_MIA: Final = "mia@example.org"
_REFUSED: Final = CloudStoreRefusedError(f"the store refuses the file of {_NAME}, {_CONTACT}")
_SILENT: Final = CloudStoreUnreachableError(f"no answer about {_NAME}, {_CONTACT}")


def _path(folder: str, person: PersonId = _FELIX) -> str:
    return f"{folder}/people/{person}.json"


_NAMES_FILE: Final = _path(SHARED.folder)
_CONTACT_FILE: Final = _path(COORDINATORS.folder)
_NAMES_FOLDER: Final = f"{SHARED.folder}/people"
_CONTACT_FOLDER: Final = f"{COORDINATORS.folder}/people"


class _Store(HalfWritingStore):
    """The fake store, which lists the person files read and fails on the paths that a test names.

    Attributes:
        read: The person files downloaded, in order.
        failing: The error that each path raises.
    """

    def __init__(self) -> None:
        super().__init__()
        self.read: list[str] = []
        self.failing: dict[str, CloudStoreError] = {}

    def read_file(self, path: str) -> bytes:
        if "/people/" in path:
            self.read.append(path)
        if path in self.failing:
            raise self.failing[path]
        return super().read_file(path)


@dataclass
class _Listing(NetworkListing):
    """The listing of the fake store, which fails on the folders that a test names.

    Attributes:
        failing: The error that each folder raises; the empty name stands for every folder.
        asked: The folders listed, in order.
        hidden: The folders that the storage lists as empty ones.
        same_time: Whether every file shows one time of change, as on a storage of coarse times.
    """

    failing: dict[str, CloudStoreError] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)
    hidden: set[str] = field(default_factory=set)
    same_time: bool = False

    @property
    def people_asked(self) -> list[str]:
        """The folders of person files that a computer asked for, in order."""
        return [folder for folder in self.asked if folder.endswith("/people")]

    def list_folder(self, folder: str) -> FolderItems:
        self.asked.append(folder)
        for failing in {folder, ""} & self.failing.keys():
            raise self.failing[failing]
        listed = super().list_folder(folder)
        if folder in self.hidden:
            return replace(listed, items=())
        if self.same_time:
            return replace(listed, items=tuple(replace(i, modified="t") for i in listed.items))
        return listed


@dataclass(frozen=True)
class _Team:  # pylint: disable=too-many-instance-attributes  # A test reaches each part.
    """The three computers, their store and what Greta's computer learns of the accesses."""

    world: World
    store: _Store
    listing: _Listing
    beatriz: Computer
    greta: Computer
    mia: Computer
    accesses: ConsoleScript
    notices: KeptNotices

    @property
    def writer(self) -> RcloneStorageProvider:
        """The adapter that writes the person files, as each command of the core does."""
        folders = LoneFolders(shared=SHARED.folder, coordinators=COORDINATORS.folder)
        return RcloneStorageProvider(self.store, (), organisation=folders)

    def write_files(self, full_name: str = _NAME, contact: str = _CONTACT) -> None:
        """Write Félix's two person files, as ``create_person`` does."""
        self.writer.write_contact_file(_FELIX, contact)
        self.writer.write_person_file(PersonFiles(_FELIX, full_name, None, contact))

    def record_felix(self) -> None:
        """Record Félix on Beatriz's computer, with the coordinator role."""
        put(self.beatriz, PERSON, {"person": str(_FELIX), "organisation": str(ORGANISATION)})
        grant(self.beatriz, _FELIX, Role.COORDINATOR, self.world.clock.now())

    def share(self, *accounts: str, folder: str = COORDINATORS.folder) -> None:
        """Open a folder to each account, and to anyone through a link that Félix made."""
        link = replace(LINK, granted_by=StorageAccountId(_CONTACT))
        self.accesses.accesses[folder] = [link, *map(account, accounts)]

    def accounts(self, folder: str = COORDINATORS.folder) -> list[str | None]:
        """Give the accounts that can open a folder; None for a link."""
        return [access.account for access in self.accesses.accesses[folder]]

    def alerts(self) -> list[dict[str, list[dict[str, object]]]]:
        """Give each alert of the access check on Greta's computer, in order."""
        return [
            json.loads(text or "{}")
            for (_, kind, _), text in self.notices.told.items()
            if kind is NoticeKind.FOLDER_ACCESS
        ]

    def run(self, *computers: Computer) -> None:
        """Run one exchange of each computer, five minutes apart."""
        for computer in computers:
            self.world.advance()
            computer.service.synchronise(
                computer.author, Trigger.REQUEST, SynchronisationScope.RECORDS_ONLY
            )


def _known(computer: Computer) -> tuple[str | None, str | None] | None:
    """Give the full name and the contact of Félix on a computer; None without a row of his."""
    felix = MembershipRows(computer.own.connection).person(_FELIX)
    return None if felix is None else (felix.full_name, felix.contact)


def _record_files(team: _Team, holding: str = "") -> str:
    """Give the text of the store's record files that hold a word, such as a record's type."""
    texts = [text.decode() for path, text in team.store.files.items() if "/records/" in path]
    return "\n".join(text for text in texts if holding in text)


def _anonymised() -> dict[str, JsonValue]:
    """Give the body of the Person record that anonymises Félix."""
    return {"person": str(_FELIX), "organisation": str(ORGANISATION), "anonymised": True}


@pytest.fixture
def team(tmp_path: Path) -> Iterator[_Team]:
    store = _Store()
    listing = _Listing(store)
    accesses, notices = ConsoleScript(), KeptNotices()
    accesses.accesses[COORDINATORS.folder] = [account(_CONTACT)]
    with world_in(tmp_path / "world", store) as world:
        world.acts = MembershipCheck()
        both = FolderList((SHARED, COORDINATORS))
        beatriz = world.computer(
            "beatriz",
            author=person_of("beatriz"),
            reacts=True,
            kinds=_KINDS,
            plan=both,
            changes=listing,
        )
        greta = world.computer(
            "greta",
            author=person_of("greta"),
            reacts=True,
            kinds=_KINDS,
            plan=both,
            changes=listing,
            notices=notices,
            sharing=ScriptedStorage(FakeCloudStore(), accesses),
        )
        mia = world.computer(
            "mia", author=person_of("mia"), reacts=True, kinds=_KINDS, changes=listing
        )
        found(beatriz)
        put(beatriz, ORGANISATION_RECORD, {"organisation": str(ORGANISATION), "name": "Bosque"})
        now = world.clock.now()
        grant(beatriz, beatriz.author, Role.COORDINATOR, now)
        sign_up(greta)
        sign_up(mia)
        grant(beatriz, greta.author, Role.COORDINATOR, now)
        grant(beatriz, mia.author, Role.ANNOTATOR, now)
        made = _Team(world, store, listing, beatriz, greta, mia, accesses, notices)
        made.run(beatriz, mia)
        yield made


@pytest.fixture
def recorded(team: _Team) -> _Team:
    """Félix recorded by Beatriz, and one exchange of each computer."""
    team.write_files()
    team.record_felix()
    team.run(team.beatriz, team.greta, team.mia)
    return team


def test_every_computer_learns_his_name_and_a_coordinators_his_contact_too(
    recorded: _Team,
) -> None:
    assert _known(recorded.greta) == (_NAME, _CONTACT)
    assert _known(recorded.mia) == (_NAME, None)
    namesake = recorded.greta.service.get_person_by_full_name(recorded.greta.author, _NAME)
    assert namesake is not None


def test_the_access_check_keeps_the_access_of_a_coordinator_recorded_elsewhere(
    recorded: _Team,
) -> None:
    assert recorded.accesses.accesses[COORDINATORS.folder] == [account(_CONTACT)]
    assert not recorded.notices.episodes(NoticeKind.FOLDER_ACCESS)


@pytest.mark.parametrize("failure", [_REFUSED, _SILENT], ids=["refusal", "silence"])
@pytest.mark.parametrize("fails", ["file", "listing"])
def test_the_check_leaves_an_unknown_account_while_the_store_fails_to_give_a_contact(
    team: _Team, caplog: pytest.LogCaptureFixture, fails: str, failure: CloudStoreError
) -> None:
    failing = team.store.failing if fails == "file" else team.listing.failing
    path = _CONTACT_FILE if fails == "file" else _CONTACT_FOLDER
    failing[path] = failure
    team.share(_CONTACT, _STRANGER)
    team.write_files()
    team.record_felix()
    team.run(team.beatriz, team.greta)
    waited = team.accounts()
    logged = caplog.text

    failing.clear()
    team.run(team.greta)

    # Félix is a coordinator whose contact this computer lacks, so nothing tells him from the
    # stranger. The link needs no contact, so it leaves at once (UC-10 E10.2).
    assert waited == [_CONTACT, _STRANGER]
    assert team.accounts() == [_CONTACT]
    assert path in logged
    assert type(failure).__name__ in logged
    assert _CONTACT not in logged


def test_the_alert_and_the_record_leave_out_an_account_that_may_be_a_members(team: _Team) -> None:
    # Greta's computer lacks Félix's contact and holds that of Mía, who is no coordinator.
    team.store.failing[_CONTACT_FILE] = _REFUSED
    team.writer.write_contact_file(team.mia.author, _MIA)
    team.share(_CONTACT, _MIA)
    group = replace(account("group@example.net"), audience=Audience.GROUP)
    team.accesses.accesses[COORDINATORS.folder].append(group)
    team.write_files()
    team.record_felix()

    # The second exchange sends the record that the first one wrote.
    team.run(team.beatriz, team.greta, team.greta)

    told = [
        (each["audience"], each["holder"], each["account"], each["granted_by"], each["removed"])
        for each in team.alerts()[0]["accesses"]
    ]
    assert told == [
        ("Anyone", None, None, None, True),
        ("Account", None, None, None, False),
        ("Account", str(team.mia.author), None, None, True),
        ("Group", None, "group@example.net", None, True),
    ]
    # A group is no member, so the check removes it and names its address.
    assert team.accounts() == [_CONTACT]
    record = _record_files(team, FOLDER_ACCESS_REMOVAL)
    assert "group@example.net" in record
    assert _CONTACT not in record


def test_the_check_removes_no_unknown_account_when_the_connection_is_lost(team: _Team) -> None:
    # The storage's own interface still answers while the store does not.
    team.store.failing[_CONTACT_FILE] = _REFUSED
    team.write_files()
    team.record_felix()
    team.run(team.beatriz, team.greta)
    team.listing.failing[""] = _SILENT
    team.share(_CONTACT)

    team.run(team.greta)

    # An extra access leaves after a failed exchange too, as the link does (D-877).
    assert team.accounts() == [_CONTACT]


def test_the_check_removes_no_unknown_account_while_a_contact_file_is_damaged(
    team: _Team,
) -> None:
    team.write_files()
    team.store.files[_CONTACT_FILE] = team.store.files[_CONTACT_FILE][:-1]
    team.record_felix()
    team.share(_CONTACT, _STRANGER)
    team.run(team.beatriz, team.greta)
    first = team.accounts()

    team.run(team.greta)

    # The second exchange downloads nothing, and Félix's row still shows that a contact is missing.
    assert first == team.accounts() == [_CONTACT, _STRANGER]
    assert team.store.read.count(_CONTACT_FILE) == 2  # Beatriz's computer and Greta's, once each.


@pytest.mark.parametrize("missing", ["mia", "felix"])
def test_one_missing_contact_among_several_leaves_every_unknown_account(
    team: _Team, missing: str
) -> None:
    team.write_files()
    team.writer.write_contact_file(team.mia.author, _MIA)
    team.store.files[_path(COORDINATORS.folder, person_of(missing))] = b"{"
    team.record_felix()
    team.share(_STRANGER)

    team.run(team.beatriz, team.greta)

    # The computer reads Mía's file first and Félix's last.
    assert team.accounts() == [_STRANGER]


@pytest.mark.parametrize("spoilt", ["damaged", "refused"])
def test_a_spoilt_contact_file_holds_no_removal_back_where_the_contact_is_known(
    recorded: _Team, spoilt: str
) -> None:
    recorded.store.files[_CONTACT_FILE] += b"}"
    if spoilt == "refused":
        recorded.store.failing[_CONTACT_FILE] = _REFUSED
    recorded.share(_CONTACT, _STRANGER)
    recorded.run(recorded.greta)
    first = recorded.accounts()
    recorded.share(_CONTACT, _STRANGER)

    recorded.run(recorded.greta)

    assert first == recorded.accounts() == [_CONTACT]


def test_the_check_removes_no_unknown_account_without_the_coordinators_folder(
    recorded: _Team,
) -> None:
    # Nadia is a new coordinator, and the storage has not shared the coordinators' folder with her.
    nadia = recorded.world.computer(
        "nadia",
        author=person_of("nadia"),
        reacts=True,
        kinds={SHARED.folder: FolderKind.SHARED_FOLDER, THIRD.folder: FolderKind.THIRD_FOLDER},
        plan=FolderList((SHARED, THIRD)),
        changes=recorded.listing,
        notices=KeptNotices(),
        sharing=ScriptedStorage(FakeCloudStore(), recorded.accesses),
    )
    sign_up(nadia)
    grant(recorded.beatriz, nadia.author, Role.COORDINATOR, recorded.world.clock.now())
    recorded.share(_CONTACT, folder=THIRD.folder)

    recorded.run(recorded.beatriz, nadia)

    assert recorded.accounts(THIRD.folder) == [_CONTACT]


def test_the_check_removes_no_unknown_account_while_the_coordinators_folder_looks_empty(
    team: _Team,
) -> None:
    # rclone lists a folder that the storage denies as an empty one.
    team.listing.hidden.add(_CONTACT_FOLDER)
    team.write_files()
    team.record_felix()
    team.share(_CONTACT)

    team.run(team.beatriz, team.greta)

    assert team.accounts() == [_CONTACT]


def test_a_contact_file_that_the_store_lost_is_not_asked_for(recorded: _Team) -> None:
    del recorded.store.files[_CONTACT_FILE]
    recorded.writer.write_contact_file(recorded.mia.author, _MIA)
    recorded.share(_CONTACT, _STRANGER)
    recorded.store.read.clear()

    recorded.run(recorded.greta)

    assert _CONTACT_FILE not in recorded.store.read
    assert recorded.accounts() == [_CONTACT]


def test_an_exchange_that_a_full_store_ends_still_reads_the_person_files(team: _Team) -> None:
    team.write_files()
    team.record_felix()
    team.run(team.beatriz, team.greta)
    team.write_files("Félix Navas Ibarra")
    team.greta.append()
    team.store.refuse = lambda: CloudStoreFullError("the store has no room")

    team.run(team.greta)

    assert team.greta.store.last_outcome(team.greta.key) is ExchangeOutcome.FULL
    assert _known(team.greta) == ("Félix Navas Ibarra", _CONTACT)


@pytest.mark.parametrize("fails", ["file", "listing"])
def test_a_silence_in_the_shared_folder_ends_the_whole_reading(team: _Team, fails: str) -> None:
    failing = team.store.failing if fails == "file" else team.listing.failing
    failing[_NAMES_FILE if fails == "file" else _NAMES_FOLDER] = _SILENT
    team.write_files()
    team.record_felix()
    team.share(_CONTACT)
    team.run(team.beatriz)
    team.listing.asked.clear()

    team.run(team.greta)

    # rclone may try each call for minutes, and the window waits meanwhile (D-379).
    assert team.listing.people_asked == [_NAMES_FOLDER]
    assert team.accounts() == [_CONTACT]


@pytest.mark.parametrize("fails", ["file", "listing"])
def test_a_refusal_in_the_shared_folder_holds_no_removal_back(team: _Team, fails: str) -> None:
    # Any member can spoil a file of the shared folder, and an extra access must still leave.
    failing = team.store.failing if fails == "file" else team.listing.failing
    failing[_NAMES_FILE if fails == "file" else _NAMES_FOLDER] = _REFUSED
    team.accesses.accesses[COORDINATORS.folder].append(account(_STRANGER))
    team.write_files()
    team.record_felix()

    team.run(team.beatriz, team.greta)

    assert _known(team.greta) == (None, _CONTACT)
    assert team.accesses.accesses[COORDINATORS.folder] == [account(_CONTACT)]


@pytest.mark.parametrize(
    ("failure", "read"),
    [(CloudStoreRefusedError("refused"), 2), (CloudStoreUnreachableError("silent"), 1)],
    ids=["a refusal lets the next file through", "a silence ends the reading"],
)
def test_a_file_that_fails_waits_for_the_next_exchange(
    recorded: _Team, failure: CloudStoreError, read: int
) -> None:
    greta = recorded.greta
    recorded.writer.write_person_file(PersonFiles(greta.author, "Greta Paz", None, None))
    recorded.write_files("Félix Navas Ibarra")
    for path in (_NAMES_FILE, _path(SHARED.folder, greta.author)):
        recorded.store.failing[path] = failure
    recorded.store.read.clear()
    recorded.run(recorded.mia)
    first = list(recorded.store.read)

    recorded.store.failing.clear()
    recorded.run(recorded.mia)

    assert len(first) == read
    assert _known(recorded.mia) == ("Félix Navas Ibarra", None)
    shown = MembershipRows(recorded.mia.own.connection).person(greta.author)
    assert shown is not None
    assert shown.full_name == "Greta Paz"


def test_an_exchange_without_a_change_downloads_no_person_file(recorded: _Team) -> None:
    downloaded = sorted(recorded.store.read)
    recorded.store.read.clear()

    recorded.run(recorded.beatriz, recorded.greta, recorded.mia)

    # Each coordinator's computer read both files once, and Mía's the shared one.
    assert downloaded == sorted([_NAMES_FILE] * 3 + [_CONTACT_FILE] * 2)
    assert not recorded.store.read


def test_a_file_written_again_gives_its_new_text(recorded: _Team) -> None:
    recorded.write_files("Félix Navas Ibarra", "felix.navas@example.org")

    recorded.run(recorded.greta, recorded.mia)

    assert _known(recorded.greta) == ("Félix Navas Ibarra", "felix.navas@example.org")
    assert _known(recorded.mia) == ("Félix Navas Ibarra", None)


def test_a_file_of_another_size_is_read_again_under_the_same_time(team: _Team) -> None:
    team.listing.same_time = True
    team.write_files()
    team.record_felix()
    team.run(team.beatriz, team.mia)
    team.write_files("Félix Navas Ibarra")

    team.run(team.mia)

    assert _known(team.mia) == ("Félix Navas Ibarra", None)


def test_a_file_waits_for_the_record_of_its_person(team: _Team) -> None:
    team.write_files()
    team.run(team.greta)
    before = _known(team.greta), list(team.store.read)

    team.record_felix()
    team.run(team.beatriz, team.greta)

    assert before == (None, [])
    assert _known(team.greta) == (_NAME, _CONTACT)


@pytest.mark.parametrize("folder", list(_KINDS))
def test_a_file_put_back_after_an_erasure_changes_nothing(
    recorded: _Team, monkeypatch: pytest.MonkeyPatch, folder: str
) -> None:
    # One note alone counts, so nothing but the note empties the row (UC-36 E7).
    body: dict[str, JsonValue] = {"person": str(_FELIX), "folder": _KINDS[folder].value}
    put(recorded.beatriz, PERSON_FILE_ERASURE, body)
    # The store keeps both files, as after a removal that it refused or a file put back.
    monkeypatch.setattr(recorded.store, "remove_file", lambda _path: None)
    recorded.run(recorded.beatriz, recorded.greta, recorded.mia)
    erased = _known(recorded.greta), _known(recorded.mia)
    recorded.write_files("Félix Navas Ibarra")
    recorded.store.read.clear()

    recorded.run(recorded.greta, recorded.mia)

    assert erased == ((None, None), (None, None))
    assert (_known(recorded.greta), _known(recorded.mia)) == erased
    assert not recorded.store.read


def test_an_erasure_that_stops_counting_gives_his_name_and_contact_back(
    recorded: _Team, monkeypatch: pytest.MonkeyPatch
) -> None:
    body: dict[str, JsonValue] = {"person": str(_FELIX), "folder": "SharedFolder"}
    put(recorded.beatriz, PERSON_FILE_ERASURE, body)
    monkeypatch.setattr(recorded.store, "remove_file", lambda _path: None)
    recorded.run(recorded.beatriz, recorded.greta, recorded.mia)
    erased = _known(recorded.greta), _known(recorded.mia)
    # A record that lands late, such as the end of Beatriz's role, makes the arrival check judge
    # the note again (D-370).
    for computer in (recorded.greta, recorded.mia):
        with computer.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ? WHERE type = ?",
                (Verdict.NOT_COUNTED.value, PERSON_FILE_ERASURE),
            )

    recorded.run(recorded.greta, recorded.mia)

    assert erased == ((None, None), (None, None))
    assert (_known(recorded.greta), _known(recorded.mia)) == ((_NAME, _CONTACT), (_NAME, None))


def test_an_anonymised_person_takes_no_name_from_a_file_that_the_store_still_holds(
    recorded: _Team,
) -> None:
    put(recorded.beatriz, PERSON, _anonymised())
    recorded.run(recorded.beatriz, recorded.greta)
    recorded.write_files("Félix Navas Ibarra")

    recorded.run(recorded.greta)

    assert _known(recorded.greta) == (None, None)


def test_a_refused_anonymisation_gives_his_name_back(recorded: _Team) -> None:
    # Mía is no coordinator, so every computer refuses her act at its arrival (D-370). Her own
    # computer applied it while it waited.
    record = put(recorded.mia, PERSON, _anonymised())
    recorded.mia.bus.hand_on_waiting([record])
    while_it_waited = _known(recorded.mia)

    recorded.run(recorded.mia)

    assert while_it_waited == (None, None)
    assert _known(recorded.mia) == (_NAME, None)


def test_a_contact_in_a_file_of_the_shared_folder_reaches_no_row(recorded: _Team) -> None:
    planted = {"person": str(_FELIX), "full_name": _NAME, "contact": _STRANGER}
    recorded.store.files[_NAMES_FILE] = json.dumps(planted).encode()

    recorded.run(recorded.greta, recorded.mia)

    assert _known(recorded.greta) == (_NAME, _CONTACT)
    assert _known(recorded.mia) == (_NAME, None)


def test_a_damaged_file_changes_nothing_and_the_log_names_it_once(
    recorded: _Team, caplog: pytest.LogCaptureFixture
) -> None:
    recorded.store.files[_CONTACT_FILE] = b'{"contact": "stranger@example.org"'

    recorded.run(recorded.greta, recorded.greta)

    assert _known(recorded.greta) == (_NAME, _CONTACT)
    assert caplog.text.count(f"the person file {_CONTACT_FILE} does not read") == 1
    assert _STRANGER not in caplog.text


def test_no_name_and_no_contact_reaches_a_log_a_notice_or_a_record(
    recorded: _Team, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    # Greta's computer holds Félix's contact, and an inactive member may open no folder, so the
    # check removes his access. The alert and the record must then name him.
    set_status(recorded.beatriz, _FELIX, PersonStatus.INACTIVE)
    recorded.write_files()
    recorded.store.files[_CONTACT_FILE] += b"}"
    recorded.store.failing[_NAMES_FILE] = _REFUSED

    recorded.run(recorded.beatriz, recorded.greta, recorded.greta, recorded.mia)

    assert f"{_NAMES_FILE} stays unread" in caplog.text
    assert f"{_CONTACT_FILE} does not read" in caplog.text
    told = [str(notice) for notice in recorded.notices.told.items()]
    record = _record_files(recorded, FOLDER_ACCESS_REMOVAL)
    assert [each["holder"] for each in recorded.alerts()[0]["accesses"]] == [str(_FELIX)]
    assert str(_FELIX) in record
    for text in (caplog.text, *told, _record_files(recorded)):
        assert _NAME not in text
        assert _CONTACT not in text


def test_an_exchange_that_cannot_reach_the_store_asks_for_no_folder_of_people(
    recorded: _Team,
) -> None:
    recorded.listing.failing[""] = CloudStoreUnreachableError("the computer has no connection")
    recorded.listing.asked.clear()

    recorded.run(recorded.greta)

    # rclone may try each listing for minutes, and the window waits meanwhile (D-379).
    assert recorded.listing.asked
    assert not recorded.listing.people_asked
