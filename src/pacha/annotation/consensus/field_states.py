"""The subscriber's derivation of each field's state from its answers (D-235, D-694).

A field of a sequence is judged again whenever something that the consensus rule reads changes:

- an answer arrives, and keeps the role that its assignment gave its author (D-914);
- a doubt flags an answer, whichever of the two records arrives first;
- a version of the rule arrives, which judges every field of its organisation again;
- a record creates a field of a sequence, such as the field of a new track.

Every computer runs the same rule over the same rows, so a replay in arrival order rebuilds the
same states (C52 of D-1079). The state columns of ``field_of_a_sequence``, the values of each
Final field in ``field_of_a_sequence_final_values`` and the values ahead of each field that is not
Final in ``field_of_a_sequence_values_ahead`` are a read model, and no record ever carries a
state. The review queue follows each judgement, and the draw of the random check follows each
sequence whose fields are all Final (pacha.annotation.consensus.review_queue). Beside the
answers, the rule reads the sensitive species of the rule in force, the blank of «Tipo de
observación», the detector's boxes on the sequence by their arrival and, through Synchronisation
and membership's view, the experts on hand when each answer arrived (D-273, D-277, D-741).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from pacha.annotation.consensus.experts import ExpertsInForce, ExpertsOnHand
from pacha.annotation.consensus.judgement import Detector, FieldJudgement, judge
from pacha.annotation.consensus.review_queue import ReviewQueue
from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldShape,
    ListedValue,
    NotCountedAnswer,
    OptionVote,
    Points,
    Rule,
    answer_points,
    arrival_order,
    casts_vote,
    current,
    option_votes,
)
from pacha.annotation.defaults import RuleValues
from pacha.shared_kernel.bus import RecordHandler, reaction_name
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    AssignmentKind,
    BoxKind,
    FieldKind,
    FieldState,
    Role,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

ROLE_OF_WORK: Final = MappingProxyType(
    {AssignmentKind.ANNOTATION: Role.ANNOTATOR, AssignmentKind.REVIEW: Role.EXPERT}
)
"""The role in which a person answers, by the kind of her assignment.

