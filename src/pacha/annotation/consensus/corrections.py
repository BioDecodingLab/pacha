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
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Final

from pacha.annotation.consensus.experts import ExpertsInForce, experts_who_may_see
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.named_species import NAMES_ANOTHER_SPECIES
from pacha.annotation.consensus.restricted import readers_in_force
from pacha.annotation.consensus.review_queue import entry_identifier
from pacha.annotation.consensus.rule import EXPERT_ROLES, arrival_order
from pacha.annotation.doubt_reads import passed_to_nobody
from pacha.annotation.field_records import listed_by_arrivals
from pacha.shared_kernel.enumerations import FieldState, ReviewReason
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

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


# An answer that names an individual of a species its animal left gives no vote (D-865), so every
# read below leaves it out: it corrects nothing, checks nothing and bars nobody from answering. A
# late answer counts from the decision that counted it, and corrects or checks from there (CE-7).
_COUNTS: Final = f" AND a.counted = 1 AND NOT {NAMES_ANOTHER_SPECIES}"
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
# The species on which the animal is Final, for an individual field that is not Final and holds an
# answer naming an individual of another species. Each comes with the mark of its row.
_TO_CONFIRM: Final = (
    "SELECT DISTINCT v.field_value, sp.identified_individually FROM field_of_a_sequence f"
    # The «+» keeps SQLite on the sequence's index: the trackless rows of a library are many.
    " JOIN field_of_a_sequence s ON s.sequence = f.sequence AND +s.track IS f.track"
    " JOIN observation_field so ON so.id = s.field AND so.kind = 'species'"
    " JOIN field_of_a_sequence_final_values v ON v.field_of_a_sequence = s.id"
    " JOIN species sp ON sp.id = v.field_value"
    " JOIN observation o ON o.field_of_a_sequence = f.id"
    " JOIN answer a ON a.id = o.id AND a.counted = 1"
    " JOIN individual i ON i.id = o.named_individual AND i.species <> v.field_value"
    " WHERE f.id = ? AND f.state <> 'Final'"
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
    """Keeps the wait of the corrections that disagree, after the rule judged their field.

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

    def keep(self, fields: Iterable[FieldOfASequenceId], at: ArrivalKey | None) -> None:
        """Write the wait of each field's newest correction that disagrees, if any.

        Call it once the rule judged every field that a record touched and the queue kept the
        rule's own entries, since the wait replaces the entry «answers disagree» of the rule or
        adds it.

        Args:
            fields: The fields of a sequence whose waits the record may move.
            at: The arrival of the record that changed the fields or the experts, which no
                correction in the file is later than, or None while that record waits.
        """
        listed = json.dumps([str(field) for field in fields])
        for row, names_individual, holds_correction in self._connection.execute(
            _TO_KEEP, (listed,)
        ).fetchall():
            field = FieldOfASequenceId(uuid.UUID(str(row)))
            if names_individual:
                self._keep_individual(field, at)
            if holds_correction:
                self._keep_correction(field, at)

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

    def _keep_individual(self, field: FieldOfASequenceId, at: ArrivalKey | None) -> None:
        # A species corrected to one that is identified individually asks only the individual
        # again, as an individual to confirm, while the field is not Final (UC-18 V4, D-865).
        entry = str(entry_identifier(field, ReviewReason.INDIVIDUAL_TO_CONFIRM))
        if not self._names_an_unconfirmed_individual(field):
            self._connection.execute(
                "UPDATE review_queue_entry SET waiting = 0 WHERE id = ?", (entry,)
            )
        elif at is not None:
            self._connection.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
                " field_of_a_sequence, entered_queue_record) VALUES (?, ?, ?, 1, NULL, ?, ?)"
                " ON CONFLICT (id) DO UPDATE SET waiting = 1",
                (
                    entry,
                    ReviewReason.INDIVIDUAL_TO_CONFIRM.value,
                    at.stamp.isoformat(),
                    str(field),
                    str(at.record),
                ),
            )

    def _names_an_unconfirmed_individual(self, field: FieldOfASequenceId) -> bool:
        # The mark counts once its record arrived, so every computer keeps the same entry (D-370,
        # D-1091). The row answers only for a species that no record versioned.
        for species, row_mark in self._connection.execute(_TO_CONFIRM, (str(field),)).fetchall():
            arrived = listed_by_arrivals(self._connection, uuid.UUID(str(species)))
            if bool(row_mark) if arrived is None else arrived:
                return True
        return False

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
