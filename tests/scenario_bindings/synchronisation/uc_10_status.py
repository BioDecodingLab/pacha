"""The steps of UC-10 E1, E2, E3 and E12, in which an exchange does not complete.

In E1 the store cannot be reached, in E2 the send stops halfway, in E3 the store is full, and in
E12 a restored laptop finds a file of its key that it does not remember sending. Each Then step
that the step table gives an operation calls it: get_exchange_status reads how the last exchange
ended, when one last succeeded and what waits in the outbox (UC-10 E1.1, E2.1, E3.1, E12.1), and
the Desktop shell's list_notices what Greta's computer told her (E3.2). E3 watches the store's
room through a fake reading. E12 restores Iker's laptop from a copy of its files taken at 19:00,
then reopens them under the key that make_computer_key made. The key's registration waits on the
coordinators' computers, where list_notices shows it to Greta, until her computer calls
countersign_key_registration. The handlers serve ``Uc10World`` of ``uc_10``.
"""

import datetime as dt
import json
from collections import Counter
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Final, NoReturn

import pytest

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.local_api.operations import Operation, catalog_operations
from pacha.shared_kernel.dtos import ExchangeStatus, MediaSelection
from pacha.shared_kernel.enumerations import (
    ExchangeOutcome,
    FolderKind,
    NoticeKind,
    Role,
    StoreWrites,
    SynchronisationTrigger,
)
from pacha.shared_kernel.enumerations import FileState as MediumState
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import ComputerKeyId, RecordId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.shared_kernel.records import Record, Verdict, decode_record
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import record_lines_of, sent_file_of
from pacha.synchronisation.key_trust import waiting_registrations
from pacha.synchronisation.records import (
    COMPUTER_KEY_REGISTRATION,
    MISPLACED_COPY_REMOVAL,
    ComputerKeyRegistrationBody,
    read_body,
)
from pacha.synchronisation.schedule import ExchangeTimer
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation.uc_10_refusals import advance_to, organisation
from tests.support.catalog_calls import (
    HEADERS,
    body_of,
    caller_of,
    opened_api,
    post_as,
    spied,
)
from tests.support.clock import START, FakeClock
from tests.support.desktop_shell import shell_in
from tests.support.exchange_world import PERSON, SHARED, Computer, RoomWatchParts, back_up
from tests.support.membership import person_of, revoke
from tests.support.misplaced_copy import COORDINATORS, copy_found
from tests.support.restores import GPS_PHOTO, restore_scene_in
from tests.support.store_room import (
    LITTLE_ROOM,
    RESERVE_LEFT,
    FakeRoom,
    grant_role,
    make_coordinator,
    writes_of,
)

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

STATUS_FLOWS: Final = frozenset({"E1", "E2", "E3", "E12"})
_DAY: Final = START.replace(hour=0, minute=0)
_TWO_DAYS: Final = dt.timedelta(days=2)
_REQUEST: Final = SynchronisationTrigger.REQUEST
_ANSWERS: Final = 23
_WAITING_IN_FULL_STORE: Final = 4
# File 0002, its copy under another path, and the file of the second restored laptop.
_COPIES_OF_PUMA: Final = 3
# The local API answers a command that needs the cloud with HTTP 507, Insufficient Storage.
_INSUFFICIENT_STORAGE: Final = 507


def _at(hour: int, minute: int) -> dt.datetime:
    return _DAY.replace(hour=hour, minute=minute)


def _status(computer: Computer) -> ExchangeStatus:
    return computer.service.get_exchange_status(computer.author)


# E1: the cloud store cannot be reached ------------------------------------------------------


def _iker_last_synchronised_at_812(world: "Uc10World", _step: Step) -> bool:
    world.open_episode(_at(8, 0), "iker")
    world.world.advance(12)
    world.computers["iker"].synchronise(SynchronisationTrigger.REQUEST)
    return True


def _iker_labels_without_signal(world: "Uc10World", _step: Step) -> bool:
    world.world.store.unreachable = True
    world.computers["iker"].append(_ANSWERS)
    return True


def _iker_tries_to_synchronise(world: "Uc10World", _step: Step) -> bool:
    world.world.advance(30)
    world.computers["iker"].synchronise(SynchronisationTrigger.CLOCK)
    return True


