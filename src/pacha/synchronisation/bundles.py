"""Weekly bundles of record files: packing, the check of a bundle on arrival, and its watch (D-596).

A new computer downloads one file per request, so a season of 16,000 record files would keep it
waiting near an hour before its person could work (D-596). Each Monday the first coordinator's
computer to synchronise therefore packs the previous week's record files of each folder,
unchanged, into one ZIP beside them, together with every earlier week not yet bundled (UC-10
V4). It uploads the bundle, checks it against the hash that the storage reports, and writes a
Bundle record with the bundle's hashes and the fingerprint of every file inside. The next record
file carries that record, and the original files stay where they are.

A computer that receives files of a bundled week takes them from the bundle instead of one by
one, once the bundle's length and SHA-256 equal those of its record. It takes one file at a time,
and only at the length that the store lists for the original. Every file taken from a bundle still
passes the whole arrival check of ``incoming``, and it counts by the bundle only once the Bundle
record counts (D-370). The module's file keeps which record delivered each file, so a later turn
still takes from the store each file whose record does not count. The record of the earliest
arrival counts for a week, and every later one is marked repeated (D-601).

A bundle that fails its check is set aside, and its files arrive one by one (UC-10 V2.3, E25). A
coordinator's computer holds the files already, so it never opens a bundle; it compares each
bundle in the store with its record and tells its person of one that no longer matches.
"""

import datetime as dt
import hashlib
import io
import json
import logging
import uuid
import zipfile
import zlib
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import NoticeKind, RefusedActReason, Role
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation.act_check import ActCheck, ActRefusal, ArrivedAct, Judgement
from pacha.synchronisation.domain import Bundle, BundleHash, Week
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import (
    UNJUDGED,
    ExchangeOutcome,
    ExchangeStore,
    FileState,
)
from pacha.synchronisation.failed_uploads import FailedUploads
from pacha.synchronisation.file_parts import (
    RECORDS_FOLDER,
    first_line_of,
    folder_of_path,
    store_name_matches,
)
from pacha.synchronisation.media_upload import (
    FileDigests,
    matches_reported_hash,
    strongest_hash,
)
from pacha.synchronisation.ports import (
    CloudStore,
    HashKind,
    ProviderHashes,
    StoredFileMissingError,
)
from pacha.synchronisation.records import BUNDLE, BundleBody, BundledFile, RecordMaker, read_body
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.store import MembershipRows

BUNDLES_FOLDER: Final = "bundles"
"""The folder beside «records» in each shared folder that holds the weekly bundles (D-596)."""

LARGEST_BUNDLE: Final = 512 * 1024 * 1024
"""The longest bundle, in bytes, that a receiving turn opens.

A turn holds a bundle whole while it takes the files out one at a time. Three bounds therefore
decide how much memory a bundle takes: this length, a central directory (the ZIP's list of
entries) no longer than ``pack`` writes for the record's files, and the length that the store
lists for each file. ``directory_fits`` checks the second bound. The reference laptop has 8 GB
(TC-4). A longer bundle is set aside, and its files arrive one by one, so a large week arrives
slower and loses nothing.
"""

# These places tell zipfile how long a ZIP's central directory is, each counted back from the
# ZIP's last byte (APPNOTE.TXT, sections 4.3.14 to 4.3.16). The end record fills the last 22 bytes
# and ends with the comment's length. In the ZIP64 form, a locator starts 42 bytes before the end
# and names where the ZIP64 end record starts, which ``pack`` puts 98 bytes before the end. Each
# entry of the directory takes 46 bytes before its name (section 4.3.12).
_END_RECORD: Final = 22
_END_SIGNATURE: Final = b"PK\x05\x06"
_END_DIRECTORY_LENGTH: Final = 10
_NO_COMMENT: Final = b"\x00\x00"
_ZIP64_LOCATOR: Final = 42
_ZIP64_LOCATOR_SIGNATURE: Final = b"PK\x06\x07"
_ZIP64_LOCATOR_RECORD: Final = 34
_ZIP64_END_RECORD: Final = 98
_ZIP64_DIRECTORY_LENGTH: Final = 58
_ENTRY: Final = 46
# zipfile writes the plain end record up to 65,535 files and the ZIP64 form beyond them.
_MOST_PLAIN_FILES: Final = 0xFFFF

_KEY_PREFIX: Final = 16
# zipfile raises errors of several kinds on a damaged or crafted ZIP, and this list names each.
# zipfile raises BadZipFile for a header that it refuses or a wrong checksum, zlib.error for
# bytes that are no deflate stream, and EOFError for a member whose bytes run past the bundle's
# end. ValueError covers an offset before the bundle's start and a name that is no UTF-8
# (UnicodeDecodeError). OverflowError covers a ZIP64 offset beyond what memory can address.
# RuntimeError covers the flag of an encrypted file and, through NotImplementedError, a version or
# flag that zipfile does not read. Each error sets the bundle or the file aside, and the files then
# come from the store one by one (UC-10 E25).
_DAMAGED_ZIP: Final = (
    zipfile.BadZipFile,
    zlib.error,
    EOFError,
    ValueError,
    OverflowError,
    RuntimeError,
)
# Every member gets this date, so packing the same files twice gives the same bytes and the same
# hash. A ZIP cannot hold a date before 1980.
_MEMBER_DATE: Final = (1980, 1, 1, 0, 0, 0)
_UNREADABLE_BUNDLE: Final = "the body names no folder, Monday, bundle and files of a week"
_LOG: Final = logging.getLogger(__name__)

