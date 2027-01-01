"""The upload of a card's files to the cloud store, once the card's import finishes (D-574).

An exchange that carries media uploads the files of every card that this computer's person
imported, whose import finished and whose files this computer holds. The upload reads only the
cards that a record of Media named since it last read them (``card_changes``), so the exchange
of a season whose files are all up reads no medium (D-379, QA-6). Each card becomes one task
in the list of background work, counted in files (UC-50). The files keep the organisation's
layout: one folder per card, and inside it each file at the path the camera gave it (D-227),
under the folder «media» of the shared folder. A photo that carries GPS sends its original to
the coordinators' folder and its copy without tags to the shared folder (D-881). A card whose
upload the person cancelled or dismissed waits until Media's record of her restart arrives
(``transfer_restarts``); the restarted run goes on with the same task and skips the files
already up (UC-50 V4.2, V5).

The files go up on a thread of their own, so the core's thread keeps answering the window and
exchanging records meanwhile (D-575, D-379, D-1059). That thread reads files and calls the store
only; every write to the module's file and to the list of background work returns to the core's
thread as a step, because Python's sqlite3 lets a connection serve only that thread.

After each write, PACHA compares the file's digest with the hash that the storage reports:
SHA-256, SHA-1 or MD5 on Google Drive, QuickXorHash on OneDrive (D-584). Only a file whose
every copy matches is noted as uploaded, in the module's own file. An upload that stops halfway
therefore resumes at the next exchange, and a file that already lies in the store with the
right hash is noted without a second write. A file that fails its check three times goes up no
more until the card's upload starts again (``failed_uploads``; UC-10 E29). The person's retry or
restart starts it again, and so does an update of PACHA that emptied the list.

Once every medium that the person imported of a card is noted, the upload writes a
``CardUpload`` record, which the next record file carries (UC-10 V3.2). A coordinator's computer
looks for a missing or altered medium of the card only after that record (UC-10 E20.1). A
retained file that Media's view holds back is not sent, and the card's record waits for it.
"""

import datetime as dt
import hashlib
import json
import logging
import threading
from collections.abc import Callable, Collection, Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from enum import Enum, StrEnum, auto
from functools import partial
from typing import Final, Protocol, Self
from uuid import UUID

import pacha_loops

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import FolderKind, TaskKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, MediaId, PersonId, RecordId, TaskId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import CardFiles, MediumFile
from pacha.shared_kernel.work import BackgroundWork, TaskProgress, ThreadApart, WorkApart
from pacha.synchronisation.card_changes import ChangedCards
from pacha.synchronisation.domain import CardUpload
from pacha.synchronisation.failed_uploads import FailedUploads
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    HashKind,
    ProviderHashes,
    StoredFileMissingError,
)
from pacha.synchronisation.records import RecordMaker

MEDIA_FOLDER: Final = "media"
"""The folder of the shared and the coordinators' folder that holds the card folders.

A card folder sits one level down, so a card named like a folder of PACHA's own, such as
«records», never mixes its files with the record files.
"""

UPLOAD_WORK: Final = "media upload"
"""The name of the upload's work apart; one upload runs at a time on each computer."""

PROVIDER_HASH_ORDER: Final = (HashKind.SHA256, HashKind.QUICK_XOR, HashKind.SHA1, HashKind.MD5)
"""The storage hashes that a check reads, strongest first.

Google Drive computes SHA-256, SHA-1 and MD5, and OneDrive QuickXorHash alone (D-584). A
storage that computes several is checked by the strongest, as Media checks a cloud backup.
"""

_LOG: Final = logging.getLogger(__name__)

SharedCopyMaker = Callable[[bytes], bytes | None]
"""Writes the copy without tags of a photo that carries GPS, or gives None for no copy.

Media's import keeps the fingerprint of that copy, and the upload must write the same bytes,
so the core hands over Media's own function (D-881). A module never imports another (C14 of
D-1066), so the function enters through this type.
"""


class MediaFiles(Protocol):
    """The card files that Media's import kept, which Media's view gives (D-1038, D-1057)."""

    def finished_cards(self, person: PersonId, among: Collection[CardId]) -> list[CardFiles]:
        """Give the cards among some whose import finished, each with a person's media.

        Args:
            person: The person whose imports the upload sends.
            among: The cards to read.
        """

    def holds_card_folder(self, medium: MediumFile) -> bool:
        """Tell whether this computer's local store keeps the folder of a medium's card.

        Args:
            medium: A medium of the card.
        """

    def holds_file(self, medium: MediumFile) -> bool:
        """Tell whether this computer's local store keeps a medium's file; reads no database.

        Args:
            medium: The medium.
        """

    def local_content(self, medium: MediumFile) -> bytes | None:
        """Read the bytes of a medium's file from this computer's local store, or give None.

        The upload's own thread calls it, so it reads the local store and no database.

        Args:
            medium: The medium.
        """


