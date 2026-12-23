"""The adapters of Annotation on this computer.

Each adapter serves one port of ports.py, and a test plugs a fake in behind the same port (C12 of
D-1066). The following adapters exist:

- ``LocalStoreDisk`` reads the free bytes of the disk for ``LocalStore``: a take compares the size
  of a batch's media with the room above the 2 GB that PACHA keeps free (UC-01 E5, D-593).
- ``MessageTexts`` drops a message's text from Annotation's own file for ``LocalStore``, and
  ``AnnotationLocalStore`` joins the two methods of the port (UC-45 V7.3, D-957).
- ``ErasedTextNotes`` serves ``BackupPort``: the erasure's own row is the note that each backup
  reads at its next run, through Media's view of the messages (UC-45 V7.3, D-958).
- ``PartitionViews`` serves ``PartitionReads``: it reads each fact of a partition from the module
  that owns it, through that module's read-only view, and reads batches and tracks from
  Annotation's own file (D-1038, D-1057).
- ``LocalWorkTables`` serves ``LocalWorkStore``: it keeps each person's unsaved work, each
  coordinator's last batch sizes and the people who closed the guide in tables of Annotation's
  own file that no replay clears (D-1050, UC-02 E2).
- ``ExpertsInForceView`` serves ``ExpertsInForce`` of the consensus rule: it reads the experts
  and specialists on hand when an answer arrived, through the people view, for the waiver of an
  absent expert (D-273, D-947).
"""