An answer made in an annotation batch is an annotator's, even from an expert, since D-914 lists a
field she answered as an annotator among those that wait for another expert. Only experts take
review batches, because a specialist sees no batch (D-270). An escalation goes to an expert or a
specialist by name, so only the holder's grant tells her role. The task that records escalated
answers adds that line; until then an escalated answer keeps no role and gives no vote.
"""

# The parameters of the version in force, which FieldStates reads by their column names. A
# version is in force while it is the one its organisation is ruled by (A204); the latest arrival
# wins if two ever claim it, so every computer reads the same version.
_RULE_IN_FORCE: Final = (
    "SELECT ordinary_target, sensitive_target, annotator_starting_reliability,"
    " expert_starting_reliability, minimum_agreeing_people, animal_answer_weight,"
    " blank_answer_weight, blank_minimum_annotators, detector_blank_weight,"
    " answers_before_experts, sensitive_species_experts, annotators_beside_one_expert,"
    " individual_needs_expert, count_tolerance_share, blank_audit_share, random_check_share,"
    " audit_line, box_match_overlap FROM consensus_rule WHERE organisation_ruled = ?"
    " ORDER BY arrived_at DESC, id DESC LIMIT 1"
)
# Only an answer that arrived and counts takes part in the vote (D-370, D-235).
_COUNTED_ANSWERS: Final = (
    "SELECT o.id, a.classified_by, o.arrived_at, a.author_role, a.answer_kind, a.flagged,"
    " o.number_value, o.classification_timestamp FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = ? AND a.counted = 1 AND o.arrived_at IS NOT NULL"
)
# An answer that arrived and does not count gives no vote, yet her newer counted answer still
# supersedes it, newer by the time she wrote it (D-241, D-371).
_NOT_COUNTED_ANSWERS: Final = (
    "SELECT o.id, a.classified_by, o.arrived_at, o.classification_timestamp FROM observation o"
    " JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = ? AND a.counted = 0 AND o.arrived_at IS NOT NULL"
)
# The species of the field's list that the rule in force marks sensitive, as Species.sensitive
# derives it for the version in force (D-696, D-948).
_SENSITIVE_VALUES: Final = (
    "SELECT v.id FROM field_value v JOIN species s ON s.id = v.id"
    " WHERE v.field = ? AND s.sensitive = 1"
)
# A box of the detector on the sequence disputes a blank, whether or not an annotator later
# cleared its track, since the detection happened (UC-02 V6, D-277). It disputes from the arrival
# of the observation it belongs to, so a box that arrives after a blank became Final leaves the
# blank Final and disputed (D-247).
_DETECTED: Final = (
    "SELECT o.arrived_at, o.id FROM bounding_box b JOIN track t ON t.id = b.track"
    " JOIN observation o ON o.id = b.observation"
    " WHERE t.sequence = ? AND b.kind = ? AND o.arrived_at IS NOT NULL"
)


@dataclass(frozen=True)
class FieldReading:
    """One reading of a field: its judgement, what each option received and the lead asked.

    Attributes:
        judgement: The state and the attributes that the rule derives.
        options: The options that the current voting answers chose, the leading one first.
        target: The lead in points that the leading option needs over the next one.
        votes: What each current answer that votes adds to the vote, by the answer.
    """

    judgement: FieldJudgement
    options: tuple[OptionVote, ...]
    target: Points
    votes: Mapping[ObservationId, Points]


class FieldStates:
    """Reads a field's answers and its rule from Annotation's file, and writes the field's state."""

    def __init__(
        self, connection: sqlite3.Connection, experts: ExpertsInForce | None = None
    ) -> None:
        """Keep the connection to the module's own file, inside the subscriber's transaction.

        Args:
            connection: The connection to Annotation's own file.
            experts: Reads the experts on hand at an instant; None where no reader is wired,
                and then the rule waives no expert and names no field as missing one.
        """
        self._connection = connection
        self._experts = experts

    def derive(self, field: FieldOfASequenceId) -> FieldJudgement | None:
        """Judge one field of a sequence again and write its state.

        Args:
            field: The identifier of the field of the sequence.

        Returns:
            The judgement written, or None when the file holds no such field or its organisation
            has no rule yet. The founding's rule judges every field once it arrives (D-1098).
        """
        judgement = self.judgement(field)
        if judgement is not None:
            self._write(field, judgement)
        return judgement

    def judgement(self, field: FieldOfASequenceId) -> FieldJudgement | None:
        """Judge one field of a sequence from what the file holds, and write nothing.

        The judgement serves a reader that must leave the row as it stands, such as the limit of
        a batch, which counts the people that each field still takes (D-541).

        Args:
            field: The identifier of the field of the sequence.

        Returns:
            The judgement, or None when the file holds no such field or its organisation has no
            rule yet.
        """
        reading = self.reading(field)
        return None if reading is None else reading.judgement

    def reading(self, field: FieldOfASequenceId) -> "FieldReading | None":
        """Judge one field of a sequence and add what each option received, and write nothing.

        The review screen reads it after an answer, to show how the vote stands (UC-16 main.4).

        Args:
            field: The identifier of the field of the sequence.

        Returns:
            The judgement, the options with their points and the lead that the rule asks, or None
            when the file holds no such field or its organisation has no rule yet.
        """
        setup = self._setup(field)
        if setup is None:
            return None
        rule, shape, answers, not_counted, detector = setup
        kept, _ = current(answers, not_counted)
        voting = [given for given in kept if casts_vote(given)]
        return FieldReading(
            judge(answers, shape, rule, not_counted, detector),
            option_votes(voting, rule, shape),
            rule.target,
            answer_points(voting, rule, shape),
        )

    def final_before(self, field: FieldOfASequenceId, answer: ObservationId) -> bool | None:
        """Tell whether a field met the rule with only the answers that arrived before one answer.

        The review screen says «the field had become Final» when an expert answers a field that
        the answers before hers already settled (UC-16 E6, D-235). The answer itself and every
        later one stay out of the replay.

        Args:
            field: The identifier of the field of the sequence.
            answer: The answer that marks the instant.

        Returns:
            True when the earlier answers made the field Final, False when they did not, and None
            when the file holds no such field or answer, or its organisation has no rule yet.
        """
        setup = self._setup(field)
        if setup is None:
            return None
        rule, shape, answers, not_counted, detector = setup
        marked = next((given for given in answers if given.answer == answer), None)
        if marked is None:
            return None
        before = [
            given
            for given in answers
            if arrival_order(given.arrival) < arrival_order(marked.arrival)
        ]
        not_counted_before = [
            given
            for given in not_counted
            if arrival_order(given.arrival) < arrival_order(marked.arrival)
        ]
        return judge(before, shape, rule, not_counted_before, detector).state is FieldState.FINAL

    def _setup(
        self, field: FieldOfASequenceId
    ) -> tuple[Rule, FieldShape, list[CountedAnswer], list[NotCountedAnswer], Detector] | None:
        # What judging one field reads: the rule in force, the field's shape, its answers and the
        # detector's boxes. None when the file holds no such field or no rule yet.
        found = self._connection.execute(
            "SELECT o.kind, o.several_values, o.organisation, o.id, f.sequence"
            " FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field WHERE f.id = ?",
            (str(field),),
        ).fetchone()
        if found is None:
            return None
        kind, several, organisation_text, observation_field, sequence = found
        organisation = OrganisationId(uuid.UUID(str(organisation_text)))
        rule = self._rule_of(organisation)
        if rule is None:
            return None
        shape = self._shape(ObservationFieldId(uuid.UUID(str(observation_field))), kind, several)
        return (
            rule,
            shape,
            self._answers(field, organisation),
            self._not_counted(field),
            self._detector(str(sequence)),
        )

    def unanswered(self, observation_field: ObservationFieldId) -> FieldJudgement | None:
        """Judge a field that a batch asks of a sequence and that has no row yet.

        A sequence gets the row of a field only once a track or an answer gives it one (D-235),
        so a batch asks fields that have no row. Such a field has no answer, and the rule counts
        it as an ordinary species, the outcome that needs the fewest people (UC-07 step 2).

        Args:
            observation_field: The observation field that the batch asks.

        Returns:
            The judgement of a field with no answer, or None when the file holds no such field
            or its organisation has no rule yet.
        """
        found = self._connection.execute(
            "SELECT kind, several_values, organisation FROM observation_field WHERE id = ?",
            (str(observation_field),),
        ).fetchone()
        if found is None:
            return None
        kind, several, organisation_text = found
        rule = self._rule_of(OrganisationId(uuid.UUID(str(organisation_text))))
        if rule is None:
            return None
        return judge((), self._shape(observation_field, kind, several), rule)

    def _shape(
        self, observation_field: ObservationFieldId, kind: object, several: object
    ) -> FieldShape:
        text = str(observation_field)
        sensitive = self._connection.execute(_SENSITIVE_VALUES, (text,)).fetchall()
        return FieldShape(
            FieldKind(str(kind)),
            bool(several),
            self._listed(observation_field),
            sensitive_values=frozenset(_value_of(value) for (value,) in sensitive),
            blank_value=self._value_termed(text, "blank"),
            animal_value=self._value_termed(text, "animal"),
        )

    def _value_termed(self, observation_field: str, term: str) -> FieldValueId | None:
        # The list's Camtrap DP terms name its blank and its animal (D-083), as the default
        # «Tipo de observación» gives them to «Vacía» and «Animal».
        found = self._connection.execute(
            "SELECT id FROM field_value WHERE field = ? AND camtrap_term = ? ORDER BY id LIMIT 1",
            (observation_field, term),
        ).fetchone()
        return None if found is None else _value_of(found[0])

    def _detector(self, sequence: str) -> Detector:
        # No record of Annotation says yet that the detector ran on a sequence and found
        # nothing, so its vote for a blank waits for that record (D-1008).
        rows = self._connection.execute(_DETECTED, (sequence, BoxKind.DETECTED.value))
        return Detector(
            boxes=frozenset(_arrival(arrived_at, observation) for arrived_at, observation in rows)
        )

    def _rule_of(self, organisation: OrganisationId) -> Rule | None:
        cursor = self._connection.execute(_RULE_IN_FORCE, (str(organisation),))
        row = cursor.fetchone()
        if row is None:
            return None
        # Each value travels with its column's name, so RuleValues refuses a missing or an
        # unknown parameter whatever the order of the columns.
        names = [column[0] for column in cursor.description]
        named: dict[str, Any] = dict(zip(names, row, strict=True))
        named["individual_needs_expert"] = bool(named["individual_needs_expert"])
        return Rule.of(RuleValues(**named))

    def _listed(self, observation_field: ObservationFieldId) -> tuple[ListedValue, ...]:
        rows = self._connection.execute(
            "SELECT id, added_at FROM field_value WHERE field = ? ORDER BY id",
            (str(observation_field),),
        ).fetchall()
        return tuple(
            ListedValue(FieldValueId(uuid.UUID(str(value))), _instant(added_at))
            for value, added_at in rows
        )

    def _answers(
        self, field: FieldOfASequenceId, organisation: OrganisationId
    ) -> list[CountedAnswer]:
        rows = self._connection.execute(_COUNTED_ANSWERS, (str(field),)).fetchall()
        chosen: dict[str, set[FieldValueId]] = {}
        for answer, value in self._connection.execute(
            "SELECT v.observation, v.field_value FROM observation_values v"
            " JOIN observation o ON o.id = v.observation WHERE o.field_of_a_sequence = ?",
            (str(field),),
        ):
            chosen.setdefault(str(answer), set()).add(FieldValueId(uuid.UUID(str(value))))
        return [
            CountedAnswer(
                answer=ObservationId(uuid.UUID(str(answer))),
                author=PersonId(uuid.UUID(str(author))),
                arrival=_arrival(arrived_at, answer),
                role=None if role is None else Role(str(role)),
                kind=AnswerKind(str(kind)),
                values=frozenset(chosen.get(str(answer), ())),
                number=None if number is None else float(number),
                flagged=bool(flagged),
                made_at=_instant(made_at),
                on_hand=self._on_hand(organisation, _arrival(arrived_at, answer)),
            )
            for answer, author, arrived_at, role, kind, flagged, number, made_at in rows
        ]

    def _on_hand(self, organisation: OrganisationId, arrival: ArrivalKey) -> ExpertsOnHand | None:
        # The waiver is judged once per answer, with the grants and removals whose records had
        # arrived before the answer's own record (D-947, D-1091).
        return None if self._experts is None else self._experts.experts_at(organisation, arrival)

    def _not_counted(self, field: FieldOfASequenceId) -> list[NotCountedAnswer]:
        rows = self._connection.execute(_NOT_COUNTED_ANSWERS, (str(field),)).fetchall()
        return [
            NotCountedAnswer(
                answer=ObservationId(uuid.UUID(str(answer))),
                author=PersonId(uuid.UUID(str(author))),
                arrival=_arrival(arrived_at, answer),
                made_at=_instant(made_at),
            )
            for answer, author, arrived_at, made_at in rows
        ]

    def _write(self, field: FieldOfASequenceId, judgement: FieldJudgement) -> None:
        # The arrival that made the field Final is kept for the draw of its sequence (D-1085).
        final = judgement.history.final_since
        self._connection.execute(
            "UPDATE field_of_a_sequence SET state = ?, final_kind = ?, final_number = ?,"
            " lead = ?, answers_still_needed = ?, needs_another_expert = ?,"
            " final_under_waiver = ?, names_sensitive_species = ?, disputed_blank = ?,"
            " final_stamp = ?, final_record = ?, final_blank = ?, number_ahead = ? WHERE id = ?",
            (
                judgement.state.value,
                None if judgement.final_kind is None else judgement.final_kind.value,
                judgement.final_number,
                judgement.lead / 1_000_000,
                judgement.answers_still_needed,
                judgement.needs_another_expert,
                judgement.final_under_waiver,
                judgement.names_sensitive_species,
                judgement.disputed_blank,
                None if final is None else to_column(final.stamp),
                None if final is None else str(final.record),
                judgement.final_blank,
                judgement.number_ahead,
                str(field),
            ),
        )
        # The values of a Final field, and the values ahead of one that is not, lie beside its
        # state, so a query or another module's view reads them and never repeats the vote
        # (D-1046, D-530). Each judgement rewrites both lists in the same transaction, so a field
        # that leaves Final, as after an expert's answer that disagrees, loses its final values
        # (D-184), and a field that becomes Final or falls into a tie loses its values ahead.
        self._connection.execute(
            "DELETE FROM field_of_a_sequence_final_values WHERE field_of_a_sequence = ?",
            (str(field),),
        )
        self._connection.executemany(
            "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
            " VALUES (?, ?)",
            [(str(field), str(value)) for value in judgement.final_values],
        )
        self._connection.execute(
            "DELETE FROM field_of_a_sequence_values_ahead WHERE field_of_a_sequence = ?",
            (str(field),),
        )
        self._connection.executemany(
            "INSERT INTO field_of_a_sequence_values_ahead (field_of_a_sequence, field_value)"
            " VALUES (?, ?)",
            [(str(field), str(value)) for value in judgement.values_ahead],
        )
        # Her newest counted answer makes each earlier answer of hers Superseded, counted or not.
        # Every other answer stays Current: a newer answer that does not count replaced nothing,
        # and a waiting answer has no place yet in the arrival order (D-241, D-1091).
        self._connection.execute(
            "UPDATE answer SET state = CASE WHEN id IN (SELECT value FROM json_each(?))"
            " THEN ? ELSE ? END"
            " WHERE id IN (SELECT id FROM observation WHERE field_of_a_sequence = ?)",
            (
                _json_list(judgement.superseded),
                AnswerState.SUPERSEDED.value,
                AnswerState.CURRENT.value,
                str(field),
            ),
        )


