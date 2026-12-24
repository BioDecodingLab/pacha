"""Weekly bundles over real record files and SQLite: packing, receiving and their checks (D-596).

Greta, a coordinator, sends one record file a day. Her computer packs each past week into a
bundle beside the files, and Olga's new computer receives the past weeks from the bundles. Iker's
new computer meets bundles that no coordinator's computer packed as their records say. The store
is the fake cloud store, which notes every read. The people are invented.
"""

import datetime as dt
import hashlib
import struct
import uuid
import zipfile
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import (
    NoticeKind,
    RefusedActReason,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation import bundles
from pacha.synchronisation.act_check import ActCheck, ActRefusal, ArrivedAct
from pacha.synchronisation.bundles import (
    BUNDLES_FOLDER,
    bundle_path,
    first_bundle_records,
    pack,
)
from pacha.synchronisation.domain import BundleHash, Week
from pacha.synchronisation.exchange_store import UNJUDGED, ExchangeOutcome, FileState
from pacha.synchronisation.media_upload import FileDigests
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    HashKind,
    StoredFile,
    StoredFileMissingError,
)
from pacha.synchronisation.records import (
    BUNDLE,
    UPLOAD_FAILURE,
    BundleBody,
    BundledFile,
    RecordMaker,
)
from tests.support.bundles import (
    ReadingStore,
    bundle_bodies,
    bundle_world,
    coordinator,
    send_days,
    with_empty_entries,
)
from tests.support.exchange_world import PERSON, SHARED, Computer, World
from tests.support.founded_upload import founded_uploader
from tests.support.media_upload import FakeMediaFiles, InlineApart, StoreHashes
from tests.support.store_room import KeptNotices, answers_of, grant_role

REQUEST = SynchronisationTrigger.REQUEST
FIRST_WEEK: Final = Week(dt.date(2030, 1, 7))
"""The week of the world's first day, whose record files the tests pack."""


def _bundles(files: dict[str, bytes]) -> list[str]:
    return sorted(path for path in files if f"/{BUNDLES_FOLDER}/" in path)


def _packed_and_sent(world: World, greta: Computer) -> list[str]:
    """Send a week of files from Greta's computer, pack it on Monday and send its record.

    Returns:
        The paths of the week's record files, ordered by path.
    """
    week = send_days(world, greta, 7)
    greta.synchronise(REQUEST)
    world.advance()
    greta.synchronise(REQUEST)
    return week