type FolderWeek = tuple[str, Week]
"""A folder, by its name inside «PACHA · name», and one week of its uploads."""

_BUNDLE_RECORDS: Final = (
    "SELECT record.identifier, record.body, record.superseded_record FROM record"
    " JOIN received_file"
    " ON received_file.fingerprint = record.file AND received_file.state = ? WHERE record.type = ?"
    " AND (record.verdict = ? OR (record.verdict = ? AND record.reason = ?))"
    " ORDER BY record.arrived_at, record.identifier"
)
_EVERY_BUNDLE: Final = "SELECT body FROM record WHERE type = ?"
_NOTE_DELIVERY: Final = "INSERT OR REPLACE INTO bundled_file (path, record) VALUES (?, ?)"
_FORGET_DELIVERY: Final = "DELETE FROM bundled_file WHERE path = ?"
# The few records that delivered files are looked up by their key, so the query never reads the
# whole table of records at each turn.
_UNVOUCHED_FILES: Final = (
    "SELECT path FROM bundled_file WHERE record IN (SELECT delivered.record FROM"
    " (SELECT DISTINCT record FROM bundled_file) AS delivered WHERE NOT EXISTS (SELECT 1 FROM"
    " record JOIN received_file ON received_file.fingerprint = record.file"
    " AND received_file.state = ? WHERE record.id = delivered.record AND record.type = ?"
    " AND record.verdict = ?)) ORDER BY path"
)


def week_of_path(path: str) -> FolderWeek | None:
    """Give the folder and the week of a record file from its path in the cloud store.

    The path names the folder and the upload day (D-582). For example,
    ``shared/records/2030-01-08/name.jsonl`` gives the folder ``shared`` and the week that starts
    on Monday 7 January 2030.

    Args:
        path: The file's path.

    Returns:
        The folder and the week, or None for a path outside a folder of records or whose day
        does not read as a date.
    """
    parts = path.split("/")
    if len(parts) < 4 or parts[-3] != RECORDS_FOLDER:  # noqa: PLR2004  # A folder, «records», a day and a name.
        return None
    try:
        day = dt.date.fromisoformat(parts[-2])
    except ValueError:
        return None
    return "/".join(parts[:-3]), Week.of(day)


def bundle_path(folder: str, week: Week, key: ComputerKeyId, blanked: int = 0) -> str:
    """Name the place of a bundle in the cloud store.

    The name carries the packing key's prefix, as a record file's name does (D-582). Two
    coordinators' computers that pack one week at once therefore leave two bundles, and the
    record with the earliest stamp decides which one counts (D-601).

    Args:
        folder: The folder whose files the bundle packs.
        week: The week whose files the bundle packs.
        key: The key of the computer that packs it.
        blanked: The number of blanked records in the bundle. A week packed again after a
            blanking takes another name, so the earlier bundle stays until its successor counts.

    Returns:
        A path such as ``shared/bundles/2030-01-07-3f2a9c1d0b7e4c55.zip``.
    """
    again = f"-{blanked}" if blanked else ""
    return f"{folder}/{BUNDLES_FOLDER}/{week.monday.isoformat()}-{key[:_KEY_PREFIX]}{again}.zip"


