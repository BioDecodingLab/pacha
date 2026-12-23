"""Contract tests of CardWork: the adapter over the owners' views gives what its fake gives.

Media reads what Models and datasets and the Desktop shell do with an imported card through
their views, opened read-only (D-1038, D-1057). Each test lists tasks through the shell's own
work, as a card's import does, or imports an archive, and asks both the adapter and the fake of
tests/support/media_world.py. The organisation has no current model, so no run follows the import,
and both give the empty run under the import's task (MQ18 in docs/design/media.md). Every card is
invented.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.media.adapters import ADAPTERS
from pacha.media.ports import CardWork
from pacha.shared_kernel.dtos import ClassificationTask
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import TaskId
from pacha.shared_kernel.records import card_named
from pacha.shared_kernel.values import ListedDownload
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.media_archive import MAPPED, PATTERNED, arrange_archive, confirmation
from tests.support.media_world import FakeCardWork, MediaWorld
from tests.support.module_files import ModuleFiles

LABEL: Final = "ST05_R3"


@pytest.fixture
def shell(module_files: ModuleFiles) -> Iterator[ShellSetup]:
    # The models' file exists with no run, as in an organisation without a current model.
    module_files.create(Module.MODELS)
    with shell_in(module_files.folder) as setup:
        yield setup


def _both(folder: Path, shell: ShellSetup) -> tuple[CardWork, CardWork]:
    return ADAPTERS.card_work(folder), FakeCardWork(shell)


def test_both_name_the_task_of_the_card_s_import_and_its_empty_run(
    module_files: ModuleFiles, shell: ShellSetup
) -> None:
    started = shell.work.start(TaskKind.IMPORT, shell.member, None, works_on=card_named(LABEL))
    adapter, fake = _both(module_files.folder, shell)

    answers = [
        (work.import_task_of(LABEL), work.classification_of(card_named(LABEL)))
        for work in (adapter, fake)
    ]

    empty = ClassificationTask(task=started.task, models=(), sequence_count=0)
    assert answers == [(started.task, empty), (started.task, empty)]


def test_both_list_the_downloads_that_name_their_work_and_have_not_finished(
    module_files: ModuleFiles, shell: ShellSetup
) -> None:
    # A finished download, one of a new version, which names no work, and an upload stay out.
    failed_take, stopped_take = uuid.UUID(int=8801), uuid.UUID(int=8802)
    failed = shell.work.start(TaskKind.DOWNLOAD, shell.member, 3, works_on=failed_take)
    failed.fail("the cloud store does not answer")
    shell.later()
    stopped = shell.work.start(TaskKind.DOWNLOAD, shell.member, 3, works_on=stopped_take)
    stopped.stopped()
    shell.work.start(TaskKind.DOWNLOAD, shell.member, 3, works_on=failed_take).finish()
    shell.work.start(TaskKind.DOWNLOAD, shell.member, 3)
    shell.work.start(TaskKind.UPLOAD, shell.member, 3, works_on=failed_take)

    answers = [work.unfinished_downloads() for work in _both(module_files.folder, shell)]

    listed = [
        ListedDownload(task=failed.task, works_on=failed_take, state=TaskState.FAILED),
        ListedDownload(task=stopped.task, works_on=stopped_take, state=TaskState.CANCELLED),
    ]
    assert answers == [listed, listed]


def test_both_refuse_a_card_whose_import_this_computer_never_listed(
    module_files: ModuleFiles, shell: ShellSetup
) -> None:
    shell.work.start(TaskKind.IMPORT, shell.member, None, works_on=card_named("ST05_R4"))
    adapter, fake = _both(module_files.folder, shell)

    for work in (adapter, fake):
        with pytest.raises(UnknownIdentifierError):
            work.import_task_of(LABEL)
        with pytest.raises(UnknownIdentifierError):
            work.classification_of(card_named(LABEL))


def test_both_name_the_archive_s_task_for_each_card_that_its_import_recorded(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.service.import_archive(world.coordinator, confirmation())
        # The models' file sits beside the shell's file and holds no run.
        ModuleFiles(tmp_path / "shell").create(Module.MODELS)
        adapter, fake = _both(tmp_path / "shell", world.shell)
        [archive] = [task.task for task in world.tasks() if task.kind is TaskKind.ARCHIVE_IMPORT]
        labels = [PurePosixPath(folder).name for folder in (PATTERNED, MAPPED)]

        answers = [
            [
                (work.import_task_of(label), work.classification_of(card_named(label)))
                for label in labels
            ]
            for work in (adapter, fake)
        ]

    empty = ClassificationTask(task=archive, models=(), sequence_count=0)
    assert answers == [[(archive, empty), (archive, empty)]] * 2


def test_both_tell_the_kind_and_the_state_of_a_listed_task_and_none_for_another(
    module_files: ModuleFiles, shell: ShellSetup
) -> None:
    upload = shell.start(TaskKind.UPLOAD)
    shell.service.cancel_task(shell.member, upload.task)
    upload.stopped()
    running = shell.start(TaskKind.DOWNLOAD)
    adapter, fake = _both(module_files.folder, shell)

    answers = [
        (
            work.standing_of(upload.task),
            work.standing_of(running.task),
            work.standing_of(TaskId(uuid.UUID(int=3))),
        )
        for work in (adapter, fake)
    ]

    expected = (
        (TaskKind.UPLOAD, TaskState.CANCELLED),
        (TaskKind.DOWNLOAD, TaskState.RUNNING),
        None,
    )
    assert answers == [expected, expected]