def test_a_coordinator_packs_each_past_week_once_and_the_originals_stay(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        sent = send_days(world, greta, 7)
        before = dict(store.files)
        greta.service.pack_bundles(PERSON)
        greta.service.pack_bundles(PERSON)
        bodies = bundle_bodies(greta)
        # The record goes up with the next file, and a computer that finds it packs nothing.
        greta.synchronise(REQUEST)
        greta.service.pack_bundles(PERSON)
        after_record = bundle_bodies(greta)
        bundles = _bundles(store.files)
        kept = all(store.files[path] == content for path, content in before.items())
    assert len(bodies) == 1
    assert bodies[0].week.isoformat() == "2030-01-07"
    assert [f"shared/{file.path}" for file in bodies[0].files] == sent
    assert bundles == [bodies[0].path]
    assert kept
    assert after_record == []


def test_a_coordinator_away_for_three_mondays_packs_each_missed_week(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, _):
        olga = world.computer("olga")
        greta = coordinator(world, "greta")
        for _ in range(3):
            send_days(world, olga, 7)
        # Greta's computer comes back on the fourth Monday, and its exchange packs.
        greta.synchronise(REQUEST)
        weeks = [body.week.isoformat() for body in bundle_bodies(greta)]
    assert weeks == ["2030-01-07", "2030-01-14", "2030-01-21"]


def test_the_open_week_waits_for_its_monday(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, _):
        greta = coordinator(world, "greta")
        send_days(world, greta, 6)
        # Sunday 13 January: the week of 7 January is still open.
        greta.service.pack_bundles(PERSON)
        on_sunday = bundle_bodies(greta)
        world.advance(24 * 60)
        greta.service.pack_bundles(PERSON)
        on_monday = bundle_bodies(greta)
    assert on_sunday == []
    assert [body.week.isoformat() for body in on_monday] == ["2030-01-07"]


def test_the_exchange_of_a_coordinator_packs_and_another_computer_does_not(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, _):
        greta = coordinator(world, "greta")
        olga = world.computer("olga", bundles=True)
        grant_role(olga.own, PERSON, Role.ANNOTATOR)
        send_days(world, greta, 7)
        olga.synchronise(REQUEST)
        greta.synchronise(REQUEST)
        packed_by_greta = bundle_bodies(greta)
        packed_by_olga = bundle_bodies(olga)
    assert len(packed_by_greta) == 1
    assert packed_by_olga == []


def test_a_new_computer_takes_each_past_week_from_its_bundle(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        # Greta's exchange of the second Monday packs the first week, and her record of that
        # bundle goes up with a file of the second week, which the second bundle holds.
        weeks = send_days(world, greta, 14)
        greta.synchronise(REQUEST)
        world.advance()
        greta.synchronise(REQUEST)
        sent = {arrival.record.identifier for arrival in greta.arrived()}
        store.reads.clear()
        olga = world.computer("olga", bundles=True)
        olga.synchronise(REQUEST)
        arrived = {arrival.record.identifier for arrival in olga.arrived()}
        reads = list(store.reads)
    assert arrived == sent
    assert not set(weeks) & set(reads)
    assert len(_bundles(dict.fromkeys(reads, b""))) == 2


def _add_a_byte(files: dict[str, bytes], path: str) -> None:
    files[path] += b"\0"


def _change_the_last_byte(files: dict[str, bytes], path: str) -> None:
    files[path] = files[path][:-1] + bytes([files[path][-1] ^ 1])


def _change_the_first_byte(files: dict[str, bytes], path: str) -> None:
    # The directory and the end record stay as ``pack`` wrote them, so only the hash check sets
    # the bundle aside before zipfile opens it.
    files[path] = bytes([files[path][0] ^ 1]) + files[path][1:]


def _remove(files: dict[str, bytes], path: str) -> None:
    del files[path]


def _replace_with_the_other(files: dict[str, bytes], path: str) -> None:
    (other,) = (bundle for bundle in _bundles(files) if bundle != path)
    files[path] = files[other]


@pytest.mark.parametrize(
    "alter",
    [
        pytest.param(_replace_with_the_other, id="replaced by the next week's bundle"),
        pytest.param(_add_a_byte, id="one byte more, which still opens as a ZIP"),
        pytest.param(_change_the_last_byte, id="one byte changed, at the same length"),
        pytest.param(_change_the_first_byte, id="one byte changed before the directory"),
    ],
)
def test_an_altered_bundle_is_set_aside_and_no_untouched_bundle_is(
    tmp_path: Path, alter: Callable[[dict[str, bytes], str], None]
) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        first = send_days(world, greta, 7)
        second = send_days(world, greta, 7)
        greta.service.pack_bundles(PERSON)
        greta.synchronise(REQUEST)
        world.advance()
        greta.synchronise(REQUEST)
        sent = {arrival.record.identifier for arrival in greta.arrived()}
        altered, _ = _bundles(store.files)
        alter(store.files, altered)
        store.reads.clear()
        olga = world.computer("olga", bundles=True)
        olga.synchronise(REQUEST)
        arrived = {arrival.record.identifier for arrival in olga.arrived()}
        rejected = olga.store.files_in(FileState.REJECTED)
        reads = list(store.reads)
    assert arrived == sent
    assert rejected == []
    assert set(first) <= set(reads)
    assert not set(second) & set(reads)


@pytest.mark.parametrize(
    ("alter", "reported"),
    [
        pytest.param(_add_a_byte, None, id="one byte more, no hash reported"),
        pytest.param(_change_the_last_byte, frozenset(HashKind), id="same length, SHA-256"),
        pytest.param(
            _change_the_last_byte, frozenset({HashKind.QUICK_XOR}), id="same length, QuickXorHash"
        ),
        pytest.param(_change_the_last_byte, frozenset({HashKind.SHA1}), id="same length, SHA-1"),
        pytest.param(_change_the_last_byte, frozenset({HashKind.MD5}), id="same length, MD5"),
        pytest.param(_change_the_last_byte, None, id="same length, no hash reported"),
        pytest.param(_remove, None, id="removed"),
    ],
)
def test_a_coordinator_hears_once_of_a_bundle_that_no_longer_matches(
    tmp_path: Path,
    alter: Callable[[dict[str, bytes], str], None],
    reported: frozenset[HashKind] | None,
) -> None:
    notices = KeptNotices()
    annotators = KeptNotices()
    with bundle_world(tmp_path) as (world, store):
        hashes = None if reported is None else StoreHashes(store, kinds=reported)
        greta = world.computer("greta", bundles=True, notices=notices, hashes=hashes)
        grant_role(greta.own, PERSON, Role.COORDINATOR)
        olga = world.computer("olga", bundles=True, notices=annotators, hashes=hashes)
        grant_role(olga.own, PERSON, Role.ANNOTATOR)
        send_days(world, greta, 7)
        greta.service.pack_bundles(PERSON)
        greta.synchronise(REQUEST)
        untouched = dict(notices.told)
        (bundle,) = _bundles(store.files)
        alter(store.files, bundle)
        # Olga's computer sets the bundle aside too, but only a coordinator's computer tells.
        for computer in (greta, olga, greta):
            world.advance()
            computer.synchronise(REQUEST)
    told = [kind for (_, kind, _) in notices.told if kind is NoticeKind.BUNDLE_SET_ASIDE]
    assert not untouched
    assert told == [NoticeKind.BUNDLE_SET_ASIDE]
    assert not annotators.told


def test_of_two_bundles_of_one_week_the_record_with_the_earliest_stamp_counts(
    tmp_path: Path,
) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        ilse = coordinator(world, "ilse")
        send_days(world, greta, 7)
        ilse.synchronise(REQUEST)
        greta.service.pack_bundles(PERSON)
        ilse.service.pack_bundles(PERSON)
        greta.synchronise(REQUEST)
        world.advance(1)
        ilse.synchronise(REQUEST)
        world.advance(1)
        greta.synchronise(REQUEST)
        counted = first_bundle_records(greta.own, unjudged=False)
        packed = _bundles(store.files)
        greta_packed = [path for path in packed if str(greta.key)[:16] in path]
    # Both bundles stay in the store; Greta's record arrived first, so her bundle counts.
    assert len(packed) == 2
    assert [body.path for body in counted.values()] == greta_packed


def test_a_bundle_that_fails_its_check_three_times_goes_up_no_more_and_is_reported_once(
    tmp_path: Path,
) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        send_days(world, greta, 7)
        original = store.read_file

        def spoiled(path: str) -> bytes:
            content = original(path)
            return content + b"\0" if f"/{BUNDLES_FOLDER}/" in path else content

        store.read_file = spoiled  # type: ignore[method-assign]  # The test spoils each read back.
        for _ in range(2):
            greta.service.pack_bundles(PERSON)
        bodies = bundle_bodies(greta)
        failed = [record.body for record in greta.waiting() if record.type == UPLOAD_FAILURE]
        checks = [path for path in store.reads if f"/{BUNDLES_FOLDER}/" in path]
    # The store computes no hash, so each upload is read back. The second packing tries nothing.
    assert bodies == []
    assert len(checks) == 3
    assert failed == [{"path": checks[0], "medium": None}]


def test_a_bundle_whose_reported_hash_differs_gets_no_record(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, store):
        hashes = StoreHashes(store)
        greta = world.computer("greta", bundles=True, hashes=hashes)
        grant_role(greta.own, PERSON, Role.COORDINATOR)
        send_days(world, greta, 7)
        hashes.wrong.add(bundle_path(SHARED.folder, FIRST_WEEK, greta.key))
        greta.service.pack_bundles(PERSON)
        bodies = bundle_bodies(greta)
    # The storage reports a hash of other bytes after each of the three uploads (D-584).
    assert bodies == []


def test_an_exchange_that_stops_halfway_leaves_the_packing_to_the_next(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        send_days(world, greta, 7)
        greta.append(2)
        store.cut_next_write = True
        greta.synchronise(REQUEST)
        after_the_cut = bundle_bodies(greta)
        world.advance()
        greta.synchronise(REQUEST)
        after_the_next = bundle_bodies(greta)
    assert after_the_cut == []
    assert [body.week for body in after_the_next] == [FIRST_WEEK.monday]


def test_a_store_that_refuses_a_bundle_leaves_its_week_for_the_next_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        send_days(world, greta, 7)
        writing = store.write_file

        def refusing(path: str, content: bytes) -> None:
            if f"/{BUNDLES_FOLDER}/" in path:
                message = "the storage refused the bundle"
                raise CloudStoreRefusedError(message)
            writing(path, content)

        monkeypatch.setattr(store, "write_file", refusing)
        greta.synchronise(REQUEST)
        refused = bundle_bodies(greta)
        outcome = greta.store.last_outcome(greta.key)
        monkeypatch.undo()
        greta.synchronise(REQUEST)
        packed = bundle_bodies(greta)
    assert refused == []
    assert outcome is ExchangeOutcome.COMPLETED
    assert [body.week for body in packed] == [FIRST_WEEK.monday]


def _stop_listing_bundles(store: ReadingStore, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the store stop answering when a computer lists a folder of bundles."""
    listing = store.list_files

    def unreachable(folder: str) -> list[StoredFile]:
        if folder.endswith(f"/{BUNDLES_FOLDER}"):
            message = "the store stopped answering"
            raise CloudStoreUnreachableError(message)
        return listing(folder)

    monkeypatch.setattr(store, "list_files", unreachable)


def test_a_store_that_stops_answering_during_the_watch_stops_the_exchange_halfway(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        _packed_and_sent(world, greta)
        _stop_listing_bundles(store, monkeypatch)
        world.advance()
        greta.synchronise(REQUEST)
        outcome = greta.store.last_outcome(greta.key)
        answered = answers_of(greta.folder, greta.key)
    # The exchange had reached the store before the watch (UC-10 E2.1).
    assert outcome is ExchangeOutcome.STOPPED
    # The store fell silent all the same, so an act that needs it is refused (CE-4).
    assert not answered


def test_a_coordinator_hears_of_an_altered_bundle_only_after_a_completed_exchange(
    tmp_path: Path,
) -> None:
    notices = KeptNotices()
    with bundle_world(tmp_path) as (world, store):
        greta = world.computer("greta", bundles=True, notices=notices)
        grant_role(greta.own, PERSON, Role.COORDINATOR)
        _packed_and_sent(world, greta)
        (bundle,) = _bundles(store.files)
        _add_a_byte(store.files, bundle)
        greta.append(1)
        store.refuse = lambda: CloudStoreFullError("the store is full")
        world.advance()
        greta.synchronise(REQUEST)
        while_full = dict(notices.told)
        store.refuse = None
        world.advance()
        greta.synchronise(REQUEST)
    told = [kind for (_, kind, _) in notices.told if kind is NoticeKind.BUNDLE_SET_ASIDE]
    assert not while_full
    assert told == [NoticeKind.BUNDLE_SET_ASIDE]


@pytest.mark.parametrize(
    ("role", "bundles_packed"),
    [
        pytest.param(Role.COORDINATOR, 1, id="a coordinator's computer"),
        pytest.param(Role.ANNOTATOR, 0, id="an annotator's computer"),
    ],
)
def test_the_composed_core_packs_only_on_a_coordinator_s_monday_exchange(
    tmp_path: Path, role: Role, bundles_packed: int
) -> None:
    records = SynchronisationScope.RECORDS_ONLY
    with founded_uploader(tmp_path, FakeMediaFiles(), InlineApart(), ReadingStore()) as founder:
        person = founder.person()
        if role is not Role.COORDINATOR:
            # Each exchange applies the founding record again, which restores the founder's
            # grant, so the exchanges run in the name of a person who holds only this role.
            person = PersonId(uuid.uuid4())
            grant_role(founder.own, person, role)
        founder.service.synchronise(person, REQUEST, records)
        founder.clock.advance(dt.timedelta(days=7))
        founder.service.synchronise(person, REQUEST, records)
        packed = [record for record in founder.outbox.records_for(SHARED) if record.type == BUNDLE]
    # Only a coordinator's first exchange of the next Monday packs the week of the founding file
    # (D-190).
    assert len(packed) == bundles_packed


def test_an_exchange_built_without_bundles_refuses_to_pack(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, _):
        olga = world.computer("olga")
        grant_role(olga.own, PERSON, Role.COORDINATOR)
        with pytest.raises(CloudStoreError, match="packs no bundle"):
            olga.service.pack_bundles(PERSON)


class _BundlesRefused(ActCheck):
    """Refuses every Bundle record and counts every other act.

    The arrival check gives the same refusal to the Bundle record of a person who is no
    coordinator (D-190).
    """

    @property
    def types(self) -> frozenset[str]:
        """Fold no type."""
        return frozenset()

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Refuse the Bundle records.

        Args:
            earlier: Unused.
            arriving: The acts to judge.
            holders: Unused.

        Yields:
            Each act with its refusal, or None.
        """
        del earlier, holders  # Nothing is folded, so neither changes a verdict.
        refusal = ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, "its author is no coordinator")
        for act in arriving:
            yield act, refusal if act.arrival.record.type == BUNDLE else None


def test_a_bundle_record_that_the_act_check_refused_never_counts(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, _):
        greta = coordinator(world, "greta")
        _packed_and_sent(world, greta)
        world.acts = _BundlesRefused()
        iker = world.computer("iker", bundles=True)
        iker.synchronise(REQUEST)
        on_greta = first_bundle_records(greta.own, unjudged=True)
        on_iker = first_bundle_records(iker.own, unjudged=True)
    assert list(on_greta) == [(SHARED.folder, FIRST_WEEK)]
    assert not on_iker


@dataclass(frozen=True)
class _Crafted:
    """A bundle that a record names, though no coordinator's computer packed it so.

    Attributes:
        files: The bytes that the bundle holds, by their name inside it.
        listed: The names that the record lists.
        one_by_one: The names whose files must still come one by one from the store.
        spoil: Changes the packed bytes before they go to the store; None keeps them.
        elsewhere: True when the record names a copy in another folder.
        gone: True when the record names a bundle that the store no longer holds.
        longer: How many bytes the record's length exceeds the bundle's.
    """

    files: Mapping[str, bytes]
    listed: tuple[str, ...]
    one_by_one: frozenset[str]
    spoil: Callable[[bytes], bytes] | None = None
    elsewhere: bool = False
    gone: bool = False
    longer: int = 0


def _swap_two(files: Mapping[str, bytes]) -> _Crafted:
    # Two files of one length pass the length check, so only their first lines tell them apart.
    first, second = next(
        (one, other)
        for one in sorted(files)
        for other in sorted(files)
        if one < other and len(files[one]) == len(files[other])
    )
    swapped = {**files, first: files[second], second: files[first]}
    return _Crafted(swapped, tuple(sorted(files)), frozenset({first, second}))


def _list_all_but_the_last(files: Mapping[str, bytes]) -> _Crafted:
    # The bundle's directory then holds one entry more than the record allows.
    *listed, _ = sorted(files)
    return _Crafted(files, tuple(listed), frozenset(files))


def _list_a_name_that_the_bundle_lacks(files: Mapping[str, bytes]) -> _Crafted:
    # The record lists, in the last file's place, a longer name that the bundle lacks. The bundle's
    # directory then fits the record, and the last file, which the record does not list, comes from
    # the store.
    *listed, last = sorted(files)
    lacking = last.replace(".jsonl", "-none.jsonl")
    return _Crafted(
        {**files, lacking: b""},
        tuple(sorted((*listed, lacking))),
        frozenset({last}),
        spoil=lambda _: pack(files),
    )


def _leave_out_the_last(files: Mapping[str, bytes]) -> _Crafted:
    # Neither the bundle nor its record holds the week's last file, which comes from the store.
    *listed, last = sorted(files)
    return _Crafted({name: files[name] for name in listed}, tuple(listed), frozenset({last}))


def _name_a_copy_elsewhere(files: Mapping[str, bytes]) -> _Crafted:
    return _Crafted(files, tuple(sorted(files)), frozenset(files), elsewhere=True)


def _name_a_bundle_that_is_gone(files: Mapping[str, bytes]) -> _Crafted:
    return _Crafted(files, tuple(sorted(files)), frozenset(files), gone=True)


def _no_zip(packed: bytes) -> bytes:
    del packed  # Text takes the place of the bundle's bytes.
    return b"no zip at all"


def _hash_bytes_that_open_as_no_zip(files: Mapping[str, bytes]) -> _Crafted:
    return _Crafted(files, tuple(sorted(files)), frozenset(files), spoil=_no_zip)


def _version_6_4(packed: bytes) -> bytes:
    # The first entry of the central directory asks for version 6.4 of the ZIP format at its
    # byte 6, and zipfile, which reads up to 6.3, refuses the whole ZIP with NotImplementedError.
    changed = bytearray(packed)
    struct.pack_into("<H", changed, changed.index(b"PK\x01\x02") + 6, 64)
    return bytes(changed)


def _ask_for_a_newer_zip_version(files: Mapping[str, bytes]) -> _Crafted:
    return _Crafted(files, tuple(sorted(files)), frozenset(files), spoil=_version_6_4)


def _one_empty_entry(packed: bytes) -> bytes:
    return with_empty_entries(packed, 1)


def _add_an_entry_to_the_directory(files: Mapping[str, bytes]) -> _Crafted:
    # zipfile would build an object for each entry before any file leaves the bundle.
    return _Crafted(files, tuple(sorted(files)), frozenset(files), spoil=_one_empty_entry)


def _name_another_length(files: Mapping[str, bytes]) -> _Crafted:
    return _Crafted(files, tuple(sorted(files)), frozenset(files), longer=1)


def _edit_a_file_inside(files: Mapping[str, bytes]) -> _Crafted:
    first, *_ = sorted(files)
    # One digit of a record's body changes, so the file keeps its length and its first line.
    edited = {**files, first: files[first].replace(b'"n":0', b'"n":7', 1)}
    return _Crafted(edited, tuple(sorted(files)), frozenset({first}))


def _zeros_in_place_of_each_file(files: Mapping[str, bytes]) -> _Crafted:
    # Zeros pack a thousandfold, so a small bundle would unpack to far more than its files.
    zeros = {name: bytes(4 * 1024 * 1024) for name in files}
    return _Crafted(zeros, tuple(sorted(files)), frozenset(files))


def _plant(olga: Computer, store: ReadingStore, crafted: _Crafted) -> None:
    """Put the crafted bundle in the store and its Bundle record in Olga's outbox.

    The world counts every act, so Olga's record counts as a coordinator's would.
    """
    content = pack(crafted.files)
    if crafted.spoil is not None:
        content = crafted.spoil(content)
    path = bundle_path(SHARED.folder, FIRST_WEEK, olga.key)
    store.files[path] = content
    if crafted.elsewhere:
        path = f"elsewhere/{BUNDLES_FOLDER}/{FIRST_WEEK.monday.isoformat()}.zip"
        store.files[path] = content
    if crafted.gone:
        # The week still lists a bundle, so the receiving turn asks for the one that is gone.
        path = f"{SHARED.folder}/{BUNDLES_FOLDER}/{FIRST_WEEK.monday.isoformat()}-gone.zip"
    digests = FileDigests.of(content)
    body = BundleBody(
        week=FIRST_WEEK.monday,
        folder=SHARED.folder,
        path=path,
        hash=BundleHash.of(content).digest,
        quick_xor=digests.hex_of(HashKind.QUICK_XOR),
        sha1=digests.hex_of(HashKind.SHA1),
        md5=digests.hex_of(HashKind.MD5),
        size=len(content) + crafted.longer,
        files=tuple(
            BundledFile(path=name, fingerprint=hashlib.sha256(crafted.files[name]).hexdigest())
            for name in crafted.listed
        ),
    )
    olga.outbox.append(RecordMaker(olga.clock, olga.key).make(BUNDLE, body, author=PERSON))


@pytest.mark.parametrize(
    "craft",
    [
        pytest.param(_swap_two, id="two files swapped"),
        pytest.param(_list_all_but_the_last, id="a file the record does not list"),
        pytest.param(_list_a_name_that_the_bundle_lacks, id="a name the bundle lacks"),
        pytest.param(_name_a_copy_elsewhere, id="a bundle outside its folder"),
        pytest.param(_name_a_bundle_that_is_gone, id="a bundle gone from the store"),
        pytest.param(_hash_bytes_that_open_as_no_zip, id="bytes that open as no ZIP"),
        pytest.param(_ask_for_a_newer_zip_version, id="a ZIP of a version that zipfile refuses"),
        pytest.param(_add_an_entry_to_the_directory, id="a directory entry beyond the record"),
        pytest.param(_name_another_length, id="a bundle of another length than its record"),
        pytest.param(_zeros_in_place_of_each_file, id="zeros at another length in each file"),
    ],
)
def test_a_bundle_delivers_only_the_files_that_its_record_vouches_for(
    tmp_path: Path, craft: Callable[[Mapping[str, bytes]], _Crafted]
) -> None:
    with bundle_world(tmp_path) as (world, store):
        olga = world.computer("olga")
        week = send_days(world, olga, 7)
        crafted = craft(
            {path.removeprefix(f"{SHARED.folder}/"): store.files[path] for path in week}
        )
        _plant(olga, store, crafted)
        olga.synchronise(REQUEST)
        world.advance()
        olga.synchronise(REQUEST)
        sent = {arrival.record.identifier for arrival in olga.arrived()}
        store.reads.clear()
        iker = world.computer("iker", bundles=True)
        iker.synchronise(REQUEST)
        arrived = {arrival.record.identifier for arrival in iker.arrived()}
        # A file that a bundle put at another file's path would stay as a repeated copy.
        rejected = iker.store.files_in(FileState.REJECTED)
        repeated = iker.store.files_in(FileState.REPEATED)
        read = set(week) & set(store.reads)
    assert arrived == sent
    assert rejected == []
    assert repeated == []
    assert read == {f"{SHARED.folder}/{name}" for name in crafted.one_by_one}


def test_a_directory_beyond_the_record_sets_the_bundle_aside_before_zipfile_reads_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[bytes] = []
    real_open = bundles.open_bundle

    def spy(content: bytes) -> zipfile.ZipFile:
        opened.append(content)
        return real_open(content)

    with bundle_world(tmp_path) as (world, store):
        olga = world.computer("olga")
        week = send_days(world, olga, 7)
        crafted = _add_an_entry_to_the_directory(
            {path.removeprefix(f"{SHARED.folder}/"): store.files[path] for path in week}
        )
        _plant(olga, store, crafted)
        olga.synchronise(REQUEST)
        world.advance()
        olga.synchronise(REQUEST)
        # zipfile builds one object per entry as it opens a bundle, so the check must come first.
        monkeypatch.setattr(bundles, "open_bundle", spy)
        world.computer("iker", bundles=True).synchronise(REQUEST)
    assert not opened


@pytest.mark.parametrize(
    ("below", "opened"),
    [
        pytest.param(0, True, id="a bound equal to the bundle's length"),
        pytest.param(1, False, id="a bound one byte below the bundle's length"),
    ],
)
def test_a_bundle_opens_up_to_the_bound_and_is_set_aside_beyond_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, below: int, *, opened: bool
) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        week = send_days(world, greta, 7)
        _packed_and_sent(world, greta)
        (body,) = [
            body
            for body in first_bundle_records(greta.own, unjudged=False).values()
            if body.week == FIRST_WEEK.monday
        ]
        # A bundle longer than the bound is never downloaded, and its files come one by one.
        monkeypatch.setattr(bundles, "LARGEST_BUNDLE", body.size - below)
        store.reads.clear()
        iker = world.computer("iker", bundles=True)
        iker.synchronise(REQUEST)
        accepted = {file.path for file in iker.store.files_in(FileState.ACCEPTED)}
    assert (body.path in store.reads) is opened
    assert set(week) & set(store.reads) == (set() if opened else set(week))
    assert set(week) <= accepted


def _untouched(store: ReadingStore, week: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    del store, week, monkeypatch  # The store keeps every file as Olga sent it.


def _edit(store: ReadingStore, path: str) -> None:
    # One digit of a record's body changes, so the file keeps its length and fails its check.
    store.files[path] = store.files[path].replace(b'"n":0', b'"n":7', 1)


def _stop_once_at(store: ReadingStore, path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the store stop answering at the first read of one file, as a lost connection does.

    The exchange then stops halfway, and the next one goes on from there (D-590).
    """
    reading = store.read_file
    stopped: list[str] = []

    def once(asked: str) -> bytes:
        if asked == path and not stopped:
            stopped.append(asked)
            message = "the store stopped answering"
            raise CloudStoreUnreachableError(message)
        return reading(asked)

    monkeypatch.setattr(store, "read_file", once)


def _edit_the_store_copy(
    store: ReadingStore, week: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    del monkeypatch  # The copy changes in the store itself.
    _edit(store, week[0])


def _lose_the_store_copy(
    store: ReadingStore, week: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    reading = store.read_file

    def lost(asked: str) -> bytes:
        if asked == week[0]:
            store.reads.append(asked)
            message = f"the store holds no file at {asked}"
            raise StoredFileMissingError(message)
        return reading(asked)

    # The listing still names the file, so only the turn's read finds it gone.
    monkeypatch.setattr(store, "read_file", lost)


def _edit_the_store_copy_and_stop_the_first_turn(
    store: ReadingStore, week: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _edit(store, week[0])
    # The store stops at the first read of the week's last file, which the record does not list,
    # after the bundle delivered the other files.
    _stop_once_at(store, week[-1], monkeypatch)


def _edit_the_second_store_copy_and_stop_the_repair(
    store: ReadingStore, week: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _edit(store, week[1])
    # The bundle delivered the week's first six files, so the turn first reads them from the
    # store in the repair, after it judged the refused record. The store stops at the second
    # file, once the repair took the first, so the next turn must still take the second.
    _stop_once_at(store, week[1], monkeypatch)


@pytest.mark.parametrize(
    ("craft", "alter", "lost"),
    [
        pytest.param(_leave_out_the_last, _untouched, None, id="store untouched"),
        pytest.param(_leave_out_the_last, _edit_the_store_copy, 0, id="store copy edited"),
        pytest.param(
            _leave_out_the_last,
            _edit_the_store_copy_and_stop_the_first_turn,
            0,
            id="store copy edited, first turn stopped",
        ),
        pytest.param(
            _leave_out_the_last,
            _edit_the_second_store_copy_and_stop_the_repair,
            1,
            id="store copy edited, repair stopped",
        ),
        pytest.param(_leave_out_the_last, _lose_the_store_copy, 0, id="store copy gone"),
        pytest.param(_edit_a_file_inside, _untouched, None, id="a file edited in the bundle"),
        pytest.param(_zeros_in_place_of_each_file, _untouched, None, id="zeros in each file"),
    ],
)
def test_a_refused_bundle_record_leaves_each_file_as_the_store_holds_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    craft: Callable[[Mapping[str, bytes]], _Crafted],
    alter: Callable[[ReadingStore, list[str], pytest.MonkeyPatch], None],
    lost: int | None,
) -> None:
    with bundle_world(tmp_path) as (world, store):
        olga = world.computer("olga")
        week = send_days(world, olga, 7)
        _plant(
            olga, store, craft({path.removeprefix("shared/"): store.files[path] for path in week})
        )
        olga.synchronise(REQUEST)
        world.advance()
        olga.synchronise(REQUEST)
        # Olga is an annotator, so the arrival check refuses her Bundle record (D-190).
        world.acts = _BundlesRefused()
        alter(store, week, monkeypatch)
        store.reads.clear()
        iker = world.computer("iker", bundles=True)
        # The second exchange completes a first turn that the store stopped.
        for _ in range(2):
            iker.synchronise(REQUEST)
            world.advance()
        accepted = {file.path for file in iker.store.files_in(FileState.ACCEPTED)}
        unjudged = iker.own.connection.execute(
            "SELECT count(*) FROM record WHERE reason = ?", (UNJUDGED,)
        ).fetchone()
        reads = list(store.reads)
        store.reads.clear()
        iker.synchronise(REQUEST)
        read_later = set(week) & set(store.reads)
    # Each file of the week is read from the store, as on a computer without bundles, and a
    # file counts only where the store holds its bytes (D-370). The turn then judges the
    # records of the store's copies too, and a later exchange reads none of them again.
    assert set(week) <= set(reads)
    assert set(week) - accepted == (set() if lost is None else {week[lost]})
    assert unjudged == (0,)
    assert not read_later


def test_a_store_copy_of_a_newer_format_stays_unread_when_its_bundle_record_is_refused(
    tmp_path: Path,
) -> None:
    with bundle_world(tmp_path) as (world, store):
        olga = world.computer("olga")
        week = send_days(world, olga, 7)
        packed = {path.removeprefix("shared/"): store.files[path] for path in week}
        _plant(olga, store, _Crafted(packed, tuple(sorted(packed)), frozenset(packed)))
        olga.synchronise(REQUEST)
        world.advance()
        world.acts = _BundlesRefused()
        # The number keeps its length, so the bundle still delivers the copy that Olga packed.
        store.files[week[0]] = store.files[week[0]].replace(b'"format":1,', b'"format":2,', 1)
        iker = world.computer("iker", bundles=True)

        iker.synchronise(REQUEST)

        (left,) = iker.store.files_in(FileState.LEFT_UNREAD)
    # The refused record vouches for nothing, so the store's copy decides, and only a newer
    # version of PACHA reads that copy (UC-10 E6, D-370). The row keeps nothing of the copy that
    # the bundle delivered.
    assert (left.path, left.number, left.fingerprint) == (week[0], None, None)


def test_the_files_of_a_bundle_record_that_stops_counting_come_from_the_store(
    tmp_path: Path,
) -> None:
    with bundle_world(tmp_path) as (world, store):
        greta = coordinator(world, "greta")
        week = _packed_and_sent(world, greta)
        iker = world.computer("iker", bundles=True)
        iker.synchronise(REQUEST)
        arrivals = bundles.BundledArrivals(iker.own, store, world.clock)
        while_counting = arrivals.unvouched()
        # A later judgement leaves Greta's record not counted, as when an earlier act that
        # removes her role arrives late (D-694).
        with iker.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ?, reason = ? WHERE type = ?",
                (Verdict.NOT_COUNTED.value, "her role ended before the record", BUNDLE),
            )
        once_not_counted = arrivals.unvouched()
    # The bundle delivered the whole week, and each delivery stays noted while the record
    # counts, so the next turn takes the week from the store (D-370).
    assert while_counting == []
    assert once_not_counted == week


def test_a_bundle_record_that_names_no_week_s_bundle_opens_none(tmp_path: Path) -> None:
    with bundle_world(tmp_path) as (world, store):
        olga = world.computer("olga")
        week = send_days(world, olga, 7)
        store.files[bundle_path(SHARED.folder, FIRST_WEEK, olga.key)] = pack({"a": b"b"})
        olga.outbox.append(olga.record(BUNDLE, week=FIRST_WEEK.monday.isoformat()))
        olga.synchronise(REQUEST)
        world.advance()
        olga.synchronise(REQUEST)
        store.reads.clear()
        iker = world.computer("iker", bundles=True)
        iker.synchronise(REQUEST)
        refused = iker.own.connection.execute("SELECT reason FROM refused_act").fetchall()
    # The record lacks its folder, bundle and files, so the turn reads the week from the store.
    assert set(week) <= set(store.reads)
    assert refused == [(RefusedActReason.UNREADABLE.value,)]