class CardUploads(Protocol):
    """Writes the record that every medium this computer imported of a card is in the store."""

    def write(self, card: CardId, author: PersonId) -> None:
        """Write the card's ``CardUpload`` record, which the next record file carries.

        Args:
            card: The card whose imported media all lie in the cloud store.
            author: The person whose import the upload sent.
        """


@dataclass(frozen=True, slots=True)
class OutboxCardUploads(CardUploads):
    """Writes each ``CardUpload`` record to the outbox, then hands it to the bus.

    Attributes:
        maker: Makes the record with this computer's key and the trusted clock (D-371).
        outbox: The outbox, which the next exchange sends.
        bus: The bus, which hands the record to the modules that react to it (D-1056).
    """

    maker: RecordMaker
    outbox: RecordOutbox
    bus: RecordBus

    def write(self, card: CardId, author: PersonId) -> None:
        """Write the card's record to the outbox, then hand it to the bus.

        Args:
            card: The card whose imported media all lie in the cloud store.
            author: The person whose import the upload sent.
        """
        record = CardUpload(card).record_of(self.maker, author)
        self.outbox.append(record)
        # The record reaches the subscribers only after the outbox holds it, so a row that a
        # subscriber writes from it always has its record on disk (D-577).
        self.bus.hand_on_waiting([record])


@dataclass(frozen=True, slots=True)
class FileDigests:
    """The four digests of a file's bytes, which the Rust loop computes in one pass (D-1046).

    Attributes:
        sha256: SHA-256, 32 bytes; it is the medium's fingerprint.
        sha1: SHA-1, 20 bytes.
        md5: MD5, 16 bytes.
        quick_xor: OneDrive's QuickXorHash, 20 bytes.
    """

    sha256: bytes
    sha1: bytes
    md5: bytes
    quick_xor: bytes

    @classmethod
    def of(cls, content: bytes) -> Self:
        """Compute the digests of a file.

        Args:
            content: The file's bytes.

        Returns:
            The digests.
        """
        sha256, sha1, md5, quick_xor = pacha_loops.digest_media(content)
        return cls(sha256=sha256, sha1=sha1, md5=md5, quick_xor=quick_xor)

    def hex_of(self, kind: HashKind) -> str:
        """Give one digest in lower-case hexadecimal, the form rclone reports.

        Args:
            kind: The hash.

        Returns:
            The digest, such as 64 hexadecimal digits for SHA-256.
        """
        digest = {
            HashKind.SHA256: self.sha256,
            HashKind.QUICK_XOR: self.quick_xor,
            HashKind.SHA1: self.sha1,
            HashKind.MD5: self.md5,
        }[kind]
        return digest.hex()


def strongest_hash(offered: Collection[HashKind]) -> HashKind | None:
    """Pick the hash that checks a storage's files, the strongest that the storage computes.

    Args:
        offered: The hashes that the storage computes.

    Returns:
        The hash, or None for a storage that computes none, whose files are read back instead.
    """
    return next((kind for kind in PROVIDER_HASH_ORDER if kind in offered), None)


def matches_reported_hash(digests: FileDigests, kind: HashKind, reported: str | None) -> bool:
    """Tell whether the hash that a storage reports for a file equals the file's own digest.

    Args:
        digests: The digests of the bytes that PACHA sent.
        kind: The hash that the storage reported.
        reported: The storage's hash in hexadecimal, in either case, or None when it gave none.

    Returns:
        True only when both hashes are equal; a missing hash never matches (D-584).
    """
    return reported is not None and reported.strip().lower() == digests.hex_of(kind)


class UploadTaskState(StrEnum):
    """Why a card's upload did not finish, which the table ``upload_task`` keeps."""

    RUNNING = "Running"
    """Its files go up, or PACHA stopped first; the next run goes on with the same task."""

    FAILED = "Failed"
    """The store stopped answering or a file failed; the next run sends the files that may go up."""

    CANCELLED = "Cancelled"
    """The person cancelled it, so its files wait for her restart (UC-50 V1.2, V5; D-575)."""

    RESTARTED = "Restarted"
    """The person started it again, so the next run goes on with its task (UC-50 V5.2).

    The list shows the task cancelled until that run resumes it, since only the module that
    runs a task reports on it (D-1059).
    """


