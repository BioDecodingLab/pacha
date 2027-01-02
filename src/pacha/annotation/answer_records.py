"""The handlers of the records that an annotator's work on a sequence makes (UC-02, D-1056).

The records are the following:

- An answer to one field of a sequence, for one track, with the values she chose or the
  proposals she accepted, and later versions of it that mark its time as estimated, name the
  later answer that supersedes it (UC-02 E12) or record when she opened the experts' reply to
  her doubt (UC-45 V3).
- The doubt that a flag writes, which opens the field's conversation.
- A behaviour span along a track, and a not-public mark on a medium that shows a person, which a
  coordinator's later record lifts (UC-11 V5).
- A change of a batch assignment: the moment its holder first worked it, or ended it.

Every answer is a record, and the state of a field is never stored (D-235). An answer counts only
when its record reaches the cloud store while her assignment is open and she holds the role that
the assignment needs, so the answer's handler judges it once, at its arrival, from the rows that
the earlier arrivals left (UC-02 E4.1, UC-10 E9, D-370). A replay in arrival order therefore
rebuilds the same rows (C52 of D-1079, D-1091). When its take arrives later, the take judges the
answer again (``late_answers.leave_out_of_take``).

Each handler writes with ``INSERT OR IGNORE`` on the record's identifier, so a second handing
leaves the same rows. Each handler first reads the keys it needs from the body; a body without
them changes no row, since one wrong body must not hold back every record behind it (D-370).
"""

import json
import uuid
from dataclasses import dataclass
from typing import Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.annotation.arrival_roles import RolesHeld
from pacha.annotation.arrived_state import mark_completed
from pacha.annotation.consensus.corrections import holds_expert_role
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.domain import Answer, BehaviourSpan, Message, NotPublicMark
from pacha.annotation.escalation_records import settle_escalation_of_answer
from pacha.annotation.late_answers import count_if_decided, decision_may_count
from pacha.annotation.ports import RolesOnArrival
from pacha.annotation.restricted_answers import (
    reaction_judging_restrictions,
    refuse_restricted_answers,
)
from pacha.annotation.sequence_fields import (
    field_counted_on,
    field_identifier,
    insert_field_row,
    let_answer_bring_refused_field,
)
from pacha.annotation.shown_records import (
    LOCKING_WORK,
    answer_is_not_blind,
    answers_are_closed,
    set_locks,
    shown_by_text,
)
from pacha.shared_kernel.bus import RecordHandler, reaction_name
from pacha.shared_kernel.coordinators import CoordinatorsInForce, blanking_counts
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    AssignmentKind,
    AssignmentState,
    BatchState,
    ClassificationMethod,
    Flank,
    NotCountedReason,
    Role,
)
from pacha.shared_kernel.files import ColumnValue, OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    IndividualId,
    MediaId,
    MessageId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Interval

ANSWER: Final = Answer.record_type
MESSAGE: Final = Message.record_type
BEHAVIOUR_SPAN: Final = BehaviourSpan.record_type
ANSWER_RECORD_TYPES: Final = frozenset({ANSWER, BEHAVIOUR_SPAN})
"""Annotation's record types that hold a person's answer to a field, whichever use case gave it.

A behaviour span is a part of its answer: the answer says that the animal ate, and the span says
when (UC-02 V13.1). Synchronisation and membership saves the records of these types, and no other
waiting record, when their author loses her access (D-929). The composition hands it the list,
since the two modules never import each other (C13 and C14 of D-1066)."""
NOT_PUBLIC_MARK: Final = NotPublicMark.record_type

ANSWER_TABLES: Final = (
    "observation",
    "answer",
    "answer_blanking",
    "observation_values",
    "answer_accepted_proposals",
    "answer_marking",
    "answer_view_flank",
    "answer_reply_opening",
    "message",
    "behaviour_span",
    "not_public_mark",
)
"""The tables that only these handlers write, which a replay clears and rebuilds."""

# The states that keep an assignment working, which a change may move forward. A closing state,
# such as Handed back, belongs to the closing's own record and stays (UC-05, UC-07).
_WORKING: Final = (
    AssignmentState.ISSUED.value,
    AssignmentState.BEING_WORKED.value,
    AssignmentState.COMPLETE.value,
)
# The states in which an arriving answer finds its assignment open (UC-02 E4, E9, E13).
_ANSWER_COUNTS_IN: Final = frozenset(_WORKING)