def pack(files: Mapping[str, bytes]) -> bytes:
    """Pack files unchanged into one ZIP, ordered by name, with the same bytes at every packing.

    Args:
        files: Each file's bytes, by its name inside the ZIP.

    Returns:
        The ZIP's bytes.
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for name in sorted(files):
            member = zipfile.ZipInfo(name, date_time=_MEMBER_DATE)
            member.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(member, files[name])
    return buffer.getvalue()


def open_bundle(content: bytes) -> zipfile.ZipFile:
    """Open a bundle's bytes as a ZIP, to take its files out one at a time with ``take``.

    Args:
        content: The bundle's bytes.

    Returns:
        The open ZIP, which the caller closes, for instance in a ``with`` block.

    Raises:
        ValueError: When the bytes are no ZIP, or a ZIP that zipfile cannot read, such as one
            that asks for a newer version of the format.
    """
    try:
        return zipfile.ZipFile(io.BytesIO(content))
    except _DAMAGED_ZIP as error:
        raise ValueError(str(error)) from error


def directory_fits(content: bytes, names: Collection[str]) -> bool:
    """Tell whether a bundle's central directory is no longer than ``pack`` writes for the names.

    The central directory is a ZIP's list of entries. Python's ZIP reader, zipfile, builds one
    object per entry before any file leaves the bundle, so a crafted bundle of empty entries would
    make a computer hold about ten times its length (TC-4). For each file, ``pack`` writes an entry
    of 46 bytes plus the name's UTF-8 bytes. ``pack`` adds no archive comment and writes the ZIP64
    end record only from 65,536 files. A longer directory lists files that the record does not, and
    the computer then sets the bundle aside before zipfile reads it (UC-10 V2.3, E25).

    Args:
        content: The bundle's bytes.
        names: The name inside the bundle of each file that its record lists.

    Returns:
        True when the directory that zipfile will read is no longer than ``pack`` writes for the
        names. False for bytes whose last 22 bytes hold no end record with an empty comment, and
        for a ZIP64 end that ``pack`` would not write for that many names.
    """
    allowed = sum(_ENTRY + len(name.encode()) for name in names)
    # zipfile reads the last 22 bytes as the end record whenever they hold one with no comment.
    if _from_end(content, _END_RECORD, 4) != _END_SIGNATURE or not content.endswith(_NO_COMMENT):
        return False
    # zipfile then reads the ZIP64 form only when its locator comes right before the end record.
    if _from_end(content, _ZIP64_LOCATOR, 4) != _ZIP64_LOCATOR_SIGNATURE:
        return _number_from_end(content, _END_DIRECTORY_LENGTH, 4) <= allowed
    # ``pack`` writes the ZIP64 form only from 65,536 files, with its end record right before the
    # locator. zipfile reads that record where the locator points, so a locator that points
    # elsewhere could name a directory that no check read.
    return (
        len(names) > _MOST_PLAIN_FILES
        and _number_from_end(content, _ZIP64_LOCATOR_RECORD, 8) == len(content) - _ZIP64_END_RECORD
        and _number_from_end(content, _ZIP64_DIRECTORY_LENGTH, 8) <= allowed
    )


def _from_end(content: bytes, back: int, width: int) -> bytes:
    """Give ``width`` bytes that start ``back`` bytes before the end of ``content``.

    A slice stops at the first byte, so bytes shorter than ``back`` give fewer bytes, never bytes
    from their other end.
    """
    return content[-back : width - back]


def _number_from_end(content: bytes, back: int, width: int) -> int:
    """Read an unsigned number of ``width`` bytes, least significant first, as a ZIP stores it."""
    return int.from_bytes(_from_end(content, back, width), "little")


def take(bundle: zipfile.ZipFile, name: str, length: int) -> bytes | None:
    """Take one file out of a bundle, only when it has the length of its original in the store.

    A ZIP's header may claim any length, a compressed stream may run on past the file that its
    header describes, and zeros pack a thousandfold. The file is therefore taken only when its
    header gives the length of its original, and the read stops at that length. The computer thus
    holds no more than the download of the original brings.

    Args:
        bundle: The open bundle.
        name: The file's name inside the bundle.
        length: The length, in bytes, that the store lists for the original.

    Returns:
        The file's bytes, or None when the bundle lacks the file, holds it at another length, holds
        it in another form than ``pack`` writes or holds it damaged.
    """
    try:
        member = bundle.getinfo(name)
        # ``pack`` deflates every file. Another method, such as bzip2, raises errors of its own on
        # damaged bytes, so a file in any other form comes from the store.
        if member.file_size != length or member.compress_type != zipfile.ZIP_DEFLATED:
            return None
        with bundle.open(member) as opened:
            content = opened.read(length)
    # The read checks the file's CRC-32 once it reaches the length. A file that the bundle lacks
    # raises KeyError, and a damaged one raises one of the errors of ``_DAMAGED_ZIP``.
    except (KeyError, *_DAMAGED_ZIP):
        return None
    # A stream cut short ends the read early, and its checksum may still match what it holds.
    return content if len(content) == length else None


def first_bundle_records(own: OwnFile, *, unjudged: bool) -> dict[FolderWeek, BundleBody]:
    """Give the Bundle record that counts for each folder and week, from the module's file.

    Of two records for one week, the one with the earliest stamp counts, and the arrival check
    marks the other repeated (D-601, ``RepeatedBundleCheck``). A record from a file that this
    computer rejected never counts, and neither does a body that names no week's bundle.

    Args:
        own: The module's own file.
        unjudged: Whether a record that waits for the arrival check of acts counts too. A turn
            that is still receiving judges no act until it has kept every file, so the turn
            reads the records of files that it accepted moments before (D-370).

    Returns:
        The body of the first record of each folder and week.
    """
    return {week: body for week, (_, body) in _first_records(own, unjudged=unjudged).items()}


def _first_records(own: OwnFile, *, unjudged: bool) -> dict[FolderWeek, tuple[str, BundleBody]]:
    """Give the identifier and body of the Bundle record that counts for each folder and week."""
    unjudged_verdict = Verdict.NOT_COUNTED.value if unjudged else Verdict.COUNTS.value
    rows = own.connection.execute(
        _BUNDLE_RECORDS,
        (
            to_column(FileState.ACCEPTED),
            BUNDLE,
            Verdict.COUNTS.value,
            unjudged_verdict,
            UNJUDGED,
        ),
    ).fetchall()
    first: dict[FolderWeek, tuple[str, BundleBody]] = {}
    for identifier, text, superseded in rows:
        read = _bundle_of(str(text))
        if read is None:
            continue
        taken = first.get(read[0])
        if taken is None or taken[0] == str(superseded):
            first[read[0]] = (str(identifier), read[1])
    return first


def _bundle_of(text: str) -> tuple[FolderWeek, BundleBody] | None:
    """Read a Bundle record's body with its folder and week; None for a body that names none."""
    try:
        body = BundleBody.model_validate_json(text)
        return _week_of(body), body
    except ValueError:  # Pydantic's ValidationError is a ValueError, as is a week of no Monday.
        return None


