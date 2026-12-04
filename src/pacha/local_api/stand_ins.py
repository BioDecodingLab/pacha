"""The stand-ins that serve each part of a service that a later task builds.

A stand-in refuses every call with NotImplementedError, which the local API answers as an
operation that its task has not built (501, D-1114). Each one waits for the task that builds an
adapter (C12 of D-1066) or reads another module's data through its owner's view (D-1038), and
that task replaces it with one line in ``core.py``. Media's stand-in lives in
``media_stand_ins.py``.
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NoReturn

from pacha.models.ports import ScopedSequences
from pacha.models.runs import RunOrder
from pacha.shared_kernel.dtos import (
    BackupHeld,
    DownloadOutcome,
    HardwareNeed,
    InferenceScope,
    ModelToImport,
    PendingItem,
    SearchMatch,
)
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    StorageAccountId,
)
from pacha.shared_kernel.views import OwnerFile, PendingWorkView, SearchView


def not_built(part: str) -> NoReturn:
    """Refuse a call that needs a part no task has built, so the local API answers 501.

    Args:
        part: The part that the call needs, which the error's message names.

    Raises:
        NotImplementedError: Always.
    """
    message = f"no adapter serves {part} yet, so the operation that needs it cannot run"
    raise NotImplementedError(message)


class PendingWorkNotBuilt(PendingWorkView):
    """The view of the work that waits for each role, which no module serves yet.

    UC-51 main.2 reads each kind of pending item through the view of the module that owns it, and
    no task builds those views yet. Until then a read raises NotImplementedError, so
    get_pending_work answers 501.
    """

    def __init__(self, folder: Path) -> None:
        """Name the data folder as the view's file, since no single module owns the waiting work.

        Args:
            folder: PACHA's data folder, which the stand-in never reads.
        """
        super().__init__(OwnerFile(folder))

    def pending_of(self, member: PersonId, role: Role) -> list[PendingItem]:
        """Refuse to list a role's waiting work, since no view serves the read.

        Args:
            member: The person.
            role: One of her roles in force.

        Raises:
            NotImplementedError: Always.
        """
        del member, role  # No view reads the waiting work.
        not_built("the waiting work of a role")


class SearchNotBuilt(SearchView):
    """The view of the names that a person's roles let her find, which no module serves yet.

    The names belong to several modules, and no task builds their views yet. Until then a read
    raises NotImplementedError, so list_matches answers 501.
    """

    def __init__(self, folder: Path) -> None:
        """Name the data folder as the view's file, since no single module owns the names.

        Args:
            folder: PACHA's data folder, which the stand-in never reads.
        """
        super().__init__(OwnerFile(folder))

    def names_containing(self, name_part: str, roles: set[Role]) -> list[SearchMatch]:
        """Refuse to find names, since no view serves the read.

        Args:
            name_part: The text that a name holds.
            roles: The roles in force of the person who searches.

        Raises:
            NotImplementedError: Always.
        """
        del name_part, roles  # No view reads the names.
        not_built("the names that a person may find")


class ReleaseFilesNotBuilt:
    """Serves the files of the folder of releases, which no adapter serves yet.

    While the repository is private, the versions come from a folder of releases in the
    organisation's own cloud folder (D-1074). The release tasks build the adapter over the cloud
    store, and until then each call raises NotImplementedError, which the local API answers as an
    operation that its task has not built (501).
    """

    def version_records(self, account: StorageAccountId | None) -> list[bytes]:
        """Refuse to read the version records, since no adapter reads the folder.

        Args:
            account: The storage account whose folder to read, or None for the organisation's.

        Raises:
            NotImplementedError: Always.
        """
        del account  # No adapter reads the folder.
        not_built("the folder of releases")

    def copy_package(self, package: str, destination: Path, report: Callable[[int], bool]) -> bool:
        """Refuse to copy a package, since no adapter reads the folder.

        Args:
            package: The package's file name.
            destination: The local file to write.
            report: The caller's report of the bytes copied.

        Raises:
            NotImplementedError: Always.
        """
        del package, destination, report  # No adapter reads the folder.
        not_built("the folder of releases")


class ModelsPartsNotBuilt:
    """Serves the ports of Models and datasets that no adapter serves yet.

    The public model source (S12 of D-1061), the cloud store's removal of a weights file, the
    weights files that the cloud store holds, the values of the fields and the hardware of this
    computer wait for the tasks that build their adapters and read the views of Synchronisation
    and membership and of Annotation (D-1038). Task MD-VALUES serves ``JobValues``, task
    MD-HARDWARE serves ``HardwareFit``, and task MD-FILES serves ``CloudFiles.file_size`` with the
    other methods of ``CloudFiles``. Until then each call raises NotImplementedError, which the
    local API answers as an operation that its task has not built (501).
    """

    def check_runnable(self, model_to_import: ModelToImport) -> bool:
        """Refuse to check that a model runs, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def weights_size(self, model_to_import: ModelToImport) -> float:
        """Refuse to size a model's weights, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def store_weights(self, model_to_import: ModelToImport) -> None:
        """Refuse to store a model's weights, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def last_download(self, model_to_import: ModelToImport) -> DownloadOutcome:
        """Refuse to report a model's download, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def categories_of(self, model_to_import: ModelToImport) -> list[str]:
        """Refuse to list a model's categories, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def remove_file(self, model: ModelId) -> None:
        """Refuse to remove a weights file, since no adapter writes the cloud store.

        Args:
            model: The model whose weights file goes.

        Raises:
            NotImplementedError: Always.
        """
        del model  # No adapter writes the cloud store.
        not_built("the removal of weights files from the cloud store")

    def may_delete(self, member: PersonId) -> bool:
        """Refuse to say whether an account may delete weights files, since no view serves it.

        Args:
            member: The person.

        Raises:
            NotImplementedError: Always.
        """
        del member  # No view reads the storage accounts.
        not_built("the weights files of the cloud store")

    def file_exists(self, m: ModelId) -> bool:
        """Refuse to say whether the cloud store holds a weights file, since no view serves it.

        Args:
            m: The model.

        Raises:
            NotImplementedError: Always.
        """
        del m  # No view reads the cloud files.
        not_built("the weights files of the cloud store")

    def file_size(self, model: ModelId) -> int:
        """Refuse to size a weights file in the cloud store, since no view serves it.

        Args:
            model: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model  # No view reads the cloud files.
        not_built("the weights files of the cloud store")

    def has_job(self, job: ObservationFieldId) -> bool:
        """Refuse to say whether a field exists, since no view of Annotation serves it yet.

        Args:
            job: The field.

        Raises:
            NotImplementedError: Always.
        """
        del job  # No view reads the fields.
        not_built("the fields and their values")

    def closest_to(self, category: str, job: ObservationFieldId) -> FieldValueId | None:
        """Refuse to match a category to a value, since no view of Annotation serves it yet.

        Args:
            category: The category of a model.
            job: The field.

        Raises:
            NotImplementedError: Always.
        """
        del category, job  # No view reads the values of a field.
        not_built("the fields and their values")

    def need_of(self, model_to_import: ModelToImport) -> HardwareNeed:
        """Refuse to say what a model needs, since no adapter knows this computer's hardware.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the hardware.
        not_built("the hardware of this computer")

    def sequences_in(self, scope: InferenceScope) -> list[ScopedSequences]:
        """Refuse to list the sequences of what a person chose, since no view serves it yet.

        Args:
            scope: The cards, deployments, survey and batches she chose.

        Raises:
            NotImplementedError: Always.
        """
        del scope  # No view of Media, Annotation and the Field register serves the scope.
        not_built("the sequences of a run's scope")

    def readable(self, sequences: Sequence[SequenceId]) -> list[SequenceId]:
        """Refuse to tell which sequences PACHA can read, since PACHA's start builds no line yet.

        Args:
            sequences: The sequences.

        Raises:
            NotImplementedError: Always.
        """
        del sequences  # PACHA's start wires the line of runs with the worker.
        not_built("the line of inference runs")

    def start(self, order: RunOrder) -> InferenceRunId:
        """Refuse to start a run, since PACHA's start builds no line of runs yet.

        Args:
            order: The run.

        Raises:
            NotImplementedError: Always.
        """
        del order  # PACHA's start wires the line of runs with the worker.
        not_built("the line of inference runs")

    def cancel(self, run: InferenceRunId, member: PersonId) -> None:
        """Refuse to cancel a run, since PACHA's start builds no line of runs yet.

        Args:
            run: The run.
            member: The person who cancels it.

        Raises:
            NotImplementedError: Always.
        """
        del run, member  # PACHA's start wires the line of runs with the worker.
        not_built("the line of inference runs")

    def retry(self, run: InferenceRunId, member: PersonId) -> None:
        """Refuse to retry a run, since PACHA's start builds no line of runs yet.

        Args:
            run: The run.
            member: The person who retries it.

        Raises:
            NotImplementedError: Always.
        """
        del run, member  # PACHA's start wires the line of runs with the worker.
        not_built("the line of inference runs")