class _Body(BaseModel):
    """The keys of a record's body that its handler reads; the other keys stay unread."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _ViewFlankBody(_Body):
    """The flank of one view of the animal, as Answer.body writes it."""

    medium: MediaId
    flank: Flank


class _AnswerBody(_Body):
    """The keys of an answer's body, as Answer.body writes them."""

    sequence: SequenceId
    field_of_a_sequence: FieldOfASequenceId
    assignment: AssignmentId | None
    classified_by: PersonId
    classification_timestamp: AwareDatetime
    answer_kind: AnswerKind
    values: tuple[FieldValueId, ...]
    accepted_from: tuple[ModelId, ...]
    number_value: float | None = None
    comment: str | None = None
    time_taken: int | None = None
    # An answer written before these keys existed names no proposal and no estimated time.
    accepted_proposals: tuple[ObservationId, ...] = ()
    time_estimated: bool = False
    # A version that records the opening of the reply holds the moment; every other answer none.
    reply_opened_at: AwareDatetime | None = None
    # Only an expert's answer on the individual field names an individual or picks views.
    named_individual: IndividualId | None = None
    picked_views: tuple[MediaId, ...] = ()
    # An answer written before these keys existed marks no flank and no camera setup (D-1093).
    view_flanks: tuple[_ViewFlankBody, ...] = ()
    marked_camera_setup: bool | None = None
    # The two parts that name the field beside the sequence; a blank covers no track.
    field: ObservationFieldId | None = None
    track: TrackId | None = None


class _BlankingBody(_Body):
    """The keys of a blanking's body, as AnswerBlanking.body writes them."""

    blanked: Literal[True]
    answer: ObservationId


class _MessageBody(_Body):
    """The keys of a message's body, as Message.body writes them."""

    written_at: AwareDatetime
    author_role: Role
    sequence: SequenceId
    author: PersonId
    field_of_a_sequence: FieldOfASequenceId
    text: str | None = None
    instant: int | None = None
    addressed_to: PersonId | None = None
    points_to: MediaId | None = None
    replies_to: MessageId | None = None
    flagged_answer: ObservationId | None = None
    escalation: AssignmentId | None = None


class _SpanBody(_Body):
    """The keys of a behaviour span's body, as BehaviourSpan.body writes them.

    A span has both ends, since she marks both (UC-02 V13.1). A record without an end therefore
    marks nothing, and no reader of a span meets one.
    """

    start: AwareDatetime
    end: AwareDatetime
    observation: ObservationId
    value: FieldValueId


class _MarkBody(_Body):
    """The keys of a not-public mark's body, as NotPublicMark.body writes them."""

    medium: MediaId
    set_by: ObservationId | None
    lifted_by: PersonId | None = None


class _ChangeBody(_Body):
    """The keys of an assignment's change, as BatchAssignment.change_body writes them."""

    assignment: AssignmentId
    opened_at: AwareDatetime | None = None
    completed_at: AwareDatetime | None = None


def _read[B: _Body](reading: type[B], record: Record) -> B | None:
    """Read the keys that a handler needs from its record's body.

    A computer judges a record by its signature and its author's right to write it, not by its
    body, so a refused record is read too: the history keeps it (D-370).

    Args:
        reading: The model of the keys that the handler needs.
        record: The record.

    Returns:
        The keys, or None when the body does not hold them.
    """
    # Strict JSON reading takes an identifier or an instant from its text, as the body wrote it.
    try:
        return reading.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


@dataclass(frozen=True)
class _Judgement:
    """Whether an answer counts at its arrival, and the reason that its row keeps when it does not.

    An answer that its author had no right to give at all keeps no reason, so that no decision
    counts it (CE-7, UC-10 E23). One that the arrival check refused keeps none either, because its
    verdict carries no reason. A correction by an expert whose role or access had ended at its
    arrival keeps one, whatever the arrival check said, since a coordinator may count it (UC-18
    E6).
    """

    counts: bool
    reason: NotCountedReason | None = None


