"""The steps of UC-10 that pack and receive the weekly bundles: flows V4 and E25 (D-596).

Nadia's and Petra's computers send the week's record files through the real sending half, one
file each eleven minutes, into the shared folder and the coordinators' folder. Greta's and
Ilse's computers read both folders and hold the coordinator role, so their exchanges pack. The
store is the fake cloud store, which reports SHA-256 as Google Drive does and notes every read.
Greta's computer tells her through the Desktop shell's notices, which the step that names a notice
reads through the shell's ``list_notices``. Every step's text is the feature file's, and the
people are invented.
"""

import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import pytest

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import NoticeKind, Role, SynchronisationTrigger
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.bundles import BUNDLES_FOLDER, first_bundle_records
from pacha.synchronisation.domain import BundleHash, Week
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.ports import HashKind
from pacha.synchronisation.records import BUNDLE, BundleBody, read_body
from tests.acceptance.steps.scenario import Step
from tests.support.bundles import ReadingStore, WriteOnly
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import PERSON, SHARED, Computer, World
from tests.support.media_upload import StoreHashes
from tests.support.misplaced_copy import COORDINATORS
from tests.support.store_room import grant_role

_BUNDLE_MARKS: Final = (
    "SELECT key, verdict, reason FROM record WHERE type = ? ORDER BY arrived_at, identifier"
)

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

BUNDLE_FLOWS: Final = frozenset({"V4", "E25"})
"""The flows of UC-10 whose steps this module performs."""

_REQUEST: Final = SynchronisationTrigger.REQUEST
_SPACING: Final = 11
"""The minutes between two sent files, so that 849 files fit in one week."""
# Thirteen answers a file give a bundle of about 1.2 MB for 812 files, as the scenario measures.
_RECORDS_PER_FILE: Final = 13
_LAST_WEEK: Final = dt.datetime(2030, 1, 7, 0, 10, tzinfo=dt.UTC)
_OCTOBER_WEEK: Final = dt.datetime(2031, 10, 6, 0, 10, tzinfo=dt.UTC)
_BOTH_FOLDERS: Final = FolderList((SHARED, COORDINATORS))

type Handler = Callable[["Uc10World", Step], bool]


@dataclass
class BundleEpisode:  # pylint: disable=too-many-instance-attributes  # One field per part the steps read.
    """The store, the coordinators' computers and what the steps saw of them.

    Attributes:
        world: The computers and the store.
        store: The store, which notes every read.
        shell: The Desktop shell of Greta's computer, whose file lists her notices.
        greta: Greta's computer.
        ilse: Ilse's computer, once a step adds it.
        sent: The record files sent, by folder.
        originals: The bytes of each record file before any packing.
        packed: The Bundle records of Greta's first packing.
        missed: The Bundle records of Greta's return after three Mondays.
        olga: Olga's new laptop, once a step adds it.
    """

    world: World
    store: ReadingStore
    shell: ShellSetup
    greta: Computer
    ilse: Computer | None = None
    sent: dict[str, list[str]] = field(default_factory=dict)
    originals: dict[str, bytes] = field(default_factory=dict)
    packed: list[BundleBody] = field(default_factory=list)
    missed: list[BundleBody] = field(default_factory=list)
    olga: Computer | None = None


def _open(world: "Uc10World", start: dt.datetime) -> BundleEpisode:
    world.open_episode(start)
    inner = world.world
    store = inner.store
    if not isinstance(store, ReadingStore):
        message = "the scenarios of bundles run over a store that notes its reads"
        raise TypeError(message)
    folder = inner.root / "shell-world"
    folder.mkdir(parents=True)
    shell = world.keep_open(shell_in(folder))
    shell.readings.allowed.add(PERSON)
    greta = _coordinator(inner, "greta", ShellStoreNotices(shell.own, shell.clock))
    world.bundles = BundleEpisode(world=inner, store=store, shell=shell, greta=greta)
    return world.bundles


def _coordinator(world: World, name: str, notices: ShellStoreNotices | None = None) -> Computer:
    computer = world.computer(
        name,
        plan=_BOTH_FOLDERS,
        bundles=True,
        hashes=StoreHashes(world.store),
        notices=notices,
    )
    grant_role(computer.own, PERSON, Role.COORDINATOR)
    return computer


def _episode(world: "Uc10World") -> BundleEpisode:
    assert world.bundles is not None  # nosec B101 # The scenario's first Given opens it.
    return world.bundles


