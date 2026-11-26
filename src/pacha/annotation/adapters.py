"""The adapters of Annotation on this computer.

Each adapter serves one port of ports.py, and a test plugs a fake in behind the same port (C12 of
D-1066). The following adapters exist:

- ``LocalStoreDisk`` reads the free bytes of the disk for ``LocalStore``: a take compares the size
  of a batch's media with the room above the 2 GB that PACHA keeps free (UC-01 E5, D-593).
- ``PartitionViews`` serves ``PartitionReads``: it reads each fact of a partition from the module
  that owns it, through that module's read-only view, and reads batches and tracks from
  Annotation's own file (D-1038, D-1057).
"""

import shutil
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self
from uuid import UUID

from pacha.annotation.domain import MediumFacts, SequenceFacts
from pacha.shared_kernel.dtos import PartitionRequest, PartitionScope
from pacha.shared_kernel.enumerations import ScopeLevel
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import BatchId, DeploymentId, SequenceId, SurveyId
from pacha.shared_kernel.views import (
    HELD_SEQUENCES,
    DeploymentView,
    ModelsView,
    OwnerFile,
    SequenceView,
    SurveyView,
    identifier_list,
)

# A track names an individual once an answer identifies its animal (A79), and the filter «la
# especie identificada individualmente» keeps or leaves out such sequences (UC-06 main.1).
_IDENTIFIED: Final = (
    "SELECT DISTINCT sequence FROM track WHERE individual IS NOT NULL"
    " AND sequence IN (SELECT value FROM json_each(?))"
)


class LocalStoreDisk:
    """Reads the free room of the disk that holds this computer's local store of media.

    It serves ``LocalStore.free_bytes``. The port's other method drops a message's text, which
    belongs to the task of ``erase_message_text``, so this class does not serve it yet.
    """

    def __init__(self, folder: Path) -> None:
        """Name the folder whose disk the adapter measures.

        Args:
            folder: The local store's folder, or another folder on its disk; it must exist.
        """
        self._folder = folder

    def free_bytes(self) -> int:
        """Give the free bytes of the disk that holds the folder.

        Steps that call it: get_room_check 4, through take_batch 6.

        Returns:
            The bytes that this computer's user may still write on that disk, as the system
            reports them.

        Raises:
            OSError: When the folder no longer exists or cannot be read.
        """
        return shutil.disk_usage(self._folder).free


@dataclass(frozen=True, slots=True)
class OwnerViews:
    """The views of the other modules whose data a partition reads.

    Attributes:
        surveys: The Field register's surveys, with the deployments each groups.
        deployments: The Field register's deployments, with their stations and cameras.
        sequences: Media's sequences, with their cards and media.
        models: The models of Models and datasets, with their untested mark.
    """

    surveys: SurveyView
    deployments: DeploymentView
    sequences: SequenceView
    models: ModelsView

    @classmethod
    def in_folder(cls, folder: Path) -> Self:
        """Make the views over the owners' files in PACHA's data folder.

        Args:
            folder: The data folder, which holds one file per module.

        Returns:
            The views, each over its owner's file, opened read-only for each read.
        """
        register = OwnerFile.of(folder, Module.FIELD_REGISTER)
        return cls(
            surveys=SurveyView(register),
            deployments=DeploymentView(register),
            sequences=SequenceView(OwnerFile.of(folder, Module.MEDIA)),
            models=ModelsView(OwnerFile.of(folder, Module.MODELS)),
        )