class UploadedMedia:
    """The media that this computer found in the cloud store with the right hash.

    The table ``uploaded_medium`` of the module's file keeps one row per such medium. No record
    gives the row, because only the computer that holds a card's files uploads them, so no
    replay clears it (D-1057).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def uploaded(self) -> set[MediaId]:
        """Give every medium noted as uploaded.

        Returns:
            The media.
        """
        rows = self._own.connection.execute("SELECT medium FROM uploaded_medium").fetchall()
        return {MediaId(UUID(str(medium))) for (medium,) in rows}

    def all_uploaded(self, media: Collection[MediaId]) -> bool:
        """Tell whether every one of some media is noted as uploaded.

        Args:
            media: The media, such as every medium of one card.

        Returns:
            True when the module's file notes each of them.
        """
        return len(self.uploaded_among(media)) == len(set(media))

    def uploaded_among(self, media: Iterable[MediaId]) -> set[MediaId]:
        """Give the media among some that are noted as uploaded.

        Args:
            media: The media to look for, such as the files of one card.

        Returns:
            The noted media among them.
        """
        named = json.dumps([str(medium) for medium in media])
        rows = self._own.connection.execute(
            "SELECT medium FROM uploaded_medium WHERE medium IN (SELECT value FROM json_each(?))",
            (named,),
        ).fetchall()
        return {MediaId(UUID(str(medium))) for (medium,) in rows}

    def note(self, medium: MediaId, checked_at: dt.datetime) -> None:
        """Note a medium whose every copy matched its hash in the store; a repeat changes nothing.

        Args:
            medium: The medium.
            checked_at: The trusted time of the check (D-371).
        """
        with self._own.connection:
            self._own.connection.execute(
                "INSERT INTO uploaded_medium (medium, checked_at) VALUES (?, ?)"
                " ON CONFLICT (medium) DO NOTHING",
                (str(medium), checked_at.isoformat()),
            )


class UploadTasks:
    """The task of each card whose upload did not finish, kept in the module's own file.

    The list of background work keeps the task itself (D-1059); this table ties the card to it.
    The next run therefore goes on with the same task after a stop or a store error, so a card
    keeps one task, and a cancelled card waits for its restart (UC-50 V1.2, V5; D-936).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def task_of(self, card: CardId) -> TaskId | None:
        """Give the task of a card whose upload did not finish, or None.

        Args:
            card: The card.

        Returns:
            The task, or None when the card has none kept.
        """
        row = self._own.connection.execute(
            "SELECT task FROM upload_task WHERE card = ?", (str(card),)
        ).fetchone()
        return None if row is None else TaskId(UUID(str(row[0])))

    def cancelled(self) -> set[CardId]:
        """Give the cards whose person cancelled their upload.

        Returns:
            The cards, which wait for her restart.
        """
        rows = self._own.connection.execute(
            "SELECT card FROM upload_task WHERE state = ?", (UploadTaskState.CANCELLED.value,)
        ).fetchall()
        return {CardId(UUID(str(card))) for (card,) in rows}

    def failed(self) -> dict[CardId, TaskId]:
        """Give the cards whose upload ended as failed, each with its task.

        Returns:
            The cards. The list shows such a task as failed until its person retries it.
        """
        rows = self._own.connection.execute(
            "SELECT card, task FROM upload_task WHERE state = ?", (UploadTaskState.FAILED.value,)
        ).fetchall()
        return {CardId(UUID(str(card))): TaskId(UUID(str(task))) for card, task in rows}

    def restarted(self) -> set[CardId]:
        """Give the cards whose person started their cancelled or dismissed upload again.

        Returns:
            The cards, which the next run takes whatever the list still shows.
        """
        rows = self._own.connection.execute(
            "SELECT card FROM upload_task WHERE state = ?", (UploadTaskState.RESTARTED.value,)
        ).fetchall()
        return {CardId(UUID(str(card))) for (card,) in rows}

    def restart(self, task: TaskId, restart: ArrivalKey) -> CardId | None:
        """Start a cancelled or dismissed card's upload again, once per record of a restart.

        The row keeps the arrival key of the last restart that it took. A restart that arrived
        no later than that one changes nothing, so a replay of the records keeps a card
        cancelled when the person cancelled it again after the restart (C52 of D-1079,
        D-1091). The caller commits, as the bus does around a handler.

        Args:
            task: The task that the restart names.
            restart: The arrival key of the restart's record.

        Returns:
            The card whose upload starts again, or None when no card has the task or the
            restart arrived no later than the last one that the row took.
        """
        row = self._own.connection.execute(
            "SELECT card, restart_stamp, restart_record FROM upload_task WHERE task = ?",
            (str(task),),
        ).fetchone()
        if row is None:
            return None
        if row[1] is not None and row[2] is not None:
            taken = ArrivalKey(dt.datetime.fromisoformat(str(row[1])), RecordId(UUID(str(row[2]))))
            if restart <= taken:
                return None
        # P3 of restart_photo_transfer lets the person restart only a task that the list shows
        # cancelled. A cancel leaves the row Cancelled, while a dismissal keeps the row that
        # the failure or the interruption left, Failed or Running (UC-50 V4.2). The next run
        # holds a card whose task the list shows cancelled, so the restart marks the row
        # Restarted whatever its state.
        self._own.connection.execute(
            "UPDATE upload_task SET state = ?, restart_stamp = ?, restart_record = ?"
            " WHERE task = ?",
            (
                UploadTaskState.RESTARTED.value,
                restart.stamp.isoformat(),
                str(restart.record),
                str(task),
            ),
        )
        return CardId(UUID(str(row[0])))

    def keep(self, card: CardId, task: TaskId, state: UploadTaskState) -> None:
        """Keep a card's task and why its upload did not finish.

        Args:
            card: The card.
            task: Its task in the list of background work.
            state: Why the upload did not finish.
        """
        with self._own.connection:
            self._own.connection.execute(
                "INSERT INTO upload_task (card, task, state) VALUES (?, ?, ?)"
                " ON CONFLICT (card) DO UPDATE SET task = excluded.task, state = excluded.state",
                (str(card), str(task), state.value),
            )

    def drop(self, card: CardId) -> None:
        """Forget a card's task once every waiting file of the card went up.

        Args:
            card: The card.
        """
        with self._own.connection:
            self._own.connection.execute("DELETE FROM upload_task WHERE card = ?", (str(card),))


