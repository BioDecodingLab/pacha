"""Acts of the types that several operations write for different roles (UC-10 E23, D-190).

A record names its type and never the operation that wrote it (D-580). One operation may admit a
role that another operation of the same type refuses, so the arrival check reads from the record
which operations can have written it (``pacha.synchronisation.record_acts``). ``ACTS`` holds the
acts that this reading tells apart, for the tests of threat RF-6.

The code of the module that writes a type builds the body of each act, so a change of that body
breaks these tests. The roles of an act come from the contracts of the operations that it names,
through the expected role matrix (``tools.role_matrix``), and never from the arrival check's own
tables. An act without an operation is a forgery that no command makes.

Every name here is invented (D-1082, C32 of D-1070).
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Final

from pydantic import JsonValue

from pacha.annotation import domain as annotation
from pacha.field_register import domain as field_register
from pacha.field_register import records as field_records
from pacha.media import domain as media
from pacha.media import records as media_records
from pacha.media.tables import CardMediumRow, MediaRow, SequenceRow
from pacha.models.run_bodies import InferenceRunBody, ProposedMarkBody
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    AnswerKind,
    AssignmentKind,
    CaptureMethod,
    ContributorKind,
    FieldKind,
    FieldReaders,
    FileState,
    InferenceRunState,
    LevelOfMeasurement,
    Role,
    SamplingDesign,
    ThreatCategory,
    ThreatList,
)
from pacha.shared_kernel.file_standing import NamedAct
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    CharacteristicId,
    DeploymentId,
    FieldOfASequenceId,
    IndividualId,
    InferenceRunId,
    MediaId,
    MessageId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
    SpeciesId,
    ThreatCategoryProposalId,
    VisitId,
)
from pacha.shared_kernel.records import Record, new_record_id
from pacha.shared_kernel.values import Extent, Interval
from tests.support.clock import START
from tests.support.exchange_world import ORGANISATION, Computer
from tests.support.fields import draft
from tests.support.media_world import invented_file
from tests.support.membership import person_of, put
from tools.role_matrix.expected import EXPECTED_FILE, read_expected

type Body = dict[str, JsonValue]
"""The body of a record."""

COLLEAGUE: Final = person_of("colleague")
"""The person whom an act names when it concerns someone other than its author."""

_ROWS: Final = read_expected(Path(__file__).parents[2] / EXPECTED_FILE)


@dataclasses.dataclass(frozen=True, slots=True)
class Act:
    """One act, as a member's changed copy of PACHA writes it.

    Attributes:
        kind: The type of the act's record.
        by: The operations whose contracts let a person make the act; none for a forgery.
        body: Builds the record's body for its author.
        replaces: Whether the act's record supersedes an earlier one.
        refused_by_contract: The roles that a precondition of the contract keeps from this act,
            although the operation admits them for another one.
    """

    kind: str
    by: tuple[str, ...]
    body: Callable[[PersonId], Body]
    replaces: bool = False
    refused_by_contract: frozenset[Role] = frozenset()

    def allows(self, role: Role) -> bool:
        """Tell whether the contracts let a person who holds one role make the act.

        Args:
            role: Her one role in force.

        Returns:
            True when an operation of the act admits her, and no precondition keeps her from it.
        """
        return role not in self.refused_by_contract and any(
            _ROWS[operation].callers.admits(role) for operation in self.by
        )

    def write(self, author: Computer) -> Record:
        """Write the act's record on a computer and leave it in the outbox.

        Args:
            author: The computer of the record's author.

        Returns:
            The record.
        """
        replaced = new_record_id(START) if self.replaces else None
        return put(author, self.kind, self.body(author.author), superseded_record=replaced)


def photo_rows() -> tuple[CardMediumRow, MediaRow]:
    deployment = DeploymentId(uuid.uuid4())
    card = media.Card.create(
        "CAM03_R1",
        dt.timedelta(seconds=30),
        deployment,
        VisitId(uuid.uuid4()),
        period=Interval(START, None),
    )
    photo = media.CardMedium.create(
        invented_file("DCIM/IMG_0001.JPG", None),
        card,
        deployment,
        COLLEAGUE,
        START,
        CaptureMethod.ACTIVITY_DETECTION,
        START,
        START,
        FileState.AVAILABLE,
        time_confirmed=True,
        time_unrecoverable=False,
        marked_camera_setup=False,
        store_path=PurePosixPath("CAM03_R1/DCIM/IMG_0001.JPG"),
    )
    # Media writes a photo only once it belongs to a sequence.
    held = dataclasses.replace(photo, sequence=SequenceId(uuid.uuid4()))
    columns = media_records.body_of(held)
    return CardMediumRow(**columns), MediaRow(**columns)


def _repair(operation: str) -> Callable[[PersonId], Body]:
    # An altered program may name any act, so the body takes a text that no command writes.
    body = media_records.repair_body(*photo_rows(), NamedAct.SEQUENCE_TO_REPAIR, START)
    return lambda _author: {**body, "act": operation}


def _decide_on_binned_photo(_author: PersonId) -> Body:
    medium, row = photo_rows()
    row.file_state = FileState.IN_THE_RECYCLE_BIN.value
    return media_records.gone_body(medium, row, NamedAct.DECIDED_AS_LOST, START)


def _restore_damaged_photo(_author: PersonId) -> Body:
    # The photo was damaged before the bin, so the restore gives it the state of a repair.
    medium, row = photo_rows()
    row.file_state = FileState.UNREADABLE.value
    return media_records.gone_body(medium, row, NamedAct.RESTORED_FROM_BIN, START)


def _photo_in(state: FileState) -> Callable[[PersonId], Body]:
    return lambda _author: media_records.medium_body(*photo_rows(), {"file_state": state.value})


def _sequence(*, withdrawn: bool) -> Body:
    row = SequenceRow(
        id=str(uuid.uuid4()),
        captured_at=START.isoformat(),
        withdrawn=False,
        incomplete=False,
        in_repair=False,
        complete=False,
        confidence=None,
        is_night=False,
        disagrees_with_comparison_model=False,
    )
    return media_records.sequence_body(row, {"withdrawn": int(withdrawn)})


def _remove_sequence(_author: PersonId) -> Body:
    return media_records.body_of(media.SequenceRemoval(SequenceId(uuid.uuid4())))


def _assignment(holder: PersonId, assigned_by: PersonId) -> Body:
    return annotation.BatchAssignment.create(
        holder,
        assigned_by,
        START,
        batch=BatchId(uuid.uuid4()),
        identifier=AssignmentId(uuid.uuid4()),
        kind=AssignmentKind.ANNOTATION,
        covered_sequences=frozenset({SequenceId(uuid.uuid4())}),
    ).body()


def _individual(code: str | None) -> annotation.Individual:
    return annotation.Individual.create(
        SpeciesId(uuid.uuid4()), code, None, {CharacteristicId(uuid.uuid4())}, made_at=START
    )


def _holding() -> annotation.HeldField:
    return annotation.HeldField(
        new_record_id(START),
        BatchId(uuid.uuid4()),
        SequenceId(uuid.uuid4()),
        ObservationFieldId(uuid.uuid4()),
        Interval(START, None),
    )


def _survey() -> field_register.Survey:
    made = field_register.Survey.create(
        "Wet season 2030",
        "WS30",
        Interval(dt.date(2030, 1, 1), dt.date(2030, 6, 30)),
        ORGANISATION,
        SamplingDesign.SYSTEMATIC_RANDOM,
    )
    # Only coordinators read a survey's exact area, so the survey also writes their own type.
    return dataclasses.replace(made, area=Extent(west=-60.1, south=-10.2, east=-60.0, north=-10.1))


def _contributor() -> field_register.Contributor:
    return field_register.Contributor.create(
        "contact", ContributorKind.PERSON, _survey(), "Dana Whitfield", None
    )


def _add_deployment(_author: PersonId) -> Body:
    added = {DeploymentId(uuid.uuid4())}
    return field_records.body_of(_survey().revise(None, None, None, added, None))


def _message(writer: PersonId, flagged: ObservationId | None = None) -> Body:
    return annotation.Message(
        text="The tail looks too short for this species.",
        written_at=START,
        author_role=Role.ANNOTATOR,
        instant=None,
        erased=False,
        sequence=SequenceId(uuid.uuid4()),
        author=writer,
        addressed_to=None,
        points_to=None,
        id=MessageId(new_record_id(START)),
        field_of_a_sequence=FieldOfASequenceId(uuid.uuid4()),
        field=ObservationFieldId(uuid.uuid4()),
        flagged_answer=flagged,
        replies_to=None,
        escalation=None,
    ).body()


def _mark() -> annotation.NotPublicMark:
    return annotation.NotPublicMark.create(MediaId(uuid.uuid4()), _answer(COLLEAGUE))


def _proposal() -> annotation.ThreatCategoryProposal:
    return annotation.ThreatCategoryProposal(
        id=ThreatCategoryProposalId(new_record_id(START)),
        species=SpeciesId(uuid.uuid4()),
        threat_list=ThreatList.IUCN,
        category=ThreatCategory.EXTINCT,
        proposed_by=COLLEAGUE,
    )


def _run(starter: PersonId, *, usual: bool) -> Body:
    run = InferenceRunBody(
        id=InferenceRunId(uuid.uuid4()),
        state=InferenceRunState.RUNNING,
        started_at=START,
        ended_at=None,
        stop_reason=None,
        media_not_read=0,
        cards=(),
        sent_sequences=(SequenceId(uuid.uuid4()),),
        covered_sequences=(),
        started_by=starter,
        model_uses=(),
        uses_usual_settings=usual,
    )
    written: Body = json.loads(run.model_dump_json())
    return written


def _answer(answerer: PersonId, individual: IndividualId | None = None) -> annotation.Answer:
    return annotation.Answer(
        id=ObservationId(new_record_id(START)),
        sequence=SequenceId(uuid.uuid4()),
        field_of_a_sequence=FieldOfASequenceId(uuid.uuid4()),
        field=ObservationFieldId(uuid.uuid4()),
        track=None,
        classified_by=answerer,
        assignment=AssignmentId(uuid.uuid4()),
        classification_timestamp=START,
        answer_kind=AnswerKind.UNKNOWN,
        values=frozenset(),
        number_value=None,
        comment=None,
        time_taken=None,
        accepted_from=frozenset(),
        holds_people=True,
        named_individual=individual,
    )


def _blank_answer(_author: PersonId) -> Body:
    return annotation.AnswerBlanking(
        answer=ObservationId(uuid.uuid4()),
        field=ObservationFieldId(uuid.uuid4()),
        record=new_record_id(START),
    ).body()


def _removal(act: RecordId | None) -> Body:
    return annotation.RemovalRecord(new_record_id(START), act=act).body()


def _field() -> annotation.ObservationField:
    return annotation.ObservationField.create(
        ORGANISATION,
        draft(
            "Pelaje", kind=FieldKind.INDIVIDUAL, granularity=AnswerGranularity.ONE_ANSWER_PER_ANIMAL
        ),
        LevelOfMeasurement.NOMINAL,
        made_at=START,
    )


def _restrict_field(_author: PersonId) -> Body:
    return _field().change_readers(FieldReaders.COORDINATORS_ONLY, made_at=START).body()


ACTS: Final[Mapping[str, Act]] = MappingProxyType(
    {
        "sends a sequence to repair": Act(
            "CardMedium", ("send_sequence_to_repair",), _repair("send_sequence_to_repair")
        ),
        "sends a track to repair": Act(
            "CardMedium", ("send_track_to_repair",), _repair("send_track_to_repair")
        ),
        "sends a photo to repair by no operation": Act("CardMedium", (), _repair("mark_lost")),
        "marks a photo as lost": Act(
            "CardMedium", ("mark_medium_lost",), _photo_in(FileState.LOST)
        ),
        "decides on a photo in «Papelera» as on a lost one": Act(
            "CardMedium", ("mark_medium_lost",), _decide_on_binned_photo
        ),
        "sends a photo to «Papelera»": Act(
            "CardMedium", ("change_file_state",), _photo_in(FileState.IN_THE_RECYCLE_BIN)
        ),
        "restores a damaged photo from «Papelera»": Act(
            "CardMedium", ("change_file_state",), _restore_damaged_photo
        ),
        "erases a photo": Act("CardMedium", ("change_file_state",), _photo_in(FileState.ERASED)),
        "withdraws a sequence": Act(
            "Sequence",
            ("remove_sequence_from_batch", "mark_medium_lost"),
            lambda _author: _sequence(withdrawn=True),
        ),
        "groups a sequence again": Act(
            "Sequence", ("regroup_sequences",), lambda _author: _sequence(withdrawn=False)
        ),
        "removes an empty sequence": Act(
            "SequenceRemoval", ("regroup_sequences",), _remove_sequence
        ),
        # A coordinator assigns a batch to any annotator, herself included (UC-07).
        "holds a batch herself": Act(
            "BatchAssignment",
            ("take_batch", "end_batch", "assign_batch"),
            lambda author: _assignment(author, author),
        ),
        "assigns a batch to a colleague": Act(
            "BatchAssignment", ("assign_batch",), lambda author: _assignment(COLLEAGUE, author)
        ),
        "proposes an individual": Act(
            "Individual",
            ("record_individual_answer", "record_sequence_answers", "create_individual"),
            lambda _author: _individual(None).body(),
        ),
        "confirms an individual": Act(
            "Individual", ("create_individual",), lambda _author: _individual("OC-07").body()
        ),
        "deletes an individual": Act(
            "Individual",
            ("delete_individual",),
            lambda _author: _individual(None).delete(at=START).body(),
            replaces=True,
        ),
        "holds a field in a review batch": Act(
            "HeldField", ("accept_partition",), lambda _author: _holding().body()
        ),
        "takes a held field out of its batch": Act(
            "HeldField",
            ("escalate_fields",),
            lambda _author: _holding().ended(START).body(),
            replaces=True,
        ),
        "credits a contributor": Act(
            "Contributor",
            ("create_survey",),
            lambda _author: field_records.body_of(_contributor()),
        ),
        "credits a contributor by name": Act(
            "ContributorForCoordinators",
            ("create_survey",),
            lambda _author: field_records.whole_body_of(_contributor()),
        ),
        "creates a survey": Act(
            "Survey", ("create_survey",), lambda _author: field_records.body_of(_survey())
        ),
        "changes a survey's design": Act(
            "Survey",
            ("update_survey",),
            lambda _author: field_records.body_of(_survey()),
            replaces=True,
        ),
        "adds a deployment to a survey": Act(
            "Survey",
            ("update_survey",),
            _add_deployment,
            replaces=True,
            # P4 of update_survey: an expert changes only the design (D-606).
            refused_by_contract=frozenset({Role.EXPERT}),
        ),
        "deletes a survey": Act(
            "Survey",
            ("delete_survey",),
            lambda _author: field_records.body_of(_survey().mark_deleted(START)),
            replaces=True,
        ),
        "changes the design of a survey with its area": Act(
            "SurveyForCoordinators",
            ("update_survey",),
            lambda _author: field_records.whole_body_of(_survey()),
        ),
        "deletes a survey with its area": Act(
            "SurveyForCoordinators",
            ("delete_survey",),
            lambda _author: field_records.whole_body_of(_survey().mark_deleted(START)),
        ),
        "writes a message": Act(
            "Message",
            ("write_message", "doubt_field", "escalate_fields"),
            _message,
        ),
        "doubts her own answer": Act(
            "Message",
            ("record_sequence_answers",),
            lambda author: _message(author, ObservationId(uuid.uuid4())),
        ),
        "writes a message in a colleague's name": Act(
            "Message", (), lambda _author: _message(COLLEAGUE)
        ),
        "marks a photo not public": Act(
            "NotPublicMark",
            ("record_sequence_answers", "record_answer"),
            lambda _author: _mark().body(),
        ),
        # The save that closes a run marks each photo on which the detector found a person (D-966).
        "marks a photo not public for a run": Act(
            "NotPublicMark",
            ("recompute_proposals", "record_hpc_inference_run", "start_inference_run"),
            lambda _author: json.loads(
                ProposedMarkBody(
                    medium=MediaId(uuid.uuid4()),
                    set_by=ObservationId(uuid.uuid4()),
                    inference_run=InferenceRunId(uuid.uuid4()),
                ).model_dump_json()
            ),
        ),
        "lifts a mark": Act(
            "NotPublicMark",
            ("lift_not_public_mark",),
            lambda author: _mark().lift(author).body(),
            replaces=True,
        ),
        "proposes a threat category": Act(
            "ThreatCategoryProposal", ("add_field_values",), lambda _author: _proposal().body()
        ),
        "rejects a threat category": Act(
            "ThreatCategoryProposal",
            ("reject_threat_category_proposal",),
            lambda _author: _proposal().reject("Another list gives the category.").body(),
            replaces=True,
        ),
        "recomputes proposals": Act(
            "InferenceRun", ("recompute_proposals",), lambda author: _run(author, usual=False)
        ),
        # A regrouping starts a recompute again. Whoever retried it signs the first record of the
        # new run, which still names the annotator who started it (UC-33 E10, UC-14 V3).
        "starts a colleague's recompute again": Act(
            "InferenceRun",
            ("retry_inference_run",),
            lambda _author: _run(COLLEAGUE, usual=False),
        ),
        "starts a run": Act(
            "InferenceRun",
            ("start_inference_run", "record_hpc_inference_run"),
            lambda author: _run(author, usual=True),
        ),
        # The end of a recompute is a later record of its run, whoever ended it (UC-33 V3).
        "ends a recompute": Act(
            "InferenceRun",
            ("recompute_proposals", "cancel_inference_run"),
            lambda author: _run(author, usual=False),
            replaces=True,
        ),
        "answers a field": Act(
            "Answer",
            ("record_sequence_answers", "record_answer"),
            lambda author: _answer(author).body(),
        ),
        "names an individual in an answer": Act(
            "Answer",
            # Q31 of record_sequence_answers: an annotator's answer on the individual is a vote.
            ("record_individual_answer", "record_sequence_answers"),
            lambda author: _answer(author, IndividualId(uuid.uuid4())).body(),
        ),
        "answers in a colleague's name": Act(
            "Answer", (), lambda _author: _answer(COLLEAGUE).body()
        ),
        "blanks an answer": Act(
            "Answer", ("restrict_observation_field",), _blank_answer, replaces=True
        ),
        "removes a reference photo": Act(
            "RemovalRecord",
            ("update_individual",),
            lambda _author: _removal(new_record_id(START)),
        ),
        # The record names the removed record alone, so an annotator, an expert or a coordinator
        # writes the same body, and Annotation judges whose record it removes.
        "removes a record": Act(
            "RemovalRecord",
            ("delete_boxes", "record_answer", "abandon_partition"),
            lambda _author: _removal(None),
        ),
        "creates a field": Act(
            "ObservationField", ("create_observation_field",), lambda _author: _field().body()
        ),
        "restricts a field": Act(
            "ObservationField", ("restrict_observation_field",), _restrict_field
        ),
    }
)
"""Each act by what its author does, in words."""