import datetime as dt
import json
import shutil
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final, Self
from uuid import UUID

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consulting import MediumDescription, SequenceDescription
from pacha.annotation.domain import LocalWork, MediumFacts, SequenceFacts
from pacha.annotation.ports import BackupPort, LocalStore
from pacha.shared_kernel.dtos import (
    AgreementScope,
    ConsultScope,
    HeightBand,
    InferenceScope,
    PartitionRequest,
    PartitionScope,
    PrioritisationScope,
    SequenceAnswer,
    UnsavedWork,
)
from pacha.shared_kernel.dtos import DeploymentView as DeploymentPlace
from pacha.shared_kernel.enumerations import BatchKind, Role, ScopeLevel
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    DeploymentId,
    FieldOfASequenceId,
    MessageId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    PrioritisedSetId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import (
    HELD_SEQUENCES,
    DeploymentView,
    ModelsView,
    OwnerFile,
    PeopleView,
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
# A person answered a sequence when one of her answers on it is current and counts (D-241).
_ANSWERED_BY: Final = (
    "SELECT DISTINCT o.sequence FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE a.counted = 1 AND a.state = 'Current'"
    " AND a.classified_by IN (SELECT value FROM json_each(?))"
)
# Each kept answer or field work takes the place after the highest place of its table, so the
# places give the order in which a person set her work aside, and a sequence or field that she sets
# aside again moves to the end (UC-02 V11.2, UC-16 V5.2).
_KEEP_ANSWER: Final = (
    "INSERT OR REPLACE INTO unsaved_answer (annotator, sequence, answer, place)"
    " VALUES (?, ?, ?, (SELECT COALESCE(MAX(place), 0) + 1 FROM unsaved_answer))"
)
_KEEP_FIELD_WORK: Final = (
    "INSERT OR REPLACE INTO unsaved_field_work (member, field_of_a_sequence, work, place)"
    " VALUES (?, ?, ?, (SELECT COALESCE(MAX(place), 0) + 1 FROM unsaved_field_work))"
)
_KEPT_ANSWER: Final = "SELECT answer FROM unsaved_answer WHERE annotator = ? AND sequence = ?"
_DROP_ANSWER: Final = "DELETE FROM unsaved_answer WHERE annotator = ? AND sequence = ?"
_CHANGE_ANSWER: Final = "UPDATE unsaved_answer SET answer = ? WHERE annotator = ? AND sequence = ?"
_KEEP_SIZE: Final = (
    "INSERT OR REPLACE INTO last_batch_size (coordinator, kind, size) VALUES (?, ?, ?)"
)
_LAST_SIZE: Final = "SELECT size FROM last_batch_size WHERE coordinator = ? AND kind = ?"
_CLOSE_GUIDE: Final = "INSERT OR IGNORE INTO closed_guide (person) VALUES (?)"
_GUIDE_CLOSED: Final = "SELECT 1 FROM closed_guide WHERE person = ?"
# An annotator sets aside whole sequences of an annotation batch only (UC-02 V11.1), so her kept
# answers belong to the assignment through the sequences that its batch holds by membership.
_ANSWERS_OF: Final = (
    "SELECT u.sequence, u.answer FROM unsaved_answer AS u"
    " JOIN assignment AS a ON a.holder = u.annotator"
    " JOIN batch_assignment AS b ON b.id = a.id"
    " WHERE a.id = ? AND EXISTS (SELECT 1 FROM batch_membership AS m"
    " WHERE m.batch = b.batch AND m.sequence = u.sequence AND m.held = 1)"
    " ORDER BY u.place"
)
# A person sets a field aside only while a review batch or an escalation holds it for her
# (set_aside_field P4; UC-16 V5.1, UC-48 V5.1), so her field work belongs to the review batch that
# holds the field now or to the escalation that names it. An annotation batch claims no field
# work: an annotator sets aside whole sequences (UC-02 V11.1). Two review batches of one expert may
# hold different fields of one sequence, so a review batch never claims a field by its sequence. It
# claims the row of every animal of a field that it holds (UC-16 V4).
_FIELD_WORK_OF: Final = (
    "SELECT w.field_of_a_sequence, w.work FROM unsaved_field_work AS w"
    " JOIN assignment AS a ON a.holder = w.member"
    " LEFT JOIN batch_assignment AS b ON b.id = a.id"
    " WHERE a.id = ? AND (EXISTS (SELECT 1 FROM held_field AS h"
    " JOIN field_of_a_sequence AS named ON named.id = h.field_of_a_sequence"
    " JOIN field_of_a_sequence AS f ON f.sequence = named.sequence AND f.field = named.field"
    " WHERE h.review_batch = b.batch AND h.held = 1 AND f.id = w.field_of_a_sequence)"
    " OR EXISTS (SELECT 1 FROM escalation_escalated_fields AS e"
    " WHERE e.escalation = a.id AND e.field_of_a_sequence = w.field_of_a_sequence))"
    " ORDER BY w.place"
)


class LocalStoreDisk:
    """Reads the free room of the disk that holds this computer's local store of media.

    It serves ``LocalStore.free_bytes``. The port's other method drops a message's text, which
    ``MessageTexts`` serves, and ``AnnotationLocalStore`` joins the two.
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


class MessageTexts:
    """Drops a message's text from Annotation's own file, where this computer keeps it.

    It serves ``LocalStore.drop_text``. The erasure's record makes the subscriber drop the text
    when it reaches the bus, but the subscriber skips a record that the arrival check refuses.
    The coordinator's own computer drops the text at once whatever the check later says, since a
    text that a coordinator chose to erase must not stay on her screen (UC-45 V7.3, D-957).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep Annotation's own file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def drop_text(self, message: MessageId) -> None:
        """Empty the text of the message's row and leave its author, role, date and field.

        Steps that call it: erase_message_text 5.

        Args:
            message: The message.
        """
        with self._own.transaction() as connection:
            connection.execute("UPDATE message SET text = NULL WHERE id = ?", (str(message),))


@dataclass(frozen=True, slots=True)
class AnnotationLocalStore:
    """Serves ``LocalStore`` by joining the disk's free room and the drop of a message's text.

    Attributes:
        disk: Reads the free bytes of the disk that holds the local store.
        texts: Drops a message's text.
    """

    disk: LocalStoreDisk
    texts: MessageTexts

    def free_bytes(self) -> int:
        """Give the free bytes of the local store's disk.

        Returns:
            The bytes that this computer's user may still write there.
        """
        return self.disk.free_bytes()

    def drop_text(self, message: MessageId) -> None:
        """Drop the text of a message from this computer's store.

        Args:
            message: The message.
        """
        self.texts.drop_text(message)


class ErasedTextNotes:
    """Serves ``BackupPort``: the erasure's row tells each backup which text to drop.

    Media lists the backups that still hold an erased text from the erasure's time, which it reads
    through its view of Annotation's messages, and each backup drops the text at its next run
    (UC-45 V7.3; D-956, D-958). No other note exists, so the call checks that the erasure's row is
    there for the view to read, and fails loudly when it is not.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep Annotation's own file.

        Args:
            own: The module's own file.
        """
        self._own = own

    def note_erased_text(self, message: MessageId) -> None:
        """Check that the erasure of the message is there for the backups to read.

        Steps that call it: erase_message_text 6.

        Args:
            message: The message whose text a coordinator erased.

        Raises:
            LookupError: When the file holds no erasure of the message, so no backup would learn
                to drop its text.
        """
        found = self._own.connection.execute(
            "SELECT 1 FROM message_erasure WHERE message = ?", (str(message),)
        ).fetchone()
        if found is None:
            text = f"no erasure of message {message} is kept for the backups to read"
            raise LookupError(text)


@dataclass(frozen=True)
class PortsAndAdapters:
    """The adapter that serves each outside port of Annotation.

    Attributes:
        local_store: Makes the adapter of LocalStore from the local store's folder and the
            module's own file.
        backups: Makes the adapter of BackupPort over the module's own file.
    """

    local_store: Callable[[Path, OwnFile], LocalStore]
    backups: Callable[[OwnFile], BackupPort]


def _local_store(folder: Path, own: OwnFile) -> AnnotationLocalStore:
    return AnnotationLocalStore(LocalStoreDisk(folder), MessageTexts(own))


ADAPTERS: Final = PortsAndAdapters(local_store=_local_store, backups=ErasedTextNotes)
"""The table of Annotation's adapters; a new adapter is one more line (C13 of D-1066)."""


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

    def sequences_in(self, scope: AgreementScope) -> frozenset[SequenceId]:
        """List the sequences that a scope of agreement covers, bounded by its period.

        A survey covers the sequences of its deployments, a deployment its own, a batch the
        sequences it holds now, and a person the sequences where she has a current answer that
        counts. The levels join as alternatives. The period then keeps the sequences whose day,
        by the calendar of the deployment's place, falls inside it, both ends included (UC-09
        main.1). A deleted deployment covers nothing, since its media stop counting (D-390).

        Args:
            scope: The surveys, deployments, batches and people, and the period.

        Returns:
            Every sequence of the scope.
        """
        deployments = set(scope.deployments)
        for survey in scope.surveys:
            deployments |= self._views.surveys.get_deployments(survey)
        covered = set(
            self._views.sequences.of_deployments(self._views.deployments.live_among(deployments))
        )
        covered |= self._held_by(scope.batches)
        covered |= self._answered_by(scope.people)
        if scope.period_start is None and scope.period_end is None:
            return frozenset(covered)
        return frozenset(self.taken_within(covered, scope.period_start, scope.period_end))

    def sequences_prioritised(self, scope: PrioritisationScope) -> frozenset[SequenceId]:
        """List the sequences that a scope of prioritisation covers, bounded by its period.

        A prioritisation names a survey, stations and deployments, as an agreement scope names
        surveys and deployments, so the stations become their deployments and one rule reads both
        (UC-20 main.1, UC-09 main.1).

        Args:
            scope: The survey, stations and deployments of the ranking, and its period.

        Returns:
            Every sequence of the scope.
        """
        period = scope.period
        return self.sequences_in(
            AgreementScope(
                surveys=frozenset() if scope.survey is None else frozenset({scope.survey}),
                deployments=scope.deployments
                | self._views.deployments.deployments_at(set(scope.stations)),
                batches=frozenset(),
                people=frozenset(),
                period_start=None if period is None else period.start,
                period_end=None if period is None else period.end,
            )
        )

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

    def deployment_code(self, deployment: DeploymentId) -> str:
        """Read the code of a deployment through the Field register's view.

        Args:
            deployment: The deployment of a sequence that a batch holds.

        Returns:
            The deployment's code.
        """
        return self._views.deployments.get_code(deployment)

    def station_code_of(self, deployment: DeploymentId) -> str:
        """Read the code of the deployment's station through the Field register's view.

        Args:
            deployment: The deployment of a sighting's sequence.

        Returns:
            The station's code.
        """
        return self._views.deployments.readings_of({deployment})[deployment].station_code

    def height_band_of(self, deployment: DeploymentId) -> HeightBand | None:
        """Read the band of the deployment's station through the Field register's view.

        Args:
            deployment: The deployment of the sequence.

        Returns:
            The band, or None while the station has no altitude (D-874).
        """
        return self._views.deployments.height_band_of(deployment)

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

    def _answered_by(self, people: Collection[PersonId]) -> set[SequenceId]:
        """Give the sequences where one of the people has a current answer that counts."""
        rows = self._own.connection.execute(_ANSWERED_BY, (identifier_list(people),))
        return {SequenceId(UUID(str(sequence))) for (sequence,) in rows}

    def taken_within(
        self, sequences: set[SequenceId], start: dt.date | None, end: dt.date | None
    ) -> set[SequenceId]:
        """Keep the sequences taken from the first day to the last, by their place's calendar."""
        readings = self._views.sequences.readings_of(sequences)
        places = self._views.deployments.readings_of({r.deployment for r in readings.values()})
        kept: set[SequenceId] = set()
        for sequence, reading in readings.items():
            # The day is the place's calendar day, as a survey's days are (D-609).
            day = (
                reading.captured_at.astimezone(dt.UTC) + places[reading.deployment].utc_offset
            ).date()
            if (start is None or start <= day) and (end is None or day <= end):
                kept.add(sequence)
        return kept

    def _identified(self, sequences: set[SequenceId]) -> set[SequenceId]:
        """Give the sequences among those that hold a track identified as an individual."""
        rows = self._own.connection.execute(_IDENTIFIED, (identifier_list(sequences),))
        return {SequenceId(UUID(str(sequence))) for (sequence,) in rows}


class LocalWorkTables:
    """Serves ``LocalWorkStore`` over tables of Annotation's own file.

    The tables ``unsaved_answer``, ``unsaved_field_work``, ``last_batch_size`` and ``closed_guide``
    stay out of the subscriber's ``REBUILT``, so a replay of the records keeps their rows: the work
    is no record, and no record file could give it back (D-1050; the planner's ruling of 18
    November 2026 under D-1114). Each change commits in a transaction of its own, and SQLite's
    synchronous setting FULL makes the commit wait for the disk, so an interruption loses at most
    the change under way (UC-02 E2, D-577).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep Annotation's own file, which holds the work beside the module's rows.

        Args:
            own: Annotation's own file, open for writing.
        """
        self._own = own

    def drop_tracks(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Drop every answer on a track from the answer that an annotator keeps on a sequence.

        Her kept answer loses its answers on tracks, and the rest of it stays, such as a blank or
        a comment (UC-02 V6.1). Clearing the proposals is an act of her annotation batch, so her
        kept work on a field that a review batch or an escalation holds keeps its tracks.

        Args:
            annotator: The annotator.
            sequence: The sequence whose tracks she clears.
        """
        with self._own.transaction() as connection:
            kept = connection.execute(_KEPT_ANSWER, (str(annotator), str(sequence))).fetchone()
            if kept is not None:
                answer = SequenceAnswer.model_validate_json(str(kept[0]))
                cleared = answer.model_copy(update={"track_answers": ()})
                connection.execute(
                    _CHANGE_ANSWER, (cleared.model_dump_json(), str(annotator), str(sequence))
                )

    def keep_answers(
        self, annotator: PersonId, sequence: SequenceId, partial_answer: SequenceAnswer
    ) -> None:
        """Keep an annotator's answers on a sequence that she sets aside, in place of earlier ones.

        Args:
            annotator: The annotator.
            sequence: The sequence that she sets aside.
            partial_answer: Her answers so far (UC-02 V11.2).
        """
        with self._own.transaction() as connection:
            connection.execute(
                _KEEP_ANSWER, (str(annotator), str(sequence), partial_answer.model_dump_json())
            )

    def drop_answers(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Drop the answers that an annotator kept on a sequence that leaves her batch.

        Media's act remove_sequence_from_batch calls it through the composition, since the work
        is Annotation's own and no sequence outside the batch needs it (UC-02 E14.2). A sequence
        with no kept answer changes nothing.

        Args:
            annotator: The annotator.
            sequence: The sequence that leaves her batch.
        """
        with self._own.transaction() as connection:
            connection.execute(_DROP_ANSWER, (str(annotator), str(sequence)))

    def drop_proposal(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Drop nothing, since this computer keeps no proposal of a partition.

        The window shows the proposal that ``get_partition_proposal`` computes, and no step of
        the contracts keeps one on this computer (UC-06 V4.2). The last batch size stays too: only
        ``accept_partition`` keeps a size, so an abandoned partition leaves none (D-498).

        Args:
            coordinator: The coordinator.
            lock: The lock of the partition that she abandons.
        """
        del coordinator, lock  # No table holds a proposal, so nothing names the lock (UC-06 V4.2).

    def keep_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Keep a member's work on a field that she sets aside, in place of earlier work.

        Args:
            member: The member.
            field_of_a_sequence: The field that she sets aside.
            work: Her tracks, answers and chosen value so far (UC-16 V5.1, UC-48 V5.1).
        """
        with self._own.transaction() as connection:
            connection.execute(
                _KEEP_FIELD_WORK, (str(member), str(field_of_a_sequence), work.model_dump_json())
            )

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Give the work that the holder of an assignment set aside on its sequences and fields.

        A sequence or field that left the batch drops out of the work, since the assignment no
        longer holds it: a coordinator frees a sequence (UC-06 V8), and a field leaves its review
        batch once it stops being doubtful (UC-06 V5).

        Args:
            assignment: The assignment.

        Returns:
            Her kept work, in the order she set it aside; empty when she kept none.
        """
        connection = self._own.connection
        answers = {
            SequenceId(UUID(str(sequence))): SequenceAnswer.model_validate_json(str(text))
            for sequence, text in connection.execute(_ANSWERS_OF, (str(assignment),))
        }
        fields = {
            FieldOfASequenceId(UUID(str(field))): UnsavedWork.model_validate_json(str(text))
            for field, text in connection.execute(_FIELD_WORK_OF, (str(assignment),))
        }
        return LocalWork(answers=MappingProxyType(answers), fields=MappingProxyType(fields))

    def keep_batch_size(self, coordinator: PersonId, kind: BatchKind, size: int) -> None:
        """Keep the size of the request whose proposal a coordinator accepted (D-498).

        Args:
            coordinator: The coordinator.
            kind: Whether the partition was of annotation or of review.
            size: The size of her request, in sequences or in doubtful fields.
        """
        with self._own.transaction() as connection:
            connection.execute(_KEEP_SIZE, (str(coordinator), kind.value, size))

    def mark_guide_closed(self, person: PersonId) -> None:
        """Keep on this computer that a person skipped or finished the guide (UC-02 V18.1).

        A second mark of the same person changes nothing, since the guide stays closed for her.

        Args:
            person: The person who closed the guide.
        """
        with self._own.transaction() as connection:
            connection.execute(_CLOSE_GUIDE, (str(person),))

    def guide_closed(self, person: PersonId) -> bool:
        """Tell whether a person skipped or finished the guide on this computer (UC-02 V18.1).

        Args:
            person: The person.

        Returns:
            True once ``mark_guide_closed`` kept her mark.
        """
        return self._own.connection.execute(_GUIDE_CLOSED, (str(person),)).fetchone() is not None

    def last_batch_size(self, coordinator: PersonId, kind: BatchKind) -> int | None:
        """Give the batch size that a coordinator used last on this computer.

        Args:
            coordinator: The coordinator.
            kind: Whether the batches are of annotation or of review.

        Returns:
            The size, or None when she has accepted no partition of that kind here yet.
        """
        row = self._own.connection.execute(_LAST_SIZE, (str(coordinator), kind.value)).fetchone()
        return None if row is None else int(row[0])


class CoordinatorsInForceView:
    """Tells whether a person was a coordinator at an arrival, through the people view.

    Synchronisation and membership owns the grants, so Annotation reads them through its
    read-only view (D-1038, D-1057).
    """

    def __init__(self, people: PeopleView) -> None:
        """Keep the people view.

        Args:
            people: The read-only view of Synchronisation and membership's people.
        """
        self._people = people

    def held_by(self, person: PersonId, arrival: ArrivalKey) -> bool:
        """Tell whether the person's coordinator grant counted when the record arrived.

        Args:
            person: The author of the record.
            arrival: The record's arrival key (D-1091).

        Returns:
            True when she was a coordinator then; a person whom the people's file lacks is none.
        """
        try:
            organisation = self._people.organisation_of(person)
        except UnknownIdentifierError:
            return False
        return person in self._people.with_role_on_arrival(organisation, Role.COORDINATOR, arrival)


class ExpertsInForceView:
    """Reads an organisation's experts and specialists at an instant through the people view.

    The consensus rule judges the waiver of an absent expert with the people on hand when each
    answer arrived (D-273, D-947). Synchronisation and membership owns the grants, so the rule
    reads them through its read-only view (D-1038, D-1057).
    """

    def __init__(self, people: PeopleView) -> None:
        """Keep the people view.

        Args:
            people: The read-only view of Synchronisation and membership's people.
        """
        self._people = people

    def organisation_of(self, person: PersonId) -> OrganisationId | None:
        """Give the organisation that a person's records name, even after her deletion.

        Args:
            person: The person.

        Returns:
            Her organisation, or None when no record of hers arrived.
        """
        return self._people.organisation_on_record(person)

    def experts_at(self, organisation: OrganisationId, arrival: ArrivalKey) -> ExpertsOnHand:
        """Give the organisation's experts and specialists on hand when a record arrived.

        Args:
            organisation: The organisation.
            arrival: The record's arrival key, such as an answer's (D-1091).

        Returns:
            The experts and the specialists whose grants and removals the view counts then.
        """
        return ExpertsOnHand(
            experts=self._people.with_role_on_arrival(organisation, Role.EXPERT, arrival),
            specialists=self._people.with_role_on_arrival(organisation, Role.SPECIALIST, arrival),
        )

    def active_experts_at(self, organisation: OrganisationId, arrival: ArrivalKey) -> ExpertsOnHand:
        """Give the experts and specialists on hand who were active when a record arrived.

        Args:
            organisation: The organisation.
            arrival: The record's arrival key (D-1091).

        Returns:
            The people of ``experts_at`` without those a coordinator had set inactive by then.
        """
        on_hand = self.experts_at(organisation, arrival)
        inactive = self._people.inactive_on_arrival(arrival)
        return ExpertsOnHand(
            experts=on_hand.experts - inactive, specialists=on_hand.specialists - inactive
        )


class ConsultViews:
    """Serves ``ConsultReads``: what Consult sequences reads of the data that other modules own.

    Media owns the sequences, their codes and their media; the Field register owns surveys,
    stations, deployments and their places; Models and datasets owns the models. Annotation owns
    the released prioritised sets, which this adapter reads from its own file (D-1038, D-1057).
    """

    def __init__(self, own: OwnFile, views: OwnerViews) -> None:
        """Keep Annotation's own file and the owners' views.

        Args:
            own: Annotation's own file, which holds the prioritised sets.
            views: The views of the other modules.
        """
        self._own = own
        self._views = views
        self._partition = PartitionViews(own, views)

    def sequences_in_scope(self, scope: ConsultScope) -> frozenset[SequenceId]:
        """List the sequences of a listing's scope, bounded by its period (UC-52 main.1).

        A survey covers the sequences of its deployments, a station those of every deployment that
        stood there, a deployment its own, and a released prioritised set its sequences. A deleted
        deployment covers nothing (D-390).

        Args:
            scope: The surveys, stations, deployments or released set, and the period.

        Returns:
            Every sequence of the scope.
        """
        stations = self._views.deployments.deployments_at(set(scope.stations))
        covered = set(
            self._partition.sequences_in(
                AgreementScope(
                    surveys=scope.surveys,
                    deployments=scope.deployments | stations,
                    batches=frozenset(),
                    people=frozenset(),
                    period_start=None,
                    period_end=None,
                )
            )
        )
        if scope.prioritised_set is not None:
            covered |= self._released(scope.prioritised_set)
        return frozenset(
            self._partition.taken_within(covered, scope.period_start, scope.period_end)
        )

    def sequences_of_request(self, scope: InferenceScope) -> frozenset[SequenceId]:
        """List the sequences that a request to run models covers (UC-33 E6).

        Args:
            scope: The cards, deployments, survey and batches of the request.

        Returns:
            Every sequence of the scope.
        """
        covered = set(
            self._partition.sequences_in(
                AgreementScope(
                    surveys=frozenset() if scope.survey is None else frozenset({scope.survey}),
                    deployments=scope.deployments,
                    batches=scope.batches,
                    people=frozenset(),
                    period_start=None,
                    period_end=None,
                )
            )
        )
        return frozenset(covered | self._views.sequences.of_cards(set(scope.cards)))

    def describe(self, sequences: Collection[SequenceId]) -> dict[SequenceId, SequenceDescription]:
        """Give what a listing and a view show of each sequence outside Annotation's file.

        Args:
            sequences: The sequences to describe.

        Returns:
            Their descriptions.

        Raises:
            UnknownIdentifierError: When Media's file lacks one of them.
        """
        rows = self._views.sequences.rows_of(set(sequences))
        places = self._views.deployments.readings_of({row.deployment for row in rows.values()})
        return {
            sequence: SequenceDescription(
                sequence=sequence,
                code=row.code,
                station=places[row.deployment].station,
                camera=places[row.deployment].camera,
                deployment=row.deployment,
                card=row.card,
                captured_at=row.captured_at,
                media=tuple(
                    MediumDescription(m.medium, m.state, m.is_night, m.erase_reason)
                    for m in row.media
                ),
                confidence=row.confidence,
                imported_at=row.imported_at,
                imported_by=row.imported_by,
            )
            for sequence, row in rows.items()
        }

    def place_of(self, deployment: DeploymentId) -> DeploymentPlace:
        """Read a deployment's place through the Field register's view.

        Args:
            deployment: The deployment of the sequence.

        Returns:
            Its station, camera, locality, habitat, height and coordinates; the last two stay
            empty while the station lacks an altitude or a position (UC-21 E2).
        """
        return self._views.deployments.place_of(deployment)

    def current_is_untested(self) -> bool:
        """Tell whether the current model that proposes answers is marked untested (D-851).

        Returns:
            True while it is marked «sin probar».
        """
        return self._views.models.current_is_untested()

    def _released(self, released: PrioritisedSetId) -> set[SequenceId]:
        row = self._own.connection.execute(
            "SELECT sequences FROM prioritised_set WHERE id = ?", (str(released),)
        ).fetchone()
        if row is None:
            message = f"no prioritised set has the identifier {released}"
            raise UnknownIdentifierError(message)
        return {SequenceId(UUID(str(sequence))) for sequence in json.loads(str(row[0]))}
