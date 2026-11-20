"""The ports of Models and datasets: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pacha.models.domain import Evaluation, InferenceRun, JobSheet, RunSettings, TrainingRun
from pacha.shared_kernel.dtos import DownloadOutcome, ModelToImport
from pacha.shared_kernel.identifiers import EvaluationId, InferenceRunId, ModelId, TrainingRunId
from pacha.shared_kernel.records import Record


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

    PACHA's start wraps the kernel's RecordOutbox so that each append also hands the records to
    the bus, and the module's rows change only when its subscriber takes them (D-1056).
    """

    def append(self, *records: Record) -> None:
        """Keep the records of one act, in the order they were made.

        Args:
            *records: The records.
        """