@dataclass(frozen=True, slots=True)
class _Copy:
    """One file to place in the store: its card folder, its path, its bytes and their digests."""

    card_folder: str
    path: str
    content: bytes
    digests: FileDigests


@dataclass(frozen=True, slots=True)
class UploadParts:
    """The parts that the upload uses beyond Synchronisation's, which the core's start hands over.

    Attributes:
        media: Media's view of the files that its imports kept (D-1038).
        shared_copy_of: Media's writer of the copy without tags (D-881).
        apart: The threads of long work, on which the files go up (D-1059).
    """

    media: MediaFiles
    shared_copy_of: SharedCopyMaker
    apart: WorkApart


@dataclass(eq=False)
class _Card:  # pylint: disable=too-many-instance-attributes  # One field per count of a card's run.
    """One card of a run: its waiting files, and how its task went so far.

    The upload's thread reads ``card`` and ``files`` and watches ``cancelled``; every other
    field changes only on the core's thread. ``read_with`` is the record that named the card
    when the run read it, so a later record keeps the card for the next run. ``media`` holds
    every medium of the card that the person imported, so a file that this computer lacks
    still holds the card's record back. ``files`` gives each file the tries it has left, and
    ``stopped`` holds the files that PACHA sends no more (UC-10 E29). ``awaits_held_back_file`` is
    True while a held-back file of the card is not in the store.
    """

    card: CardId
    files: Mapping[MediumFile, int]
    read_with: RecordId
    media: tuple[MediaId, ...]
    stopped: list[MediumFile]
    awaits_held_back_file: bool = False
    restarted: bool = False
    cancelled: threading.Event = field(default_factory=threading.Event)
    progress: TaskProgress | None = None
    done_before: int = 0
    matched: int = 0
    kept_back: int = 0


