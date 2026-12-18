"""Arrange the rows that a partition reads from the Field register, Media and Models and datasets.

A partition reads surveys, stations, deployments and cameras from the Field register, sequences,
cards and media from Media, and models from Models and datasets, each through the owner's view
(D-1038, D-1057). The owners' commands that write these rows belong to other tasks, so the tests
write them here, through tests/support/module_files.py, as those commands would. Every name and
code is invented (D-1082).
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import Final

from pacha.shared_kernel.dtos import PartitionScope
from pacha.shared_kernel.enumerations import BatchKind, FileState, ScopeLevel
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    ModelId,
    ObservationFieldId,
    SequenceId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.values import Interval
from tests.support.clock import START
from tests.support.module_files import ModuleFiles

FIRST_DAY: Final = dt.date(2030, 1, 1)
"""The first day of the invented survey of every test."""


def level_scope(level: ScopeLevel, **parts: object) -> PartitionScope:
    """Make the scope of an annotation request at a level, with only the parts that a test names.

    Args:
        level: The level, such as a survey or stations.
        **parts: The scope's parts, such as ``survey`` or ``stations``; the others stay empty.

    Returns:
        The scope.
    """
    empty: dict[str, object] = {
        "kind": BatchKind.ANNOTATION,
        "level": level,
        "survey": None,
        "stations": frozenset(),
        "deployments": frozenset(),
        "prioritised_set": None,
        "batches": frozenset(),
    }
    return PartitionScope.model_validate({**empty, **parts})


@dataclass(frozen=True)
class Medium:
    """One medium of an arranged sequence.

    Attributes:
        after: The time after the sequence's first medium, which orders the media.
        state: Where the medium's file stands.
        is_night: The night mark that Media measured, or None before any task measured it.
        unrecoverable: Whether the medium's time is marked «hora no recuperable».
        deployment: The deployment that holds the medium, when a move took it away from the
            sequence's own; None for the sequence's own.
    """

    after: dt.timedelta = dt.timedelta(0)
    state: FileState = FileState.AVAILABLE
    is_night: bool | None = False
    unrecoverable: bool = False
    deployment: DeploymentId | None = None


@dataclass(frozen=True)
class Placed:
    """Where an arranged deployment stands.

    Attributes:
        deployment: The deployment.
        station: Its station.
        camera: Its camera.
    """

    deployment: DeploymentId
    station: StationId
    camera: CameraId


@dataclass(frozen=True)
class PartitionFiles:
    """Writes the owners' rows of one test, in the test's own data folder.

    Attributes:
        files: The module files of the test.
        media: The media that every sequence gets when the test names none.
    """

    files: ModuleFiles
    media: tuple[Medium, ...] = field(default=(Medium(),))

    def survey(
        self,
        code: str = "S26",
        *,
        starts: dt.date = FIRST_DAY,
        ends: dt.date | None = None,
        deleted: bool = False,
        identifier: SurveyId | None = None,
    ) -> SurveyId:
        """Arrange a survey.

        Args:
            code: The survey's code.
            starts: The first day of its period.
            ends: The last day of its period, or None for a period that stays open.
            deleted: Whether a coordinator deleted it.
            identifier: The survey's identifier, which a test sets to order surveys by it; None
                for a new one.

        Returns:
            The survey.
        """
        row: dict[str, object] = {
            "id": identifier or SurveyId(uuid.uuid4()),
            "code": code,
            "period": Interval(start=starts, end=ends),
        }
        if deleted:
            row["deleted_at"] = START
        survey = self.files.arrange(Module.FIELD_REGISTER, "survey", row)[0]
        return SurveyId(uuid.UUID(survey))

    def station(self, code: str = "KUY03") -> StationId:
        """Arrange a station.

        Args:
            code: The station's code.

        Returns:
            The station.
        """
        station = self.files.arrange(Module.FIELD_REGISTER, "station", {"code": code})[0]
        return StationId(uuid.UUID(station))

    def deployment(
        self,
        station: StationId,
        *surveys: SurveyId,
        deleted: bool = False,
        utc_offset: dt.timedelta = dt.timedelta(0),
    ) -> Placed:
        """Arrange a deployment of a new camera at a station, grouped by the surveys.

        Args:
            station: The station.
            *surveys: The surveys that group it; none for a deployment of no survey.
            deleted: Whether a coordinator deleted it.
            utc_offset: The place's offset from UTC.

        Returns:
            The deployment, with its station and camera.
        """
        camera = CameraId(uuid.uuid4())
        row: dict[str, object] = {"station": station, "camera": camera, "utc_offset": utc_offset}
        if deleted:
            row["deleted_at"] = START
        deployment = self.files.arrange(Module.FIELD_REGISTER, "deployment", row)[0]
        links = ({"survey": survey, "deployment": deployment} for survey in surveys)
        self.files.arrange(Module.FIELD_REGISTER, "survey_deployments", *links)
        return Placed(DeploymentId(uuid.UUID(deployment)), station, camera)

    def card(self, deployment: DeploymentId, label: str = "KUY03_R1") -> CardId:
        """Arrange a memory card taken out of a deployment.

        Args:
            deployment: The deployment.
            label: The card's label.

        Returns:
            The card.
        """
        row = {"label": label, "deployment": deployment}
        card = self.files.arrange(Module.MEDIA, "card", row)[0]
        return CardId(uuid.UUID(card))

    def sequence(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of a sequence.
        self,
        deployment: DeploymentId,
        card: CardId,
        *media: Medium,
        captured_at: dt.datetime = START,
        withdrawn: bool = False,
        confidence: float | None = None,
        identifier: SequenceId | None = None,
    ) -> SequenceId:
        """Arrange a sequence with its media, all from one card.

        Args:
            deployment: The deployment that holds the sequence's media.
            card: The card that the media came from.
            *media: The media; none gives the default media of these files.
            captured_at: When its first medium was taken.
            withdrawn: Whether a coordinator withdrew it from annotation.
            confidence: The model's confidence in it, or None.
            identifier: The sequence's identifier, which a test sets to order sequences by it;
                None for a new one.

        Returns:
            The sequence.
        """
        row: dict[str, object] = {
            "captured_at": captured_at,
            "withdrawn": withdrawn,
            "confidence": confidence,
        }
        if identifier is not None:
            row["id"] = identifier
        sequence = self.files.arrange(Module.MEDIA, "sequence", row)[0]
        for medium in media or self.media:
            medium_id = str(uuid.uuid4())
            self.files.arrange(Module.MEDIA, "media", {"id": medium_id, "file_state": medium.state})
            placed = {
                "id": medium_id,
                "sequence": sequence,
                "card": card,
                "deployment": medium.deployment or deployment,
                "timestamp": captured_at + medium.after,
                "is_night": medium.is_night,
                "time_unrecoverable": medium.unrecoverable,
            }
            self.files.arrange(Module.MEDIA, "card_medium", placed)
        return SequenceId(uuid.UUID(sequence))

    def sequences_at(self, deployment: DeploymentId, count: int) -> set[SequenceId]:
        """Arrange sequences of one card of a deployment.

        Args:
            deployment: The deployment.
            count: How many sequences.

        Returns:
            The sequences.
        """
        card = self.card(deployment)
        return {self.sequence(deployment, card) for _ in range(count)}

    def model(self, *jobs: ObservationFieldId, untested: bool, current: bool = True) -> ModelId:
        """Arrange a model of Models and datasets for some fields.

        Args:
            *jobs: The fields whose answers the model proposes.
            untested: Whether the model is marked «sin probar».
            current: Whether it is the current model of each of those fields.

        Returns:
            The model.
        """
        model = self.files.arrange(Module.MODELS, "model", {"untested": untested})[0]
        settings = ({"job": job, "current_model": model if current else None} for job in jobs)
        self.files.arrange(Module.MODELS, "job_setting", *settings)
        return ModelId(uuid.UUID(model))
