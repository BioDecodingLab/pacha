"""The scenario binding of UC-41, Free space: the main flow, the two cuts and the choices.

The world is Media with the 16,412 files of a deployment whose copies are whole in the fake cloud
store and backed up on a fake disk (C12 of D-1066). The main flow frees them all and reads the
result. E6 cuts the removal with a power cut, which a store that raises ``PowerCut`` stands for,
and E7 cuts it with a connection that drops at file 6,000. The flows of the choice of
deployments, V1, E1, E2, E3, E4 and E8, run in free_space_choices.py. E5 reports pending at its
first step: the run that it names reads each file from this computer, and no part fetches a freed
file again (UC-41 E5).
"""

import hashlib
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Final

import pytest

from pacha.media.service import MediaService
from pacha.media.tables import CardMediumRow, CardRow, MediaRow
from pacha.shared_kernel.dtos import FreeSpacePreview, FreeSpaceResult, MediaFile
from pacha.shared_kernel.enumerations import (
    DeploymentState,
    FolderKind,
    FreeSpaceInterruption,
    KeptReason,
    Role,
    TaskKind,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, DeploymentId, MediaId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.media.free_space_choices import FLOWS as CHOICE_FLOWS
from tests.scenario_bindings.media.free_space_choices import FreeSpaceChoices
from tests.support.freeing_season import FreedSeason, arrange_season_to_free
from tests.support.media_world import KEY, deployment_view
from tests.support.restores import RestoreScene, restore_scene_in

_MINE: Final = frozenset({"main", "E6", "E7"})
"""The flows that this module runs itself; CHOICE_FLOWS run in free_space_choices.py."""

_E5_WAITS: Final = (
    "a run that fetches a freed file again from the cloud store, which no task builds, and "
    "InferenceRunView.reading_on_this_computer, which has no body"
)

_FILES: Final = 16_412
_GPS: Final = 12
_SIZE: Final = 2_900_317
"""The size of each file, so that 16,412 files weigh 47.6 GB, the use case's figure."""

_GB: Final = 10**9


class PowerCut(BaseException):
    """The computer goes off in the middle of a removal, so no handler of the core runs."""


class FreeingWorld:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """Media with a deployment to free, and what the last steps of the screen showed."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene, and watch the fake cloud store and the fake store."""
        self.choices: FreeSpaceChoices | None = None
        self.scene = scene
        self.world = scene.world
        self.season: FreedSeason | None = None
        self.preview: list[FreeSpacePreview] = []
        self.result: FreeSpaceResult | None = None
        self.error: BaseException | None = None
        self.opened: MediaFile | None = None
        self.records_before = b""
        self.hashed: list[tuple[MediaId, FolderKind]] = []
        self.hashes_allowed: int | None = None
        self.removals_allowed: int | None = None
        self.removed = 0
        self._watch_the_cloud_store()
        self._watch_the_store()

    def _watch_the_cloud_store(self) -> None:
        """Count each hash that the cloud store gives, and cut the connection when told to."""
        cloud = self.world.cloud
        original = cloud.hash_of

        def hash_of(medium: MediaId, folder: FolderKind) -> str:
            if self.hashes_allowed is not None and len(self.hashed) >= self.hashes_allowed:
                message = "the connection of the organisation's office dropped"
                raise ConnectionError(message)
            self.hashed.append((medium, folder))
            return original(medium, folder)

        cloud.hash_of = hash_of  # type: ignore[method-assign]  # The scene counts the hashes.

    def _watch_the_store(self) -> None:
        """Cut the power after the removals that a step allows."""
        store = self.world.store
        original = store.remove_file

        def remove_file(medium: MediaId) -> None:
            if self.removals_allowed is not None and self.removed >= self.removals_allowed:
                raise PowerCut
            original(medium)
            self.removed += 1

        store.remove_file = remove_file  # type: ignore[method-assign]  # The scene counts removals.

    # The arrangement ------------------------------------------------------------------------

    def given(self, step: Step) -> None:
        """Arrange the deployment, or check that an earlier Given arranged what the step says."""
        if step.flow in CHOICE_FLOWS:
            self.choices = self.choices or FreeSpaceChoices(self.scene)
            self.choices.given(step)
            return
        if step.flow not in _MINE:
            pytest.skip(f"{PENDING} UC-41 {step.flow} waits for {_E5_WAITS}")
        for pattern, arrange in self._givens():
            if re.search(pattern, step.text) is not None:
                arrange()
                return
        message = f"the binding of UC-41 has no Given for «{step.text}»"
        raise AssertionError(message)

    def _givens(self) -> list[tuple[str, Callable[[], object]]]:
        return [
            (r"holds on her computer all 16,412 files|is freeing the 16,412 files", self._arrange),
            (r"^each of those files has a verified backup", self._assert_arranged),
            (r"^none of the deployment's sequences", self._assert_arranged),
            (r'^the deployment is Archived \("Archivado"\)$', self._archived),
            (r"^twelve of its videos carry GPS coordinates", self._assert_arranged),
        ]

    def _arrange(self) -> None:
        """Back the imported card up, then add the deployment's 16,412 files, twelve with GPS."""
        self.scene.back_up()
        season = arrange_season_to_free(
            self.scene, label="RIO03_R1", files=_FILES, size=_SIZE, with_gps=_GPS
        )
        self.season = season
        self.world.reads.deployments[season.deployment] = deployment_view().model_copy(
            update={"code": "RIO03", "state": DeploymentState.ARCHIVED}
        )
        self.records_before = self._records()

    def _assert_arranged(self) -> None:
        assert self.season is not None, "the first Given arranges the deployment"

    def _archived(self) -> None:
        self._assert_arranged()
        assert self.season is not None
        shown = self.world.reads.deployments[self.season.deployment].state
        assert shown is DeploymentState.ARCHIVED

    def _records(self) -> bytes:
        """Digest the rows of cards and media, which freeing space never changes (UC-41 post)."""
        with self.world.own.bound():
            rows = [
                repr(sorted(model.select().dicts(), key=str))
                for model in (CardRow, CardMediumRow, MediaRow)
            ]
        return hashlib.sha256("".join(rows).encode()).digest()

    # The acts -------------------------------------------------------------------------------

    def when(self, step: Step) -> None:
        """Act as the step says, through the service."""
        if self.choices is not None:
            self.choices.when(step)
            return
        for pattern, act in self._whens():
            if re.search(pattern, step.text) is not None:
                act()
                return
        message = f"the binding of UC-41 has no When for «{step.text}»"
        raise AssertionError(message)

    def _whens(self) -> list[tuple[str, Callable[[], object]]]:
        return [
            (r"^Celia chooses the 2025 deployment of RIO03$", self._choose),
            (r'^Celia confirms with "Liberar espacio"$', self._free),
            (r"^Celia later opens one of the twelve videos$", self._open_a_video),
            (r"^the power goes off at file 9,000 of 16,412$", lambda: self._cut_power(9_000)),
            (r"^PACHA opens again$", self._open_again),
            (r"^Celia retries$", self._retry),
            (r"^the office's connection drops at file 6,000$", lambda: self._drop_at(6_000)),
            (r"^Celia chooses RIO03 again the next morning .* with no connection$", self._no_link),
            (r"^Celia frees RIO03 again back online$", self._free_again_online),
        ]

    @property
    def _service(self) -> MediaService:
        return self.world.service

    def _deployments(self) -> set[DeploymentId]:
        assert self.season is not None, "the first Given arranges the deployment"
        return {self.season.deployment}

    def _choose(self) -> None:
        self.hashed.clear()
        self.preview = self._service.list_free_space_previews(
            self.world.coordinator, ComputerKeyId(KEY), self._deployments()
        )

    def _free(self) -> None:
        self.hashed.clear()
        self._service.free_space(self.world.coordinator, ComputerKeyId(KEY), self._deployments())
        self.result = self._read_result()

    def _read_result(self) -> FreeSpaceResult:
        return self._service.get_free_space_result(self.world.coordinator, ComputerKeyId(KEY))

    def _open_a_video(self) -> None:
        # A member opens a medium only when the organisation holds her (D-190).
        self.world.people.give(self.world.coordinator, Role.COORDINATOR)
        self.opened = self._service.get_medium(self.world.coordinator, self._video())

    def _video(self) -> MediaId:
        assert self.season is not None
        return next(m for m, folder in self.season.media.items() if self._is_original(folder))

    @staticmethod
    def _is_original(folder: FolderKind) -> bool:
        return folder is FolderKind.COORDINATORS_FOLDER

    def _cut_power(self, files: int) -> None:
        """Let the removal reach a file, then cut the power in front of the next one."""
        self.removals_allowed = self.removed + files
        with suppress(PowerCut):
            self._service.free_space(
                self.world.coordinator, ComputerKeyId(KEY), self._deployments()
            )
        self.removals_allowed = None

    def _open_again(self) -> None:
        """Start PACHA again over the same files, as it starts after a power cut (CE-2).

        The start marks the freeing's task interrupted (UC-50 V3.1) and gives Media a service that
        remembers nothing of the cut run but what its file holds.
        """
        self.world.shell.service.recover_background_work(self.world.coordinator)
        self.world.service = MediaService(self.world.own, self.world.ports)
        self.result = self._read_result()

    def _retry(self) -> None:
        """Retry the interrupted task in the list, then free what still lies here (UC-50 V2.1)."""
        tasks = [task for task in self.world.tasks() if task.kind is TaskKind.COPY_REMOVAL]
        assert len(tasks) == 1, "the cut run listed one task"
        self.world.shell.service.retry_task(self.world.coordinator, tasks[0].task)
        self._service.free_space(self.world.coordinator, ComputerKeyId(KEY), self._deployments())
        self.result = self._read_result()

    def _drop_at(self, files: int) -> None:
        """Let the cloud store give the hashes of the files before the dropped one."""
        self.hashed.clear()
        self.hashes_allowed = files
        try:
            self._service.free_space(
                self.world.coordinator, ComputerKeyId(KEY), self._deployments()
            )
        except ConnectionError as error:
            self.error = error
        self.hashes_allowed = None
        self.result = self._read_result()

    def _no_link(self) -> None:
        """Ask for the preview with no connection, which fails before any hash."""
        self.hashes_allowed = 0
        self.error = None
        try:
            self._choose()
        except ConnectionError as error:
            self.error = error
        self.hashes_allowed = None

    def _free_again_online(self) -> None:
        self._choose()
        self._free()

    # The claims -----------------------------------------------------------------------------

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through the queries."""
        if self.choices is not None:
            return self.choices.then(step)
        for pattern, claim in self._thens():
            if re.search(pattern, step.text) is not None:
                return claim()
        message = f"the binding of UC-41 has no Then for «{step.text}»"
        raise AssertionError(message)

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        return [
            (r"^PACHA shows that 16,412 files, 47\.6 GB, would go$", self._would_go),
            (r"^PACHA checks the original of each of the twelve videos", self._originals_checked),
            (r"^PACHA checks each file again just before it goes", self._checked_before_going),
            (
                r'^PACHA shows the 16,412 files removed from her computer, now "sin copia local"$',
                self._all_removed,
            ),
            (
                r"^PACHA shows their records kept as they were and 47\.6 GB freed$",
                self._records_kept,
            ),
            (r"^PACHA keeps no file$", lambda: self._read_result().kept_files == ()),
            (r"^its original comes back from the coordinators' folder", self._original_came_back),
            (r"^the records, the 16,412 copies in the cloud store", self._nothing_else_changed),
            (
                r"^PACHA shows that the removal was interrupted because the computer went off$",
                self._cut_by_power,
            ),
            (r"^PACHA shows 9,000 files removed and 7,412 still here$", self._nine_thousand),
            (r"^PACHA removes the rest$", self._the_rest),
            (r"^PACHA says that freeing space needs a connection", self._needs_a_connection),
            (r'^the 6,000 files already removed stay "sin copia local"$', self._six_thousand),
            (
                r"^the 10,412 files not yet removed stay on her computer with that reason$",
                self._with_that_reason,
            ),
            (r"^PACHA says the same at once and removes nothing$", self._same_at_once),
            (r"^PACHA removes the 10,412 files left$", self._the_files_left),
            (
                r"^the records and the 16,412 copies in the cloud store do not change$",
                self._nothing_else_changed,
            ),
        ]

    def _would_go(self) -> bool:
        shown = self.preview[0]
        held = (
            shown.files_here == _FILES
            and round(shown.size_here / _GB, 1) == 47.6
            and not shown.files_without_verified_backup
            and not shown.files_without_whole_cloud_copy
        )
        assert held, f"the preview shows {shown.files_here} files of {shown.size_here} bytes"
        return held

    def _originals_checked(self) -> bool:
        """Each video with GPS was checked in the coordinators' folder, and in no other."""
        assert self.season is not None
        videos = {m for m, folder in self.season.media.items() if self._is_original(folder)}
        seen = {(medium, folder) for medium, folder in self.hashed if medium in videos}
        return len(videos) == _GPS and seen == {(m, FolderKind.COORDINATORS_FOLDER) for m in videos}

    def _checked_before_going(self) -> bool:
        """The freeing hashed each of the files again, each in the folder that holds its copy."""
        assert self.season is not None
        return len(self.hashed) == _FILES and set(self.hashed) == set(self.season.media.items())

    def _all_removed(self) -> bool:
        result = self._read_result()
        return result.removed_files == _FILES and not self._held()

    def _held(self) -> list[MediaId]:
        assert self.season is not None
        here = self.world.store.held_among(self.season.media)
        return [medium for medium in self.season.media if medium in here]

    def _records_kept(self) -> bool:
        return self._records() == self.records_before and (
            round(self._read_result().space_freed / _GB, 1) == 47.6
        )

    def _original_came_back(self) -> bool:
        assert self.season is not None
        assert self.opened is not None
        medium = self._video()
        return (
            self.opened.content == self.season.contents[medium]
            and medium in self.world.cloud.fetched
        )

    def _nothing_else_changed(self) -> bool:
        assert self.season is not None
        state = self.world.reads.deployments[self.season.deployment].state
        return (
            self._records() == self.records_before
            and len(self.world.cloud.restored) >= _FILES
            and state is DeploymentState.ARCHIVED
        )

    def _cut_by_power(self) -> bool:
        return self._read_result().interrupted_by is FreeSpaceInterruption.COMPUTER_WENT_OFF

    def _nine_thousand(self) -> bool:
        result = self._read_result()
        return result.removed_files == 9_000 and result.files_still_here == _FILES - 9_000

    def _the_rest(self) -> bool:
        result = self._read_result()
        return (
            result.removed_files == _FILES
            and result.files_still_here == 0
            and result.interrupted_by is None
            and not self._held()
        )

    def _needs_a_connection(self) -> bool:
        result = self._read_result()
        return (
            isinstance(self.error, ConnectionError)
            and result.interrupted_by is FreeSpaceInterruption.CONNECTION_DROPPED
        )

    def _six_thousand(self) -> bool:
        result = self._read_result()
        return result.removed_files == 6_000 and len(self._held()) == _FILES - 6_000

    def _with_that_reason(self) -> bool:
        result = self._read_result()
        return (
            result.files_still_here == _FILES - 6_000
            and len(result.kept_files) == _FILES - 6_000
            and {kept.reason for kept in result.kept_files} == {KeptReason.NO_CONNECTION}
        )

    def _same_at_once(self) -> bool:
        return isinstance(self.error, ConnectionError) and len(self._held()) == _FILES - 6_000

    def _the_files_left(self) -> bool:
        result = self._read_result()
        return (
            result.removed_files == _FILES - 6_000
            and result.files_still_here == 0
            and not self._held()
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list, the places and the cloud."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[FreeingWorld]:
    """Open a world in the folder."""
    with restore_scene_in(folder) as scene:
        yield FreeingWorld(scene)
