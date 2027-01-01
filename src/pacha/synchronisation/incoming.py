"""The receiving half of an exchange: look at the cloud, download and check, apply (D-583).

A file counts only after the following, in this order (D-370, D-581, D-590):

1. Its signed last line has arrived whole, so the file reads as a record file.
2. This computer knows the public key of the key its first line names. Until the registration of
   the key arrives, the file waits (UC-10 V6).
3. Its first line names this organisation and the folder that holds it (UC-10 E22).
4. The Rust check passes the file's signature, each record against its own fingerprint and the
   file's place in its key's series (D-1046, UC-10 E13, E15).
5. Every stamp it carries verifies, and two notaries' stamps fix the file's arrival (D-371,
   UC-10 E16). A file with one valid stamp counts provisionally from it, and a file without one
   waits; its author's next file carries the missing stamps (D-597, UC-10 E11.2). A file that
   comes back after that next file, such as one restored from a backup, takes the stamps that
   the next file carried (UC-15 V5.4). A coordinator's valid witness also proves the arrival,
   and the file counts from its earliest valid proof, so a witness of 10:41 moves a file
   stamped at 10:45:21 to 10:41 (``witnesses``, D-908).
6. No accepted file with the same fingerprint arrived as early. A copy of an accepted file is
   kept, marked repeated or rejected, and adds nothing, unless its stamps give the earlier
   arrival: then it takes that file's place (UC-10 E16, E17, D-601).

A file that passes these steps may hold a record without its body, which a coordinator's act took
away (D-953). The file waits, unapplied, until the act arrives and counts, because the turn judges
the acts only at its end. After a day without the act, the file is an edited one, and an act that
arrives later still brings it back (UC-10 V7.5, D-987, ``blankings``).

Before these steps, the turn reads the format number of the file's first line. A number above every
format of ``FormatReaders`` marks a file that a newer version of PACHA wrote. The file gets no
verdict: the turn leaves it unread, keeps its path and its format, and applies nothing from it. The
first exchange after the update reads the file from the store and judges it as a new one, so its
records join the others in arrival order (UC-10 E6, D-592, D-1091). Under any version, the turn also
reads again a file left unread whose content changed, or that left the store and came back.

A record applies once. Once the turn has kept every new file, the arrival check of acts judges
each record against the membership at its arrival (pacha.synchronisation.act_check). The records
of all files reach the bus in the order of their arrival, never in the order this computer
downloaded them (D-694). A countersignature that the judgement counts trusts its key, so the turn
then retries the files that wait for a key and judges again (UC-10 V6.2).

A file of a past week that a weekly bundle holds comes out of that bundle once the bundle
matches its signed record, and goes through the same checks; a bundle that fails is set aside,
and its files arrive one by one (``bundles``, UC-10 V2.3, E25, D-596). The module's file keeps
which Bundle record delivered each such file. Once a turn judged the acts, it takes as the store
holds it each file whose record does not count, a file of an earlier turn cut short included
(D-370, D-694).

A file that counted while its predecessor was missing gets the rule of its series once the
predecessor arrives (UC-10 E14.2, D-581). The turn lists the store through ``listings``, which
asks only for the changes since this computer's last listing (UC-10 main.2). The turn gives back
what it listed and which paths changed, so the exchange's repair compares the listing with the
files this computer holds (``repairs``, D-267). The copy of
a held file that the repair finds altered is judged again, as a computer that lacked the file
judges it (UC-10 E13.1, E16.1).
"""

# pylint: disable=too-many-lines  # Each judgement of a file ends in the same placing and moving of it.

import datetime as dt
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Final, Self

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.record_files import FirstLine, LastLine
from pacha.shared_kernel.records import Record, decode_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.act_check import ActCheck, KeyHolders, MembershipCheck
from pacha.synchronisation.arrival_check import Checked, FormatReaders
from pacha.synchronisation.blanked_lines import blanked_beyond, listed_lines_of, with_records_of
from pacha.synchronisation.blankings import WAITS_FOR_ACT, Blankings
from pacha.synchronisation.bundles import BundledArrivals, RepeatedBundleCheck
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.exchange_parts import FolderPlan, SigningKeys
from pacha.synchronisation.exchange_store import (
    OTHER_FOLDER,
    Dating,
    ExchangeStore,
    FileState,
    ReadRecord,
    ReceivedFile,
    blanked_records_of,
)
from pacha.synchronisation.file_parts import (
    HalfSentFileError,
    first_line_of,
    folder_of_path,
    last_line_of,
    record_lines_of,
)
from pacha.synchronisation.key_trust import ChainHolders
from pacha.synchronisation.listings import Looked, RecordListing, WholeListings
from pacha.synchronisation.ports import (
    CloudStore,
    StampChecker,
    StoredFile,
    StoredFileMissingError,
)
from pacha.synchronisation.records import FILE_STAMPS
from pacha.synchronisation.stamps import arrival_of, forged_stamps, lone_stamp
from pacha.synchronisation.witnesses import (
    CoordinatorRoles,
    SignedWitness,
    earliest_proof,
    valid_witnesses,
)

_EDITED: Final = "a record of the file no longer matches the fingerprint that its author signed"
_BLANKED_WITHOUT_ACT: Final = (
    "a record of the file lost its text, and no act of a coordinator that counts names the record"
)
_NO_ACT: Final = "a record of the file lost its text, and the file waits for the act that took it"
_FORGED_STAMP: Final = "a stamp of the file does not verify against its notary's certificate"
_OTHER_ORGANISATION: Final = "the file's first line names another organisation"
_REPEATED: Final = "the file is a copy of a file that this computer applied already"
_STAMPS_CHANGED: Final = (
    "the file is a copy of an applied file whose stamps were removed or changed"
)
_UNREADABLE_RECORD: Final = "a record line of the file does not read as a record"
_NOT_UTF8: Final = "the file is not UTF-8 text"
_NO_STAMPS: Final = "the file waits for the stamps of two notaries"
_NO_KEY: Final = "this computer holds no registration of the file's key yet"
_UNVOUCHED: Final = (
    "a bundle delivered the file on a Bundle record that did not count, and the store holds"
    " other bytes"
)
# The coordinators hear of a file rejected for one of these reasons as a misplaced file, with the
# folder that its first line names, and of any other rejected file by its reason (UC-10 E22).
MISPLACEMENT_REASONS: Final = frozenset({_OTHER_ORGANISATION, OTHER_FOLDER})


