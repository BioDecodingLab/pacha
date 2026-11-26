"""The stand-ins that serve each part of a service that a later task builds.

A stand-in refuses every call with NotImplementedError, which the local API answers as an
operation that its task has not built (501, D-1114). Each one waits for the task that builds an
adapter (C12 of D-1066) or reads another module's data through its owner's view (D-1038), and
that task replaces it with one line in ``core.py``. Media's stand-ins live in
``media_stand_ins.py``.
"""

import datetime as dt
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from pacha.annotation.domain import LocalWork
from pacha.field_register.domain import Entry
from pacha.field_register.ports import EpicollectReadState
from pacha.models.ports import ScopedSequences
from pacha.models.runs import RunOrder
from pacha.shared_kernel.dtos import (
    DownloadOutcome,
    FormQuestion,
    ImportRequest,
    InferenceScope,
    ModelToImport,
    PendingItem,
    Position,
    SearchMatch,
    SequenceAnswer,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import BatchKind, Role, VisitAction
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    CameraId,
    CardId,
    DeploymentId,
    EpicollectEntryId,
    FieldOfASequenceId,
    InferenceRunId,
    ModelId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.values import Interval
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


class AnnotationPartsNotBuilt:
    """Serves Annotation's ``LocalWorkStore``, which no adapter serves yet.

    This computer's unsaved work and batch sizes wait for the task that builds the local work
    store. Until then each call raises NotImplementedError, which the local API answers as an
    operation that its task has not built (501). An act keeps what it wrote before the call:
    ``abandon_partition`` appends the lock's removal, then meets ``drop_proposal``, so its record
    waits to be sent although the window reads 501. ``accept_partition`` appends its batches and
    the lock's removal, then meets ``keep_batch_size`` in the same way.
    """

    def drop_tracks(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Refuse to drop a sequence's tracks, since no adapter serves the unsaved work.

        Args:
            annotator: The annotator.
            sequence: The sequence.

        Raises:
            NotImplementedError: Always.
        """
        del annotator, sequence  # No adapter keeps the work.
        not_built("the unsaved work")

    def keep_answers(
        self, annotator: PersonId, sequence: SequenceId, partial_answer: SequenceAnswer
    ) -> None:
        """Refuse to keep a sequence's answers, since no adapter serves the unsaved work.

        Args:
            annotator: The annotator.
            sequence: The sequence.
            partial_answer: The answers so far.

        Raises:
            NotImplementedError: Always.
        """
        del annotator, sequence, partial_answer  # No adapter keeps the work.
        not_built("the unsaved work")

    def drop_proposal(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Refuse to drop a partition's proposal, since no adapter serves the unsaved work.

        Args:
            coordinator: The coordinator.
            lock: The lock of the proposal.

        Raises:
            NotImplementedError: Always.
        """
        del coordinator, lock  # No adapter keeps the work.
        not_built("the unsaved work")

    def keep_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Refuse to keep a field's work, since no adapter serves the unsaved work.

        Args:
            member: The member.
            field_of_a_sequence: The field.
            work: The work so far.

        Raises:
            NotImplementedError: Always.
        """
        del member, field_of_a_sequence, work  # No adapter keeps the work.
        not_built("the unsaved work")

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Refuse to open an assignment's work, since no adapter serves the unsaved work.

        Args:
            assignment: The assignment.

        Raises:
            NotImplementedError: Always.
        """
        del assignment  # No adapter keeps the work.
        not_built("the unsaved work")

    def keep_batch_size(self, coordinator: PersonId, kind: BatchKind, size: int) -> None:
        """Refuse to keep a coordinator's batch size, since no adapter serves the local work store.

        Args:
            coordinator: The coordinator.
            kind: Whether the partition was of annotation or of review.
            size: The size of her request.

        Raises:
            NotImplementedError: Always.
        """
        del coordinator, kind, size  # No adapter keeps the size.
        not_built("the batch sizes of this computer")

    def mark_guide_closed(self, person: PersonId) -> None:
        """Refuse to keep that a person closed the guide, since no adapter serves the work store.

        Args:
            person: The person.

        Raises:
            NotImplementedError: Always.
        """
        del person  # No adapter keeps the mark.
        not_built("the guide marks of this computer")

    def last_batch_size(self, coordinator: PersonId, kind: BatchKind) -> int | None:
        """Refuse to give the last batch size, since no adapter serves the local work store.

        Args:
            coordinator: The coordinator.
            kind: Whether the batches are of annotation or of review.

        Raises:
            NotImplementedError: Always.
        """
        del coordinator, kind  # No adapter keeps the size.
        not_built("the batch sizes of this computer")


class FieldRegisterPartsNotBuilt:
    """Serves the three reads of the Field register that no view serves yet.

    The organisation of the data folder, the cards that Media imported and the confirmed times of
    a deployment's media wait for the task that reads them through the views of their owners
    (D-1038). Until then each call raises NotImplementedError, which the local API answers as an
    operation that its task has not built (501).
    """

    def current(self) -> OrganisationId:
        """Refuse to name the data folder's organisation, since no view serves the read.

        Raises:
            NotImplementedError: Always.
        """
        not_built("the organisation of the data folder")

    def is_imported(self, card: CardId) -> bool:
        """Refuse to tell whether Media imported a card, since no view serves the read.

        Args:
            card: The card.

        Raises:
            NotImplementedError: Always.
        """
        del card  # No view reads the cards.
        not_built("the cards that Media imported")

    def last_confirmed_time(self, deployment: DeploymentId) -> dt.datetime | None:
        """Refuse to give a deployment's last confirmed time, since no view serves the read.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No view reads the media's times.
        not_built("the confirmed times of a deployment's media")


class EpicollectNotBuilt:
    """Serves the Field register's Epicollect project, which no adapter serves yet.

    The register reads the organisation's Epicollect5 project through its read-only interface
    (D-363). No task has built the adapter of that port, so each call raises NotImplementedError,
    which the local API answers as an operation that its task has not built (501).
    """

    def check_access(self, client_id: str, client_secret: str) -> None:
        """Refuse to check a client app's access, since no adapter reaches the project.

        Args:
            client_id: The client app's identifier.
            client_secret: The client app's secret.

        Raises:
            NotImplementedError: Always.
        """
        del client_id, client_secret  # No adapter reaches the project.
        not_built("the Epicollect project")

    def find_entry(
        self, camera: CameraId, station: StationId, day: dt.date, action: VisitAction
    ) -> EpicollectEntryId | None:
        """Refuse to find a visit's entry, since no adapter reaches the project.

        Args:
            camera: The camera.
            station: The station.
            day: The day of the visit.
            action: What the visit did with the camera.

        Raises:
            NotImplementedError: Always.
        """
        del camera, station, day, action  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_entries(self, request: ImportRequest) -> list[Entry]:
        """Refuse to read the entries of an import, since no adapter reaches the project.

        Args:
            request: The import's request.

        Raises:
            NotImplementedError: Always.
        """
        del request  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_questions(self, register_file: str | None) -> list[FormQuestion]:
        """Refuse to read the form's questions, since no adapter reaches the project.

        Args:
            register_file: The register file, or None.

        Raises:
            NotImplementedError: Always.
        """
        del register_file  # No adapter reaches the project.
        not_built("the Epicollect project")

    def has_entry(self, identifier: str) -> bool:
        """Refuse to tell whether the project holds an entry, since no adapter reaches it.

        Args:
            identifier: The entry's identifier in the project.

        Raises:
            NotImplementedError: Always.
        """
        del identifier  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_entries_of_station(
        self,
        station: StationId,
        first_photo_time: dt.datetime | None,
        period: Interval[dt.datetime] | None,
    ) -> list[Entry]:
        """Refuse to read a station's entries, since no adapter reaches the project.

        Args:
            station: The station.
            first_photo_time: The time of a card's first photo, or None.
            period: The period of the entries, or None.

        Raises:
            NotImplementedError: Always.
        """
        del station, first_photo_time, period  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_chosen_entries(self, entries: set[EpicollectEntryId]) -> list[Entry]:
        """Refuse to read the entries that a coordinator chose, since no adapter reaches them.

        Args:
            entries: The entries, by Epicollect's identifiers.

        Raises:
            NotImplementedError: Always.
        """
        del entries  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_state(self) -> EpicollectReadState:
        """Refuse to say when the project was last read, since no adapter reads it.

        Raises:
            NotImplementedError: Always.
        """
        not_built("the Epicollect project")


class SecretPlacesNotBuilt:
    """Serves the two places that keep the Epicollect client secret, which no adapter serves yet.

    The secret stays in this computer's secure store and in the coordinators' folder, out of every
    record (D-677), and the folder also keeps the values of an import that only coordinators read
    (D-354, D-874). The task of the Epicollect adapter builds both, so until then each call raises
    NotImplementedError, which the local API answers as an operation that its task has not built
    (501). One object serves both ports, because they name their secret acts alike.
    """

    def keep_secret(self, client_id: str, client_secret: str) -> None:
        """Refuse to keep a client secret, since no adapter reaches either place.

        Args:
            client_id: The client app's identifier.
            client_secret: The client app's secret.

        Raises:
            NotImplementedError: Always.
        """
        del client_id, client_secret  # No adapter reaches the places.
        not_built("the places of the Epicollect secret")

    def replace_secret(self, client_id: str, client_secret: str) -> None:
        """Refuse to replace a client secret, since no adapter reaches either place.

        Args:
            client_id: The new client app's identifier.
            client_secret: The new client app's secret.

        Raises:
            NotImplementedError: Always.
        """
        del client_id, client_secret  # No adapter reaches the places.
        not_built("the places of the Epicollect secret")

    def remove_secret(self) -> None:
        """Refuse to remove the client secret, since no adapter reaches either place.

        Raises:
            NotImplementedError: Always.
        """
        not_built("the places of the Epicollect secret")

    def keep_private_values(
        self,
        gps_reading: Position | None,
        station_name_and_altitude: tuple[str, float | None],
        team_names: list[str],
        answers_kept_as_written: list[str],
    ) -> None:
        """Refuse to keep an import's private values, since no adapter reaches the folder.

        Args:
            gps_reading: The visit's GPS reading, or None.
            station_name_and_altitude: The station's typed name and its altitude in metres.
            team_names: The field team's names.
            answers_kept_as_written: The answers that PACHA keeps as written.

        Raises:
            NotImplementedError: Always.
        """
        # No adapter reaches the coordinators' folder, so the values stay unread.
        del gps_reading, station_name_and_altitude, team_names, answers_kept_as_written
        not_built("the coordinators' folder")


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


class ModelsPartsNotBuilt:
    """Serves the ports of Models and datasets that no adapter serves yet.

    The public model source (S12 of D-1061), the cloud store's removal of a weights file and the
    weights files that the cloud store holds wait for the tasks that build their adapters and read
    the views of Synchronisation and membership (D-1038). Until then each call raises
    NotImplementedError, which the local API answers as an operation that its task has not built
    (501).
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
