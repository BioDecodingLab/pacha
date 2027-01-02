"""The validation report: how often the consensus rule is right, measured on the random checks.

A share of the Final sequences goes to an expert at random (D-721), and the experts' check gives
the experts the same Final sequences (UC-47 V6). Nobody chose these sequences, so the figures
measured on them describe every Final field. A drawn field counts once it is Final with the value
that an expert gave blind after the draw, since that value is its reference (D-935). An expert who
read the others' answers first could follow them, so her answer never makes a reference. A field
that its sequence gained after the draw stays out, since no draw took it.

The report decides each of these fields again by four methods, with what PACHA knew when the
field became Final (D-740, ``pacha.annotation.consensus.replay``). A sequence is right when the
method gives the reference on each of its fields that count. Two species are compared at the
coarser of their ranks, as the calibration compares them, so a method that gives the genus of the
reference is right (D-293). Only a field that takes one value of a list enters, such as the
species, because the audit's models read no number and no set of values (D-739).

Example: experts checked 412 sequences drawn at random, and the rule gives their value on 399 of
them. The report gives 96.8%, from 95.1% to 98.5%, and marks that 412 is under the 1,000
sequences that validating the rule needs (D-272).
"""

import datetime as dt
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from functools import partial
from typing import Final

from pacha.annotation.checked_answers import confirms
from pacha.annotation.consensus.audit import (
    AUDITED_KINDS,
    agrees_with_final,
    ballots_on,
    decided_label,
    label_of,
)
from pacha.annotation.consensus.audit_models import Ballot, Label
from pacha.annotation.consensus.evidence import FieldEvidence
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.ranks import agrees_with, settled_lineage
from pacha.annotation.consensus.replay import (
    LEARNING_METHODS,
    Decision,
    FieldAsKnown,
    by_majority,
    by_model,
    by_the_rule,
)
from pacha.annotation.consensus.rule import EXPERT_ROLES, CountedAnswer, arrival_order
from pacha.annotation.consensus.taxa import Lineage, SpeciesList
from pacha.annotation.consensus.validation import (
    SURE,
    VALIDATION_SIZE,
    Score,
    agreement_with_others,
    share_of,
)
from pacha.annotation.domain import SequenceFacts, day_or_night
from pacha.annotation.experts_check import drawn_fields
from pacha.shared_kernel.dtos import (
    ConfirmationByKind,
    DetectorMiss,
    DetectorMisses,
    ExpertAgreement,
    IntervalMeasure,
    MethodFigures,
    MonthlyAccuracy,
    SpeciesRecall,
    ValidationReport,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    BoxKind,
    DayOrNight,
    FieldKind,
    FieldState,
    ReviewReason,
    ValidationMethod,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import ArrivalKey

_RANDOM_CHECKS: Final = (
    "SELECT q.field_of_a_sequence, q.first_drawn_at, q.first_drawn_record"
    " FROM review_queue_entry q JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence"
    " JOIN observation_field o ON o.id = f.field WHERE o.organisation = ? AND q.reason = ?"
)
_ANSWER_MARKS: Final = (
    "SELECT a.id, a.not_blind, a.accepted_proposal FROM answer a"
    " JOIN observation o ON o.id = a.id WHERE o.field_of_a_sequence = ?"
)
_FIELDS_ASKING: Final = "SELECT id FROM field_of_a_sequence WHERE field = ? ORDER BY id"
_DETECTIONS: Final = (
    "SELECT MAX(b.score) FROM bounding_box b JOIN track t ON t.id = b.track"
    " WHERE t.sequence = ? AND b.kind = ?"
)
_SCIENTIFIC_NAME: Final = "SELECT scientific_name FROM species WHERE id = ?"


@dataclass(frozen=True)
class _Marks:
    """What the file marks on the answers of one field.

    Attributes:
        read_others: The answers whose author had seen the others' answers.
        accepted: The answers that accepted a model's proposal.
    """

    read_others: frozenset[ObservationId]
    accepted: frozenset[ObservationId]


@dataclass(frozen=True)
class _CheckedField:  # pylint: disable=too-many-instance-attributes  # One per fact of the field.
    """A field that experts checked at random, with its reference.

    Attributes:
        field: The field of the sequence.
        evidence: Everything that the file holds for it.
        draw: The arrival that drew it, the earliest when several did.
        known: What PACHA held when the field became Final, under the version in force now.
        instant: The arrival at which it became Final.
        final: The judgement of everything that the file holds, which an expert confirmed.
        reference: The value of that judgement.
        accepted: The answers that accepted a model's proposal.
    """

    field: FieldOfASequenceId
    evidence: FieldEvidence
    draw: ArrivalKey
    known: FieldEvidence
    instant: ArrivalKey
    final: FieldJudgement
    reference: Label
    accepted: frozenset[ObservationId]

    @property
    def sequence(self) -> SequenceId:
        """Its sequence, the unit that every figure counts."""
        return self.evidence.place.sequence

    @property
    def shows_animal(self) -> bool:
        """Whether it asks the type of observation and its reference is an animal."""
        animal = self.evidence.shape.animal_value
        return animal is not None and self.reference == animal

    @property
    def names_species(self) -> bool:
        """Whether it asks the species and its reference is a species."""
        species = self.evidence.shape.kind is FieldKind.SPECIES
        return species and not isinstance(self.reference, AnswerKind)

    @property
    def votes(self) -> tuple[Ballot, ...]:
        """The votes that PACHA held when it became Final."""
        return tuple(ballots_on(self.field, self.known.answers))

    @property
    def month(self) -> dt.date:
        """The first day of the month of its draw, in UTC."""
        return self.draw.stamp.astimezone(dt.UTC).date().replace(day=1)

    @property
    def strict_only_by_a_named_species(self) -> bool:
        """Whether it goes to the experts for a sensitive species that it does not show (D-948)."""
        sensitive = self.known.versions.first.sensitive_values
        named = any(
            not given.values.isdisjoint(sensitive) for given in self.known.current_answers()
        )
        return self.names_species and named and self.reference not in sensitive

    def is_said_by(self, given: CountedAnswer) -> bool:
        """Tell whether an answer gives the reference, a species as far as both go (D-293).

        Args:
            given: The answer.

        Returns:
            True when it does.
        """
        return agrees_with_final(self.evidence.shape, label_of(given), self.final)

    def is_decided_by(self, decision: Decision) -> bool:
        """Tell whether a method's decision gives the reference, a species as far as both go.

        Args:
            decision: The decision.

        Returns:
            True when it does; False when the method decided nothing.
        """
        if decision.label is not None:
            return agrees_with_final(self.evidence.shape, decision.label, self.final)
        # The rule may have decided a genus that the list holds no value of, and an expert then
        # named one species of it (D-293).
        ranks = self.final.final_ranks
        return bool(decision.final_ranks and ranks) and agrees_with(
            settled_lineage(decision.final_ranks), ranks
        )


type _Decisions = Mapping[FieldOfASequenceId, Decision]


class ValidationReports:
    """Replays the sequences that experts checked at random and measures each method on them."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        facts_of: Callable[[Collection[SequenceId]], Mapping[SequenceId, SequenceFacts]],
        threshold: float,
    ) -> None:
        """Keep the module's own file, the reader of the sequences' facts and the threshold.

        Args:
            connection: The connection to Annotation's own file.
            facts_of: Gives the facts of sequences, which Media and the Field register own.
            threshold: The detection threshold in force, from 0 to 1 (D-965).
        """
        self._connection = connection
        self._facts_of = facts_of
        self._threshold = threshold
        self._states = FieldStates(connection)

    def report(self, organisation: OrganisationId) -> ValidationReport:
        """Give the report of an organisation.

        Args:
            organisation: The organisation, whose rule in force decides each field.

        Returns:
            The report; before any random check it holds no method and no share.
        """
        checked = self._checked(organisation)
        sequences = {each.sequence for each in checked}
        decisions = self._decisions(checked)
        species = [each for each in checked if each.names_species]
        return ValidationReport(
            sequences=len(sequences),
            below_validation_size=len(sequences) < VALIDATION_SIZE,
            methods=tuple(
                self._figures(method, checked, decided) for method, decided in decisions.items()
            )
            if checked
            else (),
            months=tuple(_months(checked, decisions)),
            expert_agreement=tuple(self._agreement(organisation)),
            confirmation_by_kind=ConfirmationByKind(
                accepted_proposal=_confirmed(species, accepted=True),
                chosen_by_people=_confirmed(species, accepted=False),
            ),
            detector_misses=self._detector_misses(
                {each.sequence for each in checked if each.shows_animal}
            ),
            strict_rule_fields=sum(each.strict_only_by_a_named_species for each in species),
        )

    def _checked(self, organisation: OrganisationId) -> list[_CheckedField]:
        found = (
            self._checked_field(field, draw) for field, draw in self._draws(organisation).items()
        )
        return [each for each in found if each is not None]

    def _draws(self, organisation: OrganisationId) -> dict[FieldOfASequenceId, ArrivalKey]:
        # The earliest draw rules: from it on, an expert may answer the field blind. A later draw
        # of the same field would hide an error that the first one found (UC-47 V2, D-740).
        draws = self._draws_of_checks(organisation)
        for row, stamp, record in self._connection.execute(
            _RANDOM_CHECKS, (str(organisation), ReviewReason.RANDOM_CHECK.value)
        ):
            field = FieldOfASequenceId(uuid.UUID(str(row)))
            first = ArrivalKey(
                dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record)))
            )
            draws[field] = min(draws.get(field, first), first, key=arrival_order)
        return draws

    def _draws_of_checks(
        self, organisation: OrganisationId
    ) -> dict[FieldOfASequenceId, ArrivalKey]:
        # The first experts' check that drew each field.
        draws: dict[FieldOfASequenceId, ArrivalKey] = {}
        for check in drawn_fields(self._connection, organisation):
            for field in check.fields:
                draws.setdefault(field, check.start)
        return draws

    def _checked_field(self, field: FieldOfASequenceId, draw: ArrivalKey) -> _CheckedField | None:
        evidence = self._states.evidence(field)
        if evidence is None or not _takes_one_value(evidence):
            return None
        now = evidence.judged()
        if now.state is not FieldState.FINAL:
            return None
        reference = decided_label(now)
        # A field Final as unknown has no value to be right about (D-241). A species field may be
        # Final at a genus that the list holds no value of, and the recall of each species then has
        # no name to show it under, so the field stays out as it stays out of the audit (D-293).
        if reference is None or reference is AnswerKind.UNKNOWN:
            return None
        marks = self._marks(field)
        tolerance_share = evidence.versions.newest().rule.count_tolerance_share
        if not any(
            confirms(given, evidence.shape, now, tolerance_share)
            for given in _blind_checks(evidence, marks, draw)
        ):
            return None
        # Every drawn field was Final at its draw, and one that had left Final before then counts
        # from its last Final moment. A field that only the waiver of an absent expert made Final
        # shows no such moment here, since the report judges without the experts on hand, so the
        # methods read what PACHA knew at the draw (D-273).
        instant = evidence.until(draw).judged().history.final_since or draw
        return _CheckedField(
            field=field,
            evidence=evidence,
            draw=draw,
            known=self._states.as_known(evidence, instant),
            instant=instant,
            final=now,
            reference=reference,
            accepted=marks.accepted,
        )

    def _marks(self, field: FieldOfASequenceId) -> _Marks:
        rows = self._connection.execute(_ANSWER_MARKS, (str(field),)).fetchall()
        return _Marks(
            read_others=frozenset(
                ObservationId(uuid.UUID(str(answer))) for answer, read, _ in rows if read
            ),
            accepted=frozenset(
                ObservationId(uuid.UUID(str(answer))) for answer, _, accepted in rows if accepted
            ),
        )

    def _decisions(self, checked: list[_CheckedField]) -> dict[ValidationMethod, _Decisions]:
        decisions: dict[ValidationMethod, _Decisions] = {
            ValidationMethod.RULE_IN_USE: {
                each.field: by_the_rule(each.known.judged()) for each in checked
            },
            ValidationMethod.PLAIN_MAJORITY: {
                each.field: by_majority(each.votes) for each in checked
            },
        }
        # A model learns each observation field apart, since a person may know the species well
        # and the life stage badly (D-739).
        asked: dict[ObservationFieldId, list[FieldAsKnown]] = defaultdict(list)
        for each in checked:
            asked[each.evidence.place.observation_field].append(
                FieldAsKnown(each.field, each.instant, each.votes)
            )
        learned: dict[ValidationMethod, dict[FieldOfASequenceId, Decision]] = {
            method: {} for method in LEARNING_METHODS
        }
        for observation_field, fields in asked.items():
            every = self._evidence_on(observation_field)
            arrivals = [given.arrival for each in every.values() for given in each.answers]
            for method, model in LEARNING_METHODS.items():
                learned[method].update(by_model(model, fields, arrivals, partial(_taught, every)))
        return decisions | learned

    def _evidence_on(
        self, observation_field: ObservationFieldId
    ) -> dict[FieldOfASequenceId, FieldEvidence]:
        found: dict[FieldOfASequenceId, FieldEvidence] = {}
        for (row,) in self._connection.execute(
            _FIELDS_ASKING, (str(observation_field),)
        ).fetchall():
            field = FieldOfASequenceId(uuid.UUID(str(row)))
            evidence = self._states.evidence(field)
            if evidence is not None:
                found[field] = evidence
        return found

    def _figures(
        self, method: ValidationMethod, checked: list[_CheckedField], decided: _Decisions
    ) -> MethodFigures:
        accuracy = share_of(_sequences_right(checked, decided), f"accuracy|{method.value}")
        assert accuracy is not None  # noqa: S101  # nosec B101  # The caller gives a field.
        missed = {
            each.sequence
            for each in checked
            if each.shows_animal and not each.is_decided_by(decided[each.field])
        }
        sure = [each for each in checked if decided[each.field].sureness >= SURE]
        right = sum(each.is_decided_by(decided[each.field]) for each in sure)
        return MethodFigures(
            method=method,
            accuracy=accuracy,
            recall_per_species=tuple(self._recalls(method, checked, decided)),
            missed_animals=len(missed),
            answers_per_final_field=_answers_per_field(method, checked),
            confidence_fit=right / len(sure) if sure else None,
        )

    def _recalls(
        self, method: ValidationMethod, checked: Iterable[_CheckedField], decided: _Decisions
    ) -> Iterable[SpeciesRecall]:
        by_species: dict[str, list[_CheckedField]] = defaultdict(list)
        for each in checked:
            if each.names_species:
                by_species[
                    self._scientific_name(FieldValueId(uuid.UUID(str(each.reference))))
                ].append(each)
        for name, fields in sorted(by_species.items()):
            recall = share_of(_sequences_right(fields, decided), f"recall|{method.value}|{name}")
            assert recall is not None  # noqa: S101  # nosec B101  # Each species has a field.
            yield SpeciesRecall(species=name, recall=recall)

    def _scientific_name(self, species: FieldValueId) -> str:
        (name,) = self._connection.execute(_SCIENTIFIC_NAME, (str(species),)).fetchone()
        return str(name)

    def _agreement(self, organisation: OrganisationId) -> Iterable[ExpertAgreement]:
        # Only the experts' check gives several experts the same fields, so a random check, which
        # goes to one expert, compares nobody (D-742).
        answers: dict[SequenceId, list[Mapping[PersonId, Label]]] = defaultdict(list)
        lineages: dict[FieldValueId, Lineage] = {}
        for field, draw in self._draws_of_checks(organisation).items():
            evidence = self._states.evidence(field)
            if evidence is None or not _takes_one_value(evidence):
                continue
            if evidence.shape.species is not None:
                lineages.update(evidence.shape.species.lineages)
            given = _blind_checks(evidence, self._marks(field), draw)
            answers[evidence.place.sequence].append({one.author: label_of(one) for one in given})
        for expert, scores in sorted(
            agreement_with_others(answers, SpeciesList(lineages)).items(),
            key=lambda e: str(e[0]),
        ):
            share = share_of(scores, f"agreement|{expert}")
            assert share is not None  # noqa: S101  # nosec B101  # She was compared once at least.
            yield ExpertAgreement(
                expert=expert,
                agreed=sum(right for right, _ in scores),
                compared=len(scores),
                agreement=share,
            )

    def _detector_misses(self, animals: Collection[SequenceId]) -> DetectorMisses:
        misses = {DayOrNight.DAY: [0, 0], DayOrNight.NIGHT: [0, 0]}
        facts = self._facts_of(animals) if animals else {}
        for sequence in animals:
            known = facts.get(sequence)
            (best,) = self._connection.execute(
                _DETECTIONS, (str(sequence), BoxKind.DETECTED.value)
            ).fetchone()
            # A sequence that no detector ran on says nothing of the detector, and one without a
            # recoverable time belongs to neither class (D-981).
            if known is None or (known.confidence is None and best is None):
                continue
            taken = day_or_night(known)
            if taken is None:
                continue
            misses[taken][1] += 1
            misses[taken][0] += best is None or float(best) < self._threshold
        by_day, at_night = misses[DayOrNight.DAY], misses[DayOrNight.NIGHT]
        return DetectorMisses(
            by_day=DetectorMiss(missed=by_day[0], animal_sequences=by_day[1]),
            at_night=DetectorMiss(missed=at_night[0], animal_sequences=at_night[1]),
            threshold=self._threshold,
        )


def _takes_one_value(evidence: FieldEvidence) -> bool:
    return evidence.shape.kind in AUDITED_KINDS and not evidence.shape.several_values


def _blind_checks(evidence: FieldEvidence, marks: _Marks, draw: ArrivalKey) -> list[CountedAnswer]:
    return [
        given
        for given in evidence.current_answers()
        if given.role in EXPERT_ROLES
        and given.answer not in marks.read_others
        and arrival_order(given.arrival) > arrival_order(draw)
    ]


def _taught(
    every: Mapping[FieldOfASequenceId, FieldEvidence],
    instant: ArrivalKey,
) -> list[Ballot]:
    return [
        ballot
        for field, evidence in every.items()
        for ballot in ballots_on(field, evidence.until(instant).answers)
    ]


def _sequences_right(fields: Iterable[_CheckedField], decided: _Decisions) -> list[Score]:
    right: dict[SequenceId, bool] = {}
    for each in fields:
        gives = each.is_decided_by(decided[each.field])
        right[each.sequence] = right.get(each.sequence, True) and gives
    return [(int(gives), 1) for gives in right.values()]


def _months(
    checked: Iterable[_CheckedField], decisions: Mapping[ValidationMethod, _Decisions]
) -> Iterable[MonthlyAccuracy]:
    by_month: dict[dt.date, list[_CheckedField]] = defaultdict(list)
    for each in checked:
        by_month[each.month].append(each)
    for month, fields in sorted(by_month.items()):
        for method, decided in decisions.items():
            accuracy = share_of(_sequences_right(fields, decided), f"{month}|{method.value}")
            assert accuracy is not None  # noqa: S101  # nosec B101  # Each month has a field.
            yield MonthlyAccuracy(month=month, method=method, accuracy=accuracy)


def _confirmed(species: Iterable[_CheckedField], *, accepted: bool) -> IntervalMeasure | None:
    # The report asks whether people who accept a model's proposal check it, so it compares their
    # answers with those of people who chose the species themselves (D-783). An answer of unknown
    # or not visible names no species, so it belongs to neither group.
    scores: dict[SequenceId, list[int]] = defaultdict(lambda: [0, 0])
    for each in species:
        for given in each.evidence.current_answers():
            if given.role in EXPERT_ROLES or given.kind is not AnswerKind.VALUE:
                continue
            if (given.answer in each.accepted) is not accepted:
                continue
            scores[each.sequence][0] += each.is_said_by(given)
            scores[each.sequence][1] += 1
    return share_of(((right, held) for right, held in scores.values()), f"confirmed|{accepted}")


def _answers_per_field(method: ValidationMethod, checked: Collection[_CheckedField]) -> int:
    # The rule in force may make a field Final sooner than the version of that day did, so it
    # counts the answers that it needed; the other methods decide with every answer known. The
    # vote reads the newest answer of each person, so an answer that its author replaced was never
    # needed (D-241).
    spent = 0
    for each in checked:
        needed = each.known
        if method is ValidationMethod.RULE_IN_USE:
            final_since = needed.judged().history.final_since
            needed = needed if final_since is None else needed.until(final_since)
        spent += len(needed.current_answers())
    return round(spent / len(checked))
