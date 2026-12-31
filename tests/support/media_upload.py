"""Fakes and builders for the tests of the upload of a card's files (D-574, D-584).

Every card, file and folder is invented. ``medium_file`` makes a card's file as Media's view
gives it, ``FakeMediaFiles`` stands in for that view and counts what it reads, ``note_cards``
notes the cards as Media's records of their files would, ``StoreHashes`` reports the hashes of a
fake store's files as a storage would, ``UploadWork`` lists each task with its counts, and
``CardRecords`` keeps each card whose ``CardUpload`` record the upload wrote.
``InlineApart`` runs the upload's thread on the test's own thread and each step at once, so a
unit test reads every write as soon as the upload returns. ``restart_of`` makes Media's record of
a restarted upload (UC-50 V5).
"""

import datetime as dt
import hashlib
import uuid
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field

from pacha.shared_kernel.enumerations import FolderKind, TaskKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, MediaId, PersonId, RecordId, TaskId
from pacha.shared_kernel.records import Record, new_record_id
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import CardFiles, MediumFile
from pacha.shared_kernel.work import (
    BackgroundWork,
    HardwareUse,
    Progress,
    TaskProgress,
    ThreadApart,
    WorkApart,
)
from pacha.synchronisation.card_changes import ChangedCards
from pacha.synchronisation.failed_uploads import FailedUploads, FailureReports
from pacha.synchronisation.media_upload import (
    CardUploads,
    FileDigests,
    MediaUpload,
    UploadedMedia,
    UploadParts,
    UploadTasks,
)
from pacha.synchronisation.ports import CloudStore, CloudStoreError, HashKind, ProviderHashes
from pacha.synchronisation.transfer_restarts import PHOTO_TRANSFER
from tests.support.clock import START, FakeClock
from tests.support.synchronisation import FakeCloudStore

FOLDERS = {
    FolderKind.SHARED_FOLDER: "PACHA · Ridge Trust/compartida",
    FolderKind.COORDINATORS_FOLDER: "PACHA · Ridge Trust/coordinacion",
}
"""The two folders of an invented organisation (D-354)."""


def medium_file(
    card: CardId, path: str, content: bytes, *, gps: bool = False, shared: bytes | None = None
) -> MediumFile:
    """Describe one card file as Media's view gives it.

    Args:
        card: The card.
        path: The file's path in the local store, such as ``CAM03_R1/DCIM/05150001.JPG``.
        content: The file's bytes, whose SHA-256 is its fingerprint.
        gps: True for a photo that carries GPS.
        shared: The bytes of such a photo's copy without tags, or None for no copy.

    Returns:
        The file.
    """
    return MediumFile(
        medium=MediaId(uuid.uuid4()),
        card=card,
        store_path=path,
        fingerprint=Fingerprint(hashlib.sha256(content).hexdigest()),
        carries_gps=gps,
        shared_copy_fingerprint=None
        if shared is None
        else Fingerprint(hashlib.sha256(shared).hexdigest()),
    )


@dataclass
class FakeMediaFiles:
    """Stands in for Media's view: the files of the imports and their local bytes.

    Attributes:
        files: Every file of the person's imports, in the order added.
        contents: The bytes that the local store holds, by medium.
        unfinished: The cards whose import still runs, which the view leaves out.
        read: How many files the view gave, over every call.
        looked: How many folders and files the upload looked for on the disk.
    """

    files: list[MediumFile] = field(default_factory=list)
    contents: dict[MediaId, bytes] = field(default_factory=dict)
    unfinished: set[CardId] = field(default_factory=set)
    read: int = 0
    looked: int = 0

    def add(self, medium: MediumFile, content: bytes) -> MediumFile:
        """Keep a file with the bytes that the local store holds for it, and give it back."""
        self.files.append(medium)
        self.contents[medium.medium] = content
        return medium

    def finished_cards(self, person: PersonId, among: Collection[CardId]) -> list[CardFiles]:
        """Give the finished cards among some, each with its files, and count the files read."""
        del person  # The view filters by the importer; the fake holds one person's files.
        cards = dict.fromkeys(medium.card for medium in self.files)
        found = [
            CardFiles(
                card=card, files=tuple(medium for medium in self.files if medium.card == card)
            )
            for card in cards
            if card in among and card not in self.unfinished
        ]
        self.read += sum(len(card.files) for card in found)
        return found

    def holds_card_folder(self, medium: MediumFile) -> bool:
        """Tell whether the local store holds any file of the medium's card."""
        self.looked += 1
        return any(kept.card == medium.card and kept.medium in self.contents for kept in self.files)

    def holds_file(self, medium: MediumFile) -> bool:
        """Tell whether the local store holds a file's bytes."""
        self.looked += 1
        return medium.medium in self.contents

    def local_content(self, medium: MediumFile) -> bytes | None:
        """Give a file's local bytes, or None after the test removed them."""
        return self.contents.get(medium.medium)