type TouchedFields = Callable[
    [sqlite3.Connection, Record, ArrivalKey | None], Iterable[FieldOfASequenceId]
]
"""Names the fields of a sequence that one record's handling may change, after its handler ran."""


class FieldJudge:
    """Hands a record to its handler, then judges again the fields that the record touched.

    The judge composes a handler with the rule, so the handlers of answers, doubts and rule
    versions stay as they are (C11 of D-1066). The judge names its parts in the subscriber's
    declaration: the handler, the rule's function, the fields it touches, the reader of the
    experts and the review queue. A file kept by a release with another rule or another queue
    therefore replays every record once.
    """

    def __init__(
        self,
        inner: RecordHandler,
        own: OwnFile,
        touched: TouchedFields,
        experts: ExpertsInForce | None = None,
    ) -> None:
        """Keep the handler, the module's file, the reader of the touched fields and the experts.

        Args:
            inner: The handler that derives the record's own rows.
            own: The module's own file.
            touched: Names the fields of a sequence that the record changed.
            experts: Reads the experts on hand at an instant, or None where none is wired.
        """
        self._inner = inner
        self._connection = own.connection
        self._touched = touched
        self._experts = experts

    @classmethod
    def over(
        cls,
        factory: Callable[[OwnFile], RecordHandler],
        touched: TouchedFields,
        own: OwnFile,
        *,
        experts: ExpertsInForce | None = None,
    ) -> "FieldJudge":
        """Make the handler over the module's file, then compose it with the rule.

        The subscriber's table of handlers binds the first two arguments, and the subscriber
        gives the file and the reader of the experts when it starts (pacha.annotation.subscriber).

        Args:
            factory: The maker of the handler that derives the record's own rows.
            touched: Names the fields of a sequence that the record changed.
            own: The module's own file.
            experts: Reads the experts on hand at an instant, or None where none is wired.

        Returns:
            The composed handler.
        """
        return cls(factory(own), own, touched, experts)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the handler, the rule and what it reads."""
        kind = type(self)
        reading = "" if self._experts is None else f" with {_qualified(type(self._experts))}"
        return (
            f"{reaction_name(self._inner)} judged by {kind.__module__}.{kind.__qualname__}"
            f" queued by {_qualified(ReviewQueue)}"
            f" with {_qualified(judge)} over {self._touched.__name__}{reading}"
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the record's rows, then the state and the queue entries of each field it touched.

        Args:
            record: The record.
            arrival: The record's arrival key, or None while the record waits.
        """
        self._inner.handle(record, arrival)
        states = FieldStates(self._connection, self._experts)
        queue = ReviewQueue(self._connection)
        judged: list[FieldOfASequenceId] = []
        for field in dict.fromkeys(self._touched(self._connection, record, arrival)):
            judgement = states.derive(field)
            if judgement is not None:
                queue.keep(field, judgement)
                judged.append(field)
        # A field's change may make its sequence Final or take it out of Final, so the draw of
        # each sequence runs once its fields are judged (D-1085).
        queue.draw_sequences_of(judged)