def _not_connected_since_812(world: "Uc10World", _step: Step) -> bool:
    status = _status(world.computers["iker"])
    return (status.outcome, status.last_exchange_succeeded_at) == (
        ExchangeOutcome.NOT_CONNECTED,
        _at(8, 12),
    )


def _the_answers_wait(world: "Uc10World", _step: Step) -> bool:
    return len(world.computers["iker"].outbox.records_for(SHARED)) == _ANSWERS


def _the_connection_returns_at_1240(world: "Uc10World", _step: Step) -> bool:
    world.world.store.unreachable = False
    iker = world.computers["iker"]
    world.world.advance((_at(12, 40) - iker.clock.now()).total_seconds() / 60)
    iker.synchronise(SynchronisationTrigger.CONNECTION_RETURNED)
    return True


def _the_answers_go_up(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["iker"]
    sent = iker.own.connection.execute(
        "SELECT sent_records FROM exchange_log ORDER BY started_at DESC LIMIT 1"
    ).fetchone()
    return iker.outbox.records_for(SHARED) == [] and sent == (_ANSWERS,)


# E2: the power goes off while a record file goes up -----------------------------------------


def _greta_is_sending_a_file(world: "Uc10World", _step: Step) -> bool:
    world.open_episode(_at(9, 30), "greta", "iker")
    world.computers["greta"].append(2)
    world.world.store.cut_next_write = True
    return True


def _the_power_goes_off(world: "Uc10World", _step: Step) -> bool:
    world.computers["greta"].synchronise(SynchronisationTrigger.REQUEST)
    world.world.advance()
    world.computers["iker"].synchronise(SynchronisationTrigger.REQUEST)
    return True


def _the_file_counts_for_nobody(world: "Uc10World", _step: Step) -> bool:
    greta = world.computers["greta"]
    return (
        world.computers["iker"].arrived() == []
        and len(greta.outbox.records_for(SHARED)) == 2
        and _status(greta).outcome is ExchangeOutcome.STOPPED_HALFWAY
    )


def _pacha_opens_again(world: "Uc10World", _step: Step) -> bool:
    world.world.advance()
    world.computers["greta"].synchronise(SynchronisationTrigger.REQUEST)
    world.world.advance()
    world.computers["iker"].synchronise(SynchronisationTrigger.REQUEST)
    return True


def _the_file_goes_again_whole(world: "Uc10World", _step: Step) -> bool:
    greta = world.computers["greta"]
    status = _status(greta)
    return (
        status.outcome is ExchangeOutcome.SUCCEEDED
        and status.records_waiting == 0
        and status.last_exchange_succeeded_at is not None
    )


def _one_copy_applied_once(world: "Uc10World", _step: Step) -> bool:
    arrived = [arrival.record.identifier for arrival in world.computers["iker"].arrived()]
    return len(world.world.store.files) == 1 and len(arrived) == len(set(arrived)) == 2


# E3: the cloud store is full ------------------------------------------------------------


def _room_ran_out_two_days_earlier(world: "Uc10World", _step: Step) -> bool:
    # Greta's room watch reads 4% of the store free, under the warning's 5%, so her exchange tells
    # her that room is running out (UC-10 E3.2, D-891). Iker's computer reads the same store.
    world.open_episode(_at(11, 0) - _TWO_DAYS)
    folder = world.world.root / "greta-shell"
    folder.mkdir(parents=True)
    world.shell = world.keep_open(shell_in(folder))
    world.room = FakeRoom(LITTLE_ROOM)
    notices = ShellStoreNotices(world.shell.own, world.shell.clock)
    greta = world.world.computer("greta", room=RoomWatchParts(world.room, notices))
    make_coordinator(greta.own, PERSON)
    iker = world.world.computer("iker", author=person_of("iker"), room=RoomWatchParts(world.room))
    world.computers.update(greta=greta, iker=iker, laptop=world.world.computer("stolen-laptop"))
    greta.synchronise(_REQUEST)
    advance_to(world, _at(11, 5))
    for name in ("iker", "greta"):
        world.computers[name].synchronise(_REQUEST)
    return True


def _drive_reaches_its_limit(world: "Uc10World", _step: Step) -> bool:
    # PACHA counts the store full once only its reserve is left, and the store still takes the
    # security and privacy acts into that reserve (D-891).
    advance_to(world, _at(11, 20))
    world.room.reading = RESERVE_LEFT
    return True


def _iker_synchronises(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["iker"]
    iker.append(_WAITING_IN_FULL_STORE)
    world.world.advance()
    iker.synchronise(_REQUEST)
    return True


def _store_full_since_1105(world: "Uc10World", _step: Step) -> bool:
    status = _status(world.computers["iker"])
    return (status.outcome, status.last_exchange_succeeded_at) == (
        ExchangeOutcome.STORE_FULL,
        _at(11, 5),
    )


def _ikers_answers_wait(world: "Uc10World", _step: Step) -> bool:
    return len(world.computers["iker"].outbox.records_for(SHARED)) == _WAITING_IN_FULL_STORE


def _greta_tries_to_cancel_a_batch(world: "Uc10World", _step: Step) -> bool:
    # Greta's PACHA reads the state of writes that its last exchange kept, here the full store,
    # and its enforcement point refuses a command outside the reserve (UC-10 E3.2, D-594).
    folder = world.world.root / "greta-api"
    folder.mkdir()
    api = world.keep_open(opened_api(folder, FakeClock()))
    with open_file(own_file_path(api.folder, Module.SYNCHRONISATION)) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO store_room (id, writes, writes_since) VALUES (1, ?, ?)",
            (StoreWrites.FULL.value, _at(11, 20).isoformat()),
        )
    calls = spied(api)
    world.api = (api, calls)
    world.answers.append(post_as(api, _operation("cancel_batch"), Role.COORDINATOR, None))
    return True


def _pacha_needs_the_cloud_and_saves_nothing(world: "Uc10World", _step: Step) -> bool:
    _, calls = world.api
    status, text = world.answers[-1]
    full = {"exception": "CloudNeeded", "store": StoreWrites.FULL.value}
    return status == _INSUFFICIENT_STORAGE and json.loads(text) == full and calls.ran == []


def _everyone_keeps_reading(world: "Uc10World", _step: Step) -> bool:
    # A query changes nothing, so the enforcement point lets it reach its module (D-594).
    api, calls = world.api
    status, _ = post_as(api, _operation("list_notices"), Role.ANNOTATOR, None)
    return status != _INSUFFICIENT_STORAGE and calls.ran == ["list_notices"]


def _greta_synchronises(world: "Uc10World", _step: Step) -> bool:
    world.world.advance()
    world.computers["greta"].synchronise(_REQUEST)
    return True


def _greta_hears_that_the_store_is_full(world: "Uc10World", _step: Step) -> bool:
    # The warning of two days earlier stays listed beside the notice of the full store, each once
    # for its episode (UC-10 E3.2, D-591).
    kinds = Counter(notice.kind for notice in world.shell.service.list_notices(PERSON, None))
    return kinds == Counter({NoticeKind.ROOM_RUNNING_OUT: 1, NoticeKind.STORE_FULL: 1})


def _greta_revokes_a_stolen_laptops_key(world: "Uc10World", _step: Step) -> bool:
    greta = world.computers["greta"]
    world.world.advance()
    world.sent["revocation"] = [revoke(greta, world.computers["laptop"].key)]
    world.sent_paths = tuple(world.world.store.files)
    greta.synchronise(SynchronisationTrigger.URGENT_ACT)
    return True


def _went_into_the_reserve(world: "Uc10World", act: str) -> bool:
    """Tell whether Greta's act went up alone while the store counts as full for the rest."""
    greta, iker = world.computers["greta"], world.computers["iker"]
    (sent_record,) = world.sent[act]
    files = world.world.store.files
    sent = [_records_of(content) for path, content in files.items() if path not in world.sent_paths]
    return (
        sent == [[sent_record.identifier]]
        and greta.outbox.records_for(SHARED) == []
        and writes_of(greta.folder) is StoreWrites.RESERVE_ONLY
        and len(iker.outbox.records_for(SHARED)) == _WAITING_IN_FULL_STORE
    )


def _the_revocation_goes_into_the_reserve(world: "Uc10World", _step: Step) -> bool:
    return _went_into_the_reserve(world, "revocation")


def _passes_the_enforcement_point(world: "Uc10World", name: str, **arguments: str) -> bool:
    """Tell whether the local API lets an act of Greta's through while the store counts as full."""
    api, calls = world.api
    act = _operation(name)
    body = {**body_of(act, caller_of(Role.COORDINATOR)), **arguments}
    answer = api.client.post(f"/{act.module.value}/{act.name}", json=body, headers=HEADERS)
    return answer.status_code != _INSUFFICIENT_STORAGE and calls.ran[-1:] == [name]


def _greta_sends(world: "Uc10World", act: str, signed: Record) -> None:
    """Send from Greta's computer the record that an operation wrote in a world of its own."""
    greta = world.computers["greta"]
    world.world.advance()
    record = greta.record(signed.type, **signed.body)
    greta.outbox.append(record)
    world.sent[act] = [record]
    world.sent_paths = tuple(world.world.store.files)
    greta.synchronise(SynchronisationTrigger.URGENT_ACT)


def _greta_erases_a_photo(world: "Uc10World", _step: Step) -> bool:
    # The local API lets the erasure through while it refuses what needs the cloud, and her
    # computer sends the record that Media signs (UC-10 E3.1, D-891).
    passed = _passes_the_enforcement_point(
        world, "change_file_state", state=MediumState.ERASED.value
    )
    with restore_scene_in(world.world.root / "greta-media") as media:
        photo = MediaSelection(
            media=frozenset({media.medium(GPS_PHOTO)}), card=None, deployment=None
        )
        media.world.service.change_file_state(
            media.world.coordinator, photo, MediumState.ERASED, "pedido de la persona"
        )
        _greta_sends(world, "erasure", media.world.outbox.appended[-1])
    return passed


def _greta_removes_a_misplaced_copy(world: "Uc10World", _step: Step) -> bool:
    passed = _passes_the_enforcement_point(world, "remove_misplaced_copy")
    with copy_found(world.world.root / "misplaced") as scene:
        grant_role(scene.lena.own, PERSON, Role.COORDINATOR)
        scene.lena.service.remove_misplaced_copy(PERSON, scene.copy, FolderKind.SHARED_FOLDER)
        (removal,) = [
            record
            for record in scene.lena.outbox.records_for(COORDINATORS)
            if record.type == MISPLACED_COPY_REMOVAL
        ]
        _greta_sends(world, "removal", removal)
    return passed


def _the_removal_goes_into_the_reserve(world: "Uc10World", _step: Step) -> bool:
    return _went_into_the_reserve(world, "removal")


def _the_erasure_goes_into_the_reserve(world: "Uc10World", _step: Step) -> bool:
    return _went_into_the_reserve(world, "erasure")


def _operation(name: str) -> Operation:
    return next(operation for operation in catalog_operations() if operation.name == name)


# E12: a laptop restored from a backup made before its last send -----------------------------


def _tuesday(hour: int, minute: int) -> dt.datetime:
    return _at(hour, minute) + dt.timedelta(days=1)


def _puma_waits_on_monday(world: "Uc10World", _step: Step) -> bool:
    # Iker's computer writes the rows of what arrives, so his module file holds his record, which
    # make_computer_key reads after the restore (UC-10 E12.3).
    organisation(
        world, _at(18, 40), "iker", shell_reacts=True, member_reacts=True, countersigned=True
    )
    iker = world.computers["iker"] = world.computers["annotator"]
    advance_to(world, _at(18, 50))
    world.sent["puma"] = [iker.record("Answer", label="puma", photo=17)]
    iker.outbox.append(*world.sent["puma"])
    return True


def _windows_backup_copies_the_laptop(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _at(19, 0))
    world.backup = back_up(world.computers["iker"], world.world.root / "backup-1900")
    return True


def _puma_goes_up_at_1905(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _at(19, 5))
    files = world.world.store.files
    before = set(files)
    world.computers["iker"].synchronise(SynchronisationTrigger.CLOCK)
    (path,) = set(files) - before
    world.originals = {path: files[path]}
    return True


def _the_backup_is_restored_on_tuesday(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["iker"]
    advance_to(world, _tuesday(10, 0))
    world.computers["restored"] = world.world.computer(
        "iker-restored", signer=iker.signer, author=iker.author, reacts=True, backup=world.backup
    )
    return True


def _the_first_automatic_exchange_starts(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _tuesday(10, 30))
    world.sent_paths = tuple(sorted(world.world.store.files))
    # The core turns the refusal of an automatic exchange into one line of its log, so the
    # status is where the person hears of it (D-581).
    assert ExchangeTimer(world.world.clock).take()  # nosec B101 # A new timer owes one.
    with pytest.raises(KeyFilesNotRemembered):
        world.computers["restored"].synchronise(SynchronisationTrigger.CLOCK)
    return True


def _the_unremembered_file_is_found(world: "Uc10World", _step: Step) -> bool:
    restored = world.computers["restored"]
    held = restored.own.connection.execute(
        "SELECT number FROM received_file WHERE file_key = ? ORDER BY number", (restored.key,)
    ).fetchall()
    return [number for number, _ in _files_of(world, restored.key)] == [1, 2] and held == [(1,)]


def _nothing_sent_and_a_new_key_asked(world: "Uc10World", _step: Step) -> bool:
    status = _status(world.computers["restored"])
    return (
        status.outcome is ExchangeOutcome.NEW_KEY_NEEDED
        and status.records_waiting == 1
        and tuple(sorted(world.world.store.files)) == world.sent_paths
    )


def _iker_confirms(world: "Uc10World", _step: Step) -> bool:
    restored = world.computers["restored"]
    restored.service.make_computer_key(restored.author)
    (private,) = restored.secrets.private_keys.values()
    # The core reads this computer's key anew at each exchange, while the exchange world builds a
    # computer's exchange once with its key; the laptop's files therefore reopen under the key
    # that make_computer_key stored. The world's registry leaves the new key out, so Greta's and
    # Nadia's computers trust it only from a coordinator's countersignature (D-954).
    renewed = world.world.computer(
        "iker-new-key",
        register=False,
        signer=Ed25519Signer(private),
        author=restored.author,
        reacts=True,
        countersigned=True,
        backup=back_up(restored, world.world.root / "restored-1030"),
    )
    world.computers["renewed"] = renewed
    renewed.synchronise(_REQUEST)
    world.world.advance()
    _synchronise(world, "greta", "nadia")
    return True


def _the_new_key_is_registered_and_the_coordinators_told(world: "Uc10World", _step: Step) -> bool:
    greta, renewed = world.computers["greta"], world.computers["renewed"]
    # Greta's computer keeps the new key's file unapplied until a coordinator countersigns the
    # registration, so the step reads the registration from the file that the store holds.
    sent = [
        [decode_record(line) for line in record_lines_of(content)]
        for _, content in _files_of(world, renewed.key)
    ]
    if [[record.type for record in carried] for carried in sent] != [[COMPUTER_KEY_REGISTRATION]]:
        return False
    ((registration,),) = sent
    person = read_body(ComputerKeyRegistrationBody, registration).person
    if person != renewed.author or renewed.key not in waiting_registrations(greta.own):
        return False
    # The notice names the command too, so that the window tells a restored computer from a
    # second one (UC-10 E12.3, V6.1).
    told = [
        json.loads(notice.text or "{}")
        for notice in world.shell.service.list_notices(PERSON, None)
        if notice.kind is NoticeKind.COMPUTER_ADDED
    ]
    return told == [{"act": "make_computer_key", "person": str(person_of("iker"))}]


def _the_restored_laptop_receives_everything(world: "Uc10World", _step: Step) -> bool:
    # The store held these files before the laptop asked for its new key, file 0002 with puma
    # among them, which the old key signed and the laptop had forgotten.
    stored = {
        record for path in world.sent_paths for record in _records_of(world.world.store.files[path])
    }
    arrived = {arrival.record.identifier for arrival in world.computers["renewed"].arrived()}
    return world.sent["puma"][0].identifier in stored and stored <= arrived


def _puma_leaves_the_outbox_and_the_rest_goes_up(world: "Uc10World", _step: Step) -> bool:
    renewed = world.computers["renewed"]
    new_files = _files_of(world, renewed.key)
    puma = world.sent["puma"][0].identifier
    return (
        renewed.outbox.records_for(SHARED) == []
        and [number for number, _ in new_files] == [1]
        and all(puma not in _records_of(content) for _, content in new_files)
    )


def _greta_countersigns_at_1040(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _tuesday(10, 40))
    greta, renewed = world.computers["greta"], world.computers["renewed"]
    # The exchange world signs files apart from the service, so the store of private keys of
    # Greta's computer receives the key that founded the organisation here.
    greta.secrets.keep_private_key(greta.signer.private)
    greta.service.countersign_key_registration(greta.key, renewed.key)
    greta.synchronise(_REQUEST)
    world.world.advance()
    world.sent["later"] = renewed.append()
    _synchronise(world, "renewed", "greta", "nadia")
    return True


def _every_computer_applies_the_new_keys_files(world: "Uc10World", _step: Step) -> bool:
    key = world.computers["renewed"].key
    # File 0001 waited with the registration, and file 0002 went up after the countersignature.
    files = _files_of(world, key)
    records = {record for _, content in files for record in _records_of(content)}
    later = {record.identifier for record in world.sent["later"]}
    if [number for number, _ in files] != [1, 2] or not later < records:
        return False
    for name in ("greta", "nadia", "renewed"):
        verdicts = {
            arrival.record.identifier: arrival.record.verdict
            for arrival in world.computers[name].arrived()
            if arrival.record.identifier in records
        }
        if verdicts != dict.fromkeys(records, Verdict.COUNTS):
            return False
    return True


def _a_second_copy_of_puma_reaches_the_store(world: "Uc10World", _step: Step) -> bool:
    # Puma reaches the store again in the two ways that it can. A second laptop restored from
    # Monday's backup sends the record in a file of its own key, since the store lists file 0002
    # late, and a restore of the store writes file 0002 under a new path (UC-10 E17).
    store = world.world.store
    ((puma_file, held),) = world.originals.items()
    del store.files[puma_file]
    world.world.advance()
    late = world.world.computer(
        "iker-restored-again",
        author=world.computers["iker"].author,
        reacts=True,
        countersigned=True,
        backup=world.backup,
    )
    late.synchronise(_REQUEST)
    store.files[puma_file] = held
    world.forged_path = puma_file.replace(".jsonl", " (1).jsonl")
    store.write_file(world.forged_path, held)
    world.world.advance()
    _synchronise(world, "greta", "nadia")
    return True


def _the_copy_of_monday_counts(world: "Uc10World", _step: Step) -> bool:
    (puma,) = world.sent["puma"]
    (path,) = world.originals
    copies = [
        content
        for content in world.world.store.files.values()
        if puma.identifier in _records_of(content)
    ]
    # The second laptop's file carries puma with a stamp of Tuesday, so counting any copy but
    # Monday's would show here as a later arrival.
    if len(copies) != _COPIES_OF_PUMA:
        return False
    for name in ("greta", "nadia"):
        monday = world.computers[name].store.file_at(path)
        counted = [
            (arrival.key.stamp, arrival.record.verdict)
            for arrival in world.computers[name].arrived()
            if arrival.record.identifier == puma.identifier
        ]
        if monday is None or counted != [(monday.arrived_at, Verdict.COUNTS)]:
            return False
        if counted[0][0].replace(second=0, microsecond=0) != _at(19, 5):
            return False
    return True


def _the_other_copy_is_kept_repeated(world: "Uc10World", _step: Step) -> bool:
    # PACHA marks a repeated file. A record that a later file repeats has no mark of its own: it
    # stays in that file and adds no arrival, as the step before this one checks (D-601).
    rows = [world.computers[name].store.file_at(world.forged_path) for name in ("greta", "nadia")]
    return world.forged_path in world.world.store.files and all(
        row is not None and row.state is FileState.REPEATED for row in rows
    )


def _synchronise(world: "Uc10World", *names: str) -> None:
    for name in names:
        world.computers[name].synchronise(_REQUEST)


def _files_of(world: "Uc10World", key: ComputerKeyId) -> list[tuple[int, bytes]]:
    """List the number and the content of each stored file that a key signed, by number."""
    found = [
        (sent_file_of(content).number, content)
        for content in world.world.store.files.values()
        if sent_file_of(content).key == key
    ]
    return sorted(found)


def _records_of(content: bytes) -> list[RecordId]:
    return [decode_record(line).identifier for line in record_lines_of(content)]


def _pending(step: Step, waits_for: str) -> NoReturn:
    pytest.skip(f"pending: the step «{step.text}» of UC-10 {step.flow} waits for {waits_for}")


type Handler = Callable[["Uc10World", Step], bool]

GIVEN: Final[Mapping[str, Handler]] = {
    "Iker, an annotator, last synchronised at 8:12": _iker_last_synchronised_at_812,
    "Iker labels at a station without signal": _iker_labels_without_signal,
    "Greta's computer is sending a record file": _greta_is_sending_a_file,
    "two days earlier PACHA told every coordinator that room was running out": (
        _room_ran_out_two_days_earlier
    ),
    "on Monday at 18:50 Iker, an annotator, answers puma on photo 17, and the answer waits in "
    "his outbox": _puma_waits_on_monday,
    "at 19:00 Windows Backup copies Iker's laptop with puma still waiting": (
        _windows_backup_copies_the_laptop
    ),
    "at 19:05 PACHA sends puma in file 0002": _puma_goes_up_at_1905,
    "on Tuesday at 10:00 the disk fails, and a technician restores Monday's 19:00 backup on a "
    "new disk": _the_backup_is_restored_on_tuesday,
}
WHEN: Final[Mapping[str, Handler]] = {
    "Iker's computer tries to synchronise": _iker_tries_to_synchronise,
    "the connection returns at 12:40": _the_connection_returns_at_1240,
    "the power goes off before the file's signed last line arrives": _the_power_goes_off,
    "PACHA opens again": _pacha_opens_again,
    "the organisation's Drive reaches its storage limit at 11:20": _drive_reaches_its_limit,
    "Iker, an annotator, synchronises": _iker_synchronises,
    "Greta, a coordinator, tries to cancel a batch": _greta_tries_to_cancel_a_batch,
    "Greta synchronises": _greta_synchronises,
    "Greta revokes the key of a stolen laptop": _greta_revokes_a_stolen_laptops_key,
    "Greta erases with «Borrar el archivo» a photo that a person asked to have erased": (
        _greta_erases_a_photo
    ),
    "Greta's computer removes a copy of the coordinators' folder found in the shared folder": (
        _greta_removes_a_misplaced_copy
    ),
    "at 10:30 Iker opens PACHA and its first automatic synchronisation starts": (
        _the_first_automatic_exchange_starts
    ),
    "Iker confirms": _iker_confirms,
    "at 10:40 the computer of Greta, a coordinator, countersigns the new key's registration": (
        _greta_countersigns_at_1040
    ),
    "a second copy of puma still reaches the cloud store": _a_second_copy_of_puma_reaches_the_store,
}
THEN: Final[Mapping[str, Handler]] = {
    "PACHA says the computer is not connected and that it last synchronised at 8:12": (
        _not_connected_since_812
    ),
    "Iker's 23 answers wait in the outbox": _the_answers_wait,
    "the 23 answers go up": _the_answers_go_up,
    "the file counts for nobody": _the_file_counts_for_nobody,
    "PACHA sends the file again from the outbox, whole": _the_file_goes_again_whole,
    "the store holds one copy of the file, applied once": _one_copy_applied_once,
    "PACHA says the store is full and when Iker's last exchange succeeded": _store_full_since_1105,
    "Iker's answers wait in his outbox": _ikers_answers_wait,
    "PACHA says it needs the cloud and saves nothing": _pacha_needs_the_cloud_and_saves_nothing,
    "everyone keeps reading": _everyone_keeps_reading,
    "before it sends, PACHA finds file 0002 of Iker's key in the cloud, which the restored "
    "laptop does not remember": _the_unremembered_file_is_found,
    "PACHA sends nothing and asks Iker for a new key": _nothing_sent_and_a_new_key_asked,
    "PACHA tells Greta that the store is full": _greta_hears_that_the_store_is_full,
    "the revocation goes through into the reserve PACHA keeps for security and privacy acts": (
        _the_revocation_goes_into_the_reserve
    ),
    "the erasure goes through into the reserve": _the_erasure_goes_into_the_reserve,
    "the removal goes through into the reserve": _the_removal_goes_into_the_reserve,
    "PACHA makes the new key, registered under Iker's record, and tells the coordinators": (
        _the_new_key_is_registered_and_the_coordinators_told
    ),
    "PACHA receives everything": _the_restored_laptop_receives_everything,
    "PACHA removes puma from the outbox, because the cloud already has it, and sends the rest": (
        _puma_leaves_the_outbox_and_the_rest_goes_up
    ),
    "every computer applies the files of the new key from then on": (
        _every_computer_applies_the_new_keys_files
    ),
    "the copy of Monday 19:05 counts, since it has the earliest stamp": _the_copy_of_monday_counts,
    "the other copy is kept, marked repeated": _the_other_copy_is_kept_repeated,
}