@dataclass
class StoreHashes(ProviderHashes):
    """Reports the hashes of a fake store's files as a storage computes them.

    Attributes:
        store: The fake store whose files it hashes.
        kinds: The hashes the storage computes, such as QuickXorHash alone for OneDrive.
        wrong: The paths whose hash the storage reports wrong, as for a file damaged on the way.
        wrong_times: How many more checks right after an upload report each path's hash wrong.
        checked: Each path whose hash was asked for right after its upload, in order.
        checks_before_cut: How many such checks the storage still answers before the connection
            drops; None for a connection that holds.
    """

    store: FakeCloudStore
    kinds: frozenset[HashKind] = frozenset(HashKind)
    wrong: set[str] = field(default_factory=set)
    listed: list[str] = field(default_factory=list)
    wrong_times: dict[str, int] = field(default_factory=dict)
    checked: list[str] = field(default_factory=list)
    checks_before_cut: int | None = None

    def offered(self, folder: str) -> frozenset[HashKind]:
        """Name the hashes the storage computes."""
        del folder  # One storage holds every folder of the fake.
        return self.kinds

    def hashes_under(self, folder: str, kind: HashKind) -> dict[str, str]:
        """Give one hash of every file under a folder, and note the folder listed."""
        self.listed.append(folder)
        found = (path for path in self.store.files if path.startswith(f"{folder}/"))
        return {path: hashed for path in found if (hashed := self._reported(path, kind))}

    def hash_of(self, path: str, kind: HashKind) -> str | None:
        """Give one hash of a file, as the check right after its upload asks for it."""
        self.checked.append(path)
        if self.checks_before_cut is not None:
            if self.checks_before_cut == 0:
                message = "the connection dropped before the storage gave the hash"
                raise CloudStoreError(message)
            self.checks_before_cut -= 1
        reported = self._reported(path, kind)
        if self.wrong_times.get(path):
            self.wrong_times[path] -= 1
        return reported

    def _reported(self, path: str, kind: HashKind) -> str | None:
        content = self.store.files.get(path)
        if content is None:
            return None
        if path in self.wrong or self.wrong_times.get(path):
            content += b"damaged"
        return FileDigests.of(content).hex_of(kind)


@dataclass
class UploadTask:  # pylint: disable=too-many-instance-attributes  # One field per report.
    """One task that the upload listed, with what its progress report received.

    Attributes:
        kind: What the task does.
        total: The files to upload.
        done: Each count of files up that the upload reported, in order.
        state: «running», «finished», «failed» or «stopped».
        failure: Why the task failed, as the list shows it.
        resumed: How many times a later run went on with the task.
        dismissed: True once the person dismissed the task, which stays listed as cancelled.
    """

    kind: TaskKind
    total: int | None
    done: list[int] = field(default_factory=list)
    state: str = "running"
    failure: str | None = None
    resumed: int = 0
    dismissed: bool = False
    task: TaskId = field(default_factory=lambda: TaskId(uuid.uuid4()))


class _Report(TaskProgress):
    def __init__(self, task: UploadTask, go_on: Callable[[int], bool]) -> None:
        self._task = task
        self._go_on = go_on

    @property
    def task(self) -> TaskId:
        return self._task.task

    @property
    def progress(self) -> Progress:
        done = self._task.done[-1] if self._task.done else 0
        return Progress(done, self._task.total, dt.timedelta(0))

    def set_total(self, units_total: int) -> None:
        self._task.total = units_total

    def advance(self, units_done: int) -> bool:
        self._task.done.append(units_done)
        return self._go_on(units_done)

    def finish(self, result: str | None = None) -> None:
        del result  # The upload names no result.
        self._task.state = "finished"

    def fail(self, failure: str) -> None:
        self._task.state = "failed"
        self._task.failure = failure

    def stopped(self) -> None:
        self._task.state = "stopped"

    def work_on(self, subject: uuid.UUID) -> None:
        del subject  # The upload never names a subject later, so there is nothing to keep.


