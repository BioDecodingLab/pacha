"""What a stopped export keeps on this computer, under the lock of the data folder (UC-11 E6).

The export staging folder holds the package in the clear while the export runs. A stopped export
locks each finished file under ``export-staging/kept/``, with the job that it was built from, and
the plain folder goes (D-880). A retry unlocks the finished files into a new staging folder and
copies only the others. The job holds rows with exact places, so it is locked too. It holds no
password: the key that locks a locked package stands in for it (QA-0).

Each export keeps one folder, named by its task in the list of background work, so a retry of
that task finds it, and so does the next start after a power cut.
"""

import contextlib
import dataclasses
import logging
import shutil
import uuid
from pathlib import Path
from typing import Final

from pydantic import ConfigDict, TypeAdapter, ValidationError, with_config

from pacha.publication.jobs import ExportJob, PackagePlan
from pacha.publication.package import MEDIA_FOLDER
from pacha.shared_kernel.identifiers import TaskId
from pacha.shared_kernel.own_lock import WrongKeyError, read_locked, save_locked
from pacha.shared_kernel.record_files import PARTIAL_SUFFIX, save_whole

_LOG: Final = logging.getLogger(__name__)

KEPT_FOLDER: Final = "kept"
"""The folder of the staging folder that holds what stopped exports keep (UC-11 E6)."""
_JOB: Final = "export.locked"
_FILES: Final = "files"


@with_config(ConfigDict(ser_json_bytes="base64", val_json_bytes="base64"))
@dataclasses.dataclass(frozen=True, slots=True)
class KeptExport:
    """What a retry needs to build the same packages as the export that stopped.

    Attributes:
        job: What the export read when it started, without the password.
        plans: What the export decided for each package, in the order it builds them.
    """

    job: ExportJob
    plans: tuple[PackagePlan, ...]


_ADAPTER: Final = TypeAdapter(KeptExport)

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
        """Keep what the export read when it started, locked, before it copies a file.

        Args:
            task: The export's task.
            export: The job and the plans.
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

    def load(self, task: TaskId) -> KeptExport | None:
        """Read what an export kept.

        Args:
            task: The export's task.

        Returns:
            The export, or None when it kept nothing, or what it kept cannot be read, as after a
            damaged disk or an update that changed the form.
        """
        try:
            return _ADAPTER.validate_json(read_locked(self._kept / task.hex / _JOB))
        except FileNotFoundError:
            return None
        except (OSError, WrongKeyError, ValidationError):
            _LOG.warning("what a stopped export kept cannot be read", exc_info=True)
            return None

    def lock_finished(self, task: TaskId) -> None:
        """Lock the finished files of the export's staging folder, which the caller then removes.

        A file whose name starts with a dot is still being written. A disk that cannot take the
        locked copies leaves the files that it could not take for the retry to copy again.

        Args:
            task: The export's task.
        """
        working = self._staging / task.hex
        target = self._kept / task.hex / _FILES
        try:
            for package in (path for path in working.iterdir() if path.is_dir()):
                for path in sorted((package / MEDIA_FOLDER).glob("*")):
                    if path.name.startswith(".") or path.stat().st_size == 0:
                        continue
                    locked = target / package.name / MEDIA_FOLDER / path.name
                    locked.parent.mkdir(parents=True, exist_ok=True)
                    save_locked(locked, path.read_bytes())
        except OSError:
            _LOG.warning("a stopped export kept only some of its finished files", exc_info=True)

    def restore(self, task: TaskId, package: Path) -> None:
        """Unlock the finished files of one package into its new staging folder.

        A file that does not open is left out, so the export copies it from the store again.

        Args:
            task: The export's task.
            package: The package's new folder, whose name is the package's name.
        """
        locked = self._kept / task.hex / _FILES / package.name / MEDIA_FOLDER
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

    def settle_leftovers(self) -> None:
        """Lock what a power cut left in the clear, and remove the folders that nothing resumes.

        No export runs when the caller calls it, so every folder of the staging folder is left
        over: one that kept its job locks its finished files, and the others go.
        """
        if not self._staging.is_dir():
            return
        for folder in self._staging.iterdir():
            if folder.name == KEPT_FOLDER or not folder.is_dir():
                continue
            if (self._kept / folder.name / _JOB).is_file():
                self.lock_finished(TaskId(uuid.UUID(folder.name)))
            shutil.rmtree(folder, onexc=_log_leftover)

    def tasks(self) -> list[TaskId]:
        """List the tasks whose exports keep something.

        Returns:
            The tasks.
        """
        if not self._kept.is_dir():
            return []
        return [TaskId(uuid.UUID(folder.name)) for folder in self._kept.iterdir()]


def _log_leftover(_delete: object, path: str, failure: BaseException) -> None:
    """Log a file or folder of a stopped export that the deletion could not remove."""
    _LOG.warning("a stopped export left %s behind: %s", path, type(failure).__name__)