def _send(episode: BundleEpisode, folder: SharedFolder, files: int, records: int = 1) -> None:
    """Send files into one folder from a computer of its own, one each eleven minutes."""
    world = episode.world
    sender = world.computer(f"sender-{len(world.computers)}", plan=WriteOnly(folder))
    before = set(world.store.files)
    for _ in range(files):
        sender.append(records)
        sender.synchronise(_REQUEST)
        world.advance(_SPACING)
    new = sorted(set(world.store.files) - before)
    episode.sent.setdefault(folder.folder, []).extend(new)
    episode.originals.update({path: world.store.files[path] for path in new})


def _to_monday(episode: BundleEpisode, hour: int, minute: int) -> None:
    world = episode.world
    now = world.clock.now()
    monday = Week.of(now.date()).monday + dt.timedelta(days=7)
    instant = dt.datetime.combine(monday, dt.time(hour, minute), tzinfo=dt.UTC)
    world.advance((instant - now).total_seconds() / 60)


def _outbox_bundles(computer: Computer) -> list[BundleBody]:
    return [
        read_body(BundleBody, record)
        for record in computer.outbox.records_for(SHARED)
        if record.type == BUNDLE
    ]


def _bundles_in_store(episode: BundleEpisode) -> list[str]:
    return sorted(path for path in episode.world.store.files if f"/{BUNDLES_FOLDER}/" in path)


# V4: each Monday a coordinator's computer packs the previous week ------------------------


def _last_week_holds_812_and_37_files(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world, _LAST_WEEK)
    _send(episode, SHARED, 812, _RECORDS_PER_FILE)
    _send(episode, COORDINATORS, 37, _RECORDS_PER_FILE)
    return True


