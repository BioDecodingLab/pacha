"""The call that exports lists the export and returns, and the long part runs apart (UC-50 E2).

A season of 14 GB takes the export half an hour, and the core's thread answers every call of the
local API one at a time. These tests read what the call decides before the work goes apart, what
the thread apart does alone and which writes it hands back to the core's thread (D-1055, D-1059).
The test of the running core, which cancels an export that runs, is in
``tests/integration/local_api/test_core_export.py``.
"""

import threading
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell import store
from pacha.local_api.core_thread import ThreadsApart
from pacha.publication import errors
from pacha.publication.destination import FolderDestination, PackageLock
from pacha.publication.export_run import EXPORT_WORK
from pacha.publication.records import RecordType
from pacha.publication.staging import StagedExport, Staging
from pacha.shared_kernel.dtos import ExportRequest, ExportScope
from pacha.shared_kernel.enumerations import (
    ExportPurpose,
    SamplingDesign,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import SurveyId
from pacha.shared_kernel.views import DeploymentView, RecordFileView
from tests.support.export_fakes import ParkedApart
from tests.support.media_upload import DeferredApart
from tests.support.publication import PublicationWorld
from tests.support.publication_season import SEASON

# The waits end at once when the export works, so a broken export fails the test instead of
# hanging the run (D-1119).
_PATIENCE: Final = 60.0


@pytest.fixture(name="apart")
def parked() -> ParkedApart:
    """A runner that keeps the export's work until the test runs it."""
    return ParkedApart()


@pytest.fixture
def world(tmp_path: Path, apart: ParkedApart) -> Iterator[PublicationWorld]:
    """The season, a rule in force and three accepted record files, with the parked runner."""
    with PublicationWorld.open(tmp_path / "data", apart=apart) as opened:
        opened.season()
        opened.arrange_export()
        yield opened


def _tasks(world: PublicationWorld) -> list[tuple[TaskKind, TaskState, str | None]]:
    return [
        (item.kind, item.state, item.failure) for item in store.all_tasks(world.shell.connection)
    ]


def _staging_holds_only_the_kept_export(world: PublicationWorld) -> bool:
    folder = world.files.folder / "export-staging"
    return [path.name for path in folder.iterdir()] == ["kept"]


def _staging_is_empty(world: PublicationWorld) -> bool:
    folder = world.files.folder / "export-staging"
    return not folder.exists() or not any(folder.iterdir())


def _nothing_is_built(world: PublicationWorld) -> bool:
    # The export keeps its request for a retry before the work goes apart, and nothing else.
    folder = world.files.folder / "export-staging"
    kept = sorted(path.name for path in folder.rglob("*") if path.is_file())
    return kept == ["export.locked", "facts.locked"]


def test_the_call_lists_the_export_and_returns_before_anything_is_built(
    world: PublicationWorld, apart: ParkedApart
) -> None:
    request = world.request(purpose=ExportPurpose.PUBLICATION)

    world.service.export_package(world.coordinator, request)

    # The core's thread is free again, and the export waits for the thread that will run it.
    assert [name for name, _ in apart.parked] == [EXPORT_WORK]
    assert [(kind, state) for kind, state, _ in _tasks(world)] == [
        (TaskKind.EXPORT, TaskState.RUNNING)
    ]
    assert not world.out.exists()
    assert _nothing_is_built(world)
    assert not world.outbox.made

    apart.run_parked()

    assert [state for _, state, _ in _tasks(world)] == [TaskState.FINISHED]
    assert [record.type for record in world.outbox.made] == [RecordType.PACKAGE, RecordType.RELEASE]
    assert len([path for path in world.out.iterdir() if not path.name.startswith(".")]) == 1


def test_a_refusal_that_the_thread_apart_finds_shows_in_the_list_and_leaves_nothing(
    world: PublicationWorld, apart: ParkedApart
) -> None:
    # A camera tilt of 120 degrees fails the validation, which only the thread apart reaches.
    world.change(Module.FIELD_REGISTER, "deployment", SEASON.east, camera_tilt=120.0)
    world.service.export_package(world.coordinator, world.request())

    with pytest.raises(errors.PackageFailsValidation):
        apart.run_parked()

    ((_, state, failure),) = _tasks(world)
    assert state is TaskState.FAILED
    assert failure is not None
    assert "cameraTilt" in failure
    assert not world.out.exists()
    assert _staging_is_empty(world)
    assert not world.outbox.made


def test_a_second_export_waits_for_the_first_and_lists_no_task_of_its_own(
    world: PublicationWorld, apart: ParkedApart
) -> None:
    world.service.export_package(world.coordinator, world.request())

    with pytest.raises(InvalidInputError, match="another export is still running"):
        world.service.export_package(world.coordinator, world.request())

    assert len(_tasks(world)) == 1
    apart.run_parked()
    # Once the first export ended, the next one starts (UC-11 V2.2, E6).
    world.service.export_package(world.coordinator, world.request())
    assert len(_tasks(world)) == 2


def test_a_core_that_closes_starts_no_export_and_leaves_no_task_running(
    world: PublicationWorld, apart: ParkedApart
) -> None:
    apart.closing = True

    world.service.export_package(world.coordinator, world.request())

    assert not apart.parked
    assert [(kind, state) for kind, state, _ in _tasks(world)] == [
        (TaskKind.EXPORT, TaskState.CANCELLED)
    ]
    assert not world.outbox.made
    # Nobody can retry a cancelled task, so no kept request may stay behind.
    assert _staging_is_empty(world)


def test_an_export_that_meets_the_closing_of_the_core_stops_whole_at_its_next_unit(
    world: PublicationWorld, apart: ParkedApart, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.service.export_package(world.coordinator, world.request())
    validations: list[ExportRequest] = []
    staged = world.staging.staged

    def validating(request: ExportRequest) -> StagedExport:
        validations.append(request)
        return staged(request)

    monkeypatch.setattr(world.staging, "staged", validating)

    apart.closing = True
    apart.run_parked()

    # The first unit stops the export, so the packages are never validated. A stop only before
    # the write would let the validation run, so this assertion tells the two stops apart.
    assert not validations
    # The state comes from ParkedApart, which runs each handed-back step at once. A closing core
    # drops the plain step that ``stopped`` hands back, so there the task stays Running and the
    # next start lists it as interrupted. Here the state shows only that the export reported a
    # stop, and no failure.
    assert [(state, failure) for _, state, failure in _tasks(world)] == [
        (TaskState.CANCELLED, None)
    ]
    assert not world.out.exists()
    assert _staging_holds_only_the_kept_export(world)
    assert not world.outbox.made


def test_the_work_apart_hands_its_progress_and_its_records_back_instead_of_writing_them(
    tmp_path: Path,
) -> None:
    apart = DeferredApart()
    with PublicationWorld.open(tmp_path / "data", apart=apart) as world:
        world.season()
        world.arrange_export()

        world.service.export_package(
            world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
        )

        # The thread apart built and wrote the package, and it left the list and the outbox to the
        # core's thread, whose steps have not run yet (D-1057, D-1059).
        assert len([path for path in world.out.iterdir() if not path.name.startswith(".")]) == 1
        assert [state for _, state, _ in _tasks(world)] == [TaskState.RUNNING]
        assert not world.outbox.made

        apart.run_waiting()

        assert [state for _, state, _ in _tasks(world)] == [TaskState.FINISHED]
        assert [record.type for record in world.outbox.made] == [
            RecordType.PACKAGE,
            RecordType.RELEASE,
        ]


class _HeldWrite(FolderDestination):
    """A destination whose write waits for the test, as the copy of 14 GB takes its minutes."""

    def __init__(self, staging: Staging) -> None:
        super().__init__(staging)
        self.reached = threading.Event()
        self.release = threading.Event()

    def write_package(
        self, request: ExportRequest, locks: Sequence[PackageLock] | None = None
    ) -> None:
        """Say that the write began, wait until the test lets it go, then write."""
        self.reached.set()
        assert self.release.wait(_PATIENCE), "the test never let the write go"
        super().write_package(request, locks)


def _let_go_once_closing(apart: ThreadsApart, held: _HeldWrite) -> threading.Thread:
    """Start the thread that lets the held write go once the runner is closing."""

    def watch() -> None:
        for _ in range(int(_PATIENCE / 0.01)):
            if apart.stopping:
                break
            threading.Event().wait(0.01)
        held.release.set()

    watcher = threading.Thread(target=watch)
    watcher.start()
    return watcher


def _visible_packages(world: PublicationWorld) -> list[Path]:
    return [path for path in world.out.iterdir() if not path.name.startswith(".")]


def test_a_quit_during_the_write_leaves_the_package_together_with_its_records(
    tmp_path: Path,
) -> None:
    apart, held = ThreadsApart(), {}

    def holding(staging: Staging) -> _HeldWrite:
        held["write"] = _HeldWrite(staging)
        return held["write"]

    with PublicationWorld.open(tmp_path / "data", apart=apart, destination=holding) as world:
        world.season()
        world.arrange_export()
        world.service.export_package(
            world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
        )
        assert held["write"].reached.wait(_PATIENCE), "the export did not reach its write"
        watcher = _let_go_once_closing(apart, held["write"])

        # The test's thread stands for the core's thread, which closes the runner while the
        # export copies, and the copy ends after the closing began (D-1059, D-1060).
        apart.close()
        watcher.join(_PATIENCE)

        assert len(_visible_packages(world)) == 1
        assert [record.type for record in world.outbox.made] == [
            RecordType.PACKAGE,
            RecordType.RELEASE,
        ]
        assert [state for _, state, _ in _tasks(world)] == [TaskState.FINISHED]


def test_a_quit_while_the_export_validates_stops_it_before_the_write(
    world: PublicationWorld, apart: ParkedApart, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.service.export_package(world.coordinator, world.request())
    staged = world.staging.staged

    def validating(request: ExportRequest) -> StagedExport:
        # The first read of the staging folder after the build is the validation's.
        apart.closing = True
        return staged(request)

    monkeypatch.setattr(world.staging, "staged", validating)

    apart.run_parked()

    # The state comes from ParkedApart, which runs each handed-back step at once. A closing core
    # drops the plain step that ``stopped`` hands back, so there the task stays Running and the
    # next start lists it as interrupted. Here the state shows only that the export reported a
    # stop, and no failure.
    assert [(state, failure) for _, state, failure in _tasks(world)] == [
        (TaskState.CANCELLED, None)
    ]
    assert not world.out.exists()
    assert _staging_holds_only_the_kept_export(world)
    assert not world.outbox.made


def test_a_failed_append_of_the_records_shows_in_the_list_as_the_task_s_failure(
    world: PublicationWorld, apart: ParkedApart, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_records: object) -> None:
        message = "the outbox's file refused the records"
        raise OSError(message)

    monkeypatch.setattr(world.outbox, "append", refuse)
    world.service.export_package(
        world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
    )

    # The step shows the failure and lets it go on, as the running core's ``run_waiting`` logs it.
    with pytest.raises(OSError, match="refused the records"):
        apart.run_parked()

    # The conclusion runs on the core's thread, where no caller waits for it, so the list is
    # the only place that tells the coordinator why her export did not end well.
    assert [(state, failure) for _, state, failure in _tasks(world)] == [
        (TaskState.FAILED, "the outbox's file refused the records")
    ]
    assert not world.outbox.made


def test_the_work_apart_keeps_the_designs_and_the_record_files_that_the_call_read(
    world: PublicationWorld, apart: ParkedApart, monkeypatch: pytest.MonkeyPatch
) -> None:
    read: dict[str, list[str] | dict[SamplingDesign, frozenset[SurveyId]]] = {}
    designs_of, used = DeploymentView.sampling_designs_of, RecordFileView.used

    def designs(
        view: DeploymentView, scope: ExportScope
    ) -> dict[SamplingDesign, frozenset[SurveyId]]:
        found = designs_of(view, scope)
        read["designs"] = found
        return found

    def files(view: RecordFileView) -> list[str]:
        found = used(view)
        read["files"] = found
        return found

    monkeypatch.setattr(DeploymentView, "sampling_designs_of", designs)
    monkeypatch.setattr(RecordFileView, "used", files)
    world.service.export_package(
        world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
    )
    counted = list(read["files"])

    # The lists that the views gave are the call's own, so a change of theirs while the thread
    # apart works must reach neither the package nor the release record (C8 of D-1066).
    read["designs"].clear()
    read["files"].clear()
    apart.run_parked()

    assert counted
    assert len(_visible_packages(world)) == 1
    assert [files for _, files in world.releases()] == [counted]