class AnswerHandler:
    """Derives the observation and the answer from an answer's record, and judges its arrival.

    The author's computer keeps the answer at once, not counted and with no arrival. At the
    arrival, the answer counts when its author holds the assignment, when the assignment is
    neither handed back, reassigned nor cancelled and its batch is not cancelled, and when she
    held a role that the assignment needs (UC-02 E4.1, UC-10 E9, D-370). An answer weighs by the
    kind of its assignment, so an annotator's answer in a review assignment would otherwise weigh
    as an expert's (D-914, D-1114). An expert's correction names no assignment. It counts when she
    was an active expert at its arrival and had not answered the field before (UC-18 E5, E6). A
    record that the arrival check refuses stays in the history, not counted (D-370). An answer in
    another person's name writes no row at all, so it neither counts nor locks the person whom it
    names (UC-10 E23). This handler judges once, at the first handing with an arrival, so a
    later closing of the assignment or a later loss of the role changes no earlier verdict. A
    later version of an answer writes no row of the answer and only marks it, and only the
    answer's author may mark it: its time as estimated (UC-02 E12.2) or the moment she opened the
    reply to its doubt (UC-45 V3.2). The opening locks her answers on the sequence at once, and an
    answer of hers on the same sequence that arrives after the opening's arrival does not count,
    since her answers closed (D-717).
    """

    def __init__(
        self,
        own: OwnFile,
        coordinators: CoordinatorsInForce | None = None,
        experts: ExpertsInForce | None = None,
        *,
        people: RolesOnArrival | None = None,
    ) -> None:
        """Keep the module's own file and the three readers of the roles.

        Args:
            own: The module's own file, which the subscriber's transaction has open.
            coordinators: Tells whether the author of a blanking was a coordinator at its arrival.
                None says that no reader is wired, and then no blanking counts, since nothing
                shows its author's right (UC-43 E8, QA-5).
            experts: Tells whether the author of a correction was an active expert at its
                arrival, and whether she ever was an expert before it (UC-18 E6). None says that
                no reader is wired, and then the record's own verdict decides.
            people: Reads who held a role when a record arrived, which tells whether the author held
                the role that her assignment needs (UC-10 E9) and whether she may still answer a
                restricted field (UC-02 E15). None judges neither.
        """
        self._connection = own.connection
        self._coordinators = coordinators
        self._experts = experts
        self._people = people
        self._roles = RolesHeld(people)

    @property
    def reaction(self) -> str:
        """The name of the rows that the handler derives, with its rules (C52 of D-1079).

        The rule on the author's assignment and role joined the name, so a file kept before it
        replays once and judges every earlier answer again.
        """
        return f"{reaction_judging_restrictions(self)}, by the holder and her role at the arrival"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the answer's rows, then judge them once the record arrives.

        Args:
            record: The answer's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        if record.body.get("blanked") is True:
            self._keep_blanking(record, arrival)
            return
        body = _read(_AnswerBody, record)
        # Nobody answers in another person's name, in a first record or in a later version (D-241).
        # The arrival check refuses such a record first, and this second guard keeps no row of it,
        # since the row would lock the person whom it names out of a field that she never answered
        # (UC-10 E23, UC-18 E5, D-1114).
        if body is None or body.classified_by != record.author:
            return
        if record.superseded_record is not None:
            self._apply_version(record, body, arrival)
            return
        answer = str(record.identifier)
        self._bring_reviewed_field(body)
        # An answer that names a track of an animal counts on the track that stays, so every rule
        # below reads the field there: the restriction, her escalation and the shown answers
        # (UC-37). An answer that arrives before the record of its field waits on the field that
        # it names, and the match moves it once that record arrives.
        counted_on, named_field = field_counted_on(self._connection, body.field_of_a_sequence)
        body = body.model_copy(update={"field_of_a_sequence": counted_on})
        self._write(answer, body, record.author, named_field)
        # A version of her own may have arrived before this record, and its mark and its opening
        # wait for it, as does a coordinator's blanking.
        self._settle_mark(answer)
        self._settle_opening(answer)
        self._settle_blanking(answer)
        if arrival is None:
            return
        judged = self._connection.execute(
            "SELECT arrived_at FROM observation WHERE id = ?", (answer,)
        ).fetchone()
        if judged is None or judged[0] is not None:
            return
        judgement = self._judge(record, body, arrival)
        self._connection.execute(
            "UPDATE observation SET arrived_at = ? WHERE id = ?",
            (to_column(arrival.stamp), answer),
        )
        # No decision of a coordinator counts here an answer that the arrival check refused, and
        # the reason does not tell such an answer from one that Annotation refuses (UC-10 E18).
        self._connection.execute(
            "UPDATE answer SET counted = ?, not_counted_reason = ?, refused_on_arrival = ?"
            " WHERE id = ?",
            (
                int(judgement.counts),
                to_column(judgement.reason),
                int(record.verdict is Verdict.NOT_COUNTED),
                answer,
            ),
        )
        # A coordinator's decision may have arrived before the answer that it counts, or with it
        # (CE-7). An answer that she counted stays as she decided, whatever restricts its field.
        count_if_decided(self._connection, record, arrival)
        # An answer on a field restricted from its author stops counting before anything else
        # acts on it (UC-02 E15).
        refuse_restricted_answers(self._connection, self._people, body.field_of_a_sequence)
        if not self._has_row(body.field_of_a_sequence):
            # Only the field's row tells which field she answered, so nothing can judge the
            # restriction yet. The handler of the row judges it and then acts (D-1091).
            return
        let_answer_bring_refused_field(self._connection, body.field_of_a_sequence)
        # Her counted answer to the last field that her escalation holds closes the escalation as
        # Complete (UC-19 E8.2). The escalation derives its state from the answers that count, and
        # the rows of this one are written by now, so an answer that does not count moves nothing.
        if body.assignment is not None:
            settle_escalation_of_answer(self._connection, str(to_column(body.assignment)))

    def _judge_correction(
        self, record: Record, body: _AnswerBody, arrival: ArrivalKey
    ) -> _Judgement:
        # A correction comes through no assignment, so its author's role decides instead of an
        # assignment's state. The role comes before the verdict, because a coordinator may count
        # the correction of an expert whose role or access ended first (I-19, UC-18 E6, D-370).
        if self._experts is not None and not holds_expert_role(self._experts, record, arrival):
            # A person who had never been an expert had no right to correct the field. Nobody may
            # ever count such an act, so the row keeps no reason (CE-7, UC-10 E23, D-1114).
            if not self._experts.was_expert_at_or_before(record.author, arrival):
                return _Judgement(counts=False)
            return _Judgement(counts=False, reason=NotCountedReason.ROLE_OR_ACCESS_ENDED)
        # The arrival check also refuses a record signed with an active expert's revoked key,
        # which nobody may ever count (UC-10 E18.1). The verdict does not say why, so the row
        # keeps no reason (D-1114).
        if record.verdict is Verdict.NOT_COUNTED:
            return _Judgement(counts=False)
        # A person answers a field once, so her earlier answer on it bars a correction (UC-18 E5,
        # D-338). The opening of a reply closes the answers that she gave on the sequence, and it
        # bars no correction of a field that she never answered (D-717).
        if self._answered_before(body):
            return _Judgement(counts=False, reason=NotCountedReason.GIVEN_AFTER_HER_ANSWERS_CLOSED)
        return _Judgement(counts=True)

    def _answered_before(self, body: _AnswerBody) -> bool:
        # An answer counts only from its arrival, so the correction's own row never bars it.
        row = self._connection.execute(
            "SELECT 1 FROM observation o JOIN answer a ON a.id = o.id"
            " WHERE o.field_of_a_sequence = ? AND a.classified_by = ? AND a.counted = 1 LIMIT 1",
            (to_column(body.field_of_a_sequence), to_column(body.classified_by)),
        ).fetchone()
        return row is not None

    def _bring_reviewed_field(self, body: _AnswerBody) -> None:
        # An expert may answer a field that a match alone made on the animal's track, in a review
        # or as a correction, and her operations write no record of a field (the contract of
        # record_answer). Her answer then brings the field, as it brings one whose record was
        # refused, so it keeps a field when a late file shows two animals (UC-37, D-1091). The row
        # of an answer that does not count has no arrival, as after a refused record of the field
        # (D-370).
        named = body.field_of_a_sequence
        if body.field is None or body.track is None:
            return
        # A correction names no assignment (I-19).
        reviews = (
            body.assignment is None
            or self._connection.execute(
                "SELECT 1 FROM assignment WHERE id = ? AND kind IN (?, ?)",
                (to_column(body.assignment), *(kind.value for kind in LOCKING_WORK)),
            ).fetchone()
        )
        covers = (body.sequence, body.field, body.track)
        if reviews and field_identifier(*covers) == named:
            shown_by = shown_by_text(self._connection, named)
            insert_field_row(self._connection, named, covers, shown_by, refused=True)
            # Her answer brings the row to every computer, so the row is no longer one that a match
            # made here alone for another record that waits (pacha.annotation.matched_tracks).
            self._connection.execute(
                "UPDATE field_of_a_sequence SET made_here = NULL WHERE id = ?", (str(named),)
            )

    def _has_row(self, field: FieldOfASequenceId) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM field_of_a_sequence WHERE id = ?", (str(field),)
        ).fetchone()
        return row is not None

    def _keep_blanking(self, record: Record, arrival: ArrivalKey | None) -> None:
        # A coordinator's version of the answer blanks it: the answer keeps counting, and only the
        # shared folder loses its text (UC-43 E8, D-953). The version stays in the set of
        # blankings until the arrival check or the people's roles refuse it, and a refusal is
        # final, as a time mark's is: the handing of the version's waiting copy after it must not
        # count it again. It waits beside the answer's row, which another record makes, so the
        # blanking shows in any arrival order (D-1091, C52 of D-1079).
        blanking = _read(_BlankingBody, record)
        if blanking is None or record.superseded_record is None:
            return
        counts = blanking_counts(record, arrival, self._coordinators)
        self._connection.execute(
            "INSERT INTO answer_blanking (id, answer, author, counts) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET counts = MIN(counts, excluded.counts)",
            (
                str(record.identifier),
                str(record.superseded_record),
                to_column(record.author),
                int(counts),
            ),
        )
        self._settle_blanking(str(record.superseded_record))

    def _settle_blanking(self, answer: str) -> None:
        # The answer is blanked while one blanking of it counts or still waits, so every computer
        # derives the mark from the same records. A blanking that waits for the answer's own
        # record changes nothing until that record writes the row.
        self._connection.execute(
            "UPDATE answer SET blanked = EXISTS ("
            " SELECT 1 FROM answer_blanking b WHERE b.answer = answer.id AND b.counts = 1)"
            " WHERE id = ?",
            (answer,),
        )

    def _answers_closed(self, body: _AnswerBody) -> bool:
        # Her answers on a sequence close once the opening of her reply arrived, whichever field
        # she flagged, so an answer that arrives after it does not count. An opening that still
        # waits closes nothing, since a computer that handled it early would judge an answer
        # written before the opening differently from the computers that wait for its arrival
        # (D-717, D-370, D-1091).
        closed = self._connection.execute(
            "SELECT 1 FROM answer_reply_opening r JOIN observation o ON o.id = r.answer"
            " WHERE r.author = ? AND o.sequence = ? AND r.counts = 1 AND r.arrived_at IS NOT NULL"
            " LIMIT 1",
            (to_column(body.classified_by), to_column(body.sequence)),
        ).fetchone()
        return closed is not None

    def _apply_version(self, record: Record, body: _AnswerBody, arrival: ArrivalKey | None) -> None:
        # A later version of an answer supersedes its first record, whose identifier is the
        # answer's (D-580), and holds the whole answer. It writes no row of the answer: the first
        # record alone makes the rows and names the author, so a version that comes first cannot
        # decide who wrote the answer, and a version from another person changes none of the
        # rows in any arrival order (D-1091, C52 of D-1079). What a version adds is a mark on the
        # answer, which waits beside its author and its verdict until the first record shows
        # whose answer it is.
        if body.time_estimated:
            self._mark_time(record)
        if body.reply_opened_at is not None:
            self._mark_opening(record, body.reply_opened_at, arrival)

    def _mark_opening(
        self, record: Record, opened_at: AwareDatetime, arrival: ArrivalKey | None
    ) -> None:
        # The opening and the lock of her answers show at once on its author's computer, where
        # the record still waits. The opening judges an answer of hers that arrives later only
        # from its own arrival on (_answers_closed). A refusal at the arrival is final, as a time
        # mark's is, so the handing of the waiting copy after it must not count it again.
        answer = str(record.superseded_record)
        self._connection.execute(
            "INSERT INTO answer_reply_opening (id, answer, author, opened_at, arrived_at, counts)"
            " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET"
            " counts = MIN(counts, excluded.counts),"
            " arrived_at = COALESCE(arrived_at, excluded.arrived_at)",
            (
                str(record.identifier),
                answer,
                to_column(record.author),
                to_column(opened_at),
                None if arrival is None else to_column(arrival.stamp),
                int(record.verdict is not Verdict.NOT_COUNTED),
            ),
        )
        self._settle_opening(answer)

    def _settle_opening(self, answer: str) -> None:
        # The first opening that counts gives the moment, so every computer derives one moment
        # from the same versions in any arrival order.
        self._connection.execute(
            "UPDATE answer SET reply_opened_at = ("
            " SELECT MIN(r.opened_at) FROM answer_reply_opening r"
            " WHERE r.answer = answer.id AND r.author = answer.classified_by AND r.counts = 1)"
            " WHERE id = ?",
            (answer,),
        )
        # The model locks every answer of hers on the sequence once she opened the reply, and the
        # lock goes again when the arrival check refuses the opening, unless a shown sequence of
        # hers still closes them (D-717, D-1018). The lock is a function of rows (see
        # pacha.annotation.shown_records), so a shown sequence of hers that arrives refused leaves
        # the lock that this opening gives, as it is on a computer that never saw that record.
        # The read starts from the answer's opening rows, so the record of an answer without one
        # costs no second pass over her locks.
        owner = self._connection.execute(
            "SELECT a.classified_by, o.sequence FROM answer_reply_opening r"
            " JOIN answer a ON a.id = r.answer JOIN observation o ON o.id = a.id"
            " WHERE r.answer = ? LIMIT 1",
            (answer,),
        ).fetchone()
        if owner is not None:
            set_locks(
                self._connection,
                PersonId(uuid.UUID(str(owner[0]))),
                SequenceId(uuid.UUID(str(owner[1]))),
            )

    def _mark_time(self, record: Record) -> None:
        answer = str(record.superseded_record)
        # A version stays in the set of marks until the arrival check refuses it, and a refusal
        # is final: the handing of the version's waiting copy after it must not count it again.
        self._connection.execute(
            "INSERT INTO answer_marking (id, answer, author, counts) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET counts = MIN(counts, excluded.counts)",
            (
                str(record.identifier),
                answer,
                to_column(record.author),
                int(record.verdict is not Verdict.NOT_COUNTED),
            ),
        )
        self._settle_mark(answer)

    def _settle_mark(self, answer: str) -> None:
        # The mark rests on the versions that the answer's author wrote, so every computer derives
        # the same mark from the same records in any arrival order (D-1091, C52 of D-1079). It
        # stands while one of them is counted or still waits, so a refused version takes back
        # only a mark that no other version holds. An answer that none of its author's versions
        # marks keeps the mark of its first record, and the update finds no row before that
        # record arrives.
        self._connection.execute(
            "UPDATE answer SET time_estimated = EXISTS ("
            " SELECT 1 FROM answer_marking m WHERE m.answer = answer.id"
            " AND m.author = answer.classified_by AND m.counts = 1)"
            " WHERE id = ? AND EXISTS ("
            " SELECT 1 FROM answer_marking m WHERE m.answer = answer.id"
            " AND m.author = answer.classified_by)",
            (answer,),
        )

    def _write(
        self,
        answer: str,
        body: _AnswerBody,
        author: PersonId,
        named_field: FieldOfASequenceId | None,
    ) -> None:
        made_at = to_column(body.classification_timestamp)
        self._connection.execute(
            "INSERT OR IGNORE INTO observation (id, classification_method,"
            " classification_timestamp, arrived_at, number_value, sequence, field_of_a_sequence,"
            " named_individual, named_field) VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?)",
            (
                answer,
                ClassificationMethod.HUMAN.value,
                made_at,
                body.number_value,
                to_column(body.sequence),
                to_column(body.field_of_a_sequence),
                None if body.named_individual is None else to_column(body.named_individual),
                to_column(named_field),
            ),
        )
        # A doubt's record may come first, so the flag reads the message that names the answer
        # whichever of the two records arrives first (D-1091).
        flagged = self._connection.execute(
            "SELECT 1 FROM message WHERE flagged_answer = ? LIMIT 1", (answer,)
        ).fetchone()
        self._connection.execute(
            "INSERT OR IGNORE INTO answer (id, answer_kind, flagged, comment, time_taken,"
            " time_estimated, author_role, not_counted_reason, counted_later_at, counted,"
            " accepted_proposal, reply_opened_at, locked, not_blind, blanked, state,"
            " classified_by, picked_views, assignment, accepted_from, marked_camera_setup)"
            " VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, NULL, 0, ?, NULL, ?, ?, 0, ?, ?, ?, ?, ?, ?)",
            (
                answer,
                body.answer_kind.value,
                int(flagged is not None),
                body.comment,
                body.time_taken,
                int(body.time_estimated),
                int(bool(body.accepted_from or body.accepted_proposals)),
                # A coordinator may have shown the field, or the whole sequence, before her answer
                # arrived. The answer then starts not blind, or closed (D-744, D-1018).
                int(answers_are_closed(self._connection, body.classified_by, body.sequence)),
                int(
                    answer_is_not_blind(
                        self._connection,
                        body.classified_by,
                        body.field_of_a_sequence,
                        body.classification_timestamp,
                    )
                ),
                AnswerState.CURRENT.value,
                to_column(body.classified_by),
                to_column(frozenset(body.picked_views)),
                to_column(body.assignment),
                # The row keeps the models that the first record names, since a later version
                # holds the whole answer and no other row says which model each accepted value
                # came from (UC-02 V5.4, D-265).
                to_column(frozenset(body.accepted_from)),
                body.marked_camera_setup,
            ),
        )
        self._connection.executemany(
            "INSERT OR IGNORE INTO observation_values (observation, field_value) VALUES (?, ?)",
            [(answer, to_column(value)) for value in body.values],
        )
        self._connection.executemany(
            "INSERT OR IGNORE INTO answer_accepted_proposals (answer, proposal) VALUES (?, ?)",
            [(answer, to_column(proposal)) for proposal in body.accepted_proposals],
        )
        self._connection.executemany(
            "INSERT OR IGNORE INTO answer_view_flank (answer, medium, flank) VALUES (?, ?, ?)",
            [(answer, to_column(mark.medium), mark.flank.value) for mark in body.view_flanks],
        )
        # The assignment's last answer is derived from its answers (D-235), and only its holder's
        # record gives it one, since a forged one would put off the notice of an idle assignment.
        self._connection.execute(
            "UPDATE assignment SET last_answer_at = ?"
            " WHERE id = ? AND holder = ? AND (last_answer_at IS NULL OR last_answer_at < ?)",
            (made_at, to_column(body.assignment), to_column(author), made_at),
        )

    def _judge(self, record: Record, body: _AnswerBody, arrival: ArrivalKey) -> _Judgement:
        if body.assignment is None:
            return self._judge_correction(record, body, arrival)
        if record.verdict is Verdict.NOT_COUNTED:
            # The verdict carries no reason, so the row keeps none (NotCountedReason).
            return _Judgement(counts=False)
        row = self._connection.execute(
            "SELECT a.holder, a.kind, a.state, b.state FROM assignment a"
            " LEFT JOIN batch_assignment t ON t.id = a.id LEFT JOIN batch b ON b.id = t.batch"
            " WHERE a.id = ?",
            (to_column(body.assignment),),
        ).fetchone()
        reason = None
        if row is None:
            # A take that lost on arrival has no assignment, so its answers count for none.
            reason = NotCountedReason.ASSIGNMENT_CLOSED
        else:
            holder, kind, state, batch_state = row
            if str(record.author) != str(holder):
                return _Judgement(counts=False)
            # An escalation has no batch, so only its own state decides (UC-16 V13, UC-19 E5).
            if state not in _ANSWER_COUNTS_IN or batch_state == BatchState.CANCELLED.value:
                reason = NotCountedReason.ASSIGNMENT_CLOSED
            elif self._answers_closed(body):
                reason = NotCountedReason.GIVEN_AFTER_HER_ANSWERS_CLOSED
            elif not self._roles.may_answer(record.author, AssignmentKind(str(kind)), arrival):
                reason = NotCountedReason.ROLE_OR_ACCESS_ENDED
        if reason is not None and not decision_may_count(
            self._connection, self._roles, record.author, body.assignment, arrival
        ):
            # A reason would offer the answer to the coordinator, whatever its cause (CE-7).
            return _Judgement(counts=False)
        return _Judgement(counts=reason is None, reason=reason)


