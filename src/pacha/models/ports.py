"""The ports of Models and datasets: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pacha.models.domain import Evaluation, InferenceRun, JobSheet, RunSettings, TrainingRun
from pacha.models.runs import RunOrder
from pacha.shared_kernel.dtos import DownloadOutcome, InferenceScope, ModelToImport
from pacha.shared_kernel.identifiers import (
    BatchId,
    ComputerKeyId,
    EvaluationId,
    InferenceRunId,
    ModelId,
    OrganisationId,
    PersonId,
    SequenceId,
    TrainingRunId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock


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

    def store_weights(self, model_to_import: ModelToImport) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: import_external_model 7.
        """

    def last_download(self, model_to_import: ModelToImport) -> DownloadOutcome:
        """Asks this service for data and changes nothing.

        Steps that call it: get_download_outcome 2.
        """

    def categories_of(self, model_to_import: ModelToImport) -> list[str]:
        """Asks this service for data and changes nothing.

        Steps that call it: list_proposed_category_mappings 2 and list_unmatched_categories 2.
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

    Design source: S6 of D-1061, which keeps one local folder per model. The task that stores a
    model's weights on this computer serves the port (UC-26, UC-28).
    """

    def runnable(self, model: ModelId) -> RunnableModel:
        """Give what the worker needs to run the model.

        Args:
            model: A model whose weights this computer holds.

        Returns:
            The model's weights, settings and categories.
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
