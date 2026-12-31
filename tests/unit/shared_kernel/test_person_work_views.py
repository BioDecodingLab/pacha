"""Unit tests of the counts of what a person imported, started and accepted (UC-36 Retrieve).

Each test arranges the rows of the module that owns them in its own data folder, and reads them
through the kernel's read-only views (D-1038, D-1057). Every person and thing is invented.
"""

import uuid
from typing import Final

from pacha.shared_kernel.enumerations import FileState, InferenceRunState, TrainingRunState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import (
    BatchView,
    DeploymentView,
    EpicollectEntryView,
    MediaView,
    ModelsView,
)
from tests.support.module_files import ModuleFiles

_SHE: Final = PersonId(uuid.UUID(int=81))
_ANOTHER: Final = PersonId(uuid.UUID(int=82))


def _models(files: ModuleFiles) -> ModelsView:
    return ModelsView(files.owner_file(Module.MODELS))


def test_a_person_started_her_runs_of_both_kinds_in_any_state(module_files: ModuleFiles) -> None:
    training = [
        {"started_by": _SHE, "state": TrainingRunState.QUEUED},
        {"started_by": _SHE, "state": TrainingRunState.FAILED},
        {"started_by": _ANOTHER, "state": TrainingRunState.QUEUED},
    ]
    module_files.arrange(Module.MODELS, "training_run", *training)
    # PACHA makes a run after each import, and that run names nobody (D-856).
    inference = [
        {"started_by": person, "state": InferenceRunState.FINISHED} for person in (_SHE, None)
    ]
    module_files.arrange(Module.MODELS, "inference_run", *inference)

    models = _models(module_files)

    assert (models.started_by(_SHE), models.started_by(_ANOTHER)) == (3, 1)


def test_a_person_without_a_run_started_none(module_files: ModuleFiles) -> None:
    module_files.arrange(Module.MODELS, "inference_run", {"started_by": None})

    assert _models(module_files).started_by(_SHE) == 0


def test_a_person_accepted_the_models_of_her_acceptances_and_of_no_rejection(
    module_files: ModuleFiles,
) -> None:
    decisions = module_files.arrange(
        Module.MODELS, "model_decision", *({"decided_by": p} for p in (_SHE, _SHE, _SHE, _ANOTHER))
    )
    # Her third decision rejected its model, so it has no acceptance.
    accepted = [{"id": decision} for decision in (*decisions[:2], decisions[3])]
    module_files.arrange(Module.MODELS, "acceptance", *accepted)

    models = _models(module_files)

    assert (models.accepted_by(_SHE), models.accepted_by(_ANOTHER)) == (2, 1)


def test_a_person_imported_the_media_that_name_her_whatever_became_of_the_files(
    module_files: ModuleFiles,
) -> None:
    states = (FileState.AVAILABLE, FileState.ERASED, FileState.LOST)
    hers: list[dict[str, object]] = [{"imported_by": _SHE, "file_state": state} for state in states]
    media = module_files.arrange(
        Module.MEDIA, "media", *hers, {"imported_by": _ANOTHER, "file_state": FileState.AVAILABLE}
    )
    # The last of hers is a photo that she brought to an individual, which no card holds.
    module_files.arrange(Module.MEDIA, "brought_photo", {"id": media[2]})
    module_files.arrange(Module.MEDIA, "card_medium", *({"id": each} for each in media[:2]))

    view = MediaView(
        module_files.owner_file(Module.MEDIA),
        BatchView(module_files.owner_file(Module.ANNOTATION)),
        DeploymentView(module_files.owner_file(Module.FIELD_REGISTER)),
        local_store=module_files.folder,
    )

    assert (view.imported_by(_SHE), view.imported_by(_ANOTHER)) == (3, 1)


def test_a_person_imported_the_entries_that_name_her(module_files: ModuleFiles) -> None:
    entries: list[dict[str, object]] = [
        {"imported_by": _SHE, "no_longer_in_epicollect": False},
        {"imported_by": _SHE, "no_longer_in_epicollect": True},
        {"imported_by": _ANOTHER},
    ]
    module_files.arrange(Module.FIELD_REGISTER, "epicollect_entry", *entries)

    view = EpicollectEntryView(module_files.owner_file(Module.FIELD_REGISTER))

    assert (view.imported_by(_SHE), view.imported_by(_ANOTHER)) == (2, 1)
