"""The adapters of the Field register on this computer, and the table of the port each serves.

``EpicollectProject`` reads the organisation's Epicollect5 project (D-363), ``KeyringClientApp``
keeps the project's client app in the secure store (D-677), and ``FolderClientApp`` keeps it in
the coordinators' folder (D-354). ``OwnFileReads`` gives the Epicollect adapter what the register's
own file holds: the connected project, the saved mapping, the stations and the cameras' labels.
Each adapter serves one protocol, and a test plugs a fake in behind the same protocol (C12 of
D-1066).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from pacha.field_register.client_apps import (
    CurrentClientApp,
    FolderClientApp,
    FolderFiles,
    KeyringClientApp,
)
from pacha.field_register.domain import MappedQuestion, Station
from pacha.field_register.epicollect import EPICOLLECT_SERVER, EpicollectProject, EpicollectServer
from pacha.field_register.epicollect_replies import SavedMapping
from pacha.field_register.records import entity_of
from pacha.field_register.tables import (
    CameraRow,
    CameraSpellingRow,
    EpicollectConnectionRow,
    MappedQuestionRow,
    StationRow,
)
from pacha.shared_kernel.dtos import OpenBatchHold, SequenceStateCount
from pacha.shared_kernel.enumerations import EpicollectConnectionState
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import CameraId, DeploymentId
from pacha.shared_kernel.views import AnswerView, BatchView, SequenceView


class OwnFileReads:
    """Reads what the Epicollect adapter needs from the register's own file, and changes nothing.

    The data folder holds one organisation, so each read takes the folder's rows whole.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the register's own file.

        Args:
            own: The file, which only the Field register writes (D-1057).
        """
        self._own = own

    def project_name(self) -> str | None:
        """Give the name of the connected project.

        Returns:
            The name, or None while no connection stands (UC-13 V8.1, V13.2).
        """
        with self._own.bound():
            found = EpicollectConnectionRow.get_or_none(
                EpicollectConnectionRow.state == EpicollectConnectionState.CONNECTED.value
            )
        return None if found is None else str(found.project_name)

    def mapping(self) -> SavedMapping:
        """Give the saved mapping, each question's key with the answer it fills (UC-13 V8.3).

        Returns:
            The mapping's lines.
        """
        with self._own.bound():
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            lines = [entity_of(MappedQuestion, row) for row in MappedQuestionRow.select()]
        return [(line.question, line.meaning) for line in lines]

    def stations(self) -> list[Station]:
        """Give the stations of PACHA's list, where the entries' names and readings place them.

        Returns:
            The stations.
        """
        with self._own.bound():
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            return [entity_of(Station, row) for row in StationRow.select()]

    def camera_labels(self, camera: CameraId) -> set[str]:
        """Give every label that names a camera: its identifier and the register's spellings.

        Args:
            camera: The camera.

        Returns:
            The labels; none for a camera that the register lacks.
        """
        with self._own.bound():
            found = CameraRow.get_or_none(CameraRow.id == str(camera))
            spellings = CameraSpellingRow.select().where(CameraSpellingRow.camera == str(camera))
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            labels = {str(row.text) for row in spellings}
        return labels if found is None else labels | {str(found.identifier)}


class AnnotationWork:
    """Gives the register Annotation's counts for a deployment, through Annotation's views.

    The register never opens Annotation's file: each count comes from a read-only view of the
    module that owns the data (D-1038, D-1057). Until the kernel builds the three views, a call
    reaches their skeleton body (FRQ3-1 of docs/design/field-register.md).
    """

    def __init__(self, sequences: SequenceView, answers: AnswerView, batches: BatchView) -> None:
        """Keep the three views.

        Args:
            sequences: The view of the sequences and their annotation state.
            answers: The view of the answers.
            batches: The view of the batches and the sequences they hold.
        """
        self._sequences = sequences
        self._answers = answers
        self._batches = batches

    def sequence_counts(self, deployment: DeploymentId) -> list[SequenceStateCount]:
        """Count the deployment's sequences by annotation state."""
        return self._sequences.state_counts(deployment)

    def answer_count(self, deployment: DeploymentId) -> int:
        """Count the answers on the deployment's sequences."""
        return self._answers.answer_count(deployment)

    def open_batch_holds(self, deployment: DeploymentId) -> list[OpenBatchHold]:
        """Count, for each open batch, the deployment's sequences that it holds."""
        return self._batches.open_batch_holds(deployment)


@dataclass(frozen=True)
class EpicollectParts:
    """What the composed core gives the Epicollect adapter.

    Attributes:
        own: The register's own file.
        store: This computer's secure store of the client app.
        folder: The coordinators' folder's copy of the client app.
    """

    own: OwnRows
    store: KeyringClientApp
    folder: FolderClientApp


def epicollect_project(
    parts: EpicollectParts, address: str = EPICOLLECT_SERVER
) -> EpicollectProject:
    """Make the Epicollect adapter over the organisation's project.

    Args:
        parts: The register's file and the two places of the client app.
        address: The interface's address; a test gives a server of its own.

    Returns:
        The adapter.
    """
    apps = CurrentClientApp(parts.store, parts.folder)
    return EpicollectProject(EpicollectServer(address, apps), OwnFileReads(parts.own))


@dataclass(frozen=True)
class PortsAndAdapters:
    """The adapter that serves each outside port of the Field register.

    Attributes:
        epicollect: Makes the adapter of EpicollectPort, through requests (D-363, D-1051).
        address: The address of Epicollect5's interface.
        secret_store: Makes the adapter of SecretStore, through keyring (D-677).
        coordinators_folder: Makes the adapter of CoordinatorsFolder over the folder's files
            (D-354).
    """

    epicollect: Callable[[EpicollectParts, str], EpicollectProject]
    address: str
    secret_store: Callable[[], KeyringClientApp]
    coordinators_folder: Callable[[FolderFiles], FolderClientApp]


ADAPTERS: Final = PortsAndAdapters(
    epicollect=epicollect_project,
    address=EPICOLLECT_SERVER,
    secret_store=KeyringClientApp,
    coordinators_folder=FolderClientApp,
)
"""The table of the Field register's adapters; a new adapter is one more line (C13 of D-1066)."""