class MessageHandler:
    """Derives a message from its record, and flags the answer whose doubt it holds.

    A message shows in the conversation from the moment its author writes it. When the arrival
    check refuses the record, because the author's right to write it ended, the row stays in the
    history and is marked not counted, and a refusal is final (UC-45 E2, D-370).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the message's row, whatever its verdict, since the history keeps it (D-370).

        A message shows from the moment it is written. The row keeps whether its record arrived
        only so that its author's screen can say that it still waits to be sent (UC-45 E2).

        Args:
            record: The message's record; its verdict is None while it waits.
            arrival: The record's arrival key; None while it waits.
        """
        body = _read(_MessageBody, record)
        if body is None:
            return
        # A message on a track that joined another belongs to the animal's conversation, where the
        # expert reads the doubt beside the answers (UC-16 main.4, UC-52 V7.2, UC-37).
        counted_on, named_field = field_counted_on(self._connection, body.field_of_a_sequence)
        # The verdict carries no reason, so the row keeps only whether the message counts. A
        # message that waits counts, and a refusal that came once is never taken back by a later
        # handing of the waiting copy, whichever order the two come in (D-1091).
        self._connection.execute(
            "INSERT INTO message (id, text, written_at, author_role, instant, erased,"
            " sequence, author, addressed_to, points_to, replies_to, flagged_answer, escalation,"
            " field_of_a_sequence, counted, arrived, named_field)"
            " VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            # A later waiting copy keeps the mark of arrival (C52 of D-1079).
            " ON CONFLICT (id) DO UPDATE SET counted = MIN(counted, excluded.counted),"
            " arrived = COALESCE(excluded.arrived, arrived)",
            (
                str(record.identifier),
                body.text,
                to_column(body.written_at),
                body.author_role.value,
                body.instant,
                to_column(body.sequence),
                to_column(body.author),
                to_column(body.addressed_to),
                to_column(body.points_to),
                to_column(body.replies_to),
                to_column(body.flagged_answer),
                to_column(body.escalation),
                to_column(counted_on),
                int(record.verdict is not Verdict.NOT_COUNTED),
                None if arrival is None else 1,
                to_column(named_field),
            ),
        )
        # An erasure that arrived before the message leaves it without its text, in whichever
        # order the two records come (D-957, D-1091).
        self._connection.execute(
            "UPDATE message SET text = NULL, erased = 1 WHERE id = ?"
            " AND EXISTS (SELECT 1 FROM message_erasure WHERE message = ?)",
            (str(record.identifier), str(record.identifier)),
        )
        if body.flagged_answer is not None:
            self._connection.execute(
                "UPDATE answer SET flagged = 1 WHERE id = ?", (to_column(body.flagged_answer),)
            )


