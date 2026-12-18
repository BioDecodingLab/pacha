"""The running core's exchange runs the access check over the folders of its kept root (UC-10 E10).

The founder's computer is wired as the core wires it: ``FoundedExchange`` over ``ExchangeServices``
whose ``sharing`` is a scripted storage and whose kept folder names the organisation's root. The
founder holds the coordinator role, so her exchange reads who can open the two folders that
founding makes, removes a link open to anyone, tells her and records the removal for the other
coordinators (D-595, D-877). Its report of members awaiting a role reads her records that still
wait (UC-44 E2). Once her act admits experts and specialists to a field, her exchange makes the
third folder before it sends, and the check reads that folder too (D-955). The organisation, every
person and every account are invented.
"""

# pylint: disable=duplicate-code  # The founder is wired as in tests/support/founded_upload.py.

import datetime as dt
import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import (
    FolderKind,
    NoticeKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.domain import THIRD_FOLDER, LocalSettings
from pacha.synchronisation.exchange_sources import (
    ExchangeParts,
    ExchangeServices,
    FolderList,
    FoundedExchange,
    NoExtraKeys,
    ThisComputersWaiting,
    folders_in,
)
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.ports import CloudStoreRefusedError
from pacha.synchronisation.records import FOLDER_ACCESS_REMOVAL
from pacha.synchronisation.restricted_fields import ThirdFolder, note_admitting_act
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.exchange_world import SHARED, FakeStampChecker, RecordingWork, World, world_in
from tests.support.folder_access import LINK
from tests.support.founding import DETAILS, PLACE, FakeActivity, FakeOpenAssignments, access
from tests.support.people import IRIS
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_room import KeptNotices
from tests.support.synchronisation import (
    EveryFieldVersionCounts,
    FakeCloudStore,
    FakeDiskLock,
    FakeInterfaceLocale,
    FakeOrganisationFolders,
)

_ROOT: Final = "Shared drive/PACHA · Ridge Trust"
_FOLDERS: Final = {kind: shared.folder for kind, shared in folders_in(_ROOT).items()}
_FOUNDED: Final = sorted(
    folder for kind, folder in _FOLDERS.items() if kind is not FolderKind.THIRD_FOLDER
)


@dataclass(frozen=True)
class _Founder:
    """The founder's world, file and service, the storage's script, her notices and her outbox."""

    world: World
    own: OwnFile
    service: Synchronisation
    script: ConsoleScript
    notices: KeptNotices
    outbox: RecordOutbox

    def person(self) -> PersonId:
        """Give the founder, the one person of the organisation."""
        (row,) = self.own.connection.execute('SELECT "id" FROM "person"').fetchall()
        return PersonId(uuid.UUID(row[0]))


@contextmanager
def _founder(folder: Path) -> Iterator[_Founder]:
    secrets = FakeComputerKeyStore()
    folders = FolderList((SHARED,))
    script = ConsoleScript()
    notices = KeptNotices()
    with (
        world_in(folder / "world") as world,
        open_own_file(folder) as own,
        RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED)) as outbox,
    ):
        bus = RecordBus(ArrivalHistory(own), ThisComputersWaiting(own, outbox, folders, secrets))
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        services = ExchangeServices(
            cloud=world.cloud,
            folders=folders,
            notary=NotaryList(world.notaries, world.stopwatch),
            stamps=FakeStampChecker(),
            extra_keys=NoExtraKeys(),
            time=world.clock,
            kept=FakeOrganisationFolders(_ROOT),
            sharing=ScriptedStorage(FakeCloudStore(), script),
        )
        parts = ExchangeParts(
            own=own,
            outbox=outbox,
            bus=bus,
            work=RecordingWork(),
            clock=world.clock,
            secrets=secrets,
            services=services,
            outgoing=folder / "outgoing",
            fields=EveryFieldVersionCounts(),
            notices=notices,
        )
        service = Synchronisation(
            own,
            Collaborators(
                storage=ScriptedStorage(FakeCloudStore(), ConsoleScript()),
                secrets=secrets,
                clock=world.clock,
                settings=LocalSettings(FakeInterfaceLocale("en_US")),
                outbox=outbox,
                bus=bus,
                assignments=FakeOpenAssignments(),
                disk_lock=FakeDiskLock(),
                exchange=FoundedExchange(parts),
                activity=FakeActivity(),
                waiting=ThisComputersWaiting(own, outbox, folders, secrets),
            ),
        )
        service.found_organisation(access(), PLACE, DETAILS)
        yield _Founder(world, own, service, script, notices, outbox)


