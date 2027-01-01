"""Unit tests of the two views that tell Media what other modules do with an imported card.

Each test arranges rows in its own data folder, as their owners write them, and reads them
through the kernel's read-only views (D-1038, D-1057). The result of an import names the run of
the models in use over the card, which Models and datasets keeps (D-833), and the import's task,
which the Desktop shell's list keeps (D-1059, UC-14 main.4). The shell's list also gives when a
card's latest import started and which task imported an archive (UC-14 V1.3, V9.4). Every card,
archive, model and task is invented.
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

import pytest

from pacha.shared_kernel.dtos import ArchiveSource, ClassificationTask, ModelInUse
from pacha.shared_kernel.enumerations import InferenceRunState, TaskKind
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    TaskId,
)
from pacha.shared_kernel.records import archive_named, card_named
from pacha.shared_kernel.views import InferenceRunView, TaskView
from tests.support.module_files import ModuleFiles

LABEL: Final = "ST03_R1"
CARD: Final = card_named(LABEL)
OTHER_CARD: Final = card_named("ST03_R2")
ARCHIVE: Final = ArchiveSource(location="this computer", top_folder="/archives/2029")
OTHER_ARCHIVE: Final = ArchiveSource(location="this computer", top_folder="/archives/2030")
DETECTOR: Final = ModelId(uuid.UUID(int=8301))
SPECIES_MODEL: Final = ModelId(uuid.UUID(int=8302))
DETECTION: Final = ObservationFieldId(uuid.UUID(int=8311))
SPECIES: Final = ObservationFieldId(uuid.UUID(int=8312))
ANNOTATOR: Final = PersonId(uuid.UUID(int=8321))
MINE: Final = SequenceId(uuid.UUID(int=8341))
NOON: Final = dt.datetime(2030, 1, 7, 12, 0, tzinfo=dt.UTC)


def _minutes(minutes: int) -> dt.datetime:
    return NOON + dt.timedelta(minutes=minutes)


def _runs_view(files: ModuleFiles) -> InferenceRunView:
    files.arrange(
        Module.MODELS,
        "model",
        {"id": DETECTOR, "name": "Detector", "version": "v6", "jobs": frozenset({DETECTION})},
        {
            "id": SPECIES_MODEL,
            "name": "Especies",
            "version": "v3",
            "jobs": frozenset({SPECIES, DETECTION}),
        },
    )
    return InferenceRunView(files.owner_file(Module.MODELS))


@dataclasses.dataclass(frozen=True)
class _RunRow:  # pylint: disable=too-many-instance-attributes  # One field per column set.
    """One run of the models, as Models and datasets keeps it."""

    card: uuid.UUID | None = CARD
    minute: int = 0
    sequences: int = 1
    started_by: PersonId | None = None
    task: TaskId | None = None
    models: tuple[tuple[ModelId, bool], ...] = ((DETECTOR, False),)
    state: InferenceRunState = InferenceRunState.FINISHED
    sent: tuple[uuid.UUID, ...] = ()
    record: uuid.UUID | None = None


def _run(files: ModuleFiles, row: _RunRow) -> InferenceRunId:
    """Write one run of the models, with its task when this computer started it."""
    run = InferenceRunId(uuid.uuid4())
    files.arrange(
        Module.MODELS,
        "inference_run",
        {
            "id": run,
            "state": row.state,
            "cards": frozenset() if row.card is None else frozenset({row.card}),
            "started_by": row.started_by,
            "recorded_at": _minutes(row.minute),
            "record": row.record or uuid.uuid4(),
        },
    )
    files.arrange(
        Module.MODELS,
        "model_use",
        *(
            {"inference_run": run, "model": model, "untested_when_run": untested}
            for model, untested in row.models
        ),
    )
    sent = (*row.sent, *(uuid.uuid4() for _ in range(row.sequences)))
    files.arrange(
        Module.MODELS,
        "run_sequence",
        *({"inference_run": run, "sequence": sequence} for sequence in sent),
    )
    if row.task is not None:
        files.arrange(Module.MODELS, "run_task", {"run": run, "task": row.task})
    return run


def test_the_run_after_a_card_s_import_gives_its_task_models_and_sequences(
    module_files: ModuleFiles,
) -> None:
    view = _runs_view(module_files)
    task = TaskId(uuid.uuid4())
    _run(
        module_files,
        _RunRow(sequences=3, task=task, models=((SPECIES_MODEL, True), (DETECTOR, False))),
    )

    found = view.classification_of(CARD)

    # Each model shows with its version and its first job by identifier, as the run picked it,
    # and the species model keeps the mark «sin probar» it had at the run's start (D-851).
    assert found == ClassificationTask(
        task=task,
        models=(
            ModelInUse(model=DETECTOR, name="Detector v6", job=DETECTION, untested=False),
            ModelInUse(model=SPECIES_MODEL, name="Especies v3", job=DETECTION, untested=True),
        ),
        sequence_count=3,
    )


def test_a_card_imported_again_gives_the_later_run_of_this_computer(
    module_files: ModuleFiles,
) -> None:
    view = _runs_view(module_files)
    later = TaskId(uuid.uuid4())
    _run(module_files, _RunRow(minute=0, sequences=5, task=TaskId(uuid.uuid4())))
    _run(module_files, _RunRow(minute=10, sequences=2, task=later))
    # An annotator's own run and another computer's run come later and do not count: the first
    # has a person who started it, the second no task on this computer (D-856, D-1059).
    _run(module_files, _RunRow(minute=20, started_by=ANNOTATOR, task=TaskId(uuid.uuid4())))
    _run(module_files, _RunRow(minute=30))

    found = view.classification_of(CARD)

    assert (found.task, found.sequence_count) == (later, 2)


@pytest.mark.parametrize(
    "row",
    [
        pytest.param(_RunRow(card=OTHER_CARD, task=TaskId(uuid.UUID(int=1))), id="another card"),
        pytest.param(_RunRow(), id="another computer's run"),
        pytest.param(
            _RunRow(started_by=ANNOTATOR, task=TaskId(uuid.UUID(int=2))), id="a person's run"
        ),
    ],
)
def test_a_card_without_a_run_here_after_its_import_has_no_classification(
    module_files: ModuleFiles, row: _RunRow
) -> None:
    view = _runs_view(module_files)
    _run(module_files, row)

    with pytest.raises(LookupError, match="ran no model over the card"):
        view.classification_of(CARD)


def test_a_card_gives_the_state_of_its_latest_run_whoever_started_it(
    module_files: ModuleFiles,
) -> None:
    view = _runs_view(module_files)
    _run(module_files, _RunRow(minute=0, task=TaskId(uuid.uuid4())))
    _run(module_files, _RunRow(minute=10, started_by=ANNOTATOR, state=InferenceRunState.RUNNING))
    _run(module_files, _RunRow(card=OTHER_CARD, minute=20, state=InferenceRunState.FAILED))

    assert view.state_after(CARD, set()) == InferenceRunState.RUNNING


def test_a_card_that_no_run_named_has_no_state(module_files: ModuleFiles) -> None:
    view = _runs_view(module_files)
    _run(module_files, _RunRow(card=OTHER_CARD))

    with pytest.raises(LookupError, match="no run of the models covered the card"):
        view.state_after(CARD, {MINE})


def test_a_card_counts_a_run_over_a_survey_that_was_sent_one_of_its_sequences(
    module_files: ModuleFiles,
) -> None:
    view = _runs_view(module_files)
    _run(module_files, _RunRow(card=None, sent=(MINE,), state=InferenceRunState.FINISHED))

    assert view.state_after(CARD, {MINE, SequenceId(uuid.uuid4())}) == InferenceRunState.FINISHED


def test_the_later_record_orders_two_runs_of_one_stamp(module_files: ModuleFiles) -> None:
    view = _runs_view(module_files)
    first, second = uuid.UUID(int=8331), uuid.UUID(int=8332)
    _run(module_files, _RunRow(record=second, state=InferenceRunState.FAILED))
    _run(module_files, _RunRow(record=first, state=InferenceRunState.RUNNING))

    assert view.state_after(CARD, set()) == InferenceRunState.FAILED


def _task(files: ModuleFiles, kind: TaskKind, minute: int, *works_on: uuid.UUID) -> TaskId:
    task = TaskId(uuid.uuid4())
    files.arrange(
        Module.DESKTOP_SHELL,
        "background_task",
        {"id": task, "kind": kind, "started_at": _minutes(minute)},
    )
    files.arrange(
        Module.DESKTOP_SHELL,
        "task_works_on",
        *({"task": task, "works_on": subject} for subject in works_on),
    )
    return task


def test_a_card_names_the_task_of_its_import_by_label_or_by_identifier(
    module_files: ModuleFiles,
) -> None:
    task = _task(module_files, TaskKind.IMPORT, 0, CARD)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    assert view.import_task_of(LABEL) == task
    assert view.import_task_of(f"/cards/{LABEL}") == task
    assert view.import_task_of(CARD) == task


def test_a_card_imported_twice_names_its_later_import(module_files: ModuleFiles) -> None:
    _task(module_files, TaskKind.IMPORT, 0, CARD)
    later = _task(module_files, TaskKind.IMPORT, 10, CARD)
    # Another card's import and a task of another kind on the card start later and do not count.
    _task(module_files, TaskKind.IMPORT, 20, OTHER_CARD)
    _task(module_files, TaskKind.UPLOAD, 30, CARD)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    assert view.import_task_of(LABEL) == later


def test_each_card_of_an_archive_names_the_archive_s_task(module_files: ModuleFiles) -> None:
    archive = _task(module_files, TaskKind.ARCHIVE_IMPORT, 0, CARD, OTHER_CARD)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    assert [view.import_task_of(LABEL), view.import_task_of(OTHER_CARD)] == [archive, archive]


def test_a_card_names_the_later_of_its_own_import_and_its_archive_s(
    module_files: ModuleFiles,
) -> None:
    _task(module_files, TaskKind.ARCHIVE_IMPORT, 0, CARD, OTHER_CARD)
    alone = _task(module_files, TaskKind.IMPORT, 10, CARD)
    second_archive = _task(module_files, TaskKind.ARCHIVE_IMPORT, 20, OTHER_CARD)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    assert [view.import_task_of(CARD), view.import_task_of(OTHER_CARD)] == [alone, second_archive]


def test_a_computer_that_lists_no_import_of_the_card_names_no_task(
    module_files: ModuleFiles,
) -> None:
    _task(module_files, TaskKind.IMPORT, 0, OTHER_CARD)
    # An import of a folder with no name of its own names no card (MR9).
    _task(module_files, TaskKind.IMPORT, 10)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    with pytest.raises(UnknownIdentifierError, match="lists no import of the card"):
        view.import_task_of(LABEL)


def test_a_label_without_a_folder_name_names_no_task(module_files: ModuleFiles) -> None:
    module_files.create(Module.DESKTOP_SHELL)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    with pytest.raises(ValueError, match="no name of its own"):
        view.import_task_of("/")


def test_an_archive_names_the_task_of_its_later_import(module_files: ModuleFiles) -> None:
    _task(module_files, TaskKind.ARCHIVE_IMPORT, 0, archive_named(ARCHIVE), CARD)
    later = _task(module_files, TaskKind.ARCHIVE_IMPORT, 10, archive_named(ARCHIVE))
    # Another archive's import starts later and does not count.
    _task(module_files, TaskKind.ARCHIVE_IMPORT, 20, archive_named(OTHER_ARCHIVE), OTHER_CARD)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    assert view.import_task_of(ARCHIVE) == later


def test_an_archive_that_this_computer_never_imported_names_no_task(
    module_files: ModuleFiles,
) -> None:
    # Two imports name the card ST03_R1, another archive's and the card's own, and neither is an
    # import of this archive.
    _task(module_files, TaskKind.ARCHIVE_IMPORT, 0, archive_named(OTHER_ARCHIVE), CARD)
    _task(module_files, TaskKind.IMPORT, 10, CARD)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    with pytest.raises(UnknownIdentifierError, match="no import of the archive /archives/2029"):
        view.import_task_of(ARCHIVE)


def test_a_card_imported_twice_started_its_import_when_the_later_task_joined_the_list(
    module_files: ModuleFiles,
) -> None:
    _task(module_files, TaskKind.IMPORT, 0, CARD)
    _task(module_files, TaskKind.ARCHIVE_IMPORT, 10, archive_named(ARCHIVE), CARD)
    # Another card's import starts later and does not count.
    _task(module_files, TaskKind.IMPORT, 20, OTHER_CARD)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    assert view.import_started_at(LABEL) == _minutes(10)


def test_a_card_that_this_computer_never_imported_has_no_import_start(
    module_files: ModuleFiles,
) -> None:
    _task(module_files, TaskKind.IMPORT, 0, OTHER_CARD)
    view = TaskView(module_files.owner_file(Module.DESKTOP_SHELL))

    with pytest.raises(UnknownIdentifierError, match="no import of the card ST03_R1"):
        view.import_started_at(LABEL)