class BehaviourSpanHandler:
    """Derives a behaviour span from its record."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the span's row; the span counts with the answer that names its behaviour.

        Args:
            record: The span's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_SpanBody, record)
        if body is None:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO behaviour_span (id, span, observation, value)"
            " VALUES (?, ?, ?, ?)",
            (
                str(record.identifier),
                to_column(Interval(body.start, body.end)),
                to_column(body.observation),
                to_column(body.value),
            ),
        )
        # The answer that names the behaviour carries the verdict, and the span keeps its arrival
        # alone. The vote reads no span that still waits, because no other computer has it (D-370).
        if arrival is not None:
            self._connection.execute(
                "UPDATE behaviour_span SET arrived_at = ? WHERE id = ?",
                (to_column(arrival.stamp), str(record.identifier)),
            )


class NotPublicMarkHandler:
    """Derives a not-public mark from its record, counted or not, and lifts it by a coordinator's.

    A mark that an answer set stays whatever the verdict of that answer (D-966). A lift is a later
    record of the same type that names the coordinator in ``lifted_by`` and supersedes the record
    that set the mark. It counts when it arrives, from an author who was a coordinator then, or who
    had been one when a coordinator's decision counts it (CE-7). The arrival check refuses any
    other author's lift first, and this handler is a second guard.
    Whichever record of the two arrives first writes the row, and the other changes nothing but
    what the first left, so every arrival order gives the same row (C52 of D-1079).
    """

    def __init__(self, own: OwnFile, coordinators: CoordinatorsInForce | None) -> None:
        """Keep the module's own file and the reader of the coordinators.

        Args:
            own: The module's own file.
            coordinators: Tells whether a lift's author was a coordinator at its arrival. The
                caller must pass it, so that a wiring which forgets the reader fails here and
                does not drop every lift without a sign; None says that no reader is wired, and
                then no lift counts, since nothing shows its author's right (UC-11 V5, QA-5).
        """
        self._connection = own.connection
        self._coordinators = coordinators

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the mark's row whatever the verdict of the answer that set it, or lift the mark.

        Args:
            record: The mark's record, or a coordinator's lift of it.
            arrival: The record's arrival key, which only a lift reads.
        """
        body = _read(_MarkBody, record)
        if body is None:
            return
        if body.lifted_by is None:
            # Any answer that holds a person sets the mark, counted or not (D-966).
            self._connection.execute(
                "INSERT OR IGNORE INTO not_public_mark (id, lifted, medium, lifted_by, set_by)"
                " VALUES (?, 0, ?, NULL, ?)",
                (str(record.identifier), to_column(body.medium), to_column(body.set_by)),
            )
            return
        if (
            arrival is None
            or record.verdict is Verdict.NOT_COUNTED
            or record.superseded_record is None
            or self._coordinators is None
            or not self._coordinators.made(record, arrival)
        ):
            return
        # The first lift to arrive keeps its coordinator, and a lift that arrives before the record
        # of the mark writes the lifted row, which that record then leaves as it is.
        self._connection.execute(
            "INSERT INTO not_public_mark (id, lifted, medium, lifted_by, set_by)"
            " VALUES (?, 1, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET lifted = 1,"
            " lifted_by = excluded.lifted_by WHERE lifted = 0",
            (
                str(record.superseded_record),
                to_column(body.medium),
                to_column(record.author),
                to_column(body.set_by),
            ),
        )