class RoleAtArrival:
    """Hands an answer to its handler, then keeps the role in which its author answered (D-914).

    At its arrival the answer keeps the role of its assignment's kind, once, so a later grant or
    removal of a role changes none of its weight. The step runs before the judge derives the
    field's state, so the query of the touched field only reads.
    """

    def __init__(self, inner: RecordHandler, own: OwnFile) -> None:
        """Keep the answer's handler and the module's file.

        Args:
            inner: The handler that derives the answer's own rows.
            own: The module's own file.
        """
        self._inner = inner
        self._connection = own.connection

    @classmethod
    def over(cls, factory: Callable[[OwnFile], RecordHandler], own: OwnFile) -> "RoleAtArrival":
        """Make the answer's handler over the module's file, then add the step of the role.

        Args:
            factory: The maker of the handler that derives the answer's own rows.
            own: The module's own file.

        Returns:
            The composed handler.
        """
        return cls(factory(own), own)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the answer's handler and this step."""
        kind = type(self)
        return f"{reaction_name(self._inner)} with {kind.__module__}.{kind.__qualname__}"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the answer's rows, then keep its author's role once the answer arrives.

        Args:
            record: The answer's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        self._inner.handle(record, arrival)
        if arrival is None:
            return
        answer = str(record.identifier)
        found = self._connection.execute(
            "SELECT m.kind FROM answer a JOIN assignment m ON m.id = a.assignment WHERE a.id = ?",
            (answer,),
        ).fetchone()
        kind = None if found is None else found[0]
        role = None if kind is None else ROLE_OF_WORK.get(AssignmentKind(str(kind)))
        if role is not None:
            self._connection.execute(
                "UPDATE answer SET author_role = ? WHERE id = ? AND author_role IS NULL",
                (role.value, answer),
            )


