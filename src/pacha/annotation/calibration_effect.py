"""What a calibration changes: the fields' states, the people's values and the audit's findings.

Before a coordinator accepts a calibration or returns to an earlier one, PACHA shows the fields
that would become Final or stop being Final (UC-47 main.2, V5.1). PACHA judges every field of the
organisation twice for each of these two previews: once as things stand, and once as if the
calibration arrived last, since an accepted calibration judges every field again from its arrival
(D-731). Nothing is written.

A saved calibration keeps no list of the fields it changed. PACHA judges each field with what had
arrived just before the calibration and again with the calibration itself, so the difference is
the calibration's alone, whatever arrived later (UC-47 main.4, D-694).

Example: three annotators at the starting value of 0.80 agree on «deer», so the field leads by
4.158883 points and is Final, since the ordinary target of 95% asks 2.944439. A calibration that
sets each of them at 0.72 takes the lead to 2.833386, so the field would stop being Final.
"""

import datetime as dt
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Final, TypedDict

from pacha.annotation.calibration_records import CalibrationReads, CountedCalibration
from pacha.annotation.checked_answers import LearnedCalibration, expert_confirms
from pacha.annotation.consensus.audit import AuditedField, AuditSentence, audit
from pacha.annotation.consensus.audit_models import PeerGroup
from pacha.annotation.consensus.calibrated import LAST_RECORD, ProposedCalibration
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.finality import sureness
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.rule import EXPERT_ROLES, FieldShape
from pacha.annotation.defaults import RuleValues
from pacha.annotation.domain import CalibrationValues
from pacha.shared_kernel.dtos import (
    ArrivalSummary,
    AuditFinding,
    FieldChange,
    FieldReliability,
    GroupReliability,
    ValueChange,
)
from pacha.shared_kernel.enumerations import AuditModel, CalibratedValue, FieldState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    RecordId,
    SpeciesGroupId,
)
from pacha.shared_kernel.values import ArrivalKey

FIELDS_OF_ORGANISATION: Final = (
    "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " WHERE o.organisation = ? ORDER BY f.id"
)

# An organisation keeps few audits, and the audit of a calibration lists only the fields above
# its line, so one statement reads them whole.
_DISAGREEMENTS: Final = (
    "SELECT field_of_a_sequence, found_by, confidence, preferred_value FROM audit_disagreement"
    " WHERE audit = ? ORDER BY field_of_a_sequence"
)


@dataclass(frozen=True)
class StateChanges:
    """The fields whose state a calibration changes.

    Attributes:
        becoming_final: The fields that become Final.
        leaving_final: The fields that stop being Final, which go back for more answers.
    """

    becoming_final: tuple[FieldChange, ...]
    leaving_final: tuple[FieldChange, ...]


@dataclass(frozen=True)
class StartingValues:
    """What a person's answers weigh while no calibration learned her value (UC-37, D-711).

    Attributes:
        annotator: An annotator's starting reliability.
        expert: An expert's or a specialist's.
        peers: The role group of each person: that of most of her checked answers, or of all
            her answers while no expert has checked one, or of the role that she holds while she
            has no answer.
    """

    annotator: float
    expert: float
    peers: Mapping[PersonId, PeerGroup]

    def of(self, person: PersonId) -> float:
        """Give the starting reliability of a person's role.

        Args:
            person: The person; one whom ``peers`` does not name counts as an annotator.

        Returns:
            The reliability.
        """
        return self.expert if self.peers.get(person) is PeerGroup.EXPERTS else self.annotator


