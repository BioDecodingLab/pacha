"""The ports of Annotation: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

# pylint: disable=too-many-lines  # One protocol for each outside service keeps the ports in one file (C12 of D-1066).

import datetime as dt
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Protocol

from pacha.annotation.consulting import SequenceDescription
from pacha.annotation.domain import BatchPeople, DiskReading, LocalWork, SequenceFacts
from pacha.shared_kernel import dtos
from pacha.shared_kernel.author_roles import RoleReads
from pacha.shared_kernel.dtos import (
    AgreementScope,
    ConsultScope,
    ExclusionCount,
    ExportScope,
    InferenceScope,
    ModelSummary,
    PartitionRequest,
    PartitionScope,
    PrioritisationScope,
    RankedSequence,
    RankingCriterion,
    RankingModelSummary,
    SequenceAnswer,
    StationPositionChange,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import BatchKind, FileState, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    ComputerKeyId,
    DeploymentId,
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    MessageId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    RecordId,
    SequenceId,
    SpeciesId,
    SurveyId,
)
from pacha.shared_kernel.model_results import RunSettings
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ActivePerson, PersonReading, RoleHolder
from pacha.shared_kernel.views import CoveringRun, ExchangeLog


class LocalStore(Protocol):
    """Hides the local store behind a protocol, so a test plugs in a fake.

    Design source: D-1057: the local store of this computer.
    """

    def drop_text(self, message: MessageId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: erase_message_text 5.
        """

    def free_bytes(self) -> int:
        """Asks this service for data and changes nothing.

        Steps that call it: list_room_warnings and the refusal of answers without room.
        """

    def read_disk(self) -> DiskReading:
        """Gives the name, size and free space of the disk that holds the local store.

        Steps that call it: get_room_check 4, through take_batch 6.
        """