class PersonActivityNotBuilt:
    """Serves Synchronisation and membership's reads of a person's work until their views exist.

    Media's BackupView and MediaView and Models and datasets' ModelView keep their skeleton
    bodies, and the Field register has no view of the entries a person imported. Each call
    therefore refuses, so get_person, get_person_removal and get_anonymisation_warning answer
    501 until the tasks of those views replace this stand-in in ``core.py`` (D-1038).
    """

    def backups_holding_person_files(self, person: PersonId) -> list[BackupHeld]:
        """Refuse, since Media's view of the backups has no body yet.

        Args:
            person: The person.

        Raises:
            NotImplementedError: Always.
        """
        del person  # No view answers.
        not_built("Media's view of the backups that hold a person's files")

    def imported_by(self, person: PersonId) -> int:
        """Refuse, since Media's and the Field register's views of imports have no body yet.

        Args:
            person: The person.

        Raises:
            NotImplementedError: Always.
        """
        del person  # No view answers.
        not_built("the views of the media and the entries that a person imported")

    def started_by(self, person: PersonId) -> int:
        """Refuse, since the view of Models and datasets has no body yet.

        Args:
            person: The person.

        Raises:
            NotImplementedError: Always.
        """
        del person  # No view answers.
        not_built("the view of the runs that a person started")

    def accepted_by(self, person: PersonId) -> int:
        """Refuse, since the view of Models and datasets has no body yet.

        Args:
            person: The person.

        Raises:
            NotImplementedError: Always.
        """
        del person  # No view answers.
        not_built("the view of the models that a person accepted")
