"""Contract tests of ChangeViews: the adapter over the owners' views gives what its fake gives.

Media reads the authors and the batches from Annotation's file, a station's protection from the
Field register's file, the dataset versions from the file of Models and datasets, and the import
tasks from the Desktop shell's list of background work. Each read goes through the owner's view,
opened read-only (D-1038, D-1057, D-1059). In each test the owner's own service or subscriber
writes the rows, and the test asks both the adapter and the fake of tests/support/media_world.py.
Every card, archive and person is invented.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Final, NoReturn

import pytest

from pacha.media.adapters import ADAPTERS
from pacha.media.ports import ChangeViews
from pacha.shared_kernel.dtos import ArchiveSource, DatasetVersionMark
from pacha.shared_kernel.enumerations import BatchState, TaskKind, TaskState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import BatchCode, BatchId
from pacha.shared_kernel.records import archive_named, card_named
from tests.support.annotation import PartitionWorld
from tests.support.batch_acts import ActScene
from tests.support.consensus import FoundedBatch
from tests.support.datasets import generate, medium_id, scope, station_id
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.field_register_reactions import (
    PACA,
    Placed,
    Scene,
    answer,
    arrive_waiting,
    hand,
    medium,
)
from tests.support.media_archive import MAPPED, PATTERNED, SOURCE, arrange_archive, confirmation
from tests.support.media_world import FakeChangeViews, MediaWorld
from tests.support.models import ModelsWorld
from tests.support.module_files import ModuleFiles

LABEL: Final = "ST05_R3"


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


def test_both_name_who_answered_a_sequence_and_nobody_for_one_without_answers(
    tmp_path: Path, shell: ShellSetup
) -> None:
    with PartitionWorld.open(tmp_path / "annotation") as world:
        batch = FoundedBatch.found(world, sequences=2)
        voters = [batch.take() for _ in range(2)]
        for voter in voters:
            batch.answer(voter, "Animal", "Camina")
        answered, untouched = batch.offer.sequences
        adapter, fake = ADAPTERS.changes(world.folder), FakeChangeViews(shell)
        fake.authors[answered] = frozenset(voter.person for voter in voters)

        # An answer names its author before its record reaches the shared folder (D-370).
        answers = [
            (views.authors_of(answered), views.authors_of(untouched)) for views in (adapter, fake)
        ]

    assert answers == [(fake.authors[answered], frozenset())] * 2


def test_both_give_the_code_of_the_batch_asked_a_deleted_one_too_and_refuse_one_that_is_missing(
    tmp_path: Path, shell: ShellSetup
) -> None:
    with PartitionWorld.open(tmp_path / "annotation") as world:
        act = ActScene.cut(world, sequences=1)
        offers = [act.offer, act.scene.annotation_batch(sequences=1)]
        world.service.delete_batch(act.coordinator, act.offer.batch)
        act.land()
        assert act.state()[0] == BatchState.DELETED
        codes = {
            BatchId(uuid.UUID(str(batch))): BatchCode(str(code))
            for batch, code in world.rows("SELECT id, code FROM batch")
        }
        adapter, fake = ADAPTERS.changes(world.folder), FakeChangeViews(shell, codes=codes)

        answers = [[views.code_of(offer.batch) for offer in offers] for views in (adapter, fake)]

        expected = [codes[offer.batch] for offer in offers]
        assert len(set(expected)) == 2
        assert answers == [expected, expected]
        for views in (adapter, fake):
            with pytest.raises(UnknownIdentifierError):
                views.code_of(BatchId(uuid.UUID(int=2)))


def test_both_tell_the_station_that_an_answer_naming_a_sensitive_species_protected(
    tmp_path: Path, shell: ShellSetup
) -> None:
    with Scene.open(tmp_path) as scene:
        world = scene.world
        hand(world, medium(world, 1, Placed(scene.first, sequence=40), 0))
        hand(world, medium(world, 2, Placed(scene.second, sequence=41), 0))
        arrive_waiting(world, minute=1)
        adapter, fake = ADAPTERS.changes(world.folder), FakeChangeViews(shell)
        both = (scene.first, scene.second)
        before = [adapter.station_protected(each) for each in both]

        hand(world, answer(world, 40, 10, PACA))

        fake.protected.add(scene.first)
        after = [[views.station_protected(each) for each in both] for views in (adapter, fake)]

    assert before == [False, False]
    assert after == [[True, False], [True, False]]


def test_both_mark_the_version_that_models_and_datasets_generated_over_a_moved_medium(
    tmp_path: Path, shell: ShellSetup
) -> None:
    asked, not_asked, stays = medium_id(1, 0), medium_id(1, 1), medium_id(3, 0)
    home, target = str(uuid.UUID(int=2001)), str(uuid.uuid4())
    with ModelsWorld.open(tmp_path / "models") as world:
        version = generate(world, content=scope())
        adapter = ADAPTERS.changes(world.folder)
        before = adapter.dataset_marks(frozenset({asked, not_asked, stays}))

        # The records of the Field register and of Media reach the subscriber as they are made, so
        # the mark is there before the exchange sends them (D-370, D-1056).
        world.outbox.append(
            world.record("Deployment", {"id": target, "station": str(station_id(2))}),
            *(
                world.record(
                    "CardMedium", {"id": str(moved), "deployment": target, "moved_from": home}
                )
                for moved in (asked, not_asked)
            ),
        )

        whole = DatasetVersionMark(
            dataset_version=version,
            evaluations=frozenset(),
            media_now_elsewhere=frozenset({asked, not_asked}),
        )
        fake = FakeChangeViews(shell, marks=(whole,))
        answers = [
            [views.dataset_marks(frozenset(media)) for media in ({asked, stays}, {stays})]
            for views in (adapter, fake)
        ]

    narrowed = whole.model_copy(update={"media_now_elsewhere": frozenset({asked})})
    assert before == ()
    assert answers == [[(narrowed,), ()], [(narrowed,), ()]]