class CalibrationEffects:
    """Judges the fields of an organisation with a calibration and without it."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection
        self._states = FieldStates(connection)

    def of_proposed(
        self, organisation: OrganisationId, proposed: ProposedCalibration, rule: RuleValues
    ) -> StateChanges:
        """Give the fields whose state a calibration that nobody signed would change.

        Args:
            organisation: The organisation whose rule it would calibrate.
            proposed: The calibration.
            rule: The values of the rule in force, whose targets each field must reach.

        Returns:
            The fields that would become Final and those that would stop being Final.
        """
        under = FieldStates(self._connection, proposed=proposed)
        changed: list[tuple[FieldOfASequenceId, FieldJudgement]] = []
        for field in self._fields(organisation):
            # Both judgements read the same answers, and neither reads the experts on hand, so only
            # the calibration tells them apart.
            before, after = self._states.judgement(field), under.judgement(field)
            if before is None or after is None or _is_final(before) == _is_final(after):
                continue
            changed.append((field, after))
        return self._changes(organisation, changed, rule, left_out=None)

    def of_saved(
        self, organisation: OrganisationId, saved: CountedCalibration, rule: RuleValues
    ) -> StateChanges:
        """Give the fields whose state the counted calibration changed when it arrived.

        Args:
            organisation: The organisation whose rule it calibrates.
            saved: The calibration.
            rule: The values of the rule version under which it was computed.

        Returns:
            The fields that became Final and those that stopped being Final.
        """
        changed: list[tuple[FieldOfASequenceId, FieldJudgement]] = []
        for field in self._fields(organisation):
            evidence = self._states.evidence(field)
            if evidence is None:
                continue
            before = evidence.before(saved.arrival).judged()
            after = evidence.until(saved.arrival).judged()
            if _is_final(before) != _is_final(after):
                changed.append((field, after))
        return self._changes(organisation, changed, rule, left_out=saved.arrival)

    def audited(self, organisation: OrganisationId, line: float) -> tuple[AuditFinding, ...]:
        """Check the fields that are Final now with the audit's two models (D-739).

        Args:
            organisation: The organisation.
            line: How sure a model must be of another value for the audit to list a field.

        Returns:
            One finding for each listed field, with its surest model.
        """
        asked: dict[ObservationFieldId, list[AuditedField]] = defaultdict(list)
        shapes: dict[ObservationFieldId, FieldShape] = {}
        for field in self._fields(organisation):
            evidence = self._states.evidence(field)
            if evidence is None:
                continue
            place = evidence.place
            asked[place.observation_field].append(
                AuditedField(field, evidence.answers, evidence.judged())
            )
            shapes[place.observation_field] = evidence.shape
        # The models compare the answers of one observation field at a time, since a person may
        # know the species well and the life stage badly.
        return tuple(
            AuditFinding(
                field=found.field_of_a_sequence,
                sentence=found.sentence.value,
                found_by=found.surest.found_by,
                confidence=found.surest.confidence,
                preferred_value=found.surest.preferred_value,
            )
            for observation_field, fields in asked.items()
            for found in audit(shapes[observation_field], fields, line)
        )

    def _fields(self, organisation: OrganisationId) -> list[FieldOfASequenceId]:
        rows = self._connection.execute(FIELDS_OF_ORGANISATION, (str(organisation),))
        return [FieldOfASequenceId(uuid.UUID(str(row))) for (row,) in rows]

    def _changes(
        self,
        organisation: OrganisationId,
        changed: Iterable[tuple[FieldOfASequenceId, FieldJudgement]],
        rule: RuleValues,
        *,
        left_out: ArrivalKey | None,
    ) -> StateChanges:
        # The calibration that made these changes arrived at left_out, so it is no earlier one.
        earlier = [
            each.arrival
            for each in CalibrationReads(self._connection).history(organisation)
            if each.arrival != left_out
        ]
        becoming: list[FieldChange] = []
        leaving: list[FieldChange] = []
        for field, after in changed:
            # A field that names a sensitive species asks the sensitive target, every other field
            # the ordinary one (D-741, D-948).
            change = FieldChange(
                field=field,
                sureness=sureness(after.lead),
                asked=rule.sensitive_target
                if after.names_sensitive_species
                else rule.ordinary_target,
                earlier_changes=self._earlier_changes(field, earlier),
            )
            (becoming if _is_final(after) else leaving).append(change)
        return StateChanges(tuple(becoming), tuple(leaving))

    def _earlier_changes(self, field: FieldOfASequenceId, arrivals: Iterable[ArrivalKey]) -> int:
        # A field that earlier calibrations already moved lies near the line, so the coordinator
        # sees how many of them changed it (D-935).
        evidence = self._states.evidence(field)
        assert evidence is not None  # noqa: S101  # nosec B101  # The caller judged this field.
        return sum(
            _is_final(evidence.before(arrival).judged())
            != _is_final(evidence.until(arrival).judged())
            for arrival in arrivals
        )


def _is_final(judgement: FieldJudgement) -> bool:
    return judgement.state is FieldState.FINAL


def saved_findings(
    connection: sqlite3.Connection, audit_record: RecordId | None
) -> tuple[AuditFinding, ...]:
    """Read the disagreements that an accepted audit put in the review queue (UC-47 main.4).

    Args:
        connection: The connection to Annotation's own file.
        audit_record: The audit, or None for a return, which carries none.

    Returns:
        One finding for each disagreement. The saved record names the surest model alone (A131),
        so every sentence is that of one model.
    """
    if audit_record is None:
        return ()
    return tuple(
        AuditFinding(
            field=FieldOfASequenceId(uuid.UUID(str(field))),
            sentence=AuditSentence.ONE_MODEL.value,
            found_by=AuditModel(str(found_by)),
            confidence=float(confidence),
            preferred_value=FieldValueId(uuid.UUID(str(value))),
        )
        for field, found_by, confidence, value in connection.execute(
            _DISAGREEMENTS, (str(audit_record),)
        )
    )


def proposed_calibration(
    identifier: CalibrationId, values: CalibrationValues, now: dt.datetime
) -> ProposedCalibration:
    """Put a calibration's values in the form that the judge reads.

    Args:
        identifier: The identifier of the calibration that nobody signed.
        values: Its values; empty ones leave every person at her role's starting value.
        now: The trusted time, at which it would arrive.

    Returns:
        The proposed calibration.
    """
    return ProposedCalibration(
        identifier,
        {(each.person, each.species_group): each.value for each in values.group_reliabilities},
        {(each.person, each.field): each.value for each in values.field_reliabilities},
        now,
    )


def reliability_rows(
    learned: LearnedCalibration, in_use: CalibrationValues, starting: StartingValues
) -> tuple[tuple[GroupReliability, ...], tuple[FieldReliability, ...]]:
    """Lay what the checked answers teach beside the values in use (UC-47 main.2, D-723).

    Args:
        learned: What the checked answers teach.
        in_use: The values of the calibration counted now; empty ones while none counts.
        starting: The value in use of a person whom that calibration does not name.

    Returns:
        One row for each person and species group, and one for each person and other field.
    """
    values = learned.values()
    groups = {(each.person, each.species_group): each.value for each in in_use.group_reliabilities}
    fields = {(each.person, each.field): each.value for each in in_use.field_reliabilities}
    return (
        tuple(
            GroupReliability(
                person=row.person,
                group=row.species_group,
                in_use=groups.get((row.person, row.species_group), starting.of(row.person)),
                **_learned_parts(learned, (row.person, row.species_group)),
            )
            for row in values.group_reliabilities
        ),
        tuple(
            FieldReliability(
                person=row.person,
                field=row.field,
                in_use=fields.get((row.person, row.field), starting.of(row.person)),
                **_learned_parts(learned, (row.person, row.field)),
            )
            for row in values.field_reliabilities
        ),
    )


class _LearnedParts(TypedDict):
    """The figures that a row of either table shows of one person's checked answers."""

    record: float
    reliability: float
    easy_score: float
    hard_score: float
    at_bound: bool


