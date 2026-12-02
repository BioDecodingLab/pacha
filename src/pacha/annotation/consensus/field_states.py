"""The subscriber's derivation of each field's state from its answers (D-235, D-694).

A field of a sequence is judged again whenever something that the consensus rule reads changes:

- an answer arrives, and keeps the role that its assignment gave its author (D-914);
- a doubt flags an answer, whichever of the two records arrives first;
- a version of the rule arrives, which judges every field of its organisation again;
- a record creates a field of a sequence, such as the field of a new track.

Every computer runs the same rule over the same rows, so a replay in arrival order rebuilds the
same states (C52 of D-1079). The state columns of ``field_of_a_sequence`` are a read model, and
no record ever carries a state.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Iterable
from types import MappingProxyType
from typing import Any, Final

from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldJudgement,
    FieldShape,
    ListedValue,
    NotCountedAnswer,
    Rule,
    judge,
)
from pacha.annotation.defaults import RuleValues
from pacha.shared_kernel.bus import RecordHandler, reaction_name
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    AssignmentKind,
    FieldKind,
    Role,
)
from pacha.shared_kernel.files import OwnFile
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


class FieldStates:
    """Reads a field's answers and its rule from Annotation's file, and writes the field's state."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file, inside the subscriber's transaction.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def derive(self, field: FieldOfASequenceId) -> FieldJudgement | None:
        """Judge one field of a sequence again and write its state.

        Args:
            field: The identifier of the field of the sequence.

        Returns:
            The judgement written, or None when the file holds no such field or its organisation
            has no rule yet. The founding's rule judges every field once it arrives (D-1098).
        """
        found = self._connection.execute(
            "SELECT o.kind, o.several_values, o.organisation, o.id FROM field_of_a_sequence f"
            " JOIN observation_field o ON o.id = f.field WHERE f.id = ?",
            (str(field),),
        ).fetchone()
        if found is None:
            return None
        kind, several, organisation, observation_field = found
        rule = self._rule_of(OrganisationId(uuid.UUID(str(organisation))))
        if rule is None:
            return None
        listed = self._listed(ObservationFieldId(uuid.UUID(str(observation_field))))
        shape = FieldShape(FieldKind(str(kind)), bool(several), listed)
        judgement = judge(self._answers(field), shape, rule, self._not_counted(field))
        self._write(field, judgement)
        return judgement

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

    def _answers(self, field: FieldOfASequenceId) -> list[CountedAnswer]:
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
                arrival=ArrivalKey(_instant(arrived_at), RecordId(uuid.UUID(str(answer)))),
                role=None if role is None else Role(str(role)),
                kind=AnswerKind(str(kind)),
                values=frozenset(chosen.get(str(answer), ())),
                number=None if number is None else float(number),
                flagged=bool(flagged),
                made_at=_instant(made_at),
            )
            for answer, author, arrived_at, role, kind, flagged, number, made_at in rows
        ]

    def _not_counted(self, field: FieldOfASequenceId) -> list[NotCountedAnswer]:
        rows = self._connection.execute(_NOT_COUNTED_ANSWERS, (str(field),)).fetchall()
        return [
            NotCountedAnswer(
                answer=ObservationId(uuid.UUID(str(answer))),
                author=PersonId(uuid.UUID(str(author))),
                arrival=ArrivalKey(_instant(arrived_at), RecordId(uuid.UUID(str(answer)))),
                made_at=_instant(made_at),
            )
            for answer, author, arrived_at, made_at in rows
        ]

    def _write(self, field: FieldOfASequenceId, judgement: FieldJudgement) -> None:
        self._connection.execute(
            "UPDATE field_of_a_sequence SET state = ?, final_kind = ?, final_number = ?,"
            " lead = ?, answers_still_needed = ? WHERE id = ?",
            (
                judgement.state.value,
                None if judgement.final_kind is None else judgement.final_kind.value,
                judgement.final_number,
                judgement.lead / 1_000_000,
                judgement.answers_still_needed,
                str(field),
            ),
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
    versions stay as they are (C11 of D-1066). The judge names both parts in the subscriber's
    declaration, so a file kept by a release without the rule replays every record once.
    """

    def __init__(self, inner: RecordHandler, own: OwnFile, touched: TouchedFields) -> None:
        """Keep the handler, the module's file and the reader of the touched fields.

        Args:
            inner: The handler that derives the record's own rows.
            own: The module's own file.
            touched: Names the fields of a sequence that the record changed.
        """
        self._inner = inner
        self._connection = own.connection
        self._touched = touched

    @classmethod
    def over(
        cls, factory: Callable[[OwnFile], RecordHandler], touched: TouchedFields, own: OwnFile
    ) -> "FieldJudge":
        """Make the handler over the module's file, then compose it with the rule.

        The subscriber's table of handlers binds the first two arguments, and the subscriber
        gives the file when it starts (pacha.annotation.subscriber).

        Args:
            factory: The maker of the handler that derives the record's own rows.
            touched: Names the fields of a sequence that the record changed.
            own: The module's own file.

        Returns:
            The composed handler.
        """
        return cls(factory(own), own, touched)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the handler and the fields it touches."""
        kind = type(self)
        return (
            f"{reaction_name(self._inner)} judged by {kind.__module__}.{kind.__qualname__}"
            f" over {self._touched.__name__}"
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the record's rows, then the state of each field it touched.

        Args:
            record: The record.
            arrival: The record's arrival key, or None while the record waits.
        """
        self._inner.handle(record, arrival)
        states = FieldStates(self._connection)
        for field in dict.fromkeys(self._touched(self._connection, record, arrival)):
            states.derive(field)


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


def _instant(text: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(text))


def _json_list(answers: frozenset[ObservationId]) -> str:
    return json.dumps(sorted(str(answer) for answer in answers))
