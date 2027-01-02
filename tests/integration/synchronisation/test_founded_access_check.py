"""The running core's exchange runs the access check over the organisation's folders (UC-10 E10).

The founder's computer is wired as the core wires it: ``FoundedExchange`` over ``ExchangeServices``
whose ``sharing`` is a scripted storage and whose ``kept`` holds the organisation's folder. The
founder holds the coordinator role, so her exchange reads who can open the two folders that
founding makes, removes a link open to anyone, tells her and records the removal for the other
coordinators (D-595, D-877). Its report of members awaiting a role reads her records that still
wait (UC-44 E2). Once her act admits experts and specialists to a field, her exchange makes the
third folder before it sends, and the check reads that folder too (D-955). While her computer keeps
no folder, as after an update that rebuilt its file, none of these parts acts (S2 of D-1061). The
exchange also reads the person files of both folders, once the store lists its changes (D-770). The
organisation, every person and every account are invented.
"""

# pylint: disable=duplicate-code  # The founder is wired as in tests/support/founded_upload.py.

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import datetime as dt
import json
import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import pytest
from pydantic import JsonValue

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import RecordFileRef, SharedFolder
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    FolderKind,
    NoticeKind,
    Role,
    StorageKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict, decode_record, new_record_id
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import (
    OUTBOX_FILE,
    MarkedTime,
    OneFolder,
    RecordOutbox,
    TrustedClock,
)
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.answer_moves import FieldVersionHandler, MovedFields
from pacha.synchronisation.domain import ORGANISATION_FOLDER, THIRD_FOLDER, LocalSettings
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_sources import (
    ORGANISATION_FOLDERS,
    ExchangeParts,
    ExchangeServices,
    FoundedExchange,
    NoExtraKeys,
    this_computer,
)
from pacha.synchronisation.exchange_store import (
    OTHER_FOLDER,
    ArrivalHistory,
    ExchangeStore,
    FileState,
    ReceivedFile,
)
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.folder_paths import LoneFolders, WholeFolder
from pacha.synchronisation.ports import CloudStoreRefusedError, FolderAccess
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
    PERSON_FILE_ERASURE,
    ROLE_GRANT,
    RecordMaker,
    RoleGrantBody,
)
from pacha.synchronisation.restricted_fields import (
    ANSWER,
    OBSERVATION_FIELD,
    ThirdFolder,
    note_admitting_act,
)
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.waiting_records import ThisComputersWaiting
from tests.support.clock import START
from tests.support.exchange_world import FakeStampChecker, RecordingWork, World, world_in
from tests.support.folder_access import LINK
from tests.support.founding import (
    DETAILS,
    PLACE,
    FakeActivity,
    FakeLateWork,
    FakeOpenAssignments,
    NoChangedFields,
    access,
)
from tests.support.moved_answers import FieldRows
from tests.support.people import IRIS
from tests.support.records import sample_record
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_changes import NetworkListing
from tests.support.store_room import KeptNotices
from tests.support.synchronisation import (
    FakeCloudStore,
    FakeDiskLock,
    FakeInterfaceLocale,
    FakeOrganisationFolders,
)

_ROOT: Final = "Shared drive/PACHA · Ridge Trust"
_FOLDERS: Final = {kind: shared.folder for kind, shared in ORGANISATION_FOLDERS.items()}
_SHARED: Final = ORGANISATION_FOLDERS[FolderKind.SHARED_FOLDER]
_FOUNDED: Final = sorted(
    folder for kind, folder in _FOLDERS.items() if kind is not FolderKind.THIRD_FOLDER
)


@dataclass(frozen=True)
class _FoldersWhileKept(FolderPlan):
    """The three folders for a computer that keeps the organisation's folder, and none for another.

    Attributes:
        kept: The kept folder.
    """

    kept: FakeOrganisationFolders

    def written(self) -> Sequence[SharedFolder]:
        """List the folders that the computer writes."""
        return () if self.kept.last() is None else tuple(ORGANISATION_FOLDERS.values())

    def readable(self) -> Sequence[SharedFolder]:
        """List the same folders, since the founder reads what she writes."""
        return self.written()