@dataclass(frozen=True, slots=True)
class Received:
    """What one receiving turn did.

    Attributes:
        files: The files that this computer judged for the first time, rejected ones included. A
            file left unread for its format got no verdict, so it is not among them (UC-10 E6).
        records: The records that arrived for the first time.
        listed: Each record file of the readable folders, by path, as the turn listed them.
        changed: The listed paths whose content changed since the repair last looked at them,
            which the store's list of changes names even when the size stayed (UC-10 E13).
    """

    files: int = 0
    records: int = 0
    listed: Mapping[str, StoredFile] = field(default_factory=dict)
    changed: frozenset[str] = frozenset()


class ActJudgement:
    """Judges the acts that arrived, by one check and one list of key holders.

    A record counts on every computer or on none, whatever started the judgement (D-370, D-694).
    An exchange judges the acts that it received, and PACHA's start those that a power cut left
    without a verdict (D-577), so both judge through this class. The class wraps its check in
    ``RepeatedBundleCheck``, so no judgement counts two Bundle records of one week (D-601).
    """

    def __init__(self, store: ExchangeStore, acts: ActCheck, holders: KeyHolders) -> None:
        """Set the judgement over the records that arrived.

        Args:
            store: The exchange's rows, which keep each record's verdict.
            acts: The arrival check of each act (D-370).
            holders: The holder of each key that the chain of trust names (D-954).
        """
        self._store = store
        self._acts = RepeatedBundleCheck(acts)
        self._holders = holders

    @classmethod
    def of_membership(cls, own: OwnFile) -> Self:
        """Give the judgement by the membership that the module's own file holds.

        Every exchange of the running core and PACHA's start take their judgement from here.

        Args:
            own: The module's own file, open for writing.
        """
        return cls(ExchangeStore(own), MembershipCheck(), ChainHolders(own))

    def holders(self) -> Mapping[ComputerKeyId, PersonId]:
        """Give the holder of each key, which the proof by witnesses reads too (D-908)."""
        return self._holders.holders()

    def judge(self) -> None:
        """Judge each record from the first one without a verdict on, in arrival order (D-694)."""
        self._store.judge_acts(self._acts, self.holders())


