"""The adapters of the Field register on this computer, and the table of the port each serves.

``EpicollectProject`` reads the organisation's Epicollect5 project (D-363), ``KeyringClientApp``
keeps the project's client app in the secure store (D-677), and ``FolderClientApp`` keeps it in
the coordinators' folder (D-354). ``OwnFileReads`` gives the Epicollect adapter what the register's
own file holds: the connected project, the saved mapping, the stations and the cameras' labels.
``AnnotationWork`` and ``SurveySpecies`` give the register what Annotation holds of a deployment
and of a survey, through the owners' views (D-1038).
Each adapter serves one protocol, and a test plugs a fake in behind the same protocol (C12 of
D-1066).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from pacha.field_register.client_apps import (
    CurrentClientApp,
    FolderClientApp,
    FolderFiles,
    KeyringClientApp,
)
from pacha.field_register.domain import MappedQuestion, Station, Survey, read_camera_label
from pacha.field_register.epicollect import EPICOLLECT_SERVER, EpicollectProject, EpicollectServer
from pacha.field_register.epicollect_replies import SavedMapping
from pacha.field_register.records import entity_of
from pacha.field_register.rules import shown_period
from pacha.field_register.tables import (
    CameraRow,
    CameraSpellingRow,
    EpicollectConnectionRow,
    MappedQuestionRow,
    StationRow,
    SurveyDeploymentsRow,
    SurveyRow,
)
from pacha.shared_kernel.dtos import ExportScope, OpenBatchHold, SequenceStateCount
from pacha.shared_kernel.enumerations import EpicollectConnectionState
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, SurveyId
from pacha.shared_kernel.views import (
    AnswerView,
    BatchView,
    FieldOfASequenceView,
    MediaView,
    SequenceView,
)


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
            The labels, each read by its owner and number as an entry's camera is (D-620); none
            for a camera that the register lacks.
        """
        with self._own.bound():
            found = CameraRow.get_or_none(CameraRow.id == str(camera))
            spellings = CameraSpellingRow.select().where(CameraSpellingRow.camera == str(camera))
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            labels = {str(row.text) for row in spellings}
        labels = labels if found is None else labels | {str(found.identifier)}
        return {read_camera_label(label) for label in labels}


class AnnotationWork:
    """Gives the register Annotation's counts for a deployment, which two modules' files tell.

    Media's view gives the sequences whose photos and videos lie in the deployment, and
    Annotation's views count what they hold. No view can join the two, since each one reads its
    own module's file (D-1038, D-1057).
    """

    def __init__(
        self,
        *,
        sequences: SequenceView,
        fields: FieldOfASequenceView,
        answers: AnswerView,
        batches: BatchView,
    ) -> None:
        """Keep the four views.

        Args:
            sequences: The view of the sequences and of the deployment where their media lie.
            fields: The view of the fields of each sequence and their states.
            answers: The view of the answers.
            batches: The view of the batches and the sequences they hold.
        """
        self._sequences = sequences
        self._fields = fields
        self._answers = answers
        self._batches = batches

    def sequence_counts(self, deployment: DeploymentId) -> list[SequenceStateCount]:
        """Count the deployment's sequences by annotation state."""
        return self._fields.state_counts(self._sequences.of_deployments({deployment}))

    def answer_count(self, deployment: DeploymentId) -> int:
        """Count the answers in force on the deployment's sequences."""
        return self._answers.answer_count(self._sequences.of_deployments({deployment}))

    def open_batch_holds(self, deployment: DeploymentId) -> list[OpenBatchHold]:
        """Count, for each open batch, the deployment's sequences that it holds."""
        return self._batches.open_batch_holds(self._sequences.of_deployments({deployment}))


class SurveySpecies:
    """Gives the species of a survey's fields at Final, which three modules' files tell together.

    The register's own file gives the survey's deployments and period, Media's view the sequences
    of the media taken there, and Annotation's view the species that their Final fields name. No
    view can join the three, since each one reads its own module's file (D-1038, D-1057).
    """

    def __init__(self, own: OwnRows, media: MediaView, answers: AnswerView) -> None:
        """Keep the register's own file and the two views.

        Args:
            own: The file, which only the Field register writes (D-1057).
            media: The view of the media and of their sequences.
            answers: The view of the answers and of the fields that they made Final.
        """
        self._own = own
        self._media = media
        self._answers = answers

    def species_at_final(self, survey: SurveyId) -> list[str]:
        """Give the species that the Final fields of a survey's sequences name, to date (D-607).

        A sequence counts through its media taken inside the survey's own period, both days
        included, since a deployment may belong to a second survey with other days (D-609).

        Args:
            survey: The survey, which the register holds.

        Returns:
            The scientific name of each species, once, in alphabetical order.
        """
        with self._own.bound():
            found = entity_of(Survey, SurveyRow.get_by_id(str(survey)))
            links = SurveyDeploymentsRow.select().where(SurveyDeploymentsRow.survey == str(survey))
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            grouped = frozenset(DeploymentId(uuid.UUID(link.deployment)) for link in links)
        # The scope names the deployments one by one, because a scope that named a deleted survey
        # would reach none of them. A coordinator still opens that survey, and its species then
        # agree with the deployments and trap-nights beside them (UC-35 V2, D-390).
        scope = ExportScope(
            surveys=frozenset(), deployments=grouped, period=shown_period(found.period)
        )
        return self._answers.species_at_final(self._media.sequences_in_scope(scope))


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
