"""What a stopped export keeps on this computer, under the lock of the data folder (UC-11 E6).

The export staging folder holds the package in the clear while the export runs. A stopped export
locks each finished file under ``export-staging/kept/``, with the job that it was built from, and
the plain folder goes (D-880). A retry unlocks the finished files into a new staging folder and
copies only the others. The job holds rows with exact places, so it is locked too. It holds no
password: the key that locks a locked package stands in for it (QA-0).

The box rows of a package wait here too, one locked file for each deployment. PACHA reads them
while the session is open and writes them after the session closes. It holds one deployment at a
time, so a season of files never sits in memory (QA-6, TC-4).

Each export keeps one folder, named by its task in the list of background work, so a retry of
that task finds it, and so does the next start after a power cut. The request is kept before the
work goes apart, without plans until PACHA has read the rows, so an export that stops at any later
moment can be retried (UC-50 V2.2). The facts that a retry compares are kept a second time in a
small file of their own, so the list of background work reads them without the plans.
"""

import contextlib
import dataclasses
import logging
import shutil
import uuid
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Final

from pydantic import ConfigDict, TypeAdapter, ValidationError, with_config

from pacha.publication.facts import RestartFacts
from pacha.publication.jobs import ExportAttemptId, ExportJob, PackagePlan
from pacha.publication.package import MEDIA_FOLDER
from pacha.publication.rows import BoxRow
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.identifiers import DeploymentId, TaskId
from pacha.shared_kernel.own_lock import WrongKeyError, read_locked, save_locked
from pacha.shared_kernel.record_files import PARTIAL_SUFFIX, save_whole

_LOG: Final = logging.getLogger(__name__)

KEPT_FOLDER: Final = "kept"
"""The folder of the staging folder that holds what stopped exports keep (UC-11 E6)."""
_JOB: Final = "export.locked"
_FILES: Final = "files"
_BOXES: Final = "boxes"
_FACTS: Final = "facts.locked"


@with_config(ConfigDict(ser_json_bytes="base64", val_json_bytes="base64"))
@dataclasses.dataclass(frozen=True, slots=True)
class KeptExport:
    """What a retry needs to build the same packages as the export that stopped.

    Attributes:
        job: What the export read when it started, without the password.
        plans: What the export decided for each package, in the order it builds them, or None
            when it stopped before it decided, so that a retry starts again.
    """

    job: ExportJob
    plans: tuple[PackagePlan, ...] | None


_ADAPTER: Final = TypeAdapter(KeptExport)
_FACTS_ADAPTER: Final = TypeAdapter(RestartFacts)
_BOX_ADAPTER: Final = TypeAdapter(list[BoxRow])

# The kept request goes without its password, so no kept file holds it (QA-0, D-951).
_NO_PASSWORD: Final = {"password": None}  # nosec B105  # The update removes a password.


