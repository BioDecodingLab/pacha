"""The ports of Models and datasets: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pacha.models.datasets import DatasetSettings, ScopeContent
from pacha.models.domain import Evaluation, InferenceRun, JobSheet, RunSettings, TrainingRun
from pacha.models.runs import RunOrder
from pacha.shared_kernel.dtos import (
    DatasetRequest,
    DownloadOutcome,
    HardwareNeed,
    InferenceScope,
    ModelToImport,
)
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import (
    BatchId,
    ComputerKeyId,
    EvaluationId,
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
    TrainingRunId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock


class ModelSourceError(ConnectionError):
    """The public model source did not give the weights, so nothing is registered (UC-28 E7).

    The adapter raises it when the download of a public model fails after its tries or the file
    arrives damaged, as the contract of import_external_model lists the failure (B1). It is a
    ConnectionError, as the failure of every outside service that a port hides, so the scenario of
    UC-28 E7 meets one error whichever adapter serves the port. The local API answers that the
    model source is unavailable, and get_download_outcome says how much arrived.
    """


class ModelSourcePort(Protocol):
    """Hides the model source behind a protocol, so a test plugs in a fake.

    Design source: TC-5; S12 of D-1061; anticorruption layer of UC-28.
    """

    def check_runnable(self, model_to_import: ModelToImport) -> bool:
        """Asks this service for data and changes nothing.

        Steps that call it: import_external_model 2 and list_validation_failures 2.
        """

    def weights_size(self, model_to_import: ModelToImport) -> float:
        """Asks this service for data and changes nothing.

        Steps that call it: import_external_model 5.

        Returns:
            The size of the model's weights in megabytes, the unit of StoreRoom.free_room.
        """

    def store_weights(self, model_to_import: ModelToImport, model: ModelId) -> None:
        """Download a public model's weights, or copy a file's, into the model's local folder.

        Steps that call it: import_external_model 7.

        The design's call gives the model to import only, and the model's identifier does not
        exist until the service makes the record's body. The folder is named by that identifier
        (S6 of D-1061), which Synchronisation moves to the other computers, so the service makes
        the body first and passes the identifier here.

        Args:
            model_to_import: The model.
            model: The identifier that the registered model will carry.

        Raises:
            ModelSourceError: The download failed or the file arrived damaged (UC-28 E7).
            ModelNotRunnable: The file does not open as a model, or a downloaded file reads
                another input or other categories than the table's line says (X1 of
                import_external_model).
        """

    def last_download(self, model_to_import: ModelToImport) -> DownloadOutcome:
        """Asks this service for data and changes nothing.

        Steps that call it: get_download_outcome 2.
        """

    def categories_of(self, model_to_import: ModelToImport) -> list[str]:
        """Asks this service for data and changes nothing.

        Steps that call it: list_proposed_category_mappings 2 and list_unmatched_categories 2.
        """

    def public_models(self) -> list[ModelToImport]:
        """Give the public models that this version of PACHA can download.

        The table ships with the version, so the call reaches no network and changes nothing
        (S12 of D-1061). The rows come in no set order; list_public_models sorts them.

        Returns:
            One row for each model of the table, with no weights file.
        """


class CloudStorePort(Protocol):
    """Hides the cloud store behind a protocol, so a test plugs in a fake.

    Design source: D-370; D-853.
    """

    def remove_file(self, model: ModelId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: delete_model_weights 10, delete_retired_weight_files 4 and delete_model
        6.
        """