def test_a_coordinators_exchange_reads_the_folders_of_the_kept_root_and_removes_a_link(
    tmp_path: Path,
) -> None:
    with _founder(tmp_path) as founder:
        coordinators = _FOLDERS[FolderKind.COORDINATORS_FOLDER]
        founder.script.accesses[coordinators] = [LINK]

        founder.service.synchronise(
            founder.person(), SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )

        # No field admits experts and specialists, so the store lacks the third folder and the
        # check reads the two folders that founding makes (D-955).
        assert sorted(founder.script.read) == _FOUNDED
        assert founder.script.accesses[coordinators] == []
        assert {kind for _, kind, _ in founder.notices.told} == {NoticeKind.FOLDER_ACCESS}
        waiting = {record.type for record in founder.outbox.records_for(SHARED)}
        assert FOLDER_ACCESS_REMOVAL in waiting


@pytest.mark.parametrize("cut_off", ["store", "notaries"])
def test_a_person_whom_the_founder_recorded_awaits_no_role_while_her_record_waits(
    tmp_path: Path, cut_off: str
) -> None:
    # The founder records Iris with no role while her computer is offline or no notary answers,
    # so Iris's Person record waits in the outbox or for its stamps (UC-36 main-create, D-597).
    # A link open to anyone shows that the check ran.
    with _founder(tmp_path) as founder:
        coordinator = founder.person()
        founder.script.accesses[_FOLDERS[FolderKind.SHARED_FOLDER]] = [LINK]
        if cut_off == "store":
            founder.world.store.unreachable = True
        else:
            founder.world.silence_notaries()
        founder.service.create_person(
            coordinator, IRIS.model_copy(update={"roles": frozenset(), "specialty": frozenset()})
        )

        founder.service.synchronise(
            coordinator, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )

        assert {kind for _, kind, _ in founder.notices.told} == {NoticeKind.FOLDER_ACCESS}


def _admit(founder: _Founder) -> ComputerKeyId:
    # Her act that admits experts and specialists to a field arrived, as its handler notes it
    # (UC-43 V5.2, D-955); the founder's computer signed it.
    (key,) = founder.own.connection.execute('SELECT "computer_key" FROM "computer_key"').fetchone()
    record = RecordId(uuid.uuid4())
    with founder.own.transaction() as connection:
        note_admitting_act(
            connection,
            record,
            ComputerKeyId(key),
            ArrivalKey(dt.datetime(2026, 12, 17, tzinfo=dt.UTC), record),
        )
    return ComputerKeyId(key)


def test_the_founder_makes_the_third_folder_her_act_admitted_and_the_check_reads_it(
    tmp_path: Path,
) -> None:
    with _founder(tmp_path) as founder:
        _admit(founder)

        founder.service.synchronise(
            founder.person(), SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )

        assert THIRD_FOLDER in founder.world.cloud.list_folders(_ROOT)
        # The store also lists each folder above a path, so only the folder that the store
        # locked tells that the maker named the kept root itself (D-357, D-955).
        # pylint: disable-next=no-member  # World.store narrows the type by a check Pylint skips.
        assert founder.world.store.sharing_locked == {_FOLDERS[FolderKind.THIRD_FOLDER]}
        assert sorted(founder.script.read) == sorted(_FOLDERS.values())


def test_the_founder_s_exchange_makes_the_third_folder_before_it_writes_a_record_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founder(tmp_path) as founder:
        _admit(founder)
        store = founder.world.store
        held_at_each_write: list[bool] = []
        write = store.write_file

        def write_after_looking(path: str, content: bytes) -> None:
            held_at_each_write.append(THIRD_FOLDER in store.list_folders(_ROOT))
            write(path, content)

        monkeypatch.setattr(store, "write_file", write_after_looking)

        founder.service.synchronise(
            founder.person(), SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )

        # No answer may reach the store before the folder that holds it (UC-43 V5.2, D-955).
        assert held_at_each_write
        assert all(held_at_each_write)


def test_a_store_that_refuses_the_third_folder_still_takes_the_founder_s_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    with _founder(tmp_path) as founder:
        key = _admit(founder)
        store = founder.world.store

        def refuse(parent: str, names: object) -> None:
            message = f"the store refused a folder in {parent}: {names}"
            raise CloudStoreRefusedError(message)

        monkeypatch.setattr(store, "make_folders", refuse)

        with caplog.at_level(logging.WARNING, logger="pacha.synchronisation.exchange"):
            founder.service.synchronise(
                founder.person(), SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
            )

        # Only the third folder's answers need the folder, so the other records still go, and
        # the folder waits for her next exchange (D-955). The log keeps the store's refusal.
        assert store.list_files(SHARED.folder)
        assert ThirdFolder(founder.own.connection, EveryFieldVersionCounts()).waits_for(key)
        assert "the store refused a folder" in caplog.text
