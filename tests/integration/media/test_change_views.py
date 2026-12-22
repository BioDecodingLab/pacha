"""Contract tests of ChangeViews: the adapter over the owners' views gives what its fake gives.

Media reads when a card's latest import started and which task imported an archive from the
Desktop shell's list of background work, through the shell's view, opened read-only (D-1038,
D-1057, D-1059). Each test lists tasks through the shell's own work, as a card's import does, or
imports an archive, and asks both the adapter and the fake of tests/support/media_world.py. The
other four reads have no owner's view yet, so the adapter refuses them as not built, which the
local API answers with 501. Every card and archive is invented.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path, PurePosixPath
from typing import Final, NoReturn

import pytest

from pacha.media.adapters import ADAPTERS
from pacha.media.ports import ChangeViews
from pacha.shared_kernel.dtos import ArchiveSource
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import BatchId, DeploymentId, MediaId, SequenceId
from pacha.shared_kernel.records import archive_named, card_named
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.media_archive import MAPPED, PATTERNED, SOURCE, arrange_archive, confirmation
from tests.support.media_world import FakeChangeViews, MediaWorld
from tests.support.module_files import ModuleFiles

LABEL: Final = "ST05_R3"

NO_VIEW: Final[dict[str, Callable[[ChangeViews], object]]] = {
    "authors_of": lambda views: views.authors_of(SequenceId(uuid.UUID(int=1))),
    "code_of": lambda views: views.code_of(BatchId(uuid.UUID(int=2))),
    "station_protected": lambda views: views.station_protected(DeploymentId(uuid.UUID(int=3))),
    "dataset_marks": lambda views: views.dataset_marks(frozenset({MediaId(uuid.UUID(int=4))})),
}
"""The reads that wait for their owners' views, each with an invented argument."""


@pytest.fixture
def shell(module_files: ModuleFiles) -> Iterator[ShellSetup]:
    with shell_in(module_files.folder) as setup:
        yield setup


def _both(folder: Path, shell: ShellSetup) -> tuple[ChangeViews, ChangeViews]:
    return ADAPTERS.changes(folder), FakeChangeViews(shell)


def test_both_give_the_start_of_the_card_s_later_import(
    module_files: ModuleFiles, shell: ShellSetup
) -> None:
    shell.work.start(TaskKind.IMPORT, shell.member, None, works_on=card_named(LABEL))
    later = shell.clock.advance(dt.timedelta(minutes=5))
    shell.work.start(TaskKind.IMPORT, shell.member, None, works_on=card_named(LABEL))
    adapter, fake = _both(module_files.folder, shell)

    starts = [views.import_started_at(f"/cards/{LABEL}") for views in (adapter, fake)]

    assert starts == [later, later]


def test_both_refuse_both_reads_on_a_computer_that_lists_no_import(
    module_files: ModuleFiles, shell: ShellSetup
) -> None:
    # A download of the card is no import of it.
    shell.work.start(TaskKind.DOWNLOAD, shell.member, None, works_on=card_named(LABEL))
    adapter, fake = _both(module_files.folder, shell)

    for views in (adapter, fake):
        with pytest.raises(UnknownIdentifierError):
            views.import_started_at(LABEL)
        with pytest.raises(UnknownIdentifierError):
            views.archive_task_of(SOURCE)


def test_both_answer_for_the_card_and_the_archive_asked_and_refuse_any_other(
    module_files: ModuleFiles, shell: ShellSetup
) -> None:
    card_started = shell.clock.now()
    shell.work.start(TaskKind.IMPORT, shell.member, None, works_on=card_named(LABEL))
    shell.clock.advance(dt.timedelta(minutes=5))
    archive = shell.work.start(
        TaskKind.ARCHIVE_IMPORT, shell.member, None, works_on=archive_named(SOURCE)
    )
    adapter, fake = _both(module_files.folder, shell)

    answers = [
        (views.import_started_at(LABEL), views.archive_task_of(SOURCE)) for views in (adapter, fake)
    ]

    # The archive's import started later and named no card yet, so the card keeps its own start.
    expected = (card_started, archive.task)
    assert answers == [expected, expected]
    other = ArchiveSource(location=SOURCE.location, top_folder="/another archive")
    for views in (adapter, fake):
        with pytest.raises(UnknownIdentifierError):
            views.import_started_at("ST05_R4")
        with pytest.raises(UnknownIdentifierError):
            views.archive_task_of(other)


def test_an_archive_s_import_that_cannot_read_its_folders_still_names_its_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unplugged(source: ArchiveSource) -> NoReturn:
        message = f"the drive of {source.top_folder} is not connected"
        raise OSError(message)

    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        monkeypatch.setattr(world.source, "read_tree", unplugged)

        with pytest.raises(OSError, match="is not connected"):
            world.service.import_archive(world.coordinator, confirmation())

        # The import names its archive as its task joins the list, before it reads any folder, so
        # an import that fails, runs or is cancelled is found too (MQ19 of docs/design/media.md).
        [failed] = world.tasks()
        assert failed.state is TaskState.FAILED
        assert ADAPTERS.changes(tmp_path / "shell").archive_task_of(SOURCE) == failed.task


def test_both_name_the_archive_s_task_and_its_start_for_each_card_that_it_imported(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.service.import_archive(world.coordinator, confirmation())
        adapter, fake = _both(tmp_path / "shell", world.shell)
        [archive] = [task for task in world.tasks() if task.kind is TaskKind.ARCHIVE_IMPORT]
        labels = [PurePosixPath(folder).name for folder in (PATTERNED, MAPPED)]

        answers = [
            (views.archive_task_of(SOURCE), [views.import_started_at(label) for label in labels])
            for views in (adapter, fake)
        ]

    # The import named its archive when its task joined the list, and each card as its copy
    # started, so the archive and both cards find the one task (UC-14 V9.4).
    expected = (archive.task, [archive.started_at, archive.started_at])
    assert answers == [expected, expected]


@pytest.mark.parametrize("read", NO_VIEW.values(), ids=NO_VIEW.keys())
def test_the_adapter_refuses_each_read_that_no_owner_s_view_serves_yet(
    module_files: ModuleFiles, read: Callable[[ChangeViews], object]
) -> None:
    adapter = ADAPTERS.changes(module_files.folder)

    with pytest.raises(NotImplementedError, match="no view gives Media"):
        read(adapter)