class Incoming:  # pylint: disable=too-many-instance-attributes  # One field per service the half reads.
    """Downloads the new files of the readable folders, checks them and applies their records."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The receiving half needs each of these services, none twice.
        self,
        *,
        store: ExchangeStore,
        cloud: CloudStore,
        folders: FolderPlan,
        keys: SigningKeys,
        readers: FormatReaders,
        stamps: StampChecker,
        clock: TrustedClock,
        organisation: OrganisationId,
        judgement: ActJudgement,
        coordinators: CoordinatorRoles | None = None,
        bundles: BundledArrivals | None = None,
        listing: RecordListing | None = None,
        blankings: Blankings | None = None,
    ) -> None:
        """Set the receiving half over its services.

        Args:
            store: The exchange's rows.
            cloud: The cloud store's files.
            folders: The folders this computer may read.
            keys: The public keys of the registered computer keys.
            readers: The readers of the record file, one for each format that this version of
                PACHA reads, which give each file its arrival check (D-1093).
            stamps: The check of a notary's stamp.
            clock: The trusted clock, which dates the sight of each file (D-371).
            organisation: The organisation whose files this computer applies (UC-10 E22).
            judgement: The judgement of the acts that arrived, which PACHA's start shares, so
                that both give one record one verdict (D-370).
            coordinators: Who held the coordinator role, and when, which decides whether a
                witness is valid (D-908); None counts no witness.
            bundles: The weekly bundles, which deliver the files of past weeks; None downloads
                every file one by one.
            listing: The listing of the record files, which asks the store only for the changes
                since this computer's last listing (UC-10 main.2); None lists each folder whole.
            blankings: The acts that take a record's body (D-953); None takes every changed line
                for an edited one.
        """
        self._store = store
        self._blankings = blankings
        self._cloud = cloud
        self._folders = folders
        self._keys = keys
        self._readers = readers
        self._stamps = stamps
        self._clock = clock
        self._organisation = organisation
        self._judgement = judgement
        self._coordinators = coordinators
        self._bundles = bundles
        self._listing = WholeListings(cloud) if listing is None else listing

    def receive(self) -> Received:
        """Look at the readable folders, judge each new file and retry the files that wait.

        Returns:
            What the turn judged and applied.

        Raises:
            CloudStoreError: When the cloud store did not answer. The files judged before stay
                judged, and the next exchange goes on from there (D-590).
        """
        files = 0
        records = 0
        try:
            looked = self._listing.look(_shared_last(self._folders.readable()))
            listed = looked.files
            # A misplaced copy that left the store leaves no row behind, so a computer that took
            # it keeps nothing of it, and a copy put back at the same path is judged anew
            # (UC-10 E22.1, D-970). The arrival check kept none of its lines.
            seen = self._store.known_paths()
            gone = sorted(seen - listed.keys())
            self._store.forget_removable(gone)
            # The listing shows a file that comes back as added and never as changed, so the row
            # of a file left unread would keep an original from being read when someone puts it
            # back after its edited copy left (UC-10 E6, E13).
            self._store.forget_unread(gone)
            self._store.forget_first_sight(self._store.copies_seen_blanked() & set(gone))
            new = sorted(listed.keys() - (seen - self._to_read_again(looked)))
            for path, content in self._new_files(new, listed):
                if self._leave_if_newer(path, content):
                    continue
                # A file read again is judged as a new one, so its first sight dates from this
                # reading. An earlier exchange read other bytes or the format number alone, and a
                # coordinator's witness vouches for the whole file from its first sight (D-908).
                records += self._admit(path, content, None)
                files += 1
            records += self._retry_waiting()
            if files or self._store.files_in(FileState.WAITING_FOR_STAMPS):
                records += self._prove_by_witnesses()
        finally:
            # The turn keeps every new file before it judges any act, so while no file waits for
            # its key, each record is judged once per turn, whatever order the files came in
            # (QA-4, D-694). The judgement also takes the records that an earlier turn left
            # waiting when an error of the database stopped its judgement. PACHA's start judged
            # those of a power cut (D-577).
            self._judgement.judge()
        records += self._take_unvouched()
        records += self._judge_blanked(brought=files > 0)
        return Received(files=files, records=records, listed=listed, changed=looked.changed)

    def judge_again(self, paths: Sequence[str]) -> Received:
        """Judge again each altered copy of a held file at the path where it was accepted.

        The store kept the copy under the path of the file that this computer accepted, so no
        listing shows it as new. The copy is read and judged as on a computer that lacked the
        file, so a copy that fails its check is marked rejected with the reason (UC-10 E13.1,
        E16.1). A copy that names a newer format is judged too, and rejected, where ``receive``
        would leave a new file unread. PACHA never rewrites a file for a new format (D-592), so
        at the path of a held file only an edit changes that number.

        Args:
            paths: The paths of the altered copies, each of which a whole copy now replaces as
                the accepted file (``ExchangeStore.accept_copy``).

        Returns:
            What the judgement applied; a copy that fails its check applies nothing.

        Raises:
            CloudStoreError: When the cloud store did not answer. A copy not judged keeps its
                row, and the next exchange judges it.
        """
        files = 0
        records = 0
        try:
            for path in paths:
                try:
                    content = self._cloud.read_file(path)
                except StoredFileMissingError:
                    # The copy went away after the listing, so nothing is left to judge.
                    continue
                records += self._admit(path, content, self._store.file_at(path))
                files += 1
            if files:
                records += self._prove_by_witnesses()
        finally:
            if files:
                self._judgement.judge()
        # The repair names a blanked copy altered only after its day, so it is an edited one now.
        self._reject_overdue()
        return Received(files=files, records=records)

    def _to_read_again(self, looked: Looked) -> set[str]:
        """Name the files without a place in the history that this turn reads again.

        A file left unread whose format this version now reads is one, since the update brought
        its reader (UC-10 E6.2). The row kept no bytes, so a file that was half sent when the older
        version saw it is read whole (D-590).

        A file whose content changed is one too, when it was left unread, waits for an act or was
        rejected for want of one. Someone may have put the original back at its path, and the other
        computers find that copy whole and upload none (E13.2). The list of changes names the
        path; where the storage gives no such list, the size shows the change, since a line
        without its body is shorter than the original.

        Args:
            looked: The turn's listing of the readable folders.
        """
        unread = {file.path for file in self._store.files_in(FileState.LEFT_UNREAD)}
        without_act = {file.path: file.content for file in self._files_without_act()}
        resized = {
            path
            for path, content in without_act.items()
            if content is not None and path in looked.files
            if looked.files[path].size != len(content)
        }
        changed = (unread | without_act.keys()) & looked.changed
        return self._store.left_unread_in(self._readers.by_format) | changed | resized

    def _files_without_act(self) -> list[ReceivedFile]:
        """List the files that wait for the act on a blanked record or were rejected without it."""
        rejected = self._store.files_in(FileState.REJECTED)
        return [
            *self._store.files_in(FileState.WAITING_FOR_ACT),
            *(file for file in rejected if file.reason == _BLANKED_WITHOUT_ACT),
        ]

    def _leave_if_newer(self, path: str, content: bytes) -> bool:
        """Leave a file unread when its format is a newer one, and tell whether it was (UC-10 E6).

        The row of a file left unread takes the place of any earlier row of the path.
        """
        newer = self._readers.newer_format_of(content)
        if newer is None:
            return False
        self._store.leave_unread(path, newer, self._clock.now())
        return True

    def _new_files(
        self, paths: list[str], listed: Mapping[str, StoredFile]
    ) -> Iterator[tuple[str, bytes]]:
        """Give each new file's bytes, from its week's bundle where one delivers it.

        The generator opens a week's bundle only after the turn admitted the files given before,
        since one of those carries the week's Bundle record (D-596).
        """
        if self._bundles is None:
            for path in paths:
                yield path, self._cloud.read_file(path)
            return
        lengths = {path: listed[path].size for path in paths}
        for batch in self._bundles.batches(paths):
            for path, content in self._bundles.deliver(batch, lengths):
                yield path, self._cloud.read_file(path) if content is None else content

    def _take_unvouched(self) -> int:
        """Take from the store each delivered file whose Bundle record does not count.

        A turn opens a bundle on a Bundle record that the arrival check of acts judges only at the
        turn's end, and a file counts by that bundle only once the record counts (D-370). The
        module's file keeps each delivery until a turn reads the file from the store, so a turn
        that the store or a power cut stopped leaves its files to the next turn. A record that
        counted and is judged again may stop counting too (D-694).

        Returns:
            The records that arrived for the first time.

        Raises:
            CloudStoreError: When the cloud store did not answer. The files taken before stay
                taken, and the next turn takes the others.
        """
        if self._bundles is None:
            return 0
        unvouched = self._bundles.unvouched()
        fresh = 0
        for path in unvouched:
            fresh += self._take_from_store(path)
            self._bundles.forget(path)
        if unvouched:
            # A withdrawn delivery can take a witness with it, and the turn proved the witnesses
            # before this step. The proof runs again, so a file that the witness dated falls back
            # here as on a computer that read the store's copy (D-908, D-694).
            fresh += self._prove_by_witnesses()
            self._judgement.judge()
        return fresh

    def _judge_blanked(self, *, brought: bool) -> int:
        """Apply or hold each file that holds a record without its body (UC-10 V7.5).

        The step follows the judgement of the turn's acts, so an act and the copy that it blanked
        may arrive in one turn, in either order.

        Args:
            brought: Whether the turn judged a new file, without which no new act can count.

        Returns:
            The records that arrived for the first time.
        """
        if self._blankings is None:
            return 0
        fresh = self._apply_named()
        if brought:
            fresh += self._try_claimed()
        self._hold_unnamed()
        return fresh

    def _apply_named(self) -> int:
        """Apply each file whose blanked records an act that counts names; return its records.

        An act may arrive more than a day after the copy that it blanked, because its own file
        waited for a key, so the files rejected for want of an act are tried too (D-987). A file
        that applies may bring the next act, so the search goes on while it finds a new file.
        """
        fresh = 0
        tried: set[str] = set()
        while files := self._named_files(tried):
            tried.update(file.path for file in files)
            fresh += self._apply_all(files)
        return fresh

    def _named_files(self, tried: Collection[str]) -> list[ReceivedFile]:
        """List the files, but those tried, that an act which counts lets apply."""
        files = [file for file in self._files_without_act() if file.path not in tried]
        if self._blankings is None or not files:
            return []
        named = self._blankings.named()
        return [
            file
            for file in files
            if file.content and named.account_for(blanked_records_of(file.content))
        ]

    def _apply_all(self, files: Sequence[ReceivedFile]) -> int:
        """Apply files with blanked records, then what waited for a record of theirs."""
        fresh = 0
        for file in files:
            if file.content is not None:
                fresh += self._admit(file.path, file.content, file, blanked=True)
        fresh += self._retry_waiting()
        fresh += self._prove_by_witnesses()
        self._judgement.judge()
        return fresh

    def _try_claimed(self) -> int:
        """Apply the files whose act may count only once they apply; return their records.

        One file may hold a station's record that Greta blanked and the grant that made Greta a
        coordinator. A new computer would keep the file waiting for her act and refuse her act for
        want of the grant. It therefore applies each file whose blanked records some act names,
        judges the acts, and lets ``_hold_unnamed`` take out each file whose act does not count.
        """
        if self._blankings is None:
            return 0
        waiting = self._store.files_in(FileState.WAITING_FOR_ACT)
        if not waiting:
            return 0
        others = [
            *self._store.files_in(FileState.WAITING_FOR_KEY),
            *self._store.files_in(FileState.WAITING_FOR_STAMPS),
        ]
        unapplied = [
            record for file in [*waiting, *others] for record in _records_in(file.content or b"")
        ]
        claimed = self._blankings.claimed(unapplied)
        files = [
            file for file in waiting if claimed.account_for(blanked_records_of(file.content or b""))
        ]
        return self._apply_all(files) if files else 0

    def _hold_unnamed(self) -> None:
        """Let each applied file with a blanked record that no act took wait again.

        The act of one file may lie in another, or count only by a role that another file grants,
        so the search goes on until every applied file has its acts. The lines count as taken only
        then, since an act that leaves with its own file never took one (UC-10 V7.5). A turn that
        a power cut stopped leaves its files to this step too (D-577).
        """
        if self._blankings is None:
            return
        while files := self._blankings.files_without_act():
            for file in files:
                row = replace(
                    file,
                    state=FileState.WAITING_FOR_ACT,
                    reason=_NO_ACT,
                    arrived_at=None,
                    content=self._held_copy(file),
                )
                self._store.move(file, row, ())
            self._judgement.judge()
        self._blankings.remember_taken()

    def _reject_overdue(self) -> None:
        """Reject each file whose act did not arrive within a day (UC-10 V7.5, E13.1, D-987).

        The row loses the file's fingerprint, as the row of any edited file has none. A computer
        that holds the original would otherwise take the file for one withdrawn from its series
        (``ExchangeStore.held_files``), and would neither count the original nor upload it (E13.2).
        """
        now = self._clock.now()
        for file in self._store.files_in(FileState.WAITING_FOR_ACT):
            if now - self._store.first_seen_blanked(file.path, now) >= WAITS_FOR_ACT:
                self._store.note_file(
                    replace(
                        file,
                        state=FileState.REJECTED,
                        reason=_BLANKED_WITHOUT_ACT,
                        fingerprint=None,
                    )
                )
                self._store.forget_first_sight([file.path])

    def _take_from_store(self, path: str) -> int:
        """Judge the store's copy of a file in place of the one that a bundle delivered.

        A file whose bytes equal the store's stays as it is, since the download would bring the
        same file. Any other file leaves, as a file withdrawn from its series does, and the store's
        copy is judged in its place, as on a computer without bundles.

        Returns:
            The records that arrived for the first time.
        """
        file = self._store.file_at(path)
        try:
            stored: bytes | None = self._cloud.read_file(path)
        except StoredFileMissingError:
            stored = None
        if file is not None and file.state is FileState.ACCEPTED and file.fingerprint:
            if stored == self._store.held.content_of(file.fingerprint):
                return 0
            self._store.withdraw(file, _UNVOUCHED)
        if stored is None:
            # A file that the store no longer holds leaves with nothing in its place, as on a
            # computer that read the store after the file went.
            return 0
        if self._leave_if_newer(path, stored):
            return 0
        return self._admit(path, stored, file)

    def _retry_waiting(self) -> int:
        """Apply the files whose key the records of this turn made trusted; return their records.

        The chain of trust reads only the records that count, and a record counts only once the
        arrival check of acts judged it (D-954, D-370). The turn therefore judges before each
        retry. A freed file may carry a countersignature of a further key, so the retries go on
        while they free a file, and a countersignature and the files it frees apply in one
        exchange (UC-10 V6.2).
        """
        fresh = 0
        waiting = self._store.files_in(FileState.WAITING_FOR_KEY)
        while waiting:
            self._judgement.judge()
            for file in waiting:
                if file.content is not None:
                    fresh += self._admit(file.path, file.content, file)
            still = self._store.files_in(FileState.WAITING_FOR_KEY)
            if len(still) == len(waiting):
                break
            waiting = still
        return fresh

    def _prove_by_witnesses(self) -> int:
        """Count each witnessed file from its earliest valid proof; return the records that arrived.

        A witness counts only once its own record counts, so the acts are judged first (D-603).
        A file that waits for its stamps counts from its earliest valid witness. An accepted file
        moves when its earliest proof changes, as a late record moves (D-694): to an earlier
        valid witness, or back to its stamps when the witness that dated it no longer counts.
        A file that a witness dated is checked again even when the witness's own file left,
        such as a file that failed its series, since that witness no longer shows (UC-10 E14.2).
        The witness records arrive in any order, and each turn reads them all again, so every
        computer reaches the same time (D-908).
        """
        if self._coordinators is None:
            return 0
        self._judgement.judge()
        carried = self._store.carried_witnesses()
        witnessed = valid_witnesses(carried, self._judgement.holders(), self._coordinators)
        visited = {file.fingerprint for file in self._store.files_by_witness() if file.fingerprint}
        for record in carried:
            witness = SignedWitness.read(record)
            if witness is not None:
                visited.add(witness.file)
        fresh = 0
        for fingerprint in sorted(visited):
            fresh += self._count_from_witnesses(fingerprint, witnessed.get(fingerprint, []))
        return fresh

    def _count_from_witnesses(self, fingerprint: Fingerprint, times: Sequence[dt.datetime]) -> int:
        """Date a file by the times of its valid witnesses."""
        waiting = [file for file in self._store.waiting_with(fingerprint) if file.content]
        if waiting and waiting[0].content is not None:
            # A waiting file has no valid stamp, so its witnesses are its only proofs.
            if not times:
                return 0
            return self._release(waiting[0], waiting[0].content, min(times), Dating.WITNESSED)
        accepted = self._store.accepted_with(fingerprint)
        if accepted is None or accepted.arrived_at is None:
            return 0
        return self._redate(accepted, accepted.arrived_at, times)

    def _redate(
        self, accepted: ReceivedFile, arrived_at: dt.datetime, times: Sequence[dt.datetime]
    ) -> int:
        """Move an accepted file to its earliest proof, given the times of its valid witnesses."""
        dating = accepted.dating
        if dating is None:
            # Two stamps dated the file, so only an earlier witness moves it, and a witness made
            # after the stamps changes nothing (UC-10 E16).
            earliest = earliest_proof(arrived_at, times)
            return self._move(accepted, earliest, _witness_mark(earliest, arrived_at))
        if dating is Dating.ONE_STAMP:
            unchanged = not times
        else:
            unchanged = bool(times) and min(times) == arrived_at
        # Otherwise the file's proofs changed, so its stamps are read again from its bytes and
        # from the records that carried them; the bytes are read only then.
        content = (
            None
            if unchanged
            else self._store.held.content_of(accepted.fingerprint or Fingerprint(""))
        )
        if content is None:
            return 0
        stamped, stamp_mark = self._stamp_proof(accepted, content)
        arrival: dt.datetime | None
        mark: Dating | None
        if stamped is not None and stamp_mark is None:
            arrival = earliest_proof(stamped, times)
            mark = _witness_mark(arrival, stamped)
        elif times:
            # A lone stamp proves nothing yet, so a witness dates the file, even a later one.
            arrival, mark = min(times), Dating.WITNESSED
        else:
            arrival, mark = stamped, stamp_mark
        return self._move(accepted, arrival, mark, content)

    def _stamp_proof(
        self, file: ReceivedFile, content: bytes
    ) -> tuple[dt.datetime | None, Dating | None]:
        """Give the arrival that a file's stamps alone give, and its mark while one is missing."""
        fingerprint = file.fingerprint or Fingerprint("")
        stamps = last_line_of(content).stamps
        stamped = arrival_of(self._stamps, fingerprint, stamps)
        if stamped is None and file.key is not None:
            stamped = self._carried_arrival(fingerprint, file.key)
        if stamped is not None:
            return stamped, None
        alone = lone_stamp(self._stamps, fingerprint, stamps)
        return alone, None if alone is None else Dating.ONE_STAMP

    def _move(
        self,
        accepted: ReceivedFile,
        arrival: dt.datetime | None,
        mark: Dating | None,
        content: bytes | None = None,
    ) -> int:
        """Date an accepted file anew, or let it wait again when ``arrival`` is None (D-694)."""
        if arrival == accepted.arrived_at:
            if mark is not accepted.dating:
                self._store.note_file(replace(accepted, reason=mark))
            return 0
        held = content or self._store.held.content_of(accepted.fingerprint or Fingerprint(""))
        if held is None:
            return 0
        if arrival is None:
            row = replace(
                accepted,
                state=FileState.WAITING_FOR_STAMPS,
                reason=_NO_STAMPS,
                arrived_at=None,
                content=held,
            )
            self._store.move(accepted, row, ())
            return 0
        records = _listed_records_of(held)
        self._store.move(accepted, replace(accepted, reason=mark, arrived_at=arrival), records)
        return 0

    def _admit(
        self, path: str, content: bytes, earlier: ReceivedFile | None, *, blanked: bool = False
    ) -> int:
        """Judge one file and apply it when it counts; return the records that arrived.

        ``blanked`` lets a file count although a record of it lost its body, once an act accounts
        for each such record (``_judge_blanked``).
        """
        base = ReceivedFile(
            path=path,
            key=None,
            folder=None,
            number=None,
            fingerprint=None,
            state=FileState.REJECTED,
            reason=None,
            arrived_at=None,
            seen_at=self._clock.now() if earlier is None else earlier.seen_at,
            content=None,
        )
        try:
            content.decode("utf-8")
            parts = _Parts.read(content)
        except HalfSentFileError:
            # The file stopped early, so it has not arrived yet and no row is kept. Its author
            # sends it again whole to the same path, and the next listing finds it (D-590).
            return 0
        except ValueError as error:
            self._store.note_file(replace(base, reason=_unreadable(error)))
            return 0
        base = replace(base, key=parts.first.key, folder=parts.first.folder)
        base = replace(base, number=parts.first.number)
        # A file counts only in the folder and organisation that its signed first line names, so
        # a copy of the coordinators' folder in the shared folder reaches no wider readers
        # (UC-10 E22, D-354, D-581). Every organisation names its folders alike, so the
        # organisation decides last: with the folder's reason, a coordinator's computer would
        # delete a file of another organisation, which must stay where it lies (E22.1).
        misplaced = _misplacement(path, parts.first.folder)
        if parts.first.organisation != self._organisation:
            misplaced = _OTHER_ORGANISATION
        if misplaced is not None:
            self._store.note_file(replace(base, reason=misplaced))
            return 0
        public_key = self._keys.public_key_of(parts.first.key)
        if public_key is None:
            self._wait_for_key(replace(base, content=content), earlier)
            return 0
        return self._judge(base, content, parts, public_key, blanked=blanked)

    def _wait_for_key(self, file: ReceivedFile, earlier: ReceivedFile | None) -> None:
        """Let a file wait until the registration of its key arrives (UC-10 V6).

        Every exchange tries the file again from the bytes in its row. The row of a file that still
        waits stays as it is, because a new row would keep the hash of the bytes that the disk holds
        now. A backup would then take damaged bytes for those of the file (UC-15 main.4).
        """
        waits = replace(file, state=FileState.WAITING_FOR_KEY, reason=_NO_KEY)
        if earlier is None or (earlier.state, earlier.content) != (waits.state, waits.content):
            self._store.note_file(waits)

    def _judge(
        self,
        base: ReceivedFile,
        content: bytes,
        parts: "_Parts",
        public_key: bytes,
        *,
        blanked: bool,
    ) -> int:
        checked = self._readers.check(content, public_key, self._previous(base))
        fingerprint = checked.fingerprint
        reason = self._refusal_of(checked, parts.last.stamps, content)
        if reason is not None or fingerprint is None:
            self._store.note_file(replace(base, reason=reason))
            return 0
        base = replace(base, fingerprint=fingerprint)
        try:
            records = _listed_records_of(content)
        except ValueError:
            self._store.note_file(replace(base, reason=_UNREADABLE_RECORD))
            return 0
        arrival = arrival_of(self._stamps, fingerprint, parts.last.stamps)
        applied = self._store.accepted_with(fingerprint)
        held = self._held_copy(applied)
        if not blanked and _lost_texts(content, records, held):
            # The file holds its place in its series while it waits, as a file without stamps does
            # (UC-10 E11.1, E14.2), and none of its records counts (E5, D-987).
            self._check_successor(base)
            self._store.note_file(
                replace(base, state=FileState.WAITING_FOR_ACT, reason=_NO_ACT, content=content)
            )
            return 0
        if held is not None:
            # The held lines decide, so no copy with an earlier stamp brings back a text that an
            # act took, and none takes away a text that this computer still keeps (D-953).
            content = with_records_of(content, held)
            records = _listed_records_of(content)
        return self._place(base, content, records, arrival, applied)

    def _held_copy(self, applied: ReceivedFile | None) -> bytes | None:
        """Give the bytes that this computer keeps of an applied file, or None without one."""
        fingerprint = None if applied is None else applied.fingerprint
        return None if fingerprint is None else self._store.held.content_of(fingerprint)

    def _place(
        self,
        base: ReceivedFile,
        content: bytes,
        records: Sequence[ReadRecord],
        arrival: dt.datetime | None,
        applied: ReceivedFile | None,
    ) -> int:
        """Give a file that passed its check its place in the history; return its new records."""
        fingerprint = base.fingerprint or Fingerprint("")
        carrier, stamps = first_line_of(content).key, last_line_of(content).stamps
        if applied is not None and not _earlier(arrival, applied):
            self._keep_copy(base, content, arrival, applied)
            return 0
        if arrival is None and base.key is not None:
            # The author's next file carries the stamps of a file that went up without two
            # (D-597). When that next file reached this computer first, its record has already
            # arrived, so the file counts from those stamps, as on a computer that read the two
            # files in order.
            arrival = self._carried_arrival(fingerprint, base.key)
        alone = None if arrival is not None else lone_stamp(self._stamps, fingerprint, stamps)
        if alone is not None:
            # A file with one valid stamp counts provisionally from it, marked stamp pending,
            # until the second stamp moves it to the later of the two (UC-10 E11.2, D-694).
            fresh = self._settle(
                replace(base, content=content), records, alone, mark=Dating.ONE_STAMP
            )
            return fresh + self._release_stamped([read.record for read in records], carrier)
        if arrival is None:
            # A file without stamps counts provisionally from its time in the store (UC-10
            # E11.1), so it holds its place in its series, and the next file is checked against it
            # at once. The withdrawal comes before the row that waits, as in _settle: a power cut
            # leaves this file unread, and the next exchange judges it again (D-577, D-581).
            self._check_successor(base)
            self._store.note_file(
                replace(
                    base, state=FileState.WAITING_FOR_STAMPS, reason=_NO_STAMPS, content=content
                )
            )
            return 0
        # A copy whose stamps give an earlier arrival than the applied file takes its place, so
        # every computer counts the copy with the earliest stamp, whichever it read first
        # (D-601, UC-10 E17.1).
        replaced = None
        if applied is not None:
            replaced = replace(
                applied, state=FileState.REJECTED, reason=_STAMPS_CHANGED, arrived_at=arrival
            )
        fresh = self._settle(replace(base, content=content), records, arrival, replaced)
        return fresh + self._release_stamped([read.record for read in records], carrier)

    def _refusal_of(self, checked: Checked, stamps: Sequence[str], content: bytes) -> str | None:
        """Give why a file that the Rust check read fails, or None when it passes."""
        if not checked.accepted or checked.fingerprint is None:
            return checked.reason
        # A record whose line no longer matches its signed fingerprint makes the whole file an
        # edited one: no record of it applies (UC-10 E13, D-267). A line without its body is the
        # one change that may count, because a coordinator's act may have taken the body (D-953).
        # The act may arrive after the copy, so the file then waits for it (``_judge_blanked``).
        if not all(checked.records_match) and not (
            self._blankings is not None and _only_blanked(checked, content)
        ):
            return _EDITED
        if forged_stamps(self._stamps, checked.fingerprint, stamps):
            return _FORGED_STAMP
        return None

    def _keep_copy(
        self,
        copy: ReceivedFile,
        content: bytes,
        arrival: dt.datetime | None,
        applied: ReceivedFile,
    ) -> None:
        """Keep a copy of an applied file, which adds nothing (UC-10 E16, E17, D-601).

        A copy whose stamps give the same arrival is the same file sent again, marked repeated.
        Any other copy lost its stamps or carries later ones, so that its records would count
        from a later time, and stays marked rejected.
        """
        same = arrival == applied.arrived_at
        if arrival is None:
            # A file that went up without two stamps counts once its author's next file carries
            # them (D-597), so a copy without stamps may hold the very bytes of the applied file.
            # The bytes decide, as they do for a copy that waited beside that file, so every
            # computer marks the copy alike, whether it saw the copy before the stamps or after.
            # A repair uploads such a file again, and the held bytes show it the same (D-267).
            same = self._same_bytes(content, applied)
        self._store.note_file(
            replace(
                copy,
                state=FileState.REPEATED if same else FileState.REJECTED,
                reason=_REPEATED if same else _STAMPS_CHANGED,
                arrived_at=applied.arrived_at,
            )
        )

    def _carried_arrival(self, fingerprint: Fingerprint, key: ComputerKeyId) -> dt.datetime | None:
        for stamps in self._store.carried_stamps(fingerprint, key):
            arrival = arrival_of(self._stamps, fingerprint, stamps)
            if arrival is not None:
                return arrival
        return None

    def _same_bytes(self, content: bytes, applied: ReceivedFile) -> bool:
        fingerprint = applied.fingerprint
        held = None if fingerprint is None else self._store.held.content_of(fingerprint)
        if held is not None:
            return held == content
        try:
            return self._cloud.read_file(applied.path) == content
        except StoredFileMissingError:
            # A file accepted before PACHA kept its bytes, and since lost, leaves no bytes to
            # compare, so the copy stays rejected as one whose stamps were removed (UC-10 E16).
            return False

    def _settle(
        self,
        file: ReceivedFile,
        records: Sequence[ReadRecord],
        arrival: dt.datetime,
        replaced: ReceivedFile | None = None,
        mark: Dating | None = None,
    ) -> int:
        """Settle a file whose content it carries, and mark each other copy that waits."""
        # The next file of the series is withdrawn before this file counts. A power cut between
        # the two leaves this file uncounted, so the next exchange judges it again and finds the
        # next file already rejected; the other order would leave that file counting (D-577).
        self._check_successor(file)
        fresh = self._store.settle(file, records, arrival, replaced, mark)
        # Each other copy that waits for stamps adds nothing now: one with the same bytes is the
        # same file sent twice, and one with other bytes had its stamps removed (UC-10 E16, E17).
        for copy in self._store.waiting_with(file.fingerprint or Fingerprint("")):
            if copy.path != file.path:
                same = copy.content == file.content
                self._store.note_file(
                    replace(
                        copy,
                        state=FileState.REPEATED if same else FileState.REJECTED,
                        reason=_REPEATED if same else _STAMPS_CHANGED,
                        arrived_at=arrival,
                        content=None,
                    )
                )
        return fresh

    def _check_successor(self, file: ReceivedFile) -> None:
        """Check the next file of the series against this one, when it passed without it.

        The next file names the fingerprint of this one in its signed first line, and the check
        skipped that rule while this file was missing (UC-10 E14.2, D-581). Three events start the
        check: this file is accepted, it arrives waiting for its stamps, or it arrives waiting for
        the act on a blanked record. A file that waits already holds its place in the series
        (UC-10 E11.1, V7.5). The Rust check runs again with this file's fingerprint, so the rule
        exists once (D-1046). A next file that fails it is rejected, as on a computer that read the
        two files in order: an accepted one with its records withdrawn, one that waits for its
        stamps with the witnesses that it carries (D-908), and one that waits for an act before
        any record of it counted.
        """
        for successor in self._store.successors_of(file):
            if successor.fingerprint is None or successor.key is None:
                continue
            # The row of a file that waits keeps its bytes, and the held files keep the others'.
            waiting = successor.state is not FileState.ACCEPTED
            content = (
                successor.content if waiting else self._store.held.content_of(successor.fingerprint)
            )
            public_key = self._keys.public_key_of(successor.key)
            if content is None or public_key is None:
                continue
            checked = self._readers.check(content, public_key, file.fingerprint)
            if checked.reason is None:
                continue
            if waiting:
                rejected = replace(
                    successor, state=FileState.REJECTED, reason=checked.reason, content=None
                )
                self._store.note_file(rejected)
            else:
                self._store.withdraw(successor, checked.reason)

    def _previous(self, file: ReceivedFile) -> Fingerprint | None:
        if file.key is None or file.folder is None or file.number is None:
            return None
        return self._store.previous_in_series(file.key, file.folder, file.number)

    def _release_stamped(self, records: Sequence[Record], carrier: ComputerKeyId) -> int:
        """Apply the waiting files of the carrier's key whose stamps these records carry (D-597).

        The carrier is the key that signed the file of the records. Anyone may ask a notary to
        stamp any fingerprint and may name any key in an envelope, so only the key that signed
        the carrying file releases a file, and every computer then dates the file alike.
        """
        fresh = 0
        for record in records:
            if record.type != FILE_STAMPS:
                continue
            fingerprint = record.body.get("file")
            stamps = record.body.get("stamps")
            if not isinstance(fingerprint, str) or not isinstance(stamps, list):
                continue
            texts = [text for text in stamps if isinstance(text, str)]
            arrival = arrival_of(self._stamps, Fingerprint(fingerprint), texts)
            if arrival is None:
                continue
            # Only the author's computer may carry the stamps of its own file, in a file that its
            # key signed (D-597); another key's file names a file that its writer did not write.
            # The first copy applies, and settling it marks every other copy.
            copies = [
                waiting
                for waiting in self._store.waiting_with(Fingerprint(fingerprint))
                if waiting.key == carrier and waiting.content is not None
            ]
            if copies and copies[0].content is not None:
                fresh += self._release(copies[0], copies[0].content, arrival)
            counted = self._store.accepted_with(Fingerprint(fingerprint))
            if counted is not None and counted.key == carrier and counted.provisional is not None:
                # The two stamps prove the arrival. A witness's earlier time stays, since the
                # stamps only confirm it, and a lone stamp gives way to the later of the two
                # (UC-10 E11.2, E11.3, D-908).
                proven = arrival
                if counted.provisional is Dating.WITNESSED and counted.arrived_at is not None:
                    proven = earliest_proof(arrival, [counted.arrived_at])
                fresh += self._move(counted, proven, _witness_mark(proven, arrival))
        return fresh

    def _release(
        self,
        waiting: ReceivedFile,
        content: bytes,
        arrival: dt.datetime,
        mark: Dating | None = None,
    ) -> int:
        # The check runs again over the stored lines, since the records' verdicts come from it
        # and a waiting file kept only its bytes. The file's own key checks it, as at its
        # first sight.
        public_key = None if waiting.key is None else self._keys.public_key_of(waiting.key)
        if public_key is None:
            return 0
        checked = self._readers.check(content, public_key, self._previous(waiting))
        if not checked.accepted:
            # The file passed at its first sight, so only a predecessor that arrived since can
            # refuse it. A computer that read that predecessor first rejected the file with the
            # same reason, so this one rejects it too, and every computer keeps one state for
            # the file whatever order it listed the files in (UC-10 E14.2, D-585, D-694).
            self._store.note_file(
                replace(waiting, state=FileState.REJECTED, reason=checked.reason, content=None)
            )
            return 0
        records = _listed_records_of(content)
        return self._settle(replace(waiting, content=content), records, arrival, mark=mark)