class MediaUpload:  # pylint: disable=too-many-instance-attributes  # One field per service it uses.
    """Uploads the files of the cards whose import finished, and checks each by its hash."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The upload uses each service once.
        self,
        *,
        parts: UploadParts,
        cloud: CloudStore,
        hashes: ProviderHashes,
        folders: Mapping[FolderKind, str],
        own: OwnFile,
        work: BackgroundWork,
        clock: TrustedClock,
        records: CardUploads,
        failures: FailedUploads,
    ) -> None:
        """Set the upload over its services.

        Args:
            parts: Media's view, Media's writer of shared copies and the threads of long work.
            cloud: The cloud store's files (D-263).
            hashes: The hashes that the storage computes (D-584).
            folders: The name of each folder of the organisation, by kind (D-354).
            own: The module's own file, which keeps the media found in the store and the task
                of each card whose upload did not finish.
            work: The list of background work, kept by the Desktop shell (D-1059).
            clock: The trusted clock (D-371).
            records: Writes the record of each card whose imported media all lie in the store
                (UC-10 V3.2).
            failures: Counts each file's failed checks and stops a file at the third (E29).
        """
        self._parts = parts
        self._cloud = cloud
        self._hashes = hashes
        self._folders = folders
        self._uploaded = UploadedMedia(own)
        self._tasks = UploadTasks(own)
        self._changes = ChangedCards(own)
        self._work = work
        self._clock = clock
        self._records = records
        self._failures = failures

    def upload_waiting(self, person: PersonId) -> bool:
        """Start uploading each card's waiting files, one card after the other, apart.

        The run reads only the cards that a record named since the last read, and lists a
        card's task only when its thread reaches the card. A file waits when this computer's
        local store lacks it, as on a second computer of the person, so a card with no file
        here lists no task. A card whose task the person cancelled or dismissed waits for her
        restart.

        Args:
            person: The person of this computer, whose imports the run sends and who sees each
                card's task in her list.

        Returns:
            True when a run started; False when nothing waits or a run still goes on.
        """
        # A run in progress notes its files as they go up, so the waiting files are read only
        # once it ended, and a long upload costs each later exchange no read of the disk.
        if self._parts.apart.runs(UPLOAD_WORK):
            return False
        cards = self._waiting_cards(person)
        if not cards:
            return False
        return self._parts.apart.run_apart(UPLOAD_WORK, partial(self._send, person, cards))

    def _waiting_cards(self, person: PersonId) -> list[_Card]:
        noted = self._changes.noted()
        held = self._tasks.cancelled()
        restarted = self._tasks.restarted()
        # The list still shows a restarted card's task cancelled, so no look at the list holds
        # that card; the task's resume runs it again (UC-50 V5.2).
        held_now = self._cancelled_between_runs(noted.keys() - held - restarted)
        # A card held before this run is read again only after her restart, so when a record
        # names it meanwhile, the run neither reads it nor writes a second CardUpload record.
        to_read = noted.keys() - held
        if not to_read:
            return []
        started_again = restarted | self._retried()
        cards: list[_Card] = []
        for finished in self._parts.media.finished_cards(person, to_read):
            media = tuple(medium.medium for medium in finished.files)
            if finished.card in held_now:
                # A card held at this run may have all its media up already, when PACHA's
                # closing dropped the end of the run that sent its last file. Its record goes
                # out now, and its task stays cancelled until her restart (UC-10 V3.2, UC-50 V5).
                if self._uploaded.all_uploaded(media):
                    self._records.write(finished.card, person)
                continue
            if finished.card in started_again or self._tasks.task_of(finished.card) is None:
                # Each stopped file of a card whose upload starts again gets three new tries
                # (UC-50 E1.2, V2, V5). A card without a task never sent a file: any count under
                # its paths comes from a discarded card of the same name.
                self._failures.forget(medium.store_path for medium in finished.files)
            files, stopped = self._waiting_files(finished.files)
            if files:
                cards.append(
                    _Card(
                        finished.card,
                        files,
                        noted[finished.card],
                        media,
                        stopped,
                        awaits_held_back_file=self._awaits_held_back_file(finished.files),
                        restarted=finished.card in restarted,
                    )
                )
                continue
            if stopped:
                # The card stays noted, so a later run finds her retry or her restart.
                self._end_as_failed(finished.card, len(stopped))
                continue
            self._end_if_up(person, finished.card, finished.files)
            # Nothing of the card waits here, so the next exchange reads the card again only
            # after a record names it again. A card that awaits a held-back file stays noted: the
            # record that frees the file may arrive while a run has the card, whose end would
            # forget it.
            if not self._awaits_held_back_file(finished.files):
                self._changes.clear(finished.card, noted[finished.card])
        # Each hold comes after the card's record, so a stop between the two writes the record
        # again at the next run instead of losing it (D-577).
        for card, kept in held_now.items():
            self._hold(card, kept)
        return cards

    def _cancelled_between_runs(self, cards: Iterable[CardId]) -> dict[CardId, TaskId]:
        # A task that the person cancelled or dismissed while no run held its card stops
        # before any of its files goes up, and waits for her restart (UC-50 V4.2, V5).
        tasks: dict[CardId, TaskId] = {}
        for card in cards:
            kept = self._tasks.task_of(card)
            if kept is not None and self._work.is_cancelled(kept):
                tasks[card] = kept
        return tasks

    def _retried(self) -> set[CardId]:
        # A retry writes no record and calls no module, so the upload learns of it from the list: a
        # task that the upload ended as failed shows failed no more (UC-50 V2). A task that the
        # list lost counts as retried too. An update of PACHA may empty the list, and nobody can
        # retry the lost task, so its photos would stay on this computer for good (S2 of D-1061,
        # QA-9). A dismissed task shows cancelled, and both callers hold its card before they ask.
        failed = self._tasks.failed()
        return {card for card, task in failed.items() if not self._work.is_failed(task)}

    def _end_as_failed(self, card: CardId, stopped: int) -> None:
        # PACHA's closing dropped the end of the run whose last file stopped, so the list still
        # shows the task running. Without this end, the task would run for good and offer no
        # retry (UC-50 E1.2). A task that already ended as failed needs nothing.
        kept = self._tasks.task_of(card)
        if kept is None or card in self._tasks.failed():
            return
        with suppress(LookupError):
            self._work.resume(kept).fail(_failed_files(0, stopped))
        self._tasks.keep(card, kept, UploadTaskState.FAILED)

    def _awaits_held_back_file(self, files: tuple[MediumFile, ...]) -> bool:
        # One that went up before its mark or the other medium is in the store already.
        held = [medium.medium for medium in files if medium.held_back]
        return not self._uploaded.all_uploaded(held)

    def _end_if_up(self, person: PersonId, card: CardId, files: tuple[MediumFile, ...]) -> None:
        # A card that keeps its task while all its media lie in the store comes here in one of
        # two ways. PACHA's closing dropped the steps that its run handed back last, which the
        # next run must write (D-1059). Or the person restarted a task that she cancelled or
        # dismissed once its last file was up, so nothing is left to send (UC-50 V5.2). A
        # restarted row no longer tells whether a closing dropped the record of that cancel,
        # so the record goes out again and states nothing new. The end of the task comes with
        # it, and its daily reminder stops (UC-10 V3.2; D-936). A card whose files this
        # computer lacks keeps its task, since its photos are not in the store yet. A task
        # that only a held-back file keeps open ends too, without the card's record.
        kept = self._tasks.task_of(card)
        sendable = [medium.medium for medium in files if not medium.held_back]
        if kept is None or not self._uploaded.all_uploaded(sendable):
            return
        if not self._awaits_held_back_file(files):
            self._records.write(card, person)
        with suppress(LookupError):
            self._work.resume(kept).finish()
        self._tasks.drop(card)

    def _waiting_files(
        self, files: tuple[MediumFile, ...]
    ) -> tuple[dict[MediumFile, int], list[MediumFile]]:
        """Give a card's files not yet in the store.

        Args:
            files: The card's files.

        Returns:
            Each file that goes up, with the tries it has left, and the files that their third
            failed check stopped (UC-10 E29).
        """
        media = self._parts.media
        done = self._uploaded.uploaded_among(medium.medium for medium in files)
        waiting = [medium for medium in files if medium.medium not in done and not medium.held_back]
        # A computer that did not import the card has no folder for it, so one look at the
        # folder spares a look at each of the card's files.
        if not waiting or not media.holds_card_folder(waiting[0]):
            return {}, []
        tries = {
            medium: self._failures.tries_left(medium.store_path)
            for medium in waiting
            if media.holds_file(medium)
        }
        to_send = {medium: left for medium, left in tries.items() if left}
        return to_send, [medium for medium, left in tries.items() if not left]

    # The following methods run on the upload's own thread: they read files and call the store.

    def _send(self, person: PersonId, cards: list[_Card], apart: ThreadApart) -> None:
        card_in_hand: _Card | None = None
        try:
            kind = strongest_hash(self._hashes.offered(self._folders[FolderKind.SHARED_FOLDER]))
            # PACHA's closing stops the run at the next try, in ``_stops``; the later cards'
            # steps that it hands back meanwhile never run, since the closing drops them.
            for card in cards:
                card_in_hand = card
                apart.hand_back(partial(self._begin, person, card))
                if self._send_files(person, card, kind, apart):
                    apart.hand_back(partial(self._ended, person, card))
        except CloudStoreError as error:
            if card_in_hand is None:
                _LOG.warning("the store did not name its hashes: %s", type(error).__name__)
            else:
                apart.hand_back(partial(self._failed, card_in_hand, str(error)))

    def _send_files(
        self, person: PersonId, card: _Card, kind: HashKind | None, apart: ThreadApart
    ) -> bool:
        """Send each file of a card while it has a try left; False when the run stops before."""
        listed = _Listing(self._hashes, kind)
        for medium, tries in card.files.items():
            for _ in range(tries):
                # A cancel or PACHA's closing takes effect before a file or its next try, so each
                # file is whole in the store and checked, or waits (UC-50 E2).
                if _stops(apart, card):
                    return False
                result = self._upload_file(medium, kind, listed)
                # Each result goes back at once, so a connection lost at the next try leaves
                # this failure counted (UC-10 E29).
                apart.hand_back(partial(self._sent, person, card, medium, result))
                if result is not _Result.FAILED_CHECK:
                    break
        return True

    def _upload_file(
        self, medium: MediumFile, kind: HashKind | None, listed: "_Listing"
    ) -> "_Result":
        """Place every copy of one medium in the store, and tell whether each matches its hash."""
        content = self._parts.media.local_content(medium)
        if content is None:
            return _Result.KEPT_BACK
        digests = FileDigests.of(content)
        # A local copy that no longer has the import's fingerprint never goes up, since every
        # computer would then receive a damaged file (D-584).
        if digests.sha256.hex() != medium.fingerprint:
            return _Result.KEPT_BACK
        copies = self._copies_of(medium, content, digests)
        if copies is None:
            return _Result.KEPT_BACK
        whole = all(self._place(copy, kind, listed) for copy in copies)
        return _Result.MATCHED if whole else _Result.FAILED_CHECK

    def _copies_of(
        self, medium: MediumFile, content: bytes, digests: FileDigests
    ) -> tuple[_Copy, ...] | None:
        """Give the copies of a medium for each folder, or None when its shared copy differs."""
        # A retained file goes to the coordinators' folder alone, since every member reads the
        # shared one (UC-10 V7.2, D-956).
        if medium.coordinators_only:
            return (self._copy_in(FolderKind.COORDINATORS_FOLDER, medium, content, digests),)
        shared = self._copy_in(FolderKind.SHARED_FOLDER, medium, content, digests)
        if not medium.carries_gps:
            return (shared,)
        original = self._copy_in(FolderKind.COORDINATORS_FOLDER, medium, content, digests)
        if medium.shared_copy_fingerprint is None:
            # A format without a shared copy keeps its original in the coordinators' folder
            # alone, so no shared file holds the camera's place (D-881, QA-0).
            return (original,)
        copy = self._parts.shared_copy_of(content)
        if copy is None or hashlib.sha256(copy).hexdigest() != medium.shared_copy_fingerprint:
            return None
        return (
            original,
            self._copy_in(FolderKind.SHARED_FOLDER, medium, copy, FileDigests.of(copy)),
        )

    def _copy_in(
        self, folder: FolderKind, medium: MediumFile, content: bytes, digests: FileDigests
    ) -> _Copy:
        # The card folder is the first part of the import's path, since a folder of the store
        # may itself hold a folder named «media» (D-227).
        media = f"{self._folders[folder]}/{MEDIA_FOLDER}"
        card_folder = f"{media}/{medium.store_path.split('/', 1)[0]}"
        return _Copy(card_folder, f"{media}/{medium.store_path}", content, digests)

    def _place(self, copy: _Copy, kind: HashKind | None, listed: "_Listing") -> bool:
        """Write a copy unless the store holds it already, then check it; True when it matches."""
        if self._holds(copy, kind, listed.hash_of(copy)):
            return True
        self._cloud.write_file(copy.path, copy.content)
        reported = None if kind is None else self._hashes.hash_of(copy.path, kind)
        if self._holds(copy, kind, reported):
            listed.note(copy, reported)
            return True
        _LOG.warning("the store's hash of %s does not match the file sent", copy.path)
        return False

    def _holds(self, copy: _Copy, kind: HashKind | None, reported: str | None) -> bool:
        if kind is not None:
            return matches_reported_hash(copy.digests, kind, reported)
        # A storage without hashes is read back and hashed here, as UC-10's main flow does for
        # a network drive that gives no fingerprints.
        try:
            stored = self._cloud.read_file(copy.path)
        except StoredFileMissingError:
            return False
        return hashlib.sha256(stored).digest() == copy.digests.sha256

    # The following steps run on the core's thread, in the order the upload's thread handed
    # them back: they write the module's file and the list of background work.

    def _begin(self, person: PersonId, card: _Card) -> None:
        kept = self._tasks.task_of(card.card)
        cancelled = kept is not None and self._work.is_cancelled(kept)
        if kept is not None and cancelled and not card.restarted:
            # The person cancelled or dismissed the card's task after this run read the card,
            # so the card stops before its next file and waits for her restart (UC-50 V4.2, V5).
            self._hold(card.card, kept)
            card.cancelled.set()
            return
        # The stopped files belong to the card's upload too, so the list shows «5 of 6» for a card
        # whose sixth photo waits for a retry (UC-10 E29, QA-9).
        units = len(card.files) + len(card.stopped)
        if card.stopped and card.card in self._retried():
            # The person retried the task after this run read the card, and the run can no longer
            # take the stopped files. They get their new tries now, so the next run sends them
            # without a second retry (UC-50 V2).
            self._failures.forget(medium.store_path for medium in card.stopped)
            card.kept_back += len(card.stopped)
            card.stopped.clear()
        progress: TaskProgress | None = None
        if kept is not None:
            # A task that the list no longer holds gives the card a task of its own again.
            with suppress(LookupError):
                if cancelled:
                    # The list still shows the task cancelled, and a resume keeps a cancel that
                    # its module has not ended. Her restart's run therefore ends the cancel at
                    # this safe point first, then goes on (UC-50 V5.2; D-570).
                    self._work.resume(kept).stopped()
                progress = self._work.resume(kept)
        if progress is None:
            progress = self._work.start(TaskKind.UPLOAD, person, units)
        else:
            card.done_before = progress.progress.units_done
            progress.set_total(card.done_before + units)
        card.progress = progress
        self._tasks.keep(card.card, progress.task, UploadTaskState.RUNNING)

    def _hold(self, card: CardId, task: TaskId) -> None:
        # A cancel made while no run held the card leaves its task Stopping, since the shell
        # waits for the module's next safe point. Holding the card is that point, so the task
        # ends Cancelled and the list keeps it with its daily reminder (UC-50 E2, main step 2;
        # D-570, D-936). A dismissed task already shows Cancelled and stays so.
        self._work.resume(task).stopped()
        self._tasks.keep(card, task, UploadTaskState.CANCELLED)

    def _sent(self, person: PersonId, card: _Card, medium: MediumFile, result: "_Result") -> None:
        match result:
            case _Result.MATCHED:
                self._uploaded.note(medium.medium, self._clock.now())
                card.matched += 1
            case _Result.KEPT_BACK:
                card.kept_back += 1
            case _Result.FAILED_CHECK:
                self._failures.count(person, medium.store_path, medium.medium)
                if not self._failures.tries_left(medium.store_path):
                    card.stopped.append(medium)
        progress = card.progress
        # A file sent after a cancel is whole and checked, so its note stays, while the
        # stopped task counts nothing more.
        if progress is None:
            return
        # The task counts the files that are up, so a retry goes on from them; each file
        # still asks whether the person cancelled.
        if not progress.advance(card.done_before + card.matched):
            progress.stopped()
            self._tasks.keep(card.card, progress.task, UploadTaskState.CANCELLED)
            card.cancelled.set()
            card.progress = None

    def _ended(self, person: PersonId, card: _Card) -> None:
        progress = card.progress
        if card.kept_back or card.stopped:
            # The card's record waits for the file, so no coordinator's computer looks for a
            # medium that never came (UC-10 E29, E20.1; D-971). The next exchange tries a file
            # whose local copy was damaged again, since the person may restore the copy. A task
            # that the person cancelled meanwhile stays cancelled.
            if progress is not None:
                progress.fail(_failed_files(card.kept_back, len(card.stopped)))
                self._tasks.keep(card.card, progress.task, UploadTaskState.FAILED)
            return
        # A medium that this computer's local store lacks never went up, so it holds the record
        # back (UC-10 V3.2). The record follows the card's last file even when her cancel took
        # effect at that file, since that cancel leaves no medium unsent.
        if self._uploaded.all_uploaded(card.media):
            self._records.write(card.card, person)
        if progress is None:
            # The cancel keeps the task cancelled, listed until her restart (UC-50 V1.2, V5).
            return
        # The record comes before the task's end: a stop between the two writes the record a
        # second time at the next run, which says nothing new, while the other order would
        # lose it (D-577).
        progress.finish()
        self._tasks.drop(card.card)
        if not card.awaits_held_back_file:
            self._changes.clear(card.card, card.read_with)

    def _failed(self, card: _Card, failure: str) -> None:
        progress = card.progress
        if progress is None:
            return
        progress.fail(failure)
        self._tasks.keep(card.card, progress.task, UploadTaskState.FAILED)


class _Result(Enum):
    """What became of one try to send a medium."""

    MATCHED = auto()
    FAILED_CHECK = auto()
    # The local copy no longer has the fingerprint of the import, so it never went up (D-584).
    KEPT_BACK = auto()


def _failed_files(kept_back: int, stopped: int) -> str:
    """Write why a card's task failed, as the list of background work shows it (UC-50 V2)."""
    reasons: list[str] = []
    if kept_back == 1:
        reasons.append("1 file failed its check and goes up again later")
    elif kept_back:
        reasons.append(f"{kept_back} files failed their check and go up again later")
    if stopped == 1:
        reasons.append("1 file failed its check three times and goes up no more")
    elif stopped:
        reasons.append(f"{stopped} files failed their check three times and go up no more")
    return "; ".join(reasons)


def _stops(apart: ThreadApart, card: _Card) -> bool:
    """Tell whether the run stops before a card's next try: PACHA closes or she cancelled."""
    return apart.stopping or card.cancelled.is_set()


class _Listing:
    """The hashes of each card folder's files, listed once per folder and run.

    One listing replaces a question per file, so an upload that resumes after a stop finds the
    files that already lie in the store in one call per folder.
    """

    def __init__(self, hashes: ProviderHashes, kind: HashKind | None) -> None:
        self._hashes = hashes
        self._kind = kind
        self._folders: dict[str, dict[str, str]] = {}

    def hash_of(self, copy: _Copy) -> str | None:
        """Give the hash that the listing of the copy's card folder reports, or None."""
        if self._kind is None:
            return None
        if copy.card_folder not in self._folders:
            self._folders[copy.card_folder] = self._hashes.hashes_under(
                copy.card_folder, self._kind
            )
        return self._folders[copy.card_folder].get(copy.path)

    def note(self, copy: _Copy, reported: str | None) -> None:
        """Keep the hash of a copy that passed its check, so the file's next try skips the copy.

        A photo that carries GPS has two copies, and only the one that failed goes up again.
        """
        if reported is not None:
            self._folders[copy.card_folder][copy.path] = reported