class UploadWork(BackgroundWork):
    """Lists the upload's tasks; ``cancel_at`` cancels the first task at that many files up.

    Attributes:
        tasks: The tasks, in the order the upload listed them.
        cancel_at: The count of files up at which the person cancels the first task, or None;
            a test sets None once she starts the task again.
    """

    def __init__(self, cancel_at: int | None = None) -> None:
        """Start with an empty list."""
        self.tasks: list[UploadTask] = []
        self.cancel_at = cancel_at

    def start(
        self,
        kind: TaskKind,
        person: PersonId,
        units_total: int | None,
        hardware: HardwareUse = HardwareUse.NONE,
        *,
        works_on: uuid.UUID | None = None,
    ) -> TaskProgress:
        """List a task and give its report."""
        # The upload holds no hardware and names no subject; one person runs every test.
        del person, hardware, works_on
        task = UploadTask(kind, units_total)
        self.tasks.append(task)
        return self._report(task)

    def resume(self, task: TaskId, *, waits: bool = False) -> TaskProgress:
        """Go on with a listed task, as the shell's list does after a failure or a stop."""
        assert not waits  # Media's tasks wait for no hardware.
        found = next((kept for kept in self.tasks if kept.task == task), None)
        if found is None:
            raise LookupError(task)
        found.state = "running"
        found.resumed += 1
        return self._report(found)

    def retried(self, kind: TaskKind) -> list[TaskId]:
        """Give no task, since no test of Media's uploads retries one in the list."""
        del kind
        return []

    def holds(self, task: TaskId) -> bool:
        """Tell whether a test's list holds a task."""
        return any(kept.task == task for kept in self.tasks)

    def is_stopping(self, task: TaskId) -> bool:
        """Answer no, since this list ends each cancel at once."""
        del task
        return False

    def is_cancelled(self, task: TaskId) -> bool:
        """Tell whether a task stopped after a cancel or was dismissed, as the shell lists it."""
        found = next((kept for kept in self.tasks if kept.task == task), None)
        return found is not None and (found.dismissed or found.state == "stopped")

    def is_failed(self, task: TaskId) -> bool:
        """Tell whether a task failed, which it no longer shows once a test retried it."""
        return any(kept.task == task and kept.state == "failed" for kept in self.tasks)

    def retry(self, task: UploadTask) -> None:
        """Run a failed task again, as the shell's list does when its person retries it."""
        task.state = "running"

    def _report(self, task: UploadTask) -> _Report:
        first = task is self.tasks[0]
        return _Report(
            task, lambda done: not first or self.cancel_at is None or done < self.cancel_at
        )


class InlineApart(WorkApart, ThreadApart):
    """Runs the upload's work on the calling thread and each handed-back step at once.

    Attributes:
        started: How many runs started.
    """

    def __init__(self) -> None:
        """Start with no run."""
        self.started = 0

    @property
    def stopping(self) -> bool:
        """Never: the fake core never closes."""
        return False

    def runs(self, name: str) -> bool:
        """Answer no, since each run ends before ``run_apart`` returns."""
        del name  # No run outlives its call.
        return False

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        """Run the work at once, on this thread."""
        del name  # One run at a time holds, since each run ends before this method returns.
        self.started += 1
        work(self)
        return True

    def hand_back(self, step: Callable[[], None]) -> None:
        """Run the step at once."""
        step()

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        """Run the step at once, as a step of ``hand_back``."""
        step()


class BusyApart(InlineApart):
    """Runs work at once, while a test may keep an earlier run going or close the core.

    Attributes:
        busy: The names whose earlier run still goes on.
        closing: Whether the core closes, which drops each step from then on.
    """

    def __init__(self) -> None:
        """Start with no run going on, in an open core."""
        super().__init__()
        self.busy: set[str] = set()
        self.closing = False

    @property
    def stopping(self) -> bool:
        """Whether the test closed the core."""
        return self.closing

    def hand_back(self, step: Callable[[], None]) -> None:
        """Run the step at once, or drop it once the core closes."""
        if not self.closing:
            step()

    def runs(self, name: str) -> bool:
        """Tell whether the test left work of the name running."""
        return name in self.busy

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        """Run the work at once, or refuse it while an earlier run goes on."""
        return name not in self.busy and super().run_apart(name, work)


class DeferredApart(InlineApart):
    """Runs the upload's work at once and keeps its steps until the test runs them.

    The upload's thread runs ahead of the core's thread in PACHA, so a step may meet a task
    that an earlier step already stopped; this fake makes that order certain.
    """

    def __init__(self) -> None:
        """Start with no run and no step."""
        super().__init__()
        self.steps: list[Callable[[], None]] = []

    def runs(self, name: str) -> bool:
        """Tell whether a run's steps still wait, as a thread's run counts until its last step."""
        del name  # The upload is the only work of these tests.
        return bool(self.steps)

    def hand_back(self, step: Callable[[], None]) -> None:
        """Keep the step for ``run_waiting``."""
        self.steps.append(step)

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        """Keep the step for ``run_waiting``, as a step of ``hand_back``."""
        self.steps.append(step)

    def run_waiting(self) -> None:
        """Run every kept step in order, as the core's thread does."""
        steps, self.steps = self.steps, []
        for step in steps:
            step()