@dataclass(frozen=True, slots=True)
class _Parts:
    first: FirstLine
    last: LastLine

    @classmethod
    def read(cls, content: bytes) -> "_Parts":
        """Read the signed first line and the last line, which place the file and date it.

        Args:
            content: The whole file.

        Returns:
            The first line and the last line.

        Raises:
            ValueError: When the file is no record file.
        """
        return cls(first_line_of(content), last_line_of(content))


def _only_blanked(checked: Checked, content: bytes) -> bool:
    """Tell whether each line that fails its fingerprint is a record without its body."""
    pairs = zip(checked.records_match, listed_lines_of(content), strict=True)
    return all(matches or line.is_blanked for matches, line in pairs)


def _lost_texts(content: bytes, records: Sequence[ReadRecord], held: bytes | None) -> bool:
    """Tell whether a copy lacks the body of a record that the held copy, if any, still has."""
    if held is None:
        # The records of the content were read already, and a second reading of each one would
        # take a tenth of a first exchange's time (QA-4).
        return any(read.blanked for read in records)
    return bool(blanked_beyond(content, held))


def _listed_records_of(content: bytes) -> list[ReadRecord]:
    """Read a file's records, each with the fingerprint that its author signed for it.

    A blanked line no longer gives that fingerprint, so the file's signed list does (D-953).
    """
    return [ReadRecord.of(line) for line in listed_lines_of(content)]


