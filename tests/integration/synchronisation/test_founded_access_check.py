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

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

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
    FieldReaders,
    FolderKind,
    NoticeKind,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, PersonId, RecordId
from pacha.shared_kernel.records import Record, decode_record, new_record_id
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.answer_moves import FieldVersionHandler, MovedFields
from pacha.synchronisation.domain import THIRD_FOLDER, LocalSettings
from pacha.synchronisation.exchange_sources import (
    ExchangeParts,
    ExchangeServices,
    FolderList,
    FoundedExchange,
    NoExtraKeys,
    ThisComputersWaiting,
    folders_in,
    this_computer,
)
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.ports import CloudStoreRefusedError
from pacha.synchronisation.records import (
    FOLDER_ACCESS_REMOVAL,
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
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.exchange_world import FakeStampChecker, RecordingWork, World, world_in
from tests.support.folder_access import LINK
from tests.support.founding import DETAILS, PLACE, FakeActivity, FakeOpenAssignments, access
from tests.support.moved_answers import FieldRows
from tests.support.people import IRIS
from tests.support.records import sample_record
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_room import KeptNotices
from tests.support.synchronisation import (
    FakeCloudStore,
    FakeDiskLock,
    FakeInterfaceLocale,
    FakeOrganisationFolders,
)

_ROOT: Final = "Shared drive/PACHA · Ridge Trust"
_FOLDERS: Final = {kind: shared.folder for kind, shared in folders_in(_ROOT).items()}
_SHARED: Final = folders_in(_ROOT)[FolderKind.SHARED_FOLDER]
_FOUNDED: Final = sorted(
    folder for kind, folder in _FOLDERS.items() if kind is not FolderKind.THIRD_FOLDER
)


class _Restriction(FrozenModel):
    """The keys of a field's version that a change of its readers writes."""

    field: ObservationFieldId
    version: int
    readers: FieldReaders


@dataclass(frozen=True)
class _Founder:
    """The founder's world, file, service, notices, outbox and keys, with the storage's script."""

    world: World
    own: OwnFile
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
def _founder(folder: Path, fields: MovedFields | None = None) -> Iterator[_Founder]:
    secrets = FakeComputerKeyStore()
    folders = FolderList(tuple(folders_in(_ROOT).values()))
    script = ConsoleScript()
    notices = KeptNotices()
    with (
        world_in(folder / "world") as world,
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
            ),
        )
        service.found_organisation(access(), PLACE, DETAILS)
        yield _Founder(world, own, service, script, notices, outbox, secrets)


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
        waiting = {record.type for record in founder.outbox.records_for(_SHARED)}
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
        assert store.list_files(_SHARED.folder)
        assert ThirdFolder(founder.own.connection, FieldRows()).awaited_key() == key
        assert "the store refused a folder" in caplog.text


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


def _answer(founder: _Founder, field: ObservationFieldId) -> Record:
    """Save her answer to a field, which waits in the outbox for the shared folder."""
    answer = sample_record(record_type=ANSWER).model_copy(
        update={
            "identifier": new_record_id(founder.world.clock.now()),
            "key": _key_of(founder),
            "author": founder.person(),
            "body": {"field": str(field)},
        }
    )
    founder.outbox.append(answer)
    return answer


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