def _learned_parts(
    learned: LearnedCalibration, cell: tuple[PersonId, SpeciesGroupId | ObservationFieldId]
) -> _LearnedParts:
    checked, taught = learned.records[cell].total, learned.learned[cell]
    return {
        "record": checked.right / checked.checked,
        "reliability": taught.value,
        "easy_score": taught.easy_score,
        "hard_score": taught.hard_score,
        "at_bound": taught.at_bound,
    }


def value_changes(
    now: CalibrationValues, after: CalibrationValues, starting: StartingValues
) -> tuple[ValueChange, ...]:
    """Give each value that a return to other values would change (UC-47 V5.1).

    Args:
        now: The values of the calibration counted now.
        after: The values that she returns to.
        starting: The value of a person whom one of the two calibrations does not name.

    Returns:
        One change for each person's reliability on a species group or a field, then one for each
        box weight and behaviour-span weight, in the order of the people. A weight that only one
        of the two calibrations holds gives no change, since no starting weight exists.
    """
    changes = [
        *_reliability_changes(
            {(each.person, each.species_group): each.value for each in now.group_reliabilities},
            {(each.person, each.species_group): each.value for each in after.group_reliabilities},
            starting,
            _in_group,
        ),
        *_reliability_changes(
            {(each.person, each.field): each.value for each in now.field_reliabilities},
            {(each.person, each.field): each.value for each in after.field_reliabilities},
            starting,
            _on_field,
        ),
    ]
    earlier = {each.person: each for each in after.drawing_weights}
    for each in now.drawing_weights:
        back = earlier.get(each.person)
        if back is None:
            continue
        for value, held, returned in (
            (CalibratedValue.BOX_WEIGHT, each.box_weight, back.box_weight),
            (CalibratedValue.BEHAVIOUR_SPAN_WEIGHT, each.span_weight, back.span_weight),
        ):
            if held != returned:
                changes.append(
                    ValueChange(person=each.person, value=value, now=held, after=returned)
                )
    return tuple(changes)