def _records_in(content: bytes) -> list[Record]:
    """Read the records of a file that no check passed yet, none from a file that does not read."""
    try:
        return [decode_record(line) for line in record_lines_of(content)]
    except ValueError:
        return []


def _witness_mark(proven: dt.datetime, stamped: dt.datetime) -> Dating | None:
    # A witness earlier than the two stamps dates the file, and the mark lets each exchange
    # check that witness again, so the file falls back to its stamps once the witness goes
    # (D-908, D-694).
    return Dating.WITNESS_BEFORE_STAMPS if proven < stamped else None


def _earlier(arrival: dt.datetime | None, applied: ReceivedFile) -> bool:
    return arrival is not None and applied.arrived_at is not None and arrival < applied.arrived_at


def _shared_last(folders: Sequence[SharedFolder]) -> list[SharedFolder]:
    """Order the folders of a turn's listing so that the shared folder comes last.

    An answer to a restricted field goes up after the restriction, which lies in the shared folder
    (``answer_moves``). Both may go up while the turn lists the folders. A shared folder listed
    first would then show no restriction beside an answer that the next folder shows, and a
    coordinator's computer would copy the answer to people whom the restriction shuts out (QA-0).
    """
    return sorted(folders, key=lambda each: each.folder == SHARED_FOLDER)


def _misplacement(path: str, folder: str) -> str | None:
    # The path that a listing gives starts with the folder's name, which every computer shares, so
    # a file that lies where its first line says passes on each of them (D-581, D-582).
    return None if folder_of_path(path) == folder else OTHER_FOLDER


def _unreadable(error: ValueError) -> str:
    if isinstance(error, UnicodeDecodeError):
        return _NOT_UTF8
    return f"the file does not read as a record file: {error}".splitlines()[0]