class _Restriction(FrozenModel):
    """The keys of a field's version that a change of its readers writes."""

    field: ObservationFieldId
    version: int
    readers: FieldReaders


@dataclass(frozen=True)
class _Founder:  # pylint: disable=too-many-instance-attributes  # A test reaches each part.
    """The founder's world, file, kept folder, service, notices, outbox, keys and storage script."""

    world: World
    own: OwnFile
    kept: FakeOrganisationFolders
    service: Synchronisation
    script: ConsoleScript
    notices: KeptNotices
    outbox: RecordOutbox
    secrets: FakeComputerKeyStore

    def person(self) -> PersonId:
        """Give the founder, the one person of the organisation."""
        (row,) = self.own.connection.execute('SELECT "id" FROM "person"').fetchall()
        return PersonId(uuid.UUID(row[0]))


@contextmanager
def _founder(  # pylint: disable=too-many-locals  # One local for each part of her computer.
    folder: Path,
    fields: MovedFields | None = None,
    *,
    lists_changes: bool = False,
    founded_at: dt.datetime = START,
) -> Iterator[_Founder]:
    secrets = FakeComputerKeyStore()
    kept = FakeOrganisationFolders(WholeFolder(_ROOT))
    folders = _FoldersWhileKept(kept)
    script = ConsoleScript()
    notices = KeptNotices()
    with (
        world_in(folder / "world", start=founded_at) as world,
        open_own_file(folder) as own,
        RecordOutbox(folder / OUTBOX_FILE, OneFolder(_SHARED)) as outbox,
    ):
        bus = RecordBus(ArrivalHistory(own), ThisComputersWaiting(own, outbox, folders))
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        services = ExchangeServices(
            cloud=world.cloud,
            folders=folders,
            notary=NotaryList(world.notaries, world.stopwatch),
            stamps=FakeStampChecker(),
            extra_keys=NoExtraKeys(),
            time=world.clock,
            kept=kept,
            sharing=ScriptedStorage(FakeCloudStore(), script),
            changes=NetworkListing(world.store) if lists_changes else None,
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
            fields=FieldRows() if fields is None else fields,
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
                waiting=ThisComputersWaiting(own, outbox, folders),
                annotation=FakeLateWork(),
                people_read=SeenVersions.following(bus),
                fields=NoChangedFields(),
            ),
        )
        service.found_organisation(access(), PLACE, DETAILS)
        yield _Founder(world, own, kept, service, script, notices, outbox, secrets)