def _greta_synchronises_first_on_monday(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    _to_monday(episode, 7, 50)
    episode.greta.synchronise(_REQUEST)
    episode.packed = _outbox_bundles(episode.greta)
    # The next record file carries the records: a minute later, as a request sends (D-583).
    episode.world.advance(1)
    episode.greta.synchronise(_REQUEST)
    return True


def _body_of(episode: BundleEpisode, folder: str) -> BundleBody | None:
    found = [body for body in episode.packed if body.folder == folder]
    return found[0] if len(found) == 1 else None


def _the_shared_files_form_one_bundle_of_about_1_2_mb(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    body = _body_of(episode, SHARED.folder)
    return (
        body is not None
        and [f"{SHARED.folder}/{file.path}" for file in body.files] == episode.sent["shared"]
        and 1_000_000 <= body.size <= 1_400_000
    )


def _the_coordinators_files_form_another_bundle(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    body = _body_of(episode, COORDINATORS.folder)
    shared = _body_of(episode, SHARED.folder)
    return (
        body is not None
        and shared is not None
        and body.path != shared.path
        and [f"{COORDINATORS.folder}/{f.path}" for f in body.files] == episode.sent["coordinators"]
    )


def _both_bundles_are_up_and_checked(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    hashes = StoreHashes(episode.world.store)
    return len(episode.packed) == 2 and all(
        hashes.hash_of(body.path, HashKind.SHA256) == body.hash for body in episode.packed
    )


def _the_next_file_lists_each_bundle(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    greta = episode.greta
    arrived = [
        arrival
        for arrival in greta.arrived()
        if arrival.record.type == BUNDLE and arrival.record.key == greta.key
    ]
    bodies = [read_body(BundleBody, arrival.record) for arrival in arrived]
    # Records of one file arrive in the order of their lines' fingerprints, so the order differs.
    by_folder = sorted(bodies, key=lambda body: body.folder)
    # Each listed fingerprint is the one that a computer keeps for the accepted file: the
    # fingerprint of its signed first line and list (D-953), never a hash of its bytes.
    kept = {file.path: file.fingerprint for file in greta.store.files_in(FileState.ACCEPTED)}
    listed = {
        f"{body.folder}/{file.path}": file.fingerprint for body in bodies for file in body.files
    }
    return (
        by_folder == sorted(episode.packed, key=lambda body: body.folder)
        and bool(listed)
        and all(kept.get(path) == fingerprint for path, fingerprint in listed.items())
        and not _outbox_bundles(greta)
    )


def _the_originals_stay(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    files = episode.world.store.files
    return all(files.get(path) == content for path, content in episode.originals.items())


def _ilse_synchronises_at_7_52(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    episode.ilse = _coordinator(episode.world, "ilse")
    episode.world.advance(1)
    episode.ilse.synchronise(_REQUEST)
    return True


def _ilse_packs_nothing(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    assert episode.ilse is not None  # nosec B101 # The When step adds it.
    found = first_bundle_records(episode.ilse.own, unjudged=False)
    return (
        sorted(found.values(), key=lambda body: body.folder)
        == sorted(episode.packed, key=lambda body: body.folder)
        and _outbox_bundles(episode.ilse) == []
    )


def _greta_returns_after_three_mondays(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world, _LAST_WEEK)
    for _ in range(3):
        _send(episode, SHARED, 3)
        _to_monday(episode, 0, 10)
    _to_monday(episode, 7, 50)
    episode.greta.synchronise(_REQUEST)
    episode.missed = _outbox_bundles(episode.greta)
    return True


def _greta_packs_each_missed_week(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    weeks = [body.week.isoformat() for body in episode.missed]
    listed = [f"{SHARED.folder}/{file.path}" for body in episode.missed for file in body.files]
    return weeks == ["2030-01-07", "2030-01-14", "2030-01-21"] and listed == episode.sent["shared"]


def _greta_and_ilse_pack_within_one_minute(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world, _LAST_WEEK)
    episode.ilse = _coordinator(episode.world, "ilse")
    _send(episode, SHARED, 3)
    _to_monday(episode, 7, 50)
    # Both computers pack before either record reaches the store, then each sends its record.
    episode.greta.synchronise(_REQUEST)
    episode.ilse.synchronise(_REQUEST)
    for computer in (episode.greta, episode.ilse, episode.greta, episode.ilse):
        episode.world.advance(0.25)
        computer.synchronise(_REQUEST)
    return True


def _the_earliest_bundle_counts(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    assert episode.ilse is not None  # nosec B101 # The When step adds it.
    greta_bundle = [path for path in _bundles_in_store(episode) if episode.greta.key[:16] in path]
    counted = {
        name: [body.path for body in first_bundle_records(computer.own, unjudged=False).values()]
        for name, computer in (("greta", episode.greta), ("ilse", episode.ilse))
    }
    return counted == {"greta": greta_bundle, "ilse": greta_bundle}


def _the_other_bundle_is_kept_repeated(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    assert episode.ilse is not None  # nosec B101 # The When step adds it.
    ilse = episode.ilse
    marks = {
        name: computer.own.connection.execute(_BUNDLE_MARKS, (BUNDLE,)).fetchall()
        for name, computer in (("greta", episode.greta), ("ilse", ilse))
    }
    (_, first_verdict, _), (later_key, later_verdict, reason) = marks["ilse"]
    later = [body for body in _bodies_of(ilse) if body.path in episode.world.store.files]
    # Both computers mark Ilse's later record repeated, naming Greta's record, and her bundle
    # stays in the store (D-601).
    return (
        marks["greta"] == marks["ilse"]
        and str(later_key) == str(ilse.key)
        and (first_verdict, later_verdict) == (Verdict.COUNTS.value, Verdict.NOT_COUNTED.value)
        and "repeated" in str(reason)
        and len(later) == 1
    )


def _bodies_of(computer: Computer) -> list[BundleBody]:
    return [
        read_body(BundleBody, arrival.record)
        for arrival in computer.arrived()
        if arrival.record.type == BUNDLE and arrival.record.key == computer.key
    ]


# E25: a weekly bundle no longer matches its signed record ---------------------------------


def _greta_signed_the_october_record(world: "Uc10World", _step: Step) -> bool:
    _open(world, _OCTOBER_WEEK)
    return True


def _that_week_holds_812_files(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    _send(episode, SHARED, 812)
    _to_monday(episode, 7, 50)
    episode.greta.synchronise(_REQUEST)
    episode.packed = _outbox_bundles(episode.greta)
    episode.world.advance(1)
    episode.greta.synchronise(_REQUEST)
    return [body.week.isoformat() for body in episode.packed] == ["2031-10-06"]


def _someone_replaces_the_bundle(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    (body,) = episode.packed
    files = episode.world.store.files
    files[body.path] = files[body.path][: len(files[body.path]) // 2]
    return True


def _olgas_new_laptop_synchronises(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    episode.world.advance(5)
    episode.store.reads.clear()
    episode.olga = episode.world.computer("olga", bundles=True)
    episode.olga.synchronise(_REQUEST)
    # Greta's computer exchanges at its next five-minute tick, and its watch of the bundles
    # finds the replaced one (UC-10 V1, E25.1).
    episode.world.advance(5)
    episode.greta.synchronise(SynchronisationTrigger.CLOCK)
    return True


def _the_laptop_finds_the_bundle_no_longer_matches(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    assert episode.olga is not None  # nosec B101 # The When step adds it.
    (body,) = episode.packed
    held = first_bundle_records(episode.olga.own, unjudged=False)[(SHARED.folder, Week(body.week))]
    stored = episode.world.store.files[body.path]
    # The laptop compares the store's length with the record's first, and reads the bundle to
    # compare its SHA-256 only when the lengths agree, so a replaced bundle may go unread.
    found = len(stored) != held.size or body.path in episode.store.reads
    return held == body and BundleHash.of(stored).digest != held.hash and found


def _the_laptop_receives_the_files_one_by_one(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    assert episode.olga is not None  # nosec B101 # The When step adds it.
    week = episode.sent["shared"]
    accepted = {file.path for file in episode.olga.store.files_in(FileState.ACCEPTED)}
    sent = {arrival.record.identifier for arrival in episode.greta.arrived()}
    arrived = {arrival.record.identifier for arrival in episode.olga.arrived()}
    return (
        len(week) == 812
        and set(week) <= set(episode.store.reads)
        and set(week) <= accepted
        and arrived == sent
    )


def _greta_is_told(world: "Uc10World", step: Step) -> bool:
    # The flows of tampering tell Greta with the same words, and uc_10 hands them to their own
    # binding.
    if step.flow != "E25":
        pytest.fail(f"the step «{step.text}» of UC-10 {step.flow} needs a handler of its own")
    episode = _episode(world)
    (body,) = episode.packed
    notices = episode.shell.service.list_notices(PERSON, None)
    kinds = [notice.kind for notice in notices]
    return kinds == [NoticeKind.BUNDLE_SET_ASIDE] and body.path in (notices[0].text or "")


GIVEN: Final[Mapping[str, Handler]] = {
    "the shared folder received 812 record files last week and the coordinators' folder 37": (
        _last_week_holds_812_and_37_files
    ),
    "Greta's computer signed the bundle record of the week of 6 October in the shared folder": (
        _greta_signed_the_october_record
    ),
    "that week holds 812 record files": _that_week_holds_812_files,
}
WHEN: Final[Mapping[str, Handler]] = {
    "on Monday at 7:50 Greta's computer is the first coordinator's computer to synchronise": (
        _greta_synchronises_first_on_monday
    ),
    "at 7:52 the computer of Ilse, a second coordinator, synchronises": _ilse_synchronises_at_7_52,
    "Greta's computer, away for three Mondays, is the first coordinator's computer to "
    "synchronise on the fourth": _greta_returns_after_three_mondays,
    "the computers of Greta and Ilse both pack the same week within the same minute": (
        _greta_and_ilse_pack_within_one_minute
    ),
    "someone replaces the bundle of that week": _someone_replaces_the_bundle,
    "Olga's new laptop synchronises for the first time": _olgas_new_laptop_synchronises,
}
THEN: Final[Mapping[str, Handler]] = {
    "Greta's computer packs the 812 files of the shared folder into one bundle of about 1.2 MB": (
        _the_shared_files_form_one_bundle_of_about_1_2_mb
    ),
    "Greta's computer packs the 37 files of the coordinators' folder into another bundle": (
        _the_coordinators_files_form_another_bundle
    ),
    "Greta's computer uploads both bundles and checks them against Drive's fingerprints": (
        _both_bundles_are_up_and_checked
    ),
    "Greta's next record file lists each bundle's fingerprint and its files": (
        _the_next_file_lists_each_bundle
    ),
    "the original files stay where they were": _the_originals_stay,
    "Ilse's computer finds Greta's bundle record for that week and packs nothing": (
        _ilse_packs_nothing
    ),
    "Greta's computer packs each of the three missed weeks in the same way": (
        _greta_packs_each_missed_week
    ),
    "the bundle with the earliest stamp counts": _the_earliest_bundle_counts,
    "the other bundle is kept, marked repeated": _the_other_bundle_is_kept_repeated,
    "the laptop finds that the bundle no longer matches the fingerprint in Greta's signed record": (
        _the_laptop_finds_the_bundle_no_longer_matches
    ),
    "the laptop sets the bundle aside and receives the week's 812 files one by one, each "
    "checked": _the_laptop_receives_the_files_one_by_one,
    "PACHA tells Greta": _greta_is_told,
}