class PartitionViews:
    """Serves ``PartitionReads``: what a partition reads of the data that other modules own.

    Media owns sequences, cards and media; the Field register owns surveys, stations, deployments
    and cameras; Models and datasets owns models. Annotation owns batches, prioritised sets and
    tracks, and this adapter reads them from Annotation's own file (D-1038, D-1057).
    """

    def __init__(self, own: OwnFile, views: OwnerViews) -> None:
        """Keep Annotation's own file and the owners' views.

        Args:
            own: Annotation's own file, which holds batches, prioritised sets and tracks.
            views: The views of the other modules.
        """
        self._own = own
        self._views = views

    def sequences_of(self, scope: PartitionScope) -> frozenset[SequenceId]:
        """List the sequences that a level covers, whatever its period and filters (D-535).

        A survey covers the sequences of the deployments it groups. Stations cover those of every
        deployment that stood there, and only those of the scope's survey when the scope names
        one. Deployments cover their own sequences, and batches the sequences they hold now. A
        deleted deployment enters no level of a survey, of stations or of deployments, since its
        media stop counting while the deletion stands (D-390).

        Args:
            scope: The survey, stations, deployments or batches of the request.

        Returns:
            Every sequence of the level.

        Raises:
            NotImplementedError: For a prioritised set. A partition of a set cuts it in rank order
                (UC-06 V3.2), and the table ``prioritised_set`` keeps its sequences without their
                order, so no read gives the ranks until release_prioritised_set keeps them.
            InvalidInputError: When a survey level names no survey, which the screen assures.
        """
        if scope.level is ScopeLevel.PRIORITISED_SET:
            message = "no adapter serves the ranks of a prioritised set"
            raise NotImplementedError(message)
        if scope.level is ScopeLevel.BATCHES:
            return frozenset(self._held_by(scope.batches))
        deployments = self._deployments_of(scope)
        return frozenset(self._views.sequences.of_deployments(deployments))

    def survey_code(self, survey: SurveyId) -> str:
        """Give the code that starts the readable code of the survey's batches (D-348).

        Args:
            survey: The survey of the batch, which the Field register holds.

        Returns:
            The survey's code, such as ``S26``.
        """
        return self._views.surveys.code_of(survey)

    def facts_of(self, sequences: Collection[SequenceId]) -> dict[SequenceId, SequenceFacts]:
        """Give what a partition cuts by, for each sequence: card, station, camera, time, media.

        Media gives the sequence's card, deployment, time and media; the Field register gives the
        deployment's station, camera and surveys; Annotation's own tracks tell whether an animal of
        the sequence is identified as an individual. A sequence takes the survey whose period
        holds the day it was captured (A109, D-609), by the rule of ``DeploymentReading.survey_at``.
        No sequence carries a rank, because only a prioritised set gives one and ``sequences_of``
        refuses a set.

        Args:
            sequences: The sequences to describe; each exists with its media.

        Returns:
            The facts of every one of them.

        Raises:
            NotImplementedError: When no survey groups a sequence's deployment, which a coordinator
                may leave so (D-611, D-785). A batch names its survey and starts its code with the
                survey's code (D-348), and no decision says what a batch of no survey names, so
                the planner must decide it first (D-1114).
        """
        wanted = set(sequences)
        readings = self._views.sequences.readings_of(wanted)
        places = self._views.deployments.readings_of({r.deployment for r in readings.values()})
        identified = self._identified(wanted)
        facts: dict[SequenceId, SequenceFacts] = {}
        for sequence, reading in readings.items():
            place = places[reading.deployment]
            survey = place.survey_at(reading.captured_at)
            if survey is None:
                message = (
                    f"no survey groups the deployment {reading.deployment}, and no decision gives"
                    " the survey that its batches name"
                )
                raise NotImplementedError(message)
            facts[sequence] = SequenceFacts(
                sequence=sequence,
                survey=survey,
                station=place.station,
                station_code=place.station_code,
                deployment=reading.deployment,
                camera=place.camera,
                card=reading.card_label,
                card_id=reading.card,
                captured_at=reading.captured_at,
                media=tuple(MediumFacts(m.state, m.is_night) for m in reading.media),
                withdrawn=reading.withdrawn,
                confidence=reading.confidence,
                individually_identified=sequence in identified,
            )
        return facts

    def model_untested(self, request: PartitionRequest) -> bool:
        """Tell whether a model whose proposals the request's batches carry is marked untested.

        Args:
            request: The request, whose fields name the models meant (D-851).

        Returns:
            True while the current model of a field that the request asks is marked «sin
            probar».
        """
        return self._views.models.get_model_untested(request)

    def _deployments_of(self, scope: PartitionScope) -> set[DeploymentId]:
        """Give the deployments of a survey, stations or deployments level.

        Raises:
            InvalidInputError: When a survey level names no survey, which the screen assures.
        """
        surveys = self._views.surveys
        if scope.level is ScopeLevel.SURVEY:
            if scope.survey is None:
                field, problem = "scope", "a level of a survey names its survey"
                raise InvalidInputError(field, problem)
            return surveys.get_deployments(scope.survey)
        if scope.level is ScopeLevel.STATIONS:
            at_stations = self._views.deployments.deployments_at(set(scope.stations))
            if scope.survey is None:
                return at_stations
            # A station hosts the deployments of several surveys over the years, and the
            # coordinator asked for the stations of one of them (UC-06 main.1).
            return at_stations & surveys.get_deployments(scope.survey)
        return self._views.deployments.live_among(set(scope.deployments))

    def _held_by(self, batches: Collection[BatchId]) -> set[SequenceId]:
        """Give the sequences that the batches hold now, by the statement that BatchView runs."""
        held: set[SequenceId] = set()
        for batch in batches:
            rows = self._own.connection.execute(HELD_SEQUENCES, (str(batch), str(batch)))
            held |= {SequenceId(UUID(str(sequence))) for (sequence,) in rows}
        return held

    def _identified(self, sequences: set[SequenceId]) -> set[SequenceId]:
        """Give the sequences among those that hold a track identified as an individual."""
        rows = self._own.connection.execute(_IDENTIFIED, (identifier_list(sequences),))
        return {SequenceId(UUID(str(sequence))) for (sequence,) in rows}