@dataclass
class CardRecords(CardUploads):
    """Keeps each card whose ``CardUpload`` record the upload wrote, in the order written.

    Attributes:
        own: Synchronisation's file, read at each write; None to read nothing.
        written: Each card with the author of its record.
        noted: The media noted as uploaded at each write, when ``own`` is given.
        kept: Whether the file still kept the card's task at each write, when ``own`` is given.
        held: Whether the file held the card as cancelled at each write, when ``own`` is given.
    """

    own: OwnFile | None = None
    written: list[tuple[CardId, PersonId]] = field(default_factory=list)
    noted: list[set[MediaId]] = field(default_factory=list)
    kept: list[bool] = field(default_factory=list)
    held: list[bool] = field(default_factory=list)

    def write(self, card: CardId, author: PersonId) -> None:
        """Keep the card and its author, and what the module's file held at that moment."""
        self.written.append((card, author))
        if self.own is not None:
            self.noted.append(UploadedMedia(self.own).uploaded())
            tasks = UploadTasks(self.own)
            self.kept.append(tasks.task_of(card) is not None)
            self.held.append(card in tasks.cancelled())


@dataclass
class KeptFailureReports(FailureReports):
    """Keeps each file that the upload reported as failed, in the order reported.

    Attributes:
        written: Each file's author, path and medium.
    """

    written: list[tuple[PersonId, str, MediaId | None]] = field(default_factory=list)

    def write(self, author: PersonId, path: str, medium: MediaId | None) -> None:
        """Keep the file, its author and its medium."""
        self.written.append((author, path, medium))


def note_cards(own: OwnFile, media: FakeMediaFiles) -> None:
    """Note each card of the fake's files, as Media's record of a card file would.

    Args:
        own: Synchronisation's file, open for writing.
        media: The files whose cards changed.
    """
    with own.connection:
        for card in dict.fromkeys(medium.card for medium in media.files):
            ChangedCards(own).note(card, RecordId(uuid.uuid4()))


def upload_over(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test names only the parts it changes.
    own: OwnFile,
    media: FakeMediaFiles,
    cloud: CloudStore,
    hashes: ProviderHashes,
    work: BackgroundWork,
    *,
    shared_copy_of: Callable[[bytes], bytes | None] = lambda _content: None,
    apart: WorkApart | None = None,
    records: CardUploads | None = None,
    reports: FailureReports | None = None,
) -> MediaUpload:
    """Make the upload over fakes and the module's own file, with every card of the fake noted.

    Args:
        own: Synchronisation's file, open for writing.
        media: The files that wait.
        cloud: The cloud store.
        hashes: The storage's hashes.
        work: The list of background work.
        shared_copy_of: The writer of a GPS photo's copy without tags.
        apart: Where the files go up; on the test's thread, step by step, by default.
        records: Writes each card's ``CardUpload`` record; a fake that keeps them by default.
        reports: Writes the record of each file that PACHA stops sending; a fake by default.

    Returns:
        The upload.
    """
    note_cards(own, media)
    return MediaUpload(
        parts=UploadParts(
            media=media,
            shared_copy_of=shared_copy_of,
            apart=InlineApart() if apart is None else apart,
        ),
        cloud=cloud,
        hashes=hashes,
        folders=FOLDERS,
        own=own,
        work=work,
        clock=FakeClock(),
        records=CardRecords() if records is None else records,
        failures=FailedUploads(own, KeptFailureReports() if reports is None else reports),
    )


def cloud_path(folder: FolderKind, medium: MediumFile) -> str:
    """Give the path at which a medium's copy lies in one folder of the store (D-227)."""
    return f"{FOLDERS[folder]}/media/{medium.store_path}"


def paths_of(media: Iterable[MediumFile], folder: FolderKind) -> set[str]:
    """Give the paths of some media's copies in one folder of the store."""
    return {cloud_path(folder, medium) for medium in media}


def restart_of(task: object, person: PersonId) -> Record:
    """Make Media's record by which a person starts a cancelled upload again (UC-50 V5.1).

    Args:
        task: The task that the body names, as text; a test may pass a value that is no task.
        person: The person who starts it again.

    Returns:
        The record, signed on an invented laptop, without a verdict.
    """
    return Record.model_validate(
        {
            "identifier": new_record_id(START),
            "type": PHOTO_TRANSFER,
            "version": 1,
            "author": person,
            "key": "cd" * 32,
            "time": START,
            "superseded_record": None,
            "body": {"task": task, "status": "Running"},
        }
    )