def _lost_bodies_since(body: BundleBody, counts: Mapping[str, int]) -> bool:
    """Tell whether a file of a bundle lost a record's body since the bundle was packed."""
    return any(counts.get(file.fingerprint, 0) > file.blanked for file in body.files)


def _holds_more_text(body: BundleBody, counting: BundleBody) -> bool:
    """Tell whether a bundle holds a text that the counting bundle of its week lost."""
    return _lost_bodies_since(body, {file.fingerprint: file.blanked for file in counting.files})


class RepeatedBundleCheck(ActCheck):
    """The arrival check of acts, which also marks every later Bundle record of a week repeated.

    Two coordinators' computers may pack one week at once. The record of the earliest arrival
    counts, and each later record of the same folder and week stays, not counted, with a reason
    that names the earlier record (D-601). Every computer judges in arrival order, so every
    computer marks the same record (D-694). A Bundle record that the wrapped check refuses, such
    as one whose author is no coordinator (D-190), takes no week. ``incoming.ActJudgement`` wraps
    the check that it receives, and every exchange and PACHA's start judge through it, so no
    composition can omit this rule.
    """

    def __init__(self, acts: ActCheck) -> None:
        """Wrap the arrival check that judges each act's author and key.

        Args:
            acts: The wrapped check.
        """
        self._acts = acts

    @property
    def types(self) -> frozenset[str]:
        """The types that the wrapped check folds, and the Bundle records, whose order decides."""
        return self._acts.types | {BUNDLE}

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, Judgement]]:
        """Judge each act by the wrapped check, then each counted Bundle record by its week.

        Args:
            earlier: The records of ``types`` that arrived before, as ``ActCheck.judge`` says.
            arriving: The acts to judge, in arrival order.
            holders: The holder of each key that the chain of trust names (D-954).

        Yields:
            Each act once with its judgement.
        """
        before = list(earlier)
        first: dict[FolderWeek, str] = {}
        for act in before:
            if act.arrival.record.type == BUNDLE:
                _repeat_of(act.arrival.record, first)
        folded = [act for act in before if act.arrival.record.type in self._acts.types]
        for act, refusal in self._acts.judge(folded, arriving, holders):
            record = act.arrival.record
            if refusal is None and record.type == BUNDLE:
                yield act, _repeat_of(record, first)
            else:
                yield act, refusal


def _repeat_of(record: Record, first: dict[FolderWeek, str]) -> ActRefusal | None:
    """Note a counted Bundle record's week; give why it is repeated when an earlier one took it."""
    try:
        where = _week_of(read_body(BundleBody, record))
    except ValueError:  # Pydantic's ValidationError is a ValueError, as is a week of no Monday.
        return ActRefusal(RefusedActReason.UNREADABLE, _UNREADABLE_BUNDLE)
    identifier = str(record.identifier)
    taken = first.setdefault(where, identifier)
    # A week packed again after a blanking supersedes the record that counted, so the later record
    # takes the week. Of two that supersede one record, the earlier takes it (D-601, D-987).
    if str(record.superseded_record) == taken:
        first[where] = identifier
        return None
    if taken == identifier:
        return None
    words = f"repeated: the Bundle record {taken} of the same folder and week arrived first"
    return ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, words)


@dataclass(frozen=True, slots=True)
class BundleServices:  # pylint: disable=too-many-instance-attributes  # One field per service the packing uses.
    """The services that pack, upload and record the bundles of a coordinator's computer.

    Attributes:
        own: The module's own file, which holds the received files and their records.
        cloud: The cloud store's files.
        hashes: The hashes that the storage computes (D-584); None reads each bundle back.
        folders: The folders that this computer may read, whose files it packs.
        outbox: The records that wait to be sent.
        bus: The event bus, which learns of the record once the outbox holds it.
        maker: Makes the Bundle record with this computer's key.
        clock: The trusted clock, which tells which weeks have passed (D-371).
        failures: Counts each bundle's failed checks and stops it at the third (UC-10 E29).
        notices: Where a coordinator hears of a bundle that no longer matches; None tells no
            one.
    """

    own: OwnFile
    cloud: CloudStore
    hashes: ProviderHashes | None
    folders: FolderPlan
    outbox: RecordOutbox
    bus: RecordBus
    maker: RecordMaker
    clock: TrustedClock
    failures: FailedUploads
    notices: StoreNotices | None = None