class JobKitPort(Protocol):
    """Hides the job kit behind a protocol, so a test plugs in a fake.

    Design source: D-477, D-479; S3 of D-1061.
    """

    def write_kit(self, job: TrainingRun | Evaluation | InferenceRun) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: record_hpc_training_run 8, record_hpc_evaluation 8 and
        record_hpc_inference_run 6.
        """


class WorkerPort(Protocol):
    """Hides the worker behind a protocol, so a test plugs in a fake.

    Design source: D-1058; boundary T2.
    """

    def submit(self, sheet: JobSheet) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: set_current_model 12, start_training_run 12, retry_training_run 8,
        cancel_training_run 12, start_experiment_series 11, start_evaluation 14, cancel_evaluation
        10, restart_evaluation_training 7 and 5 more.
        """

    def measure(self, sheet: JobSheet) -> float:
        """Asks the outside service behind this port to act.

        Steps that call it: time_models 3.
        """

    def stop(self, job: TrainingRunId | EvaluationId | InferenceRunId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: cancel_training_run 9, cancel_evaluation 7 and cancel_inference_run 8.
        """


@dataclass(frozen=True, slots=True)
class RunnableModel:
    """What the worker needs to run one stored model: its weights, settings and categories.

    Attributes:
        weights: The model's weight files on this computer (S6 of D-1061).
        settings: The input size and the lowest kept score of the model's job sheets.
        categories: The model's own categories in its output's order, such as «animal»,
            «person» and «vehicle» for MegaDetector. The model's mapping turns each into a value
            of its job's field.
    """

    weights: tuple[Path, ...]
    settings: RunSettings
    categories: tuple[str, ...]


class ModelFilesPort(Protocol):
    """Gives the files and settings of each stored model, so a test plugs in a fake.

    Design source: S6 of D-1061, which keeps one local folder per model. LocalModelFiles serves
    the port from the folders that ModelSource fills (UC-26, UC-28).
    """

    def runnable(self, model: ModelId) -> RunnableModel:
        """Give what the worker needs to run the model.

        Args:
            model: A model whose weights this computer holds.

        Returns:
            The model's weights, settings and categories.
        """


class FillingModelPort(Protocol):
    """Gives the files of the filling model, EdgeTAM, so a test plugs in a fake (C12 of D-1066).

    Design source: D-469, which names EdgeTAM as the model that fills a track. The release ships
    the model, so it is no registered model: it has no record, no mapping and no job.
    LocalFillingModel serves the port from the folder ``filling`` of the folder of models.
    """

    def filling_model(self) -> RunnableModel | None:
        """Give the filling model's weights and settings.

        Returns:
            The model, or None when this computer holds none, which leaves every track as it is.
        """


class Outbox(Protocol):
    """The outbox of Synchronisation and membership, where each act's records wait to be sent.

    A command ends by appending its records here. PACHA's start wraps the kernel's RecordOutbox so
    that each append also hands the records to the bus, and the module's rows change only when its
    subscriber takes them (D-1056, D-1050).
    """

    def append(self, *records: Record) -> None:
        """Keep the records of one act, in the order they were made.

        Args:
            *records: The records.
        """


class Organisations(Protocol):
    """The organisation of the data folder, which OrganisationView reads from its owner (D-1038)."""

    def current(self) -> OrganisationId:
        """Give the one organisation of the folder.

        Returns:
            Its identifier.
        """


class StoreRoom(Protocol):
    """The free room of this computer's store, which MediaView reads from Media (D-1038)."""

    def free_room(self) -> float:
        """Give the room left in the local store.

        Returns:
            The free room in megabytes, the unit of ModelSourcePort.weights_size.
        """


class CloudFiles(Protocol):
    """The weights files of the cloud store and who may delete them, read through BC2's views.

    CloudFileView and StorageAccountView read them from Synchronisation and membership (D-1038).
    """

    def may_delete(self, member: PersonId) -> bool:
        """Tell whether a person's storage account may delete weights files in the cloud store.

        Args:
            member: The person.

        Returns:
            True for the uploader's account where it may delete, or a coordinator's with that
            right (D-895, D-1023).
        """

    def file_exists(self, m: ModelId) -> bool:
        """Tell whether the cloud store still holds a model's weights file.

        Args:
            m: The model.

        Returns:
            True while the file is there.
        """

    def file_size(self, model: ModelId) -> int:
        """Give the size of a model's weights files in the cloud store.

        Args:
            model: The model.

        Returns:
            The bytes, as CloudFileView.file_size gives them; 0 when the folder holds no file of
            the model, as CloudFileView reports it once a record says the file left for good
            (D-895). Models keeps the size in that record's space_freed, and a screen that shows
            a removal reads it there once the record exists.
        """


class JobValues(Protocol):
    """The values of a job's field, which FieldView and FieldValueView read from Annotation.

    Design source: FieldValueView of BC1 (D-1038); UC-28 main.1 and E5.
    """

    def has_job(self, job: ObservationFieldId) -> bool:
        """Tell whether a field with this identifier exists (P2 of the queries on a job).

        Args:
            job: The field that the model's categories map to.

        Returns:
            True when the organisation holds the field.
        """

    def closest_to(self, category: str, job: ObservationFieldId) -> FieldValueId | None:
        """Find the value of the job's field whose name matches a category of a model.

        Args:
            category: The category, as the model's file or its public source names it.
            job: The field.

        Returns:
            The matching value; None when no value of the field has that name.
        """


class HardwareFit(Protocol):
    """What a model to import needs of the hardware, and how this computer fares with it.

    The catalog files both fields as hardware data, which belongs to technology and not to the
    model of the domain (UC-28 E4.1, ssd/ops_catalog.json).
    """

    def need_of(self, model_to_import: ModelToImport) -> HardwareNeed:
        """Say which hardware the declared model size needs and how slow this computer runs it.

        Args:
            model_to_import: The model, by its source or file, name, version and size.

        Returns:
            The hardware that the size and the architecture need, and the slowdown: how many
            times as long 1,000 media take on this computer as with the reference model that
            UC-28 E4 names, 1.0 when this computer has the hardware the model needs.
        """


@dataclass(frozen=True, slots=True)
class ScopedSequences:
    """The sequences of one part of what a person chose to run the models on.

    Attributes:
        batch: The batch that the sequences belong to, or None for the cards, deployments and
            survey that she chose without a batch.
        sequences: The sequences, in the order that the owner's view lists them.
    """

    batch: BatchId | None
    sequences: tuple[SequenceId, ...]


class RunScopes(Protocol):
    """The sequences of the cards, deployments, survey and batches that a person chose.

    Annotation's BatchView, Media's MediaView and the Field register's views hold them, and
    Models and datasets reads them there (D-1038).
    """

    def sequences_in(self, scope: InferenceScope) -> list[ScopedSequences]:
        """List the sequences of what the person chose, one part for each batch.

        Args:
            scope: The cards, deployments, survey and batches she chose.

        Returns:
            One part for each batch, in the order of the batches' identifiers, then one part
            with no batch for the cards, deployments and survey, when she chose any.
        """


class InferenceLine(Protocol):
    """The inference runs of this computer, which wait for the worker, use it and end.

    One object holds the line, because one long run holds the hardware at a time and a run's
    results come back on one thread (D-255, S10 of D-1061). CardClassifications serves it.
    """

    def readable(self, sequences: Sequence[SequenceId]) -> list[SequenceId]:
        """Keep the sequences that have a medium whose copy this computer holds.

        Args:
            sequences: The sequences.

        Returns:
            Those that PACHA can read, in the order given.
        """

    def start(self, order: RunOrder) -> InferenceRunId:
        """Record a new run, and send its job sheet unless another run holds the hardware.

        A run that waits stays Queued, and its sheet goes out when the run ahead of it ends. A
        recompute is a quick request, which the worker takes ahead of the long runs (S7 of D-1061).
        A run whose detector has no sequence has nothing for the worker, so it ends at once.

        Args:
            order: The run.

        Returns:
            The new run.

        Raises:
            ValueError: When no medium of the detector's sequences is on this computer.
        """

    def cancel(self, run: InferenceRunId, member: PersonId) -> None:
        """End a run Failed with the reason cancelled, which writes no proposals (D-570).

        Args:
            run: A run that is queued, running, interrupted or out on an HPC.
            member: The person who cancels it, who signs the record of its end.
        """

    def retry(self, run: InferenceRunId, member: PersonId) -> None:
        """Continue an Interrupted run with the media that its journal lacks (D-577).

        Args:
            run: An Interrupted run of this computer.
            member: The person who retries it, who signs the record of its new start.
        """


class People(Protocol):
    """The roles in force of each person, which PeopleView reads from its owner (D-1038).

    Design source: the step people.roles_in_force of delete_dataset_version (D-190).
    """

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Give the roles that a person holds now.

        Args:
            person: The person.

        Returns:
            Her roles in force; empty for a person whom the file does not know.
        """


class DatasetSources(Protocol):
    """What a dataset version takes from the other modules and from the organisation's settings.

    Annotation's answer and observation views, Media's views of sequences and media, the Field
    register's views of stations and deployments, and the organisation's settings hold it, and
    Models and datasets reads them there (D-1038). The draw runs on what this port gives, so the
    split is the same on every computer that holds the same records (D-556).
    """

    def settings(self) -> DatasetSettings:
        """Give the organisation's settings that a version takes and that its draw reads.

        Returns:
            The frames per second, the crops per track, the share of the test, the fewest
            held-back stations and the cap of draws (D-554, D-556, D-642).
        """

    def content_of(self, request: DatasetRequest) -> ScopeContent:
        """Read what the scope of a request holds.

        The adapter only reads the views and gives the facts of every answer that a person gave in
        the scope. The rule ``select_answers`` of the module tests those facts against the evidence
        level, field by field, so that a field that depends on the species enters only with the
        species (D-529).

        Args:
            request: The request, whose surveys, deployments, period and target fields select the
                content.

        Returns:
            The stations of the scope with their tracks, units, habitats, localities, media and
            facts of answers, the species field, the carried fields, the detectors that drew boxes
            and the media that the scope leaves out.
        """


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # One port per outside service of the design.
class ModelsPorts:
    """What the service of Models and datasets needs from outside its own file.

    Attributes:
        outbox: Where each command appends its records.
        clock: The trusted clock, which dates each record (D-371).
        key: This computer's key, by its full fingerprint, which signs each record (D-580).
        organisations: The organisation of the data folder.
        source: The public model source and the files of models to import (S12 of D-1061).
        cloud: The cloud store, which removes a weights file for good (D-895).
        room: The free room of this computer's store.
        cloud_files: The weights files that the cloud store holds.
        scopes: The sequences of what a person chose to run the models on.
        runs: The inference runs of this computer.
        values: The values of a job's field.
        hardware: What a model needs of the hardware.
        people: The roles in force of each person.
        datasets: What a dataset version takes from the other modules and the settings.
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    organisations: Organisations
    source: ModelSourcePort
    cloud: CloudStorePort
    room: StoreRoom
    cloud_files: CloudFiles
    scopes: RunScopes
    runs: InferenceLine
    values: JobValues
    hardware: HardwareFit
    people: People
    datasets: DatasetSources