def _reliability_changes[Cell: (SpeciesGroupId, ObservationFieldId)](
    now: Mapping[tuple[PersonId, Cell], float],
    after: Mapping[tuple[PersonId, Cell], float],
    starting: StartingValues,
    change: Callable[[PersonId, Cell, float, float], ValueChange],
) -> Iterable[ValueChange]:
    for person, cell in sorted(now.keys() | after.keys(), key=str):
        role_value = starting.of(person)
        held = now.get((person, cell), role_value)
        returned = after.get((person, cell), role_value)
        if held != returned:
            yield change(person, cell, held, returned)


def _in_group(person: PersonId, group: SpeciesGroupId, now: float, after: float) -> ValueChange:
    return ValueChange(
        person=person, value=CalibratedValue.RELIABILITY, now=now, after=after, group=group
    )


def _on_field(person: PersonId, field: ObservationFieldId, now: float, after: float) -> ValueChange:
    return ValueChange(
        person=person, value=CalibratedValue.RELIABILITY, now=now, after=after, field=field
    )


class ArrivalsSince:
    """Tells what arrived since PACHA first computed a calibration (UC-47 E5)."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection
        self._states = FieldStates(connection)

    def summary(self, organisation: OrganisationId, first: dt.datetime) -> ArrivalSummary:
        """Count the fields that experts confirmed or changed, and the other answers.

        A field is confirmed since when it teaches the calibration now and did not teach it then:
        it is Final, and an expert who had not read the others' answers is among those who agree.
        An answer that leaves the field as it was, such as an expert's who disagrees with a field
        that stays Final, counts with the others (UC-47 E5.1, D-744).

        Args:
            organisation: The organisation.
            first: When PACHA first computed the values.

        Returns:
            The fields confirmed since, the Final fields whose value an expert changed since, and
            every answer that arrived since but the experts' on those fields.
        """
        instant = ArrivalKey(first, LAST_RECORD)
        confirmed = changed = 0
        # One answer may bear on several fields, as an animal reported against a blank does (D-978).
        named: set[ObservationId] = set()
        for field in self._fields_answered_since(organisation, first):
            evidence = self._states.evidence(field)
            if evidence is None:
                continue
            known = evidence.until(instant)
            now, before = evidence.judged(), known.judged()
            read_others = self._answers_after_reading(field)
            by_experts = {
                given.answer
                for given in evidence.answers
                if given.role in EXPERT_ROLES and given not in known.answers
            }
            if by_experts and _is_final(before) and _outcome(before) != _outcome(now):
                changed += 1
            elif expert_confirms(evidence, now, read_others) and not expert_confirms(
                known, before, read_others
            ):
                confirmed += 1
            else:
                continue
            named |= by_experts
        arrived = CalibrationReads(self._connection).answers_since(organisation, first)
        return ArrivalSummary(
            expert_confirmed_fields=confirmed,
            changed_fields=changed,
            other_answers=arrived - len(named),
        )

    def _fields_answered_since(
        self, organisation: OrganisationId, first: dt.datetime
    ) -> list[FieldOfASequenceId]:
        rows = self._connection.execute(
            "SELECT DISTINCT o.field_of_a_sequence FROM observation o"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " JOIN observation_field k ON k.id = f.field"
            " WHERE k.organisation = ? AND o.arrived_at > ?",
            (str(organisation), to_column(first)),
        )
        return [FieldOfASequenceId(uuid.UUID(str(row))) for (row,) in rows]

    def _answers_after_reading(self, field: FieldOfASequenceId) -> frozenset[ObservationId]:
        rows = self._connection.execute(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence = ? AND a.not_blind = 1",
            (str(field),),
        )
        return frozenset(ObservationId(uuid.UUID(str(row))) for (row,) in rows)


def _outcome(judgement: FieldJudgement) -> tuple[object, ...]:
    # A field that left Final has no Final kind, so it differs from every Final outcome. The
    # settled rank tells two genera apart when the list holds no value of either (D-293).
    settled = judgement.final_ranks[:1]
    return judgement.final_kind, judgement.final_values, judgement.final_number, settled