class Bundling:
    """Packs each past week not yet bundled, and watches the bundles in the store (UC-10 V4)."""

    def __init__(self, services: BundleServices) -> None:
        """Set the packing over its services.

        Args:
            services: The services.
        """
        self._services = services

    def is_coordinator(self, member: PersonId) -> bool:
        """Tell whether this computer's person holds the coordinator role now.

        Only a coordinator's Bundle record counts (D-190), so only a coordinator's computer
        packs, and only it hears of a bundle that no longer matches.

        Args:
            member: The person of this computer.

        Returns:
            True for a coordinator in force.
        """
        services = self._services
        rows = MembershipRows(services.own.connection)
        return Role.COORDINATOR in rows.roles_in_force(member, services.clock.now())

    def packs_now(self, member: PersonId) -> bool:
        """Tell whether this computer packs the past weeks after the exchange that just ran.

        Each Monday the first coordinator's computer to synchronise packs (UC-10 V4.1). Every
        exchange asks here, so the rule exists once. An exchange that the store stopped, or that
        found it full, leaves the packing for the next one (D-891).

        Args:
            member: The person of this computer.

        Returns:
            True when this computer's last exchange completed and its person is a coordinator
            in force.
        """
        services = self._services
        last = ExchangeStore(services.own).last_outcome(services.maker.key)
        return last is ExchangeOutcome.COMPLETED and self.is_coordinator(member)

    def pack(self, coordinator: PersonId) -> int:
        """Pack each folder's files of every past week not yet bundled, one bundle per week.

        Args:
            coordinator: The coordinator in whose name the Bundle records go.

        Returns:
            The number of bundles packed. A bundle that fails its check three times gets no
            record and goes up no more from this computer, which keeps the week's files. Every
            coordinator hears of it, and another coordinator's computer may pack the week
            (UC-10 E29, D-971).

        Raises:
            CloudStoreError: When the cloud store did not answer or refused a write.
        """
        services = self._services
        packed = 0
        self._remove_outdated()
        earlier = _first_records(services.own, unjudged=True)
        for (folder, week), files in self._unbundled_weeks().items():
            body = self._store_bundle(coordinator, folder, week, files)
            if body is None:
                continue
            replaced = earlier.get((folder.folder, week))
            record = services.maker.make(
                BUNDLE,
                body,
                author=coordinator,
                superseded_record=None if replaced is None else RecordId(uuid.UUID(replaced[0])),
            )
            services.outbox.append(record)
            # The record reaches the bus only once the outbox holds it, as every act's does
            # (D-577).
            services.bus.hand_on_waiting([record])
            packed += 1
        return packed

    def _store_bundle(
        self,
        coordinator: PersonId,
        folder: SharedFolder,
        week: Week,
        files: Mapping[str, tuple[str, bytes]],
    ) -> BundleBody | None:
        """Pack one week's files, upload the bundle and give its record's body.

        Args:
            coordinator: The person of this computer, who reports a bundle that fails.
            folder: The folder whose files the bundle packs.
            week: The week whose files the bundle packs.
            files: Each file's fingerprint and bytes, by its path inside the folder.

        Returns:
            The body, or None when the bundle failed its check three times, now or before.
        """
        counts = ExchangeStore(self._services.own).blanked_counts()
        blanked = sum(counts.get(fingerprint, 0) for fingerprint, _ in files.values())
        path = bundle_path(folder.folder, week, self._services.maker.key, blanked)
        if not self._services.failures.tries_left(path):
            return None
        content = pack({name: data for name, (_, data) in files.items()})
        bundle = Bundle.create(week, folder, BundleHash.of(content))
        if not self._upload(coordinator, path, content):
            return None
        digests = FileDigests.of(content)
        return BundleBody(
            week=week.monday,
            folder=folder.folder,
            path=path,
            hash=bundle.hash.digest,
            quick_xor=digests.hex_of(HashKind.QUICK_XOR),
            sha1=digests.hex_of(HashKind.SHA1),
            md5=digests.hex_of(HashKind.MD5),
            size=len(content),
            files=tuple(
                BundledFile(path=name, fingerprint=fingerprint, blanked=counts.get(fingerprint, 0))
                for name, (fingerprint, _) in sorted(files.items())
            ),
        )

    def watch(self, member: PersonId) -> list[str]:
        """Tell a coordinator of each bundle in the store that no longer matches its record.

        A new computer sets such a bundle aside and receives its files one by one, and only a
        coordinator's computer can tell the coordinators, since it alone keeps every folder's
        files (UC-10 E25.1). A bundle missing, of another length or of another hash no longer
        matches. The hash is the strongest that the storage reports (D-584); on a storage that
        reports none, such as a network drive, the bundle is read back.

        Args:
            member: The person of this computer.

        Returns:
            The paths of the bundles that no longer match, ordered by path; none on a computer
            whose person is no coordinator.

        Raises:
            CloudStoreError: When the cloud store did not answer.
        """
        services = self._services
        if not self.is_coordinator(member):
            return []
        counts = ExchangeStore(services.own).blanked_counts()
        # A week that waits to be packed again keeps its old bundle only until the new one counts,
        # so a bundle that left is no alarm there (D-987).
        records = {
            week: body
            for week, body in first_bundle_records(services.own, unjudged=False).items()
            if not _lost_bodies_since(body, counts)
        }
        altered: list[str] = []
        for folder in services.folders.readable():
            mine = [body for (name, _), body in records.items() if name == folder.folder]
            if not mine:
                continue
            place = f"{folder.folder}/{BUNDLES_FOLDER}"
            lengths = {stored.path: stored.size for stored in services.cloud.list_files(place)}
            reported = self._reported(folder.folder, place)
            for body in mine:
                if not self._matches(body, lengths, reported):
                    altered.append(body.path)
                    self._tell(member, body)
        return sorted(altered)

    def _unbundled_weeks(self) -> dict[tuple[SharedFolder, Week], dict[str, tuple[str, bytes]]]:
        """List the files of each folder and past week that no bundle record names yet.

        Returns:
            Each week's files by their path inside the folder, each with its fingerprint and
            bytes, for each folder and week.
        """
        services = self._services
        this_week = Week.of(services.clock.now().astimezone(dt.UTC).date())
        store = ExchangeStore(services.own)
        counts = store.blanked_counts()
        # A bundle whose files lost a body since still holds the text, so its week is packed again
        # with the blanked copies (UC-10 V7.6, D-596, D-987).
        bundled = {
            week
            for week, body in first_bundle_records(services.own, unjudged=True).items()
            if not _lost_bodies_since(body, counts)
        } | self._waiting()
        folders = {folder.folder: folder for folder in services.folders.readable()}
        weeks: dict[tuple[SharedFolder, Week], dict[str, tuple[str, bytes]]] = {}
        for held in store.held_files():
            for path in held.accepted:
                placed = week_of_path(path)
                if placed is None or placed[1] >= this_week or placed in bundled:
                    continue
                folder = folders.get(placed[0])
                content = store.held.content_of(held.fingerprint)
                if folder is None or content is None:
                    continue
                name = path.removeprefix(f"{folder.folder}/")
                weeks.setdefault((folder, placed[1]), {})[name] = (held.fingerprint, content)
        return dict(sorted(weeks.items(), key=lambda item: (item[0][1], item[0][0].folder)))

    def _remove_outdated(self) -> None:
        """Delete each bundle that holds a text which the bundle of its week no longer holds.

        The bundle that a week packed again supersedes is one, and so is the unused bundle of a
        coordinator who packed the week at the same moment (BU5, D-601). The later record counts
        before any bundle leaves, so a new computer always finds a bundle that its record names,
        or takes the week's files one by one (UC-10 V7.6, V2.3, D-987).
        """
        services = self._services
        counting = first_bundle_records(services.own, unjudged=False)
        rows = services.own.connection.execute(_EVERY_BUNDLE, (BUNDLE,)).fetchall()
        packed = [read for (text,) in rows if (read := _bundle_of(str(text))) is not None]
        outdated = {
            body.path
            for week, body in packed
            if week in counting and _holds_more_text(body, counting[week])
        }
        # Anyone's record may name any path, so no bundle that counts ever leaves here.
        outdated -= {body.path for body in counting.values()}
        if not outdated:
            return
        # Every exchange lists the bundles again, because someone may put a bundle back that holds
        # a text which an act took, and it must leave again (UC-10 E17.3, D-987).
        for folder in services.folders.written():
            for stored in services.cloud.list_files(f"{folder.folder}/{BUNDLES_FOLDER}"):
                if stored.path in outdated:
                    services.cloud.remove_file(stored.path)

    def _waiting(self) -> set[FolderWeek]:
        """Name the folder and week of each Bundle record that waits in the outbox."""
        outbox = self._services.outbox
        waiting: set[FolderWeek] = set()
        for folder in self._services.folders.readable():
            for record in outbox.records_for(folder):
                if record.type == BUNDLE:
                    body = read_body(BundleBody, record)
                    waiting.add((body.folder, Week(body.week)))
        return waiting

    def _upload(self, coordinator: PersonId, path: str, content: bytes) -> bool:
        """Write the bundle and check it while it has a try left; True once the store holds it."""
        failures = self._services.failures
        while failures.tries_left(path):
            self._services.cloud.write_file(path, content)
            if self._holds(path, content):
                return True
            _LOG.warning("the store's copy of the bundle %s does not match", path)
            failures.count(coordinator, path)
        return False

    def _holds(self, path: str, content: bytes) -> bool:
        services = self._services
        offered = frozenset[HashKind]()
        if services.hashes is not None:
            offered = services.hashes.offered(folder_of_path(path))
        kind = strongest_hash(offered)
        if services.hashes is None or kind is None:
            # A storage that computes no hash is read back, as the media upload does (D-584).
            stored = services.cloud.read_file(path)
            return hashlib.sha256(stored).digest() == hashlib.sha256(content).digest()
        return matches_reported_hash(
            FileDigests.of(content), kind, services.hashes.hash_of(path, kind)
        )

    def _reported(self, folder: str, place: str) -> tuple[HashKind, dict[str, str]] | None:
        """Give the strongest hash that the storage reports for a folder, with each bundle's."""
        hashes = self._services.hashes
        kind = None if hashes is None else strongest_hash(hashes.offered(folder))
        if hashes is None or kind is None:
            return None
        return kind, hashes.hashes_under(place, kind)

    def _matches(
        self,
        body: BundleBody,
        lengths: Mapping[str, int],
        reported: tuple[HashKind, dict[str, str]] | None,
    ) -> bool:
        """Tell whether the store still holds a record's bundle at its length and hash."""
        if lengths.get(body.path) != body.size:
            return False
        if reported is not None:
            kind, hashes = reported
            return hashes.get(body.path, "").strip().lower() == _digest_of(body, kind)
        # A storage that reports no hash is read back, as the upload's check does (D-584).
        try:
            stored = self._services.cloud.read_file(body.path)
        except StoredFileMissingError:
            return False
        return BundleHash.of(stored).digest == body.hash

    def _tell(self, member: PersonId, body: BundleBody) -> None:
        notices = self._services.notices
        if notices is None:
            return
        details = {"folder": body.folder, "path": body.path, "week": body.week.isoformat()}
        text = json.dumps(details, sort_keys=True, separators=(",", ":"))
        notices.tell(member, NoticeKind.BUNDLE_SET_ASIDE, text, f"{body.path}|{body.hash}")