class AssignmentRecordHandler:
    """Hands each record of a batch assignment to its reaction: a take, or a change of one.

    A take issues the assignment, and the handler of the takes derives its rows. A change
    supersedes the take and records when the holder first worked the assignment or ended it,
    which moves its derived state to Being worked or Complete (D-235). A change that the arrival
    check refuses takes back the moment it set. A completion that arrived is marked beside the
    assignment, since the places of a batch and the acts of other people count only what arrived
    (D-370).

    Only the holder works her assignment, so another person's record changes neither moment, and
    one that the arrival check refuses takes back none of hers. The arrival check cannot see who
    holds an assignment (CE-7, D-1114).
    """

    def __init__(self, own: OwnFile, takes: RecordHandler) -> None:
        """Keep the module's own file and the reaction to a take.

        Args:
            own: The module's own file.
            takes: The handler that derives the rows of a take (pacha.annotation.subscriber).
        """
        self._connection = own.connection
        self._takes = takes

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the handler of the takes beside this one.

        A version that changes how a take or a change of an assignment is judged then replays the
        file (C52 of D-1079).
        """
        kind = type(self)
        return (
            f"{kind.__module__}.{kind.__qualname__} by the holder's records"
            f" with {reaction_name(self._takes)}"
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """React to a take or to a change of an assignment.

        Args:
            record: The assignment's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if record.superseded_record is None:
            self._takes.handle(record, arrival)
            return
        body = _read(_ChangeBody, record)
        if body is None:
            return
        assignment = to_column(body.assignment)
        held_by_author = self._connection.execute(
            "SELECT 1 FROM assignment WHERE id = ? AND holder = ?",
            (assignment, to_column(record.author)),
        ).fetchone()
        if held_by_author is None:
            return
        if record.verdict is Verdict.NOT_COUNTED:
            # A completion's body holds the earlier opening too, so it takes back its end only.
            if body.completed_at is not None:
                self._connection.execute(
                    "UPDATE assignment SET completed_at = NULL WHERE id = ? AND completed_at = ?",
                    (assignment, to_column(body.completed_at)),
                )
            elif body.opened_at is not None:
                self._connection.execute(
                    "UPDATE assignment SET opened_at = NULL WHERE id = ? AND opened_at = ?",
                    (assignment, to_column(body.opened_at)),
                )
        else:
            self._connection.execute(
                "UPDATE assignment SET opened_at = COALESCE(opened_at, ?),"
                " completed_at = COALESCE(completed_at, ?) WHERE id = ?",
                (to_column(body.opened_at), to_column(body.completed_at), assignment),
            )
            if arrival is not None and body.completed_at is not None:
                mark_completed(self._connection, str(body.assignment))
        self._derive_state(assignment)

    def _derive_state(self, assignment: ColumnValue) -> None:
        # The state follows the two moments while the assignment works, and a closing keeps its
        # own state (D-235, D-167).
        self._connection.execute(
            "UPDATE assignment SET state = CASE"
            " WHEN completed_at IS NOT NULL THEN ? WHEN opened_at IS NOT NULL THEN ? ELSE ? END"
            " WHERE id = ? AND state IN (?, ?, ?)",
            (
                AssignmentState.COMPLETE.value,
                AssignmentState.BEING_WORKED.value,
                AssignmentState.ISSUED.value,
                assignment,
                *_WORKING,
            ),
        )