def test_a_coordinators_exchange_reads_the_folders_by_their_names_and_removes_a_link(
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
        waiting = {record.type for record in founder.outbox.records_for(_SHARED)}
        assert FOLDER_ACCESS_REMOVAL in waiting


def test_a_silent_store_ends_the_exchange_before_the_check_asks_who_opens_a_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def note(_storage: ScriptedStorage, folder: str) -> list[FolderAccess]:
        asked.append(folder)
        return []

    monkeypatch.setattr(ScriptedStorage, "accesses_of", note)
    with _founder(tmp_path) as founder:
        _synchronise(founder)
        answered = list(asked)
        founder.world.store.unreachable = True

        _synchronise(founder)

    # A coordinator's computer asks after each other exchange (UC-10 E10), and a silent storage
    # would hold the window once more for each folder (UC-10 E1).
    assert sorted(answered) == _FOUNDED
    assert asked == answered


class _WholeSeconds(TrustedClock):
    """The time that a notary stamps: the clock's, without its fraction of a second (D-370)."""

    def __init__(self, clock: TrustedClock) -> None:
        self._clock = clock

    def now(self) -> dt.datetime:
        """Give the second that holds the clock's instant."""
        return self._clock.now().replace(microsecond=0)

    def marked_now(self) -> MarkedTime:
        """Give the same second with the clock's mark."""
        return replace(self._clock.marked_now(), instant=self.now())


def test_an_act_stamped_in_the_second_of_the_founding_counts(tmp_path: Path) -> None:
    # Her role starts at 9:30:19.9 and every notary stamps 9:30:19, as on a fast drive (#1089).
    founded_at = START + dt.timedelta(seconds=19, milliseconds=900)
    with _founder(tmp_path, founded_at=founded_at) as founder:
        for notary in founder.world.notaries:
            notary.clock = _WholeSeconds(founder.world.clock)
        founder.script.accesses[_FOLDERS[FolderKind.COORDINATORS_FOLDER]] = [LINK]
        # She synchronises within the same second, so one stamp dates her role and her act, and the
        # identifiers put the act after the role (D-1091).
        founder.world.clock.advance(dt.timedelta(milliseconds=50))

        # The first exchange removes the link and records it, and the second sends the record.
        for trigger in (SynchronisationTrigger.REQUEST, SynchronisationTrigger.URGENT_ACT):
            founder.service.synchronise(
                founder.person(), trigger, SynchronisationScope.RECORDS_ONLY
            )
            # The notaries may stamp again, while the clock stays inside the same second.
            founder.world.stopwatch.advance(300)

        arrived = {
            item.record.type: (item.key.stamp, item.record.verdict)
            for item in ArrivalHistory(founder.own).after(None)
        }
        stamped = founded_at.replace(microsecond=0)
        assert arrived[FOLDER_ACCESS_REMOVAL] == (stamped, Verdict.COUNTS)
        assert founder.service.list_refused_acts(founder.person()) == []


@pytest.mark.parametrize("cut_off", ["store", "notaries"])
def test_a_person_whom_the_founder_recorded_awaits_no_role_while_her_record_waits(
    tmp_path: Path, cut_off: str
) -> None:
    # The founder's connection drops in the middle of an upload, or no notary answers, so Iris's
    # Person record waits in the outbox or for its stamps (UC-36 main-create, D-597).
    # A link open to anyone shows that the check ran.
    with _founder(tmp_path) as founder:
        coordinator = founder.person()
        founder.script.accesses[_FOLDERS[FolderKind.SHARED_FOLDER]] = [LINK]
        if cut_off == "notaries":
            founder.world.silence_notaries()
        founder.service.create_person(
            coordinator, IRIS.model_copy(update={"roles": frozenset(), "specialty": frozenset()})
        )
        founder.world.store.cut_next_write = cut_off == "store"

        founder.service.synchronise(
            coordinator, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )

        assert {kind for _, kind, _ in founder.notices.told} == {NoticeKind.FOLDER_ACCESS}


def test_the_founder_s_exchange_reads_her_person_files_from_both_folders(tmp_path: Path) -> None:
    with _founder(tmp_path, lists_changes=True) as founder:
        person = founder.person()
        written = {_SHARED.folder: "full_name", _FOLDERS[FolderKind.COORDINATORS_FOLDER]: "contact"}
        for folder, given in written.items():
            content = json.dumps({"person": str(person), given: f"new {given}"})
            founder.world.store.files[f"{folder}/people/{person}.json"] = content.encode()

        _synchronise(founder)

        shown = MembershipRows(founder.own.connection).person(person)
        assert shown is not None
        assert (shown.full_name, shown.contact) == ("new full_name", "new contact")


def _key_of(founder: _Founder) -> ComputerKeyId:
    """Give the key that signs her records now."""
    computer = this_computer(founder.own, founder.secrets)
    assert computer is not None
    return computer.key


def _admit(founder: _Founder) -> ComputerKeyId:
    # Her act that admits experts and specialists to a field arrived, as its handler notes it
    # (UC-43 V5.2, D-955); the founder's computer signed it.
    key = _key_of(founder)
    record = RecordId(uuid.uuid4())
    with founder.own.transaction() as connection:
        note_admitting_act(
            connection, record, key, ArrivalKey(dt.datetime(2026, 12, 17, tzinfo=dt.UTC), record)
        )
    return key


def _synchronise(founder: _Founder) -> None:
    founder.world.advance()
    founder.service.synchronise(
        founder.person(), SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
    )


def _restrict(
    founder: _Founder, fields: FieldRows, field: ObservationFieldId, readers: FieldReaders
) -> Record:
    """Save her restriction of a field, which waits in the outbox and shows to her at once."""
    act = RecordMaker(founder.world.clock, _key_of(founder)).make(
        OBSERVATION_FIELD,
        _Restriction(field=field, version=2, readers=readers),
        author=founder.person(),
    )
    founder.outbox.append(act)
    fields.readers[field] = readers
    with founder.own.transaction():
        FieldVersionHandler(founder.own).handle(act, None)
    return act


def _sent(founder: _Founder) -> list[Record]:
    return [
        decode_record(line)
        for content in founder.world.store.files.values()
        for line in record_lines_of(content)
    ]


def test_the_founder_makes_the_third_folder_her_act_admitted_and_the_check_reads_it(
    tmp_path: Path,
) -> None:
    with _founder(tmp_path) as founder:
        _admit(founder)

        founder.service.synchronise(
            founder.person(), SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )

        assert THIRD_FOLDER in founder.world.cloud.list_folders(ORGANISATION_FOLDER)
        # The store also lists each folder above a path, so only the folder that the store
        # locked tells that the maker named the organisation's folder itself (D-357, D-955).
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
            held_at_each_write.append(THIRD_FOLDER in store.list_folders(ORGANISATION_FOLDER))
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
        assert store.list_files(_SHARED.folder)
        assert ThirdFolder(founder.own.connection, FieldRows()).awaited_key() == key
        assert "the store refused a folder" in caplog.text


def test_a_computer_that_reaches_the_shared_folder_alone_makes_no_third_folder(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with _founder(tmp_path) as founder:
        _admit(founder)
        founder.kept.paths = LoneFolders("drive/1AbC")

        with caplog.at_level(logging.WARNING, logger="pacha.synchronisation.exchange"):
            _synchronise(founder)

        # «third» lies in the folder that she does not reach, so her computer asks for no folder
        # there, and her exchange goes on as any other.
        assert founder.world.store.list_files(_SHARED.folder)
        assert THIRD_FOLDER not in founder.world.cloud.list_folders(ORGANISATION_FOLDER)
        assert not caplog.records


def _let_her_annotate(founder: _Founder) -> None:
    """Give the founder the annotator role and send it, since a coordinator alone answers nothing.

    The grant arrives in a file before the answer's, since two records of one file have one stamp
    and their identifiers then order them (D-1091).
    """
    grant = RoleGrantBody(
        person=founder.person(),
        role=Role.ANNOTATOR,
        valid_from=founder.world.clock.now(),
        valid_to=None,
    )
    maker = RecordMaker(founder.world.clock, _key_of(founder))
    founder.outbox.append(maker.make(ROLE_GRANT, grant, author=founder.person()))
    _synchronise(founder)


def _save(founder: _Founder, record_type: str, body: dict[str, JsonValue]) -> Record:
    """Save a record of hers, which waits in the outbox for the shared folder."""
    record = sample_record(record_type=record_type).model_copy(
        update={
            "identifier": new_record_id(founder.world.clock.now()),
            "key": _key_of(founder),
            "author": founder.person(),
            "body": body,
        }
    )
    founder.outbox.append(record)
    return record


def _answer(founder: _Founder, field: ObservationFieldId) -> Record:
    """Save her answer to a field."""
    return _save(founder, ANSWER, {"field": str(field)})


def _copied_into(founder: _Founder, kind: FolderKind) -> list[object]:
    """List the answers whose copies lie in a folder of the store, in upload order."""
    return [
        record.body["answer"]
        for path, content in founder.world.store.files.items()
        if path.startswith(f"{_FOLDERS[kind]}/")
        for record in map(decode_record, record_lines_of(content))
        if record.type == ANSWER_COPY
    ]


def test_the_founder_s_exchange_copies_the_answers_of_a_field_that_she_restricts(
    tmp_path: Path,
) -> None:
    field = ObservationFieldId(uuid.uuid4())
    fields = FieldRows({field: FieldReaders.EVERY_MEMBER})
    with _founder(tmp_path, fields) as founder:
        _let_her_annotate(founder)
        answer = _answer(founder, field)
        _synchronise(founder)
        _restrict(founder, fields, field, FieldReaders.COORDINATORS_ONLY)

        _synchronise(founder)

        assert _copied_into(founder, FolderKind.COORDINATORS_FOLDER) == [str(answer.identifier)]


@pytest.mark.parametrize(
    ("readers", "kind"),
    [
        (FieldReaders.COORDINATORS_ONLY, FolderKind.COORDINATORS_FOLDER),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, FolderKind.THIRD_FOLDER),
    ],
)
def test_an_act_that_waits_while_her_computer_takes_a_new_key_still_leaves_with_its_copies(
    tmp_path: Path, readers: FieldReaders, kind: FolderKind
) -> None:
    field = ObservationFieldId(uuid.uuid4())
    fields = FieldRows({field: FieldReaders.EVERY_MEMBER})
    with _founder(tmp_path, fields) as founder:
        _let_her_annotate(founder)
        answer = _answer(founder, field)
        _synchronise(founder)
        act = _restrict(founder, fields, field, readers)

        # Her computer was restored from a backup, so the rest of its records leave under the new
        # key and keep naming the old one (UC-10 E12.3).
        founder.service.make_computer_key(founder.person())
        _synchronise(founder)

        assert act.key != _key_of(founder)
        assert act in _sent(founder)
        assert _copied_into(founder, kind) == [str(answer.identifier)]


def test_an_answer_that_arrives_after_her_computer_took_a_new_key_is_copied_for_her_earlier_act(
    tmp_path: Path,
) -> None:
    field = ObservationFieldId(uuid.uuid4())
    fields = FieldRows({field: FieldReaders.EVERY_MEMBER})
    with _founder(tmp_path, fields) as founder:
        _let_her_annotate(founder)
        _restrict(founder, fields, field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        _synchronise(founder)
        founder.service.make_computer_key(founder.person())
        late = _answer(founder, field)

        for _ in range(2):
            _synchronise(founder)

        # The copies count in place of the blanked text, so the answer would drop out of the vote
        # without one (UC-10 V7).
        assert _copied_into(founder, FolderKind.THIRD_FOLDER) == [str(late.identifier)]


def test_the_founder_s_act_waits_while_the_store_refuses_the_folder_that_it_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    field = ObservationFieldId(uuid.uuid4())
    fields = FieldRows({field: FieldReaders.EVERY_MEMBER})
    with _founder(tmp_path, fields) as founder:
        _synchronise(founder)
        act = _restrict(founder, fields, field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)

        def refuse(parent: str, names: object) -> None:
            message = f"the store refused a folder in {parent}: {names}"
            raise CloudStoreRefusedError(message)

        with monkeypatch.context() as patch:
            patch.setattr(founder.world.store, "make_folders", refuse)
            _synchronise(founder)
        refused = _sent(founder)
        _synchronise(founder)

        # Every other computer takes the folder as made once the act counts (D-955).
        assert act not in refused
        assert act in _sent(founder)


def _erase_a_person_file(founder: _Founder) -> str:
    """Save the note that erases one person's file of the shared folder, and give its path."""
    person = str(uuid.uuid4())
    _save(
        founder, PERSON_FILE_ERASURE, {"person": person, "folder": FolderKind.SHARED_FOLDER.value}
    )
    return f"{_SHARED.folder}/people/{person}.json"


def test_an_exchange_after_an_update_cleared_the_kept_folder_waits_with_every_change_of_a_folder(
    tmp_path: Path,
) -> None:
    field = ObservationFieldId(uuid.uuid4())
    fields = FieldRows({field: FieldReaders.EVERY_MEMBER})
    with _founder(tmp_path, fields) as founder:
        _let_her_annotate(founder)
        answer = _answer(founder, field)
        erased = _erase_a_person_file(founder)
        _synchronise(founder)
        # The erased person files, the access check, the third folder and the copies of moved
        # answers now each have something to do. The two tests below cover the blankings and the
        # misplaced copies.
        store, link = founder.world.store, {_SHARED.folder: [LINK]}
        store.write_file(erased, b"{}")
        founder.script.accesses.update(link)
        founder.script.read.clear()
        _admit(founder)
        _restrict(founder, fields, field, FieldReaders.COORDINATORS_ONLY)
        waiting = founder.outbox.every_line()
        files, folders = dict(store.files), set(store.folders)
        # An update that rebuilds this module's file clears the path (S2 of D-1061).
        founder.kept.forget()

        _synchronise(founder)
        read, still_waiting = list(founder.script.read), founder.outbox.every_line()
        untouched = (store.files, store.folders) == (files, folders)
        founder.kept.keep(WholeFolder(_ROOT), StorageKind.NETWORK_DRIVE)
        _synchronise(founder)

        assert not read
        assert still_waiting == waiting
        assert untouched
        # Once the computer keeps the folder again, the same exchange does the work of each part.
        assert founder.script.accesses[_SHARED.folder] == []
        assert erased not in store.files
        assert _FOLDERS[FolderKind.THIRD_FOLDER] in store.list_folders(ORGANISATION_FOLDER)
        assert _copied_into(founder, FolderKind.COORDINATORS_FOLDER) == [str(answer.identifier)]


def _blanked_lines(founder: _Founder) -> int:
    """Count the lines of her computer's files that lost their text."""
    (count,) = founder.own.connection.execute("SELECT COUNT(*) FROM blanked_record").fetchone()
    return int(count)


def test_an_exchange_after_an_update_cleared_the_kept_folder_blanks_no_answer(
    tmp_path: Path,
) -> None:
    field = ObservationFieldId(uuid.uuid4())
    fields = FieldRows({field: FieldReaders.EVERY_MEMBER})
    with _founder(tmp_path, fields) as founder:
        _let_her_annotate(founder)
        answer = _answer(founder, field)
        _synchronise(founder)
        # A coordinator's computer keeps an answer until its copy arrived, which her restriction
        # sends to the coordinators' folder (UC-10 V7).
        _restrict(founder, fields, field, FieldReaders.COORDINATORS_ONLY)
        _synchronise(founder)
        # The copy took the stamps of that exchange, so the restriction arrives with the next one,
        # and no answer leaves before the restriction of its field arrived (UC-10 E11).
        _synchronise(founder)
        # The field is open again while her act on the answer arrives, so the act takes nothing
        # before the field is restricted once more.
        fields.readers[field] = FieldReaders.EVERY_MEMBER
        act: dict[str, JsonValue] = {
            "field": str(field),
            "answer": str(answer.identifier),
            "blanked": True,
        }
        _save(founder, ANSWER, act)
        _synchronise(founder)
        fields.readers[field] = FieldReaders.COORDINATORS_ONLY
        founder.kept.forget()

        _synchronise(founder)
        blanked = _blanked_lines(founder)
        founder.kept.keep(WholeFolder(_ROOT), StorageKind.NETWORK_DRIVE)
        _synchronise(founder)

        assert blanked == 0
        # Once the computer keeps the folder again, the same act takes the text.
        assert _blanked_lines(founder) == 1
        assert answer not in _sent(founder)


def test_a_computer_whose_kept_folder_an_update_cleared_removes_no_misplaced_copy(
    tmp_path: Path,
) -> None:
    with _founder(tmp_path) as founder:
        _synchronise(founder)
        files, coordinator = founder.world.store.files, founder.person()
        path = f"{_SHARED.folder}/records/2030-01-07/094500-ab12cd34ef56ab12-0001.jsonl"
        files[path] = b"an invented copy"
        copy = RecordFileRef(
            computer_key=_key_of(founder),
            folder=_FOLDERS[FolderKind.COORDINATORS_FOLDER],
            number=1,
        )
        # The arrival check rejects a file of the coordinators' folder that lies in the shared one.
        ExchangeStore(founder.own).note_file(
            ReceivedFile(
                path=path,
                key=copy.computer_key,
                folder=copy.folder,
                number=copy.number,
                fingerprint=None,
                state=FileState.REJECTED,
                reason=OTHER_FOLDER,
                arrived_at=None,
                seen_at=founder.world.clock.now(),
                content=None,
            )
        )
        founder.kept.forget()

        founder.service.remove_misplaced_copy(coordinator, copy, FolderKind.SHARED_FOLDER)
        left = path in files
        founder.kept.keep(WholeFolder(_ROOT), StorageKind.NETWORK_DRIVE)
        founder.service.remove_misplaced_copy(coordinator, copy, FolderKind.SHARED_FOLDER)

        assert left
        # Once the computer keeps the folder again, the same act removes the copy (UC-10 E22.1).
        assert path not in files