class LocalWorkStore(Protocol):
    """Keeps each person's unsaved work on this computer.

    The work is no record: it never leaves this computer, and an answer becomes a record only
    when she saves it (D-1050). Each call that changes the work reaches the disk before it
    returns, so an interruption loses at most the last change (UC-02 E2, D-577). A test plugs in
    a fake behind this protocol (C12 of D-1066).

    Design source: D-1050: the unsaved work of this computer; UC-02 V6.1.
    """

    def drop_tracks(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Drop every answer on a track from the answer that an annotator keeps on a sequence.

        The detector's tracks stay recorded. Her kept answer loses its answers on tracks, and the
        rest of it stays, such as a blank or a comment (UC-02 V6.1). Her kept work on a field that
        a review batch or an escalation holds stays whole, since clearing the proposals is an act
        of her annotation batch.

        Steps that call it: clear_proposals 6.

        Args:
            annotator: The annotator.
            sequence: The sequence whose tracks she clears.
        """

    def keep_answers(
        self, annotator: PersonId, sequence: SequenceId, partial_answer: SequenceAnswer
    ) -> None:
        """Keep an annotator's answers on a sequence that she sets aside, in place of earlier ones.

        Steps that call it: set_aside_sequence 6.

        Args:
            annotator: The annotator.
            sequence: The sequence that she sets aside.
            partial_answer: Her answers so far (UC-02 V11.2).
        """

    def keep_open_answers(
        self,
        annotator: PersonId,
        assignment: AssignmentId,
        partial_answer: SequenceAnswer,
        changed_at: dt.datetime,
    ) -> None:
        """Keep an annotator's answers on the sequence open on her screen, in place of earlier ones.

        The sequence counts as left open from then on, so the next session gives it first, until
        she saves it or sets it aside (UC-02 E2.1). The work belongs to the assignment alone.

        Steps that call it: keep_partial_answer, whose contract has no sequence diagram.

        Args:
            annotator: The annotator.
            assignment: The assignment in which she works on the sequence.
            partial_answer: Her answers so far, which name the sequence.
            changed_at: When she made the change, by the trusted time.
        """

    def drop_answers(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Drop the answers that an annotator kept on a sequence, set aside or left open.

        A sequence with no kept answer changes nothing.

        Steps that call it: record_sequence_answers, once her saved answer is on disk (UC-02 E2).

        Args:
            annotator: The annotator.
            sequence: The sequence.
        """

    def drop_proposal(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Drop what this computer keeps of a partition's proposal once she abandons it.

        Steps that call it: abandon_partition 5.

        Args:
            coordinator: The coordinator.
            lock: The lock of the partition that she abandons (UC-06 V4.2).
        """

    def keep_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Keep a member's work on a field that she sets aside, in place of earlier work.

        Steps that call it: set_aside_field 6.

        Args:
            member: The member.
            field_of_a_sequence: The field that she sets aside.
            work: Her tracks, answers and chosen value so far (UC-16 V5.1, UC-48 V5.1).
        """

    def keep_open_work(
        self,
        member: PersonId,
        field_of_a_sequence: FieldOfASequenceId,
        work: UnsavedWork,
        *,
        assignment: AssignmentId,
        changed_at: dt.datetime,
    ) -> None:
        """Keep a member's work on the field open on her screen, in place of earlier work.

        The field counts as left open from then on, so the next session gives it first, until she
        saves her answer or sets the field aside (UC-16 E3.1). The work is lost once the
        assignment closes (UC-16 E8).

        Steps that call it: keep_partial_work, whose contract has no sequence diagram.

        Args:
            member: The member.
            field_of_a_sequence: The field that she works on.
            work: Her tracks, answers and chosen value so far.
            assignment: The review assignment or the escalation through which she works the field.
            changed_at: When she made the change, by the trusted time.
        """

    def drop_work(self, member: PersonId, field_of_a_sequence: FieldOfASequenceId) -> None:
        """Drop the work that a member kept on a field, set aside or left open.

        A field with no kept work changes nothing.

        Steps that call it: record_answer and record_individual_answer, once her saved answer is
        on disk (UC-16 E3).

        Args:
            member: The member.
            field_of_a_sequence: The field that she answered.
        """

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Give the unsaved work of an assignment's holder on its sequences and fields.

        Steps that call it: get_hand_back_preview 4.

        Args:
            assignment: The assignment.

        Returns:
            Her kept work on what the assignment holds now; empty when she kept none. A sequence
            that she left open in another assignment stays out, since the closing of that
            assignment lost the work (UC-02 E4, E9, UC-05). A field that she left open stays out
            for the same reason once the assignment through which she worked it closed (UC-16 E8).
        """

    def keep_batch_size(self, coordinator: PersonId, kind: BatchKind, size: int) -> None:
        """Remember the size of the request whose proposal a coordinator accepted.

        The window offers it first the next time she partitions (UC-06 main.1, D-498).

        Args:
            coordinator: The coordinator.
            kind: Whether the partition was of annotation or of review.
            size: The size of her request, in sequences or in doubtful fields.
        """

    def mark_guide_closed(self, person: PersonId) -> None:
        """Keep on this computer that a person skipped or finished the guide (UC-02 V18.1).

        The class diagram puts this step on the people view, but a view only reads (D-1057), and
        the contract names the window's local settings, which this store holds.

        Steps that call it: close_guide 2.

        Args:
            person: The person who closed the guide.
        """

    def guide_closed(self, person: PersonId) -> bool:
        """Tell whether a person skipped or finished the guide on this computer (UC-02 V18.1).

        Steps that call it: list_guide_parts 2.

        Args:
            person: The person.

        Returns:
            True once ``mark_guide_closed`` kept her mark.
        """

    def last_batch_size(self, coordinator: PersonId, kind: BatchKind) -> int | None:
        """Give the batch size that a coordinator used last on this computer.

        Args:
            coordinator: The coordinator.
            kind: Whether the batches are of annotation or of review.

        Returns:
            The size, or None when she has accepted no batches of that kind here yet.
        """


class BackupPort(Protocol):
    """Hides the backup behind a protocol, so a test plugs in a fake.

    Design source: D-957 and D-958: backups drop erased text.
    """

    def note_erased_text(self, message: MessageId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: erase_message_text 6.
        """


class PhotoFiles(Protocol):
    """Opens the files of the photos that an expert gives, which Media reads later.

    Annotation decodes no image itself, so the local API plugs in Media's decoder (C12 and C14
    of D-1066).
    """

    def opens_as_image(self, file: str) -> bool:
        """Tell whether the file exists and holds an image that PACHA can read.

        Args:
            file: The file as the expert gave it.

        Returns:
            False for a missing, unreadable, damaged or cut file, and for another kind of file.
        """


class Outbox(Protocol):
    """Takes the records of one act, which the command of Annotation hands over.

    Synchronisation and membership owns the outbox. Its ``append`` writes the records to disk,
    then hands them to the bus, so the author's computer shows the act at once (D-577, D-1056).

    Design source: the sequence diagrams of the commands, message ``append`` to the RecordOutbox.
    """

    def append(self, *records: Record) -> None:
        """Write the records of one act, which commit together or not at all.

        Args:
            *records: The records of the act, in the order the act made them.
        """


class PartitionReads(Protocol):
    """Reads what a partition needs from the data that the other modules own.

    An adapter over the read-only views serves it (D-1038, D-1057). The design names no view
    method for these two reads, so the module asks for them through this port (C12 of D-1066).
    """

    def sequences_of(self, scope: PartitionScope) -> frozenset[SequenceId]:
        """List the sequences that a level covers, whatever its period and filters.

        Two requests collide when their levels share sequences (UC-06 main.2).

        Args:
            scope: The survey, stations, deployments, prioritised set or batches of the request.

        Returns:
            Every sequence of the level.
        """

    def sequences_in(self, scope: AgreementScope) -> frozenset[SequenceId]:
        """List the sequences that a scope of agreement covers, bounded by its period.

        The design reads them through Media's view with ``get_scope_sequences``, whose body is a
        skeleton and which needs the surveys and the batches too, so the module asks for them
        through this port as a partition does (D-1038, C12 of D-1066). The scope's levels are
        alternatives: a sequence belongs when its survey, its deployment, one of its batches or
        one of its people names it, and the period then bounds the day it was taken (UC-09 main.1).

        Steps that call it: open_field_disagreements 2.

        Args:
            scope: The surveys, deployments, batches and people of the measure, and its period.

        Returns:
            Every sequence of the scope.
        """

    def sequences_prioritised(self, scope: PrioritisationScope) -> frozenset[SequenceId]:
        """List the sequences that a scope of prioritisation covers, bounded by its period.

        Steps that call it: get_sequence_ranking 2.

        Args:
            scope: The survey, stations and deployments of the ranking, and its period (UC-20
                main.1).

        Returns:
            Every sequence of the scope, annotated or not; the level names join as alternatives.
        """

    def survey_code(self, survey: SurveyId) -> str:
        """Give the code that starts the readable code of the survey's batches (D-348).

        Args:
            survey: The survey of the batch.

        Returns:
            The survey's code, such as ``S26``.
        """

    def deployment_code(self, deployment: DeploymentId) -> str:
        """Give the code that names a deployment on screen, such as ``ST22 CAM 207 2026-10-19``.

        The offer names the deployments of each batch by their codes, since an annotator may not
        read a deployment's place (UC-01 main.2, QA-0).

        Steps that call it: list_offered_batches 3 and get_offer_counts 3, which share the summary
        of an offer.

        Args:
            deployment: A deployment of one of the batch's sequences; the Field register holds it.

        Returns:
            The deployment's code, which the register keeps after a coordinator deletes the
            deployment.
        """

    def facts_of(self, sequences: Collection[SequenceId]) -> Mapping[SequenceId, SequenceFacts]:
        """Give what a partition cuts by, for each sequence: card, station, camera, time, media.

        Media owns the sequences, their cards and their media, and the Field register owns the
        stations and cameras that its deployments link them to (D-1038).

        Args:
            sequences: The sequences to describe; each exists.

        Returns:
            The facts of every one of them.
        """

    def current_models(
        self, fields: Collection[ObservationFieldId]
    ) -> Mapping[ObservationFieldId, ModelId]:
        """Give the current model of each field, whose proposals the filter by value counts.

        Models and datasets owns the models, so the module asks for them through this port
        (D-1038, C12 of D-1066).

        Steps that call it: get_partition_proposal, list_left_out_groups and get_held_sequences,
        when the filters name a proposed species or observation type.

        Args:
            fields: The fields.

        Returns:
            The current model of each field that has one; a field with none is left out.
        """

    def station_code_of(self, deployment: DeploymentId) -> str:
        """Give the code of the station where a deployment's camera stood.

        A sighting of an individual names its place by this code and a height band, never by
        coordinates (UC-49 main-retrieve.2, D-874).

        Steps that call it: get_individual_detail 3.

        Args:
            deployment: The deployment of the sighting's sequence.

        Returns:
            The station's code, such as EST07.
        """

    def height_band_of(self, deployment: DeploymentId) -> dtos.HeightBand | None:
        """Give the band of 500 m that holds the altitude of a deployment's station.

        The Field register keeps the altitude, and the annotation screen shows only its band, so
        an annotator never reads an exact place (UC-02 main.2, Part 1).

        Steps that call it: get_next_sequence 4.

        Args:
            deployment: The deployment of the sequence.

        Returns:
            The band, such as 2,500 to 3,000 m, or None while the station has no altitude.
        """

    def model_untested(self, request: PartitionRequest) -> bool:
        """Tell whether the model whose proposals the request's batches carry is marked untested.

        Models and datasets owns the model, and the screen says so beside the bands, the order and
        the difficulty while the answer is yes (UC-06 main.1, D-851).

        Args:
            request: The request, which names the scope whose model is meant.

        Returns:
            True while the current model is marked «sin probar».
        """


class ConsultReads(Protocol):
    """Reads what Consult sequences shows of the data that other modules own.

    Media owns the sequences, their codes and their media; the Field register owns the places; and
    Models and datasets owns the models. The class diagrams give ``MediaView.sequencesInScope``,
    ``MediaView.describe`` and ``ModelView.currentIsUntested`` no signature that fits the scope
    of a listing, so the module asks for them through this port (D-1038, C12 of D-1066).
    """

    def sequences_in_scope(self, scope: ConsultScope) -> frozenset[SequenceId]:
        """List the sequences of a listing's scope, bounded by its period.

        The levels of the scope are alternatives: a sequence belongs when its survey, its station,
        its deployment or the prioritised set names it. The period then bounds the day it was
        taken (UC-52 main.1).

        Steps that call it: get_sequence_listing 2 and get_review_queue 2.

        Args:
            scope: The surveys, stations, deployments or released set, and the period.

        Returns:
            Every sequence of the scope.
        """

    def sequences_of_request(self, scope: InferenceScope) -> frozenset[SequenceId]:
        """List the sequences that a request to run models covers.

        The levels of the scope are alternatives, as in ``sequences_in_scope``.

        Steps that call it: list_answered_sequences 2.

        Args:
            scope: The cards, deployments, survey and batches of the request.

        Returns:
            Every sequence of the scope.
        """

    def describe(
        self, sequences: Collection[SequenceId]
    ) -> Mapping[SequenceId, SequenceDescription]:
        """Give what a listing and a view show of each sequence outside Annotation's file.

        Steps that call it: get_sequence_listing 4 and get_sequence_view 2.

        Args:
            sequences: The sequences to describe.

        Returns:
            The description of every one of them.

        Raises:
            UnknownIdentifierError: When Media's file lacks one of them.
        """

    def place_of(self, deployment: DeploymentId) -> dtos.DeploymentView:
        """Give a deployment with its station, camera, locality, habitat, height and coordinates.

        The height and the coordinates stay empty while the station has no altitude or no position
        (UC-21 E2).

        Steps that call it: get_sequence_view 2.

        Args:
            deployment: The deployment of the sequence.

        Returns:
            Its place, read from the Field register.
        """

    def current_is_untested(self) -> bool:
        """Tell whether the current model that proposes answers is marked untested.

        Steps that call it: get_sequence_listing 9 and get_sequence_view 9.

        Returns:
            True while that model is marked «sin probar» (D-851).
        """

    def a_run_follows_an_import(self) -> bool:
        """Tell whether an import made now starts a run of the models in use.

        Steps that call it: get_sequence_view 9.

        Returns:
            True when a job has a current detector (D-833).
        """

    def runs_over(self, sequence: SequenceId) -> Sequence[CoveringRun]:
        """Give the inference runs with the usual settings whose job sheets listed a sequence.

        Steps that call it: get_sequence_view 9.

        Args:
            sequence: The sequence.

        Returns:
            The runs, the one that changed last at the end.
        """


class LockHeartbeats(Protocol):
    """Keeps when a coordinator's computer last marked a partition lock alive (D-904).

    The cloud store holds the marks: the computer marks its lock each time it reads the locks,
    every 5 seconds while the request is open (D-535). A lock lapses 10 minutes after its last
    mark.
    """

    def last_marked(self, lock: PartitionLockId) -> dt.datetime | None:
        """Give the instant of the lock's last mark.

        Args:
            lock: The lock.

        Returns:
            The instant, or None when no mark exists.
        """

    def mark_alive(self, lock: PartitionLockId, at: dt.datetime) -> None:
        """Mark the lock alive at an instant.

        Args:
            lock: The lock.
            at: The trusted time of the mark (D-371).
        """


class ExchangesOfRecords(Protocol):
    """Tells since which exchange of this computer a record counts here.

    The read-only exchange log of Synchronisation and membership serves it, and its methods keep
    the signatures of the same methods of ``ExchangeLogView`` (D-1038, D-1057).
    """

    def that_brought(self, record: RecordId) -> ExchangeLog | None:
        """Give the exchange that first brought a record to this computer.

        Args:
            record: The record.

        Returns:
            The exchange, or None when no exchange of this computer brought the record.
        """

    def that_counted(self, record: RecordId) -> ExchangeLog | None:
        """Give the exchange since which a late act counts here by a coordinator's decision (CE-7).

        Args:
            record: The act.

        Returns:
            The exchange, or None when no exchange of this computer brought what counts the act.
        """


class RolesOnArrival(RoleReads, Protocol):
    """Reads a person's organisation, and who held a role there when a record arrived.

    The read-only people view serves it, and each method keeps the signature of the same method of
    ``PeopleView`` (D-1038, D-1057). Example: the handler of a threat category proposal counts a
    rejection only when its author was a coordinator at its arrival (UC-37 P1).
    """

    def organisation_on_record(self, person: PersonId) -> OrganisationId | None:
        """Give the organisation that a person's arrived records name, even after her deletion.

        Args:
            person: The person.

        Returns:
            Her organisation, or None when no record of hers arrived and counts.
        """


class PeopleReads(RolesOnArrival, Protocol):
    """Reads a person's standing, roles and display name from Synchronisation and membership.

    The read-only people view serves it, and its methods keep the signatures that the class
    diagrams give ``PeopleView.get_person``, ``PeopleView.organisation_of`` and
    ``PeopleView.display_name_of`` (D-1038, D-1057).
    ``person_of`` keeps the signature of ``ComputerView.person_of``, which the view reads. The
    preview of a decision on late acts reads the roles as the arrival of the decision does, so
    the port also gives the reads of ``RolesOnArrival`` (CE-7).
    """

    def get_person(self, person: PersonId) -> PersonReading:
        """Give the person's status and the roles she holds now.

        Args:
            person: The person.

        Returns:
            Her reading.
        """

    def organisation_of(self, person: PersonId) -> OrganisationId:
        """Give the organisation that the person belongs to.

        Args:
            person: The person.

        Returns:
            Her organisation, whose settings Annotation keeps in its own file.
        """

    def display_name_of(self, person: PersonId) -> str:
        """Give the name that PACHA shows beside a person's work.

        Steps that call it: get_next_doubtful_field 4, get_answered_field 4,
        get_escalation_outcome 3 and list_review_assignments 3.

        Args:
            person: The person.

        Returns:
            Her display name; empty while her person file has not arrived.
        """

    def active_holders(self, roles: frozenset[Role]) -> list[RoleHolder]:
        """Give the active people who hold one of the roles in force, one entry for each role.

        Steps that call it: list_escalation_candidates 3.

        Args:
            roles: The roles that make a person a candidate.

        Returns:
            The holders, in the order of their display names.
        """

    def person_of(self, key: ComputerKeyId) -> PersonId | None:
        """Give the person whose computer a key signs for.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The person; None while the key's registration has not arrived.
        """

    def get_active_people(self) -> list[ActivePerson]:
        """Give every active person with the roles she holds now (UC-07 main.2).

        Returns:
            The active people, in the order of their identifiers.
        """

    def has_lost_specialist_access(self, person: PersonId) -> bool:
        """Tell whether the person held a specialist grant that no longer counts (UC-07 E2).

        Args:
            person: The person.

        Returns:
            True when she has a specialist grant and none is in force; False when she never held
            the role or holds it now.
        """


class TimeLimitReads(Protocol):
    """Reads the time limit that a specialist's role grant gives for an escalation.

    The read-only time-limit view serves it, and its method keeps the signature that the class
    diagram gives ``TimeLimitView.get_escalation_days`` (D-1038, D-1057).
    """

    def get_escalation_days(self, holder: PersonId | None) -> int | None:
        """Give the days that the person named has to answer an escalation.

        Args:
            holder: The person who receives the escalation, or None when nobody does.

        Returns:
            The days of her specialist grant, or None when she is no specialist with a limit.
        """


class StationReads(Protocol):
    """Reads the stations that a sensitive species would protect, for a coordinator's previews.

    The Field register's read-only station view serves it, and ``positions_under`` keeps the
    signature that the class diagram gives it (D-1038, D-1057).
    """

    def positions_under(self, species: SpeciesId) -> list[StationPositionChange]:
        """List the stations that a species would protect if its mark started now (UC-37 main.2).

        Args:
            species: The species.

        Returns:
            Each station with a position, by its code, with the precision of that position now and
            under the mark.
        """

    def positions_if_named(
        self, species: SpeciesId, sequence: SequenceId, named_at: dt.datetime
    ) -> list[StationPositionChange]:
        """List the stations that a late answer would protect if a coordinator counted it (CE-7).

        Args:
            species: The species that the answer names.
            sequence: The sequence that it answers.
            named_at: When its author gave it.

        Returns:
            Each station that nothing protects yet, by its code, with the precision of its position
            now and once the answer counts.
        """


class MediaReads(Protocol):
    """Reads a batch's media sizes, a sequence's media and where their files lie, from Media.

    The read-only media view serves it, and each method keeps the signature that the class
    diagrams give the method of ``MediaView`` with its name (D-1038, D-1057).
    """

    def media_order(self, sequence: SequenceId) -> tuple[MediaId, ...]:
        """Give the media of a sequence in the camera's order, which orders its frames.

        Steps that call it: place_box, delete_boxes, fill_stretch and give_stretch, through
        _frame_order (UC-02 V7.3, V14.3).

        Args:
            sequence: The sequence.

        Returns:
            Its media, first taken first; empty for a sequence that Media's file lacks.
        """

    def sequence_of(self, medium: MediaId) -> SequenceId:
        """Give the sequence that a medium lies in.

        Steps that call it: lift_not_public_mark 2.

        Args:
            medium: The medium.

        Returns:
            Its sequence.
        """

    def total_size(self, batch: BatchId) -> int:
        """Give the total size of the media of the sequences the batch holds.

        Args:
            batch: The batch.

        Returns:
            The size in bytes.
        """

    def file_state(self, medium: MediaId) -> FileState:
        """Give where the file of a medium stands, a photo brought from outside included.

        Steps that call it: get_individual 3.1.1, get_individual_by_code 3.1.1,
        list_candidate_individuals 4.1, list_known_individuals 5.2.1 and
        get_next_animal_to_identify 3.1.

        Args:
            medium: The medium.

        Returns:
            Its state; available while no record says otherwise.
        """

    def erase_reason(self, medium: MediaId) -> str | None:
        """Give why a coordinator erased the file of a medium (D-956).

        Steps that call it: get_individual 3.1.1.

        Args:
            medium: The medium.

        Returns:
            The coordinator's reason, or None for a file that nobody erased.
        """

    def get_media(self, a_sequence: SequenceId) -> list[dtos.MediaView]:
        """Give the media of a sequence, in the camera's order, with their kinds and file states.

        Steps that call it: get_next_sequence 4.

        Args:
            a_sequence: The sequence.

        Returns:
            Its media, first taken first.
        """

    def summaries(self, sequence: SequenceId) -> list[dtos.MediaSummary]:
        """Give the media of a sequence in the camera's order, with why a medium cannot be shown.

        Steps that call it: get_next_doubtful_field 4.1, get_adjacent_doubtful_field 4.1 and
        get_next_blank 4.1.

        Args:
            sequence: The sequence.

        Returns:
            Its media, first taken first; a medium whose file is whole on this computer has no
            status.
        """

    def holds_here(self, sequence: SequenceId) -> bool:
        """Tell whether this computer's local store keeps every file a sequence can still show.

        A lost, erased, binned or retained file may never come to this computer, so it holds no
        sequence back (UC-02 E14, D-956, D-968).

        Steps that call it: get_next_sequence, which gives such a sequence first (UC-02 E3.1,
        E11.1), get_next_doubtful_field 3, when local_media_only is set (UC-16 E4.1), and
        get_sequence_view, which tells a coordinator that media are unavailable (UC-52 E3).

        Args:
            sequence: The sequence.

        Returns:
            True for a sequence with at least one such file, when every one lies in the store.
        """

    def rankable(self, sequences: list[SequenceId]) -> set[SequenceId]:
        """Keep the sequences that PACHA can rank: those whose media are verified and readable.

        Steps that call it: get_sequence_ranking 4.

        Args:
            sequences: The unannotated sequences of the scope.

        Returns:
            The ones that no medium state, withdrawal or erasure leaves out (UC-20 E6).
        """

    def excluded_sequences(self, sequences: list[SequenceId]) -> list[ExclusionCount]:
        """Count the sequences of the scope that the ranking leaves out, for each reason.

        Steps that call it: list_excluded_sequence_counts 2.

        Args:
            sequences: The sequences of the scope, which Annotation reads through the Field
                register's view, since only that view knows what a survey or a station holds.

        Returns:
            One count for each reason, including the reasons that no sequence has (D-956, D-968).
        """

    def sequences_in_scope(self, scope: ExportScope) -> set[SequenceId]:
        """Give the sequences that hold a medium of an export's scope.

        Steps that call it: count_media_showing_people 2 and list_scope_species 2 (UC-11 E2.1,
        V1.1).

        Args:
            scope: The surveys, deployments and period that the coordinator chose.

        Returns:
            The sequences of the scope's media, left out of «Papelera» and erased files.
        """

    def count_in_scope(self, media: frozenset[MediaId], scope: ExportScope) -> int:
        """Count how many of the media lie in an export's scope.

        Steps that call it: count_media_showing_people 6 (UC-11 E2.1).

        Args:
            media: The media to test.
            scope: The surveys, deployments and period that the coordinator chose.

        Returns:
            How many of the media the scope holds.
        """

    def local_size(self, batch: BatchId) -> int:
        """Give the bytes of a batch's media that this computer holds in its local store.

        Steps that call it: get_space_freed 3; list_offered_review_batches reads it through the
        helper heldHere (D-1120).

        Args:
            batch: The batch.

        Returns:
            The bytes that leave this computer once its assignment ends (UC-02 V12.3).
        """


class ModelReads(Protocol):
    """Reads the current models and their stored results, from Models and datasets.

    The read-only view of the Models module serves it, and each method keeps the signature that
    the class diagrams give the method of ``ModelsView`` with its name (D-1038, D-1057). The
    ranking asks what the current species model scored, never the model itself (D-868).
    """

    def current_species_model(self) -> ModelSummary | None:
        """Give the species model that the organisation set as current.

        Steps that call it: get_sequence_ranking 2.

        Returns:
            Its summary, or None while no species model is current (UC-20 E1).
        """

    def comparison_model(self) -> ModelSummary | None:
        """Give the model that the current one is compared with, when the expert set one.

        Steps that call it: get_sequence_ranking 3.

        Returns:
            Its summary, or None when none is set (D-965).
        """

    def is_untested(self, model: ModelId) -> bool:
        """Tell whether a model is marked untested, so that the screens say «sin probar».

        Steps that call it: the result of get_answered_field, for each proposal.

        Args:
            model: The model that made a proposal.

        Returns:
            True when the model carries the mark (D-851).
        """

    def automated_categories(self) -> dict[ModelId, dict[FieldValueId, float]]:
        """Give the categories that each current model labels by itself, with their thresholds.

        Steps that call it: list_sequence_counts_by_level, for the level of models alone.

        Returns:
            The threshold of each automated category, by current model. A category that an
            expert withdrew is left out (D-839).
        """

    def comparison_automated_categories(self) -> dict[ModelId, dict[FieldValueId, float]]:
        """Give the categories that each comparison model automated, with their thresholds.

        Steps that call it: list_sequence_counts_by_level, for the level of models alone.

        Returns:
            The threshold of each automated category, by comparison model (UC-21 V12.1).
        """

    def run_settings(self, runs: Iterable[InferenceRunId]) -> dict[InferenceRunId, RunSettings]:
        """Give how each inference run was made.

        Steps that call it: get_answered_field, list_sequence_counts_by_level, accept_proposals,
        get_sequence_listing, and every read that shows the detector's boxes.

        Args:
            runs: The runs that proposals name.

        Returns:
            The settings of each run that Models and datasets holds; an unknown run is left out.
        """

    def detection_threshold_at(self, detector: ModelId, at: dt.datetime | None) -> float | None:
        """Give the detection threshold that was in force for a detector at a moment.

        Steps that call it: every read that shows the detector's boxes (UC-26 V3.4).

        Args:
            detector: The detector.
            at: The moment, or None for the threshold in force now.

        Returns:
            The threshold, or None while no expert had set one.
        """

    def usual_detection_threshold(self) -> float | None:
        """Give the detection threshold that the expert set for the current detector.

        Steps that call it: the result of get_sequence_ranking, for its detection_threshold.

        Returns:
            The threshold of the current detector, or None while it has none; a species model
            carries none (D-965).
        """

    def ranking_scores(
        self,
        sequences: list[SequenceId],
        criterion: RankingCriterion | None,
        *,
        with_proposals_only: bool,
    ) -> list[RankedSequence]:
        """Rank the sequences that carry a stored result of the current models.

        Steps that call it: get_sequence_ranking 5.

        Args:
            sequences: The rankable sequences.
            criterion: What the ranking favours, or None for the model's uncertainty.
            with_proposals_only: Whether to keep only the sequences that hold a proposal.

        Returns:
            The sequences with a result, best rank first; one without a result is left out.
        """

    def summary(self, ranked_by: ModelId) -> RankingModelSummary:
        """Give the name of a model and whether it was never tested.

        Steps that call it: get_sequence_ranking 2 and get_latest_prioritised_set 3.

        Args:
            ranked_by: The model.

        Returns:
            Its identifier, name and untested mark.
        """


class BatchLimits(Protocol):
    """Tells how many people may hold a batch at once.

    A batch may have as many people as its neediest answer needs when everyone agrees; the
    answers given count at their authors' weights and each person still to answer at the rule's
    default weight (UC-01 main.2, D-901, D-905). The consensus rule gives that number through
    ``ConsensusLimits`` (pacha.annotation.consensus.limits). A module with no adapter treats the
    limit as unknown, so it refuses no take for it.
    """

    def people_allowed(
        self,
        batch: BatchId,
        people: BatchPeople,
        discarded: frozenset[ObservationId] = frozenset(),
    ) -> int | None:
        """Give the number of people that the batch may have.

        The number depends on the people the batch has already: a holder will still answer the
        fields she has not answered, and a person who finished will not. The caller names them,
        because the arrival of a take counts only the people who came before it (D-370, D-694).
        A reassignment may discard the answers of the person it replaces, and her successor's
        place then rests on the fields without them (UC-07 V1.1, V1.2).

        Args:
            batch: The batch.
            people: The people who fill a place of the batch.
            discarded: The answers that the same act discards, which count as given by nobody.

        Returns:
            The number, those people included, or None when no limit is known for the batch.
        """


class FieldUses(Protocol):
    """Reads what other modules hold of a field: the model in use and what carries the field.

    UC-43's warnings count the proposals of the model in use and name the dataset versions and
    packages that hold a field's values. Models and datasets and Publication and analysis own
    those data, so an adapter over their read-only views serves this port (D-1038, D-1057).
    """

    def is_current_for(self, model: ModelId, field: ObservationFieldId) -> bool:
        """Tell whether a model is the one in use for a field (D-852).

        Steps that call it: count_proposals_naming 3.

        Args:
            model: The model that made a proposal.
            field: The observation field.

        Returns:
            True when the model is the field's current model.
        """

    def versions_carrying(self, field: ObservationFieldId) -> tuple[str, ...]:
        """Name the dataset versions that carry a field.

        Steps that call it: get_restriction_impact 4.

        Args:
            field: The observation field.

        Returns:
            The names of the versions, in order.
        """

    def packages_carrying(self, field: ObservationFieldId) -> tuple[str, ...]:
        """Name the published packages that carry a field as observation tags.

        Steps that call it: get_restriction_impact 5.

        Args:
            field: The observation field.

        Returns:
            Each package's title and version number, in order.
        """