class KeptExports:
    """The stopped exports of one staging folder, one folder each."""

    def __init__(self, staging: Path) -> None:
        """Keep the staging folder, which need not exist yet.

        Args:
            staging: The staging folder of the data folder.
        """
        self._staging = staging
        self._kept = staging / KEPT_FOLDER

    def save(self, task: TaskId, export: KeptExport) -> None:
        """Keep what the export read, locked, so that a retry finds it.

        Args:
            task: The export's task.
            export: The job and, once the rows are read, the plans.
        """
        # A mapping that the thread cannot change does not serialise, so plain copies go.
        job = dataclasses.replace(
            export.job,
            request=export.job.request.model_copy(update=_NO_PASSWORD),
            designs=dict(export.job.designs),
            versions=dict(export.job.versions),
        )
        folder = self._kept / task.hex
        folder.mkdir(parents=True, exist_ok=True)
        content = _ADAPTER.dump_json(dataclasses.replace(export, job=job), warnings="error")
        save_locked(folder / _JOB, content)
        save_locked(folder / _FACTS, _FACTS_ADAPTER.dump_json(job.facts, warnings="error"))

    def keep_boxes(
        self,
        task: TaskId,
        attempt: ExportAttemptId,
        design: SamplingDesign,
        groups: Iterable[tuple[DeploymentId, list[BoxRow]]],
    ) -> tuple[DeploymentId, ...]:
        """Keep the box rows of one package, locked, as its deployments are read.

        Args:
            task: The export's task.
            attempt: The start that read the rows.
            design: The package's sampling design, since a deployment may sit in two packages.
            groups: Each deployment with its rows, which this call takes one at a time.

        Returns:
            The deployments that it kept, in the order given.
        """
        folder = self._boxes_of(task, attempt, design)
        kept: list[DeploymentId] = []
        for deployment, rows in groups:
            folder.mkdir(parents=True, exist_ok=True)
            save_locked(folder / deployment.hex, _BOX_ADAPTER.dump_json(rows, warnings="error"))
            kept.append(deployment)
        return tuple(kept)

    def read_boxes(
        self,
        task: TaskId,
        attempt: ExportAttemptId,
        design: SamplingDesign,
        deployments: Iterable[DeploymentId],
    ) -> Iterator[list[BoxRow]]:
        """Read the box rows that an export kept, one deployment at a time.

        A file that is lost or does not open ends the export with its error, because a package
        without those rows would look whole.

        Args:
            task: The export's task.
            attempt: The start that read the rows.
            design: The package's sampling design.
            deployments: The deployments whose rows ``keep_boxes`` kept.

        Yields:
            The rows of each deployment, in the order given.
        """
        folder = self._boxes_of(task, attempt, design)
        for deployment in deployments:
            yield _BOX_ADAPTER.validate_json(read_locked(folder / deployment.hex))

    def _boxes_of(self, task: TaskId, attempt: ExportAttemptId, design: SamplingDesign) -> Path:
        return self._kept / task.hex / _BOXES / attempt.hex / design.value

    def load(self, task: TaskId) -> KeptExport | None:
        """Read what an export kept.

        Args:
            task: The export's task.

        Returns:
            The export, or None when it kept nothing, or what it kept cannot be read, as after a
            damaged disk or an update that changed the form.
        """
        return _read_kept(self._kept / task.hex / _JOB, _ADAPTER)

    def load_facts(self, task: TaskId) -> RestartFacts | None:
        """Read only the facts that a retry compares, which is short however big the export is.

        Args:
            task: The export's task.

        Returns:
            The facts as the export's start read them, or None as ``load`` answers.
        """
        return _read_kept(self._kept / task.hex / _FACTS, _FACTS_ADAPTER)

    def lock_finished(
        self, task: TaskId, attempt: ExportAttemptId, after_each: Callable[[], None] | None = None
    ) -> None:
        """Lock the finished files of the export's staging folder, which the caller then removes.

        A file whose name starts with a dot is still being written. A file that cannot be locked,
        as on a full disk or when it is larger than the cipher takes, is left for the retry to
        copy again, and never replaces the reason why the export stopped.

        Args:
            task: The export's task.
            attempt: The start that copied the files.
            after_each: Called after each file, and raises to stop, as when PACHA closes.
        """
        working = self._staging / task.hex
        target = self._kept / task.hex / _FILES / attempt.hex
        try:
            packages = [path for path in working.iterdir() if path.is_dir()]
        except OSError:
            _LOG.warning("a stopped export left no staging folder to lock", exc_info=True)
            return
        for package in packages:
            for path in sorted((package / MEDIA_FOLDER).glob("*")):
                if path.name.startswith("."):
                    continue
                locked = target / package.name / MEDIA_FOLDER / path.name
                try:
                    if path.stat().st_size == 0:
                        continue
                    locked.parent.mkdir(parents=True, exist_ok=True)
                    save_locked(locked, path.read_bytes())
                except (OSError, OverflowError, MemoryError) as failure:
                    name = type(failure).__name__
                    _LOG.warning("a stopped export could not keep a file: %s", name)
                if after_each is not None:
                    after_each()

    def restore(self, task: TaskId, attempt: ExportAttemptId, package: Path) -> None:
        """Unlock the finished files of one package into its new staging folder.

        A file that does not open is left out, so the export copies it from the store again.

        Args:
            task: The export's task.
            attempt: The start whose files the retry goes on with.
            package: The package's new folder, whose name is the package's name.
        """
        locked = self._kept / task.hex / _FILES / attempt.hex / package.name / MEDIA_FOLDER
        for path in sorted(locked.glob("*")):
            if path.name.endswith(PARTIAL_SUFFIX):
                continue
            try:
                content = read_locked(path)
            except (OSError, WrongKeyError):
                _LOG.warning("a kept file does not open, so the export copies it again")
                continue
            (package / MEDIA_FOLDER).mkdir(exist_ok=True)
            save_whole(package / MEDIA_FOLDER / path.name, content)

    def discard_files(self, task: TaskId) -> None:
        """Remove the finished files and box rows that the export kept, and keep its request.

        Args:
            task: The export's task.
        """
        for name in (_FILES, _BOXES):
            folder = self._kept / task.hex / name
            if folder.exists():
                shutil.rmtree(folder, onexc=_log_leftover)

    def discard(self, task: TaskId) -> None:
        """Remove everything that the export kept, which ends its retry.

        Args:
            task: The export's task.
        """
        folder = self._kept / task.hex
        if folder.exists():
            shutil.rmtree(folder, onexc=_log_leftover)
        # An empty folder would count as a leftover of the staging folder, so it goes too.
        with contextlib.suppress(OSError):
            self._kept.rmdir()

    def leftovers(self) -> list[Path]:
        """List the folders of the staging folder that exports left behind.

        No export runs when the caller asks, so every folder of the staging folder is left over,
        as after a power cut.

        Returns:
            The folders, without the one that holds what stopped exports keep.
        """
        if not self._staging.is_dir():
            return []
        return [
            folder
            for folder in self._staging.iterdir()
            if folder.name != KEPT_FOLDER and folder.is_dir()
        ]

    def lock_leftovers(self, after_each: Callable[[], None]) -> None:
        """Lock what a power cut left in the clear, and remove the folders.

        A folder whose export kept its request locks its finished files first; the others go.

        Args:
            after_each: Called after each locked file, and raises to stop, which leaves the
                folder for the next opening.
        """
        for folder in self.leftovers():
            task = _task_named(folder.name)
            export = None if task is None else self.load(task)
            if task is not None and export is not None:
                self.lock_finished(task, export.job.attempt, after_each)
            shutil.rmtree(folder, onexc=_log_leftover)

    def tasks(self) -> list[TaskId]:
        """List the tasks whose exports keep something.

        Returns:
            The tasks; a file that another program put beside their folders, such as the
            ``.DS_Store`` of macOS, is not one.
        """
        if not self._kept.is_dir():
            return []
        named = (_task_named(folder.name) for folder in self._kept.iterdir())
        return [task for task in named if task is not None]


def _read_kept[Kept](path: Path, form: TypeAdapter[Kept]) -> Kept | None:
    """Read a locked file that an export kept.

    Returns:
        What the file holds, or None when there is none, or it cannot be read, as after a
        damaged disk or an update that changed the form.
    """
    try:
        return form.validate_json(read_locked(path))
    except FileNotFoundError:
        return None
    except (OSError, WrongKeyError, ValidationError):
        _LOG.warning("what a stopped export kept cannot be read", exc_info=True)
        return None


def _task_named(name: str) -> TaskId | None:
    """Read a folder's name as the task it belongs to, or None when it names none."""
    try:
        return TaskId(uuid.UUID(name))
    except ValueError:
        return None


def _log_leftover(_delete: object, path: str, failure: BaseException) -> None:
    """Log a file or folder of a stopped export that the deletion could not remove."""
    _LOG.warning("a stopped export left %s behind: %s", path, type(failure).__name__)