def answered_field(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the field of an answer once it arrives, since a waiting answer does not count yet.

    Args:
        connection: The connection to Annotation's own file.
        record: The answer's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The answer's field of a sequence, or nothing while it waits or when its body was unread.
    """
    if arrival is None:
        return []
    found = connection.execute(
        "SELECT field_of_a_sequence FROM observation WHERE id = ?", (str(record.identifier),)
    ).fetchone()
    return [] if found is None else [_field_of(found[0])]


def flagged_field(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the field of the answer that a doubt flags, since a flag holds the field Open (D-246).

    Args:
        connection: The connection to Annotation's own file.
        record: The message's record.
        arrival: The record's arrival key, which the flag does not read.

    Returns:
        The flagged answer's field of a sequence, or nothing when the message flags no answer or
        the answer has not been handled yet.
    """
    del arrival  # The answer carries the verdict; the flag only marks it.
    flagged = record.body.get("flagged_answer")
    if flagged is None:
        return []
    found = connection.execute(
        "SELECT field_of_a_sequence FROM observation WHERE id = ?", (str(flagged),)
    ).fetchone()
    return [] if found is None else [_field_of(found[0])]


def recorded_field(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the field of a sequence that a record of its own creates, such as a new track's.

    The new field has no answer yet, and the rule gives it the answers it still needs from the
    start (D-235). The field's row takes the record's identifier, and FieldStates skips a row
    that the file lacks, such as one whose body went unread.

    Args:
        connection: The connection to Annotation's own file, which the name does not read.
        record: The field's record.
        arrival: The record's arrival key, which the field does not read.

    Returns:
        The field of a sequence that the record creates.
    """
    del connection, arrival  # The record's identifier names the row.
    return [FieldOfASequenceId(record.identifier)]


def ended_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields of the track that a removal names, once the removal arrives.

    Nobody answers the rows of an ended track, so the draw leaves them out, and the removal's
    arrival may leave every other field of the sequence Final. The judge therefore draws the
    sequence again at that arrival, the same on every computer (D-1085, D-1091). A removal of
    anything else names no track, and a waiting removal has no place yet in the arrival order.

    Args:
        connection: The connection to Annotation's own file.
        record: The removal's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence on the removed track, or nothing.
    """
    removed = record.body.get("removed")
    if arrival is None or removed is None:
        return []
    rows = connection.execute(
        "SELECT id FROM field_of_a_sequence WHERE track = ? ORDER BY id", (str(removed),)
    ).fetchall()
    return [_field_of(field) for (field,) in rows]


def ruled_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give every field of the organisation whose rule a record wrote (D-694).

    Args:
        connection: The connection to Annotation's own file.
        record: A record that writes a version of an organisation's rule, such as its founding.
        arrival: The record's arrival key, which the fields do not read.

    Returns:
        The fields of a sequence of the organisation, or nothing when the body names none.
    """
    del arrival  # The rule's handler already placed the version in force.
    organisation = record.body.get("organisation")
    if organisation is None:
        return []
    rows = connection.execute(
        "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
        " WHERE o.organisation = ? ORDER BY f.id",
        (str(organisation),),
    ).fetchall()
    return [_field_of(field) for (field,) in rows]


def _field_of(text: object) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(str(text)))


def _value_of(text: object) -> FieldValueId:
    return FieldValueId(uuid.UUID(str(text)))


def _qualified(named: Callable[..., object]) -> str:
    return f"{named.__module__}.{named.__qualname__}"


def _instant(text: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(text))


def _arrival(arrived_at: object, record: object) -> ArrivalKey:
    # An observation's row keeps the arrival stamp of its record, whose identifier it shares, so
    # the two give the record's place in the order that every computer shares (D-1091).
    return ArrivalKey(_instant(arrived_at), RecordId(uuid.UUID(str(record))))


def _json_list(answers: frozenset[ObservationId]) -> str:
    return json.dumps(sorted(str(answer) for answer in answers))
