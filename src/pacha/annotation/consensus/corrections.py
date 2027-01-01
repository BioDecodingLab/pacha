"""An expert's correction of a Final field: when it counts and who sees it next (UC-18).

A correction is the one answer that comes through no assignment (I-19). It counts when its author
is an active expert at its arrival (UC-18 E6, D-370). A correction that disagrees with what was
Final waits for another expert, whether it reopened the field or left it Final (D-184, D-996).
While no other expert may see and answer the field, it waits on the coordinators' list «necesita
otro experto o un especialista» instead of the review queue (D-941, D-955).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.annotation.consensus.experts import ExpertsInForce, experts_who_may_see
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.named_individuals import NamedIndividuals
from pacha.annotation.consensus.restricted import readers_in_force
from pacha.annotation.consensus.review_queue import entry_identifier
from pacha.annotation.consensus.rule import EXPERT_ROLES, arrival_order
from pacha.annotation.doubt_reads import passed_to_nobody
from pacha.shared_kernel.enumerations import FieldState, ReviewReason
from pacha.shared_kernel.given_answers import COUNTS_ONCE_FINAL, STILL_ANSWERS
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import identifier_list

type JudgedBefore = Callable[[FieldOfASequenceId, ArrivalKey], FieldJudgement | None]
"""Judges a field with only the records that had arrived before one arrival."""


def holds_expert_role(experts: ExpertsInForce | None, record: Record, arrival: ArrivalKey) -> bool:
    """Tell whether the author of a correction, or of its box, held the role that it needs.

    Args:
        experts: Reads the experts at an arrival, or None where no reader is wired. The record's
            own arrival verdict then decides alone.
        record: The record of the correction or of its box.
        arrival: The arrival from which the record counts.

    Returns:
        True when its author was an active expert then, or no reader can tell. Once a coordinator's
        decision counts the record, it is enough that she had been an expert by then (UC-18 E6).
    """
    if experts is None:
        return True
    if record.counted_by_decision:
        return experts.was_expert_at_or_before(record.author, arrival)
    organisation = experts.organisation_of(record.author)
    return (
        organisation is not None
        and record.author in experts.active_experts_at(organisation, arrival).experts
    )


def answered_before(
    connection: sqlite3.Connection, field: FieldOfASequenceId, person: PersonId
) -> bool:
    """Tell whether an earlier answer of hers bars her correction of a field (UC-18 E5, D-338).

    An answer on an individual that waits for its animal's species still answers the field. One that
    names an individual of another species answers it no more, since PACHA asks her again (UC-48 E2,
    E9).

    Args:
        connection: The connection to Annotation's own file.
        field: The field of the sequence that she corrects.
        person: The author of the correction.

    Returns:
        True when she answered the field. An answer counts only from its arrival, so the
        correction's own row never bars it.
    """
    found = connection.execute(_ANSWER_OF_HERS, (str(field), str(person)))
    return found.fetchone() is not None


_ANSWER_OF_HERS: Final = (
    "SELECT 1 FROM observation o JOIN answer a ON a.id = o.id"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " WHERE o.field_of_a_sequence = ? AND a.classified_by = ?"
    f" AND {COUNTS_ONCE_FINAL.format(answer='a')} AND {STILL_ANSWERS.format(answer='a')} LIMIT 1"
)
# An answer that names an individual of a species its animal left gives no vote (D-865), and the
# judge's mark takes it out of ``counted``. Every read below therefore leaves it out: it corrects
# nothing, checks nothing and bars nobody from answering. A late answer counts from the decision
# that counted it, and corrects or checks from there (CE-7).
_COUNTS: Final = " AND a.counted = 1"
# Each correction that counts on the field, with the kind and the number that it gave.
_CORRECTIONS: Final = (
    "SELECT o.id,"  # noqa: S608  # nosec B608  # The joined parts are module constants.
    " a.classified_by, COALESCE(a.counted_later_at, o.arrived_at), a.answer_kind, o.number_value"
    " FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = ? AND a.assignment IS NULL AND a.author_role = 'expert'"
    " AND o.arrived_at IS NOT NULL" + _COUNTS
)
_CHECKS: Final = (
    "SELECT a.classified_by,"  # noqa: S608  # nosec B608  # The joined parts are module constants.
    " COALESCE(a.counted_later_at, o.arrived_at), o.id"
    " FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = ? AND o.arrived_at IS NOT NULL"
    " AND a.author_role IN (SELECT value FROM json_each(?))" + _COUNTS
)
# The values that a correction names. It names no individual, since an answer that names one comes
# through an assignment (UC-48 pre).
_NAMED: Final = "SELECT field_value FROM observation_values WHERE observation = ?"
_ANSWERERS: Final = (
    "SELECT DISTINCT a.classified_by"  # noqa: S608  # nosec B608  # The joined parts are module constants.
    " FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = ? AND o.arrived_at IS NOT NULL" + _COUNTS
)
_OBSERVATION_FIELD: Final = (
    "SELECT o.id, o.organisation FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field WHERE f.id = ?"
)
# For each listed field, whether it names an individual and whether it holds an answer that came
# through no assignment. Most fields name no individual and hold no such answer, and a new version
# of the rule lists every field of the organisation, so one statement spares those fields the reads
# of the two waits (QA-8).
_TO_KEEP: Final = (
    "SELECT f.id, k.kind = 'individual', EXISTS (SELECT 1 FROM observation o"
    " JOIN answer a ON a.id = o.id AND a.assignment IS NULL WHERE o.field_of_a_sequence = f.id)"
    " FROM field_of_a_sequence f JOIN observation_field k ON k.id = f.field"
    " WHERE f.id IN (SELECT value FROM json_each(?))"
)


@dataclass(frozen=True)
class _Disagreement:
    """The corrections of one field that gave another answer than the Final one they met.

    Attributes:
        correctors: The experts who gave them, whose own later answers check nothing.
        newest: The arrival of the last one, after which another expert's answer checks them.
    """

    correctors: frozenset[PersonId]
    newest: ArrivalKey


class CorrectionQueue:
    """Keeps the waits that a correction starts, after the rule judged their field.

    The entry «individual to confirm» is written here alone. A corrected species starts that wait,
    and so do annotators who agree on an individual that an expert confirms (D-286, D-865).

    A correction disagrees with what was Final when it arrived (D-184, D-996). An expert who agreed
    then still agrees after a new version of the rule reopens the field. The wait is a function of
    the answers that arrived and of the experts at the latest arrival, so every computer derives
    the same entry from the same records (C52 of D-1079, D-1091).
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        experts: ExpertsInForce | None,
        judged_before: JudgedBefore,
    ) -> None:
        """Keep the connection inside the subscriber's transaction, and the two readers.

        Args:
            connection: The connection to Annotation's own file.
            experts: Reads the experts at an arrival, or None where no reader is wired.
            judged_before: Tells what was Final on a field when a correction arrived.
        """
        self._connection = connection
        self._experts = experts
        self._judged_before = judged_before

    def keep(
        self, judged: Mapping[FieldOfASequenceId, FieldJudgement], at: ArrivalKey | None
    ) -> None:
        """Write the waits of each field judged: its correction that disagrees, its individual.

        Call it once the rule judged every field that a record touched and the queue kept the
        rule's own entries, since the wait replaces the entry «answers disagree» of the rule or
        adds it.

        Args:
            judged: The fields of a sequence that the record touched, with their judgements.
            at: The arrival of the record, which no correction in the file is later than, or None
                while that record waits.
        """
        for field, names_individual, holds_correction in self._to_keep(judged):
            if names_individual:
                self._keep_individual(field, judged[field], at)
            if holds_correction:
                self._keep_correction(field, at)

    def keep_corrections(self, fields: Iterable[FieldOfASequenceId], at: ArrivalKey) -> None:
        """Write again the waits of the corrections that disagree, once the experts changed.

        No individual starts or ends its wait with the experts, so its entry stays as it is.

        Args:
            fields: The fields of a sequence whose waits the experts may move.
            at: The arrival of the record that changed the experts.
        """
        for field, _, holds_correction in self._to_keep(fields):
            if holds_correction:
                self._keep_correction(field, at)

    def _to_keep(
        self, fields: Iterable[FieldOfASequenceId]
    ) -> Iterator[tuple[FieldOfASequenceId, bool, bool]]:
        rows = self._connection.execute(_TO_KEEP, (identifier_list(fields),)).fetchall()
        for field, names_individual, holds_correction in rows:
            yield (
                FieldOfASequenceId(uuid.UUID(str(field))),
                bool(names_individual),
                bool(holds_correction),
            )

    def _keep_correction(self, field: FieldOfASequenceId, at: ArrivalKey | None) -> None:
        disagreement = self._find_disagreement(field)
        if disagreement is None:
            return
        latest = disagreement.newest
        checked = any(
            PersonId(uuid.UUID(str(person))) not in disagreement.correctors
            and arrival_order(_key(stamp, record)) > arrival_order(latest)
            for person, stamp, record in self._connection.execute(
                _CHECKS, (str(field), json.dumps(sorted(role.value for role in EXPERT_ROLES)))
            )
        )
        if checked:
            return
        if self._nobody_may_answer(field, latest if at is None else at):
            self._connection.execute(
                "UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?",
                (str(field),),
            )
            self._connection.execute(
                "DELETE FROM review_queue_entry WHERE id = ?",
                (str(entry_identifier(field, ReviewReason.ANSWERS_DISAGREE)),),
            )
            return
        self._connection.execute(
            "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
            " field_of_a_sequence, entered_queue_record) VALUES (?, ?, ?, 1, NULL, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET waiting = 1",
            (
                str(entry_identifier(field, ReviewReason.ANSWERS_DISAGREE)),
                ReviewReason.ANSWERS_DISAGREE.value,
                latest.stamp.isoformat(),
                str(field),
                str(latest.record),
            ),
        )

    def _keep_individual(
        self, field: FieldOfASequenceId, judgement: FieldJudgement, at: ArrivalKey | None
    ) -> None:
        # The entry has two causes: annotators agree on an individual that an expert confirms
        # (D-286), and a species corrected to one that is identified individually asks the
        # individual again (UC-18 V4, D-865). One entry serves both, so its wait ends with the
        # last cause, and a cause that joins it leaves the arrival at which the wait began.
        entry = str(entry_identifier(field, ReviewReason.INDIVIDUAL_TO_CONFIRM))
        confirming = judgement.history.to_confirm
        waits = (confirming is not None and confirming.holds) or NamedIndividuals(
            self._connection
        ).asks_another(field, judgement.state)
        if not waits:
            self._connection.execute(
                "UPDATE review_queue_entry SET waiting = 0 WHERE id = ?", (entry,)
            )
        elif at is not None:
            self._connection.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
                " field_of_a_sequence, entered_queue_record) VALUES (?, ?, ?, 1, NULL, ?, ?)"
                " ON CONFLICT (id) DO UPDATE SET waiting = 1,"
                " entered_queue_at = excluded.entered_queue_at,"
                " entered_queue_record = excluded.entered_queue_record"
                " WHERE review_queue_entry.waiting = 0",
                (
                    entry,
                    ReviewReason.INDIVIDUAL_TO_CONFIRM.value,
                    at.stamp.isoformat(),
                    str(field),
                    str(at.record),
                ),
            )

    def _find_disagreement(self, field: FieldOfASequenceId) -> _Disagreement | None:
        correctors: set[PersonId] = set()
        newest: ArrivalKey | None = None
        for answer, author, stamp, kind, number in self._connection.execute(
            _CORRECTIONS, (str(field),)
        ).fetchall():
            arrival = _key(stamp, answer)
            met = self._judged_before(field, arrival)
            # An answer on a field that was not Final corrects nothing. The rule itself then
            # decides whether the field still waits for an expert (D-943).
            if met is None or met.state is not FieldState.FINAL:
                continue
            named = {str(value) for (value,) in self._connection.execute(_NAMED, (str(answer),))}
            agrees = (
                str(kind) == str(met.final_kind)
                and number == met.final_number
                and named == {str(value) for value in met.final_values}
            )
            if agrees:
                continue
            correctors.add(PersonId(uuid.UUID(str(author))))
            if newest is None or arrival_order(arrival) > arrival_order(newest):
                newest = arrival
        return None if newest is None else _Disagreement(frozenset(correctors), newest)

    def _nobody_may_answer(self, field: FieldOfASequenceId, at: ArrivalKey) -> bool:
        # An expert who answered the field, as an expert or as an annotator, is not offered it
        # again (D-914), and neither is one who passed it to nobody (D-941) or whom a restricted
        # field does not admit (UC-18 V5.2, D-955). PACHA names no field as missing an expert
        # where it cannot tell.
        if self._experts is None:
            return False
        answerers = [
            PersonId(uuid.UUID(str(row[0])))
            for row in self._connection.execute(_ANSWERERS, (str(field),))
        ]
        # The field's organisation, since an annotator who answered holds no grant to read it from.
        asked, organisation = self._connection.execute(_OBSERVATION_FIELD, (str(field),)).fetchone()
        on_hand = experts_who_may_see(
            self._experts,
            OrganisationId(uuid.UUID(str(organisation))),
            readers_in_force(self._connection, ObservationFieldId(uuid.UUID(str(asked)))),
            at,
        )
        return not on_hand.who_may_answer(answerers, passed_to_nobody(self._connection, field))


def _key(stamp: object, record: object) -> ArrivalKey:
    return ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record))))