def _digest_of(body: BundleBody, kind: HashKind) -> str:
    """Give the bundle's digest of one hash kind, as its record keeps it."""
    return {
        HashKind.SHA256: body.hash,
        HashKind.QUICK_XOR: body.quick_xor,
        HashKind.SHA1: body.sha1,
        HashKind.MD5: body.md5,
    }[kind]


@dataclass(frozen=True, slots=True)
class Batch:
    """A group of a receiving turn's new files that come from one place.

    Attributes:
        week: The folder and past week whose bundle may hold the files; None for the files of
            the open week and those outside a folder of records.
        paths: The files' paths, in the order of the turn.
        bundles: The length that the store lists for each bundle of the week's folder, by its
            path; empty for the files whose week is None.
    """

    week: FolderWeek | None
    paths: tuple[str, ...]
    bundles: Mapping[str, int]


class BundledArrivals:
    """Delivers the files of bundled weeks from their bundles to a receiving turn (UC-10 V2.3).

    A file counts by a bundle only once the Bundle record that delivered it counts (D-370). The
    module's file therefore keeps that record for each delivered file, and ``unvouched`` names
    the files whose record does not count, as long as the receiving turns have not taken them
    from the store.
    """

    def __init__(self, own: OwnFile, cloud: CloudStore, clock: TrustedClock) -> None:
        """Set the deliveries over the module's file and the cloud store.

        Args:
            own: The module's own file, which holds the Bundle records already received.
            cloud: The cloud store's files.
            clock: The trusted clock, which tells which week is still open (D-371).
        """
        self._own = own
        self._cloud = cloud
        self._clock = clock

    def batches(self, paths: Sequence[str]) -> list[Batch]:
        """Order a turn's new files: the open week's first, then each past week, newest first.

        The record of a week's bundle rides in a file of a later week, so the newest files come
        first, and each opened bundle brings the record of the week before it (D-596). A past
        week without a Bundle record has its files read one by one. The store lists a folder's
        bundles only when a new file belongs to a past week of it.

        Args:
            paths: The new files' paths, ordered by path.

        Returns:
            The batches, each keeping the order of ``paths``.

        Raises:
            CloudStoreError: When the cloud store did not answer.
        """
        this_week = Week.of(self._clock.now().astimezone(dt.UTC).date())
        placed = {path: week_of_path(path) for path in paths}
        past = {where for where in placed.values() if where is not None and where[1] < this_week}
        listed = {
            folder: {
                stored.path: stored.size
                for stored in self._cloud.list_files(f"{folder}/{BUNDLES_FOLDER}")
            }
            for folder in sorted({folder for folder, _ in past})
        }
        loose = tuple(path for path in paths if placed[path] not in past)
        batches = [Batch(None, loose, {})] if loose else []
        batches.extend(
            Batch(where, tuple(path for path in paths if placed[path] == where), listed[where[0]])
            for where in sorted(past, key=lambda item: (item[1], item[0]), reverse=True)
        )
        return batches

    def deliver(
        self, batch: Batch, lengths: Mapping[str, int]
    ) -> Iterator[tuple[str, bytes | None]]:
        """Give each file of a batch, from the week's bundle where it holds the file as stored.

        The week's first Bundle record must name a bundle that the store lists in the week's
        folder, at the record's length and at most ``LARGEST_BUNDLE`` long. The bundle's SHA-256
        must equal the record's hash, and its central directory must be no longer than ``pack``
        writes for the record's files. A bundle that fails is set aside, and its files arrive one
        by one (UC-10 V2.3, E25.1).

        A file leaves the bundle only when the record lists it, its length equals the length of
        its original in the store, and its signed first line names its path. A bundle thus never
        puts one file in another's place (UC-10 E21), and the three bounds of ``LARGEST_BUNDLE``
        cap the memory that the bundle takes. The turn judges each file before the next leaves
        the bundle.

        Each file of the batch that the record lists is noted with the record, in one transaction,
        before the turn judges any file. A power cut therefore leaves no file from the bundle
        without its note (D-577). A noted file that comes from the store instead only makes a
        later turn compare it with the store again.

        Args:
            batch: The batch.
            lengths: The length that the store lists for each new file, by path.

        Yields:
            Each path of the batch, in its order, with the bytes that the bundle delivered, or
            with None for a file that comes from the store.

        Raises:
            CloudStoreError: When the cloud store did not answer.
        """
        opened = None if batch.week is None else self._open(batch.week, batch.bundles)
        if opened is None:
            for path in batch.paths:
                yield path, None
            return
        record, body, bundle = opened
        names = {f"{body.folder}/{file.path}": file.path for file in body.files}
        with self._own.transaction() as connection:
            connection.executemany(
                _NOTE_DELIVERY, [(path, record) for path in batch.paths if path in names]
            )
        with bundle:
            for path in batch.paths:
                name = names.get(path)
                length = lengths.get(path)
                file = None if name is None or length is None else take(bundle, name, length)
                yield path, file if file is not None and _named_by(path, file) else None

    def unvouched(self) -> list[str]:
        """Name each delivered file whose Bundle record does not count.

        A turn opens a bundle on a record that waits for the arrival check of acts, since that
        record rides in a file of the same turn (D-596). Once the check judged it, a file counts
        by the bundle only when that very record counts (D-370). A record that counted may stop
        counting when an earlier act arrives late (D-694), so the answer follows the verdicts as
        they stand.

        Returns:
            The paths, ordered by path.
        """
        rows = self._own.connection.execute(
            _UNVOUCHED_FILES, (to_column(FileState.ACCEPTED), BUNDLE, Verdict.COUNTS.value)
        ).fetchall()
        return [str(path) for (path,) in rows]

    def forget(self, path: str) -> None:
        """Forget which Bundle record delivered a file, once the turn took the file from the store.

        Args:
            path: The file's path.
        """
        with self._own.transaction() as connection:
            connection.execute(_FORGET_DELIVERY, (path,))

    def _open(
        self, week: FolderWeek, bundles: Mapping[str, int]
    ) -> tuple[str, BundleBody, zipfile.ZipFile] | None:
        """Open the bundle of a week's first Bundle record, or give None to set it aside.

        Returns:
            The record's identifier, its body and the open bundle.
        """
        first = _first_records(self._own, unjudged=True).get(week)
        if first is None:
            return None
        record, body = first
        # The listing bounds what the turn downloads: a bundle outside the week's folder, gone,
        # of another length than its record or longer than the bound is never read.
        if bundles.get(body.path) != body.size or body.size > LARGEST_BUNDLE:
            _LOG.warning("the bundle %s is not as its record lists it; it is set aside", body.path)
            return None
        try:
            content = self._cloud.read_file(body.path)
        except StoredFileMissingError:
            _LOG.warning("the bundle %s is missing, so its files arrive one by one", body.path)
            return None
        # A central directory longer than ``pack`` writes lists files that the record does not, and
        # zipfile would build an object for each of them (UC-10 V2.3).
        if (
            len(content) != body.size
            or BundleHash.of(content).digest != body.hash
            or not directory_fits(content, [file.path for file in body.files])
        ):
            _LOG.warning("the bundle %s does not match its record; it is set aside", body.path)
            return None
        try:
            return record, body, open_bundle(content)
        except ValueError as error:
            _LOG.warning("the bundle %s does not open: %s", body.path, error)
            return None


def _week_of(body: BundleBody) -> FolderWeek:
    return body.folder, Week(body.week)


def _named_by(path: str, content: bytes) -> bool:
    """Tell whether a file's signed first line names the folder, key and number of its path."""
    try:
        first = first_line_of(content)
    except ValueError:
        return False
    return store_name_matches(path, first.folder, first.key, first.number)
