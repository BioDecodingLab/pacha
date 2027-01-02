"""The answers that experts checked, as Annotation's file holds them, and what they teach.

A field teaches the calibration once it is Final and a blind expert's answer agrees with its
Final value (UC-47 pre, D-744). Each other current answer on it is a checked answer of its
author: right when it agrees with the Final value, wrong otherwise. A field that takes several
values, such as the behaviour, is judged value by value, as the vote counts it, and never on a
value that joined the field's list after the answer (D-688, D-886). A species answer is compared
with the Final value at the coarser of their two ranks, since an answer counts at its own rank
and above (D-293). An answer marked not blind is never checked (D-744). An expert's own answer is
checked only where another expert agrees, so no expert checks herself. A field Final as unknown
teaches nothing (D-241), and nor does an individual field, whose answers name individuals and no
value of a list.

A field that reached the experts by escalation, or because it names a sensitive species, is a
hard field; every other field is easy, as the random checks draw them among the Final fields
(D-721, D-738). A species answer counts in the group of the species she named, and an answer
that names no group, such as a blank, in the group of the Final value (D-715). Any other answer
counts on its field. The module ``pacha.annotation.consensus.learning`` turns these counts into
reliabilities.
"""

import datetime as dt
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from typing import Final

from pacha.annotation.answering import COUNT_COLUMN
from pacha.annotation.consensus.audit_models import PeerGroup
from pacha.annotation.consensus.counts import count_reach, is_raised
from pacha.annotation.consensus.evidence import FieldEvidence
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.learning import (
    NO_CHECKS,
    RANGES,
    CellRecord,
    Learned,
    Pull,
    Tally,
    flagged_annotators,
    learn,
    role_pull,
)
from pacha.annotation.consensus.ranks import FinalRank, agrees_with
from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    CountedAnswer,
    FieldShape,
    ListedValue,
)
from pacha.annotation.consensus.species_list import read_species_list
from pacha.annotation.consensus.taxa import RANKS, SpeciesList, Taxon, reaches
from pacha.annotation.consensus.whole_answers import animals_of_species
from pacha.annotation.defaults import RuleValues
from pacha.annotation.domain import (
    CalibrationValues,
    FieldReliability,
    GroupReliability,
    ReliabilityParts,
    RoleAverage,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    FieldKind,
    FieldState,
    FinalKind,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    SpeciesGroupId,
    TrackId,
)

# Every counted answer in force that arrived, on every field of the organisation but the individual
# ones. The judge of the fields ended the answers that a newer one of their author replaced, a blank
# and the answers on the animals of its sequence included, so each field holds one answer of each
# person (D-241, D-744).
_ANSWERS: Final = (
    "SELECT o.id, o.field_of_a_sequence, a.classified_by, a.author_role, a.answer_kind,"
    " o.number_value, a.not_blind, o.classification_timestamp,"
    " CASE of.camtrap_column WHEN ? THEN f.track END"
    " FROM observation o JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " JOIN observation_field of ON of.id = f.field"
    " WHERE of.organisation = ? AND of.kind <> ? AND a.counted = 1 AND o.arrived_at IS NOT NULL"
    " AND a.state = ?"
)
_FIELDS: Final = (
    "SELECT f.id, f.field, of.kind, of.several_values, f.state, f.final_kind, f.final_number,"
    " f.names_sensitive_species,"
    " EXISTS (SELECT 1 FROM escalation_escalated_fields e WHERE e.field_of_a_sequence = f.id)"
    " FROM field_of_a_sequence f JOIN observation_field of ON of.id = f.field"
    " WHERE of.organisation = ? AND of.kind <> ?"
)
_VALUES: Final = (
    "SELECT v.observation, v.field_value FROM observation_values v"
    " JOIN observation o ON o.id = v.observation"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " JOIN observation_field of ON of.id = f.field WHERE of.organisation = ?"
)
_FINAL_VALUES: Final = (
    "SELECT fv.field_of_a_sequence, fv.field_value FROM field_of_a_sequence_final_values fv"
    " JOIN field_of_a_sequence f ON f.id = fv.field_of_a_sequence"
    " JOIN observation_field of ON of.id = f.field WHERE of.organisation = ?"
)
_FINAL_RANKS: Final = (
    "SELECT fr.field_of_a_sequence, fr.rank, fr.taxon, fr.field_value"
    " FROM field_of_a_sequence_final_ranks fr"
    " JOIN field_of_a_sequence f ON f.id = fr.field_of_a_sequence"
    " JOIN observation_field of ON of.id = f.field WHERE of.organisation = ?"
)
# A retired value stays in the list that the check reads, as it stays in the vote's list: the
# answers already given to it keep counting (UC-43 step 4, D-241).
_LISTED: Final = (
    "SELECT v.field, v.id, v.added_at FROM field_value v"
    " JOIN observation_field of ON of.id = v.field WHERE of.organisation = ?"
)
_GROUPS: Final = 'SELECT id, "group" FROM species WHERE "group" IS NOT NULL'
_PEERS_OF_ROLE: Final = {
    Role.ANNOTATOR.value: PeerGroup.ANNOTATORS,
    Role.EXPERT.value: PeerGroup.EXPERTS,
    Role.SPECIALIST.value: PeerGroup.EXPERTS,
}

type Cell = SpeciesGroupId | ObservationFieldId
"""A species group, for species answers, or a field, for every other answer (D-723)."""


@dataclass(frozen=True)
class _Verdict:
    """What an answer says, or what a Final field holds, as the check compares them.

    Attributes:
        kind: The kind of answer; a Final field's kind takes the same three texts.
        values: The values of the list that it names.
        number: The count that it gives, on a number field.
        raised_by_hand: Whether its author raised that count above the animals she answered,
            which lets it lie within the rule's tolerance (D-693, UC-02 E5).
    """

    kind: AnswerKind
    values: frozenset[FieldValueId]
    number: float | None
    raised_by_hand: bool = False

    def says(self, final: "_Verdict | None", tolerance_share: float) -> bool:
        """Tell whether it says what a Final field holds.

        Args:
            final: What the Final field holds, or None.
            tolerance_share: The share of the count by which a raised count may miss it.

        Returns:
            True when both give the same kind and values, and either the same count or, for a
            raised count, one within the tolerance.
        """
        if final is None or (self.kind, self.values) != (final.kind, final.values):
            return False
        if self.raised_by_hand and self.number is not None and final.number is not None:
            return abs(self.number - final.number) <= count_reach(tolerance_share, final.number)
        return self.number == final.number


@dataclass(frozen=True)
class _Answer:
    """One person's current answer on one field, as the learning reads it.

    Attributes:
        author: The person who gave it.
        peers: The role group of the role that it kept from its arrival (D-914).
        verdict: What it says.
        blind: Whether she gave it without seeing the others' answers (D-744).
        group: The species group of the species it names, if any.
        made_at: When she gave it, which decides the values it votes on (D-688).
    """

    author: PersonId
    peers: PeerGroup
    verdict: _Verdict
    blind: bool
    group: SpeciesGroupId | None
    made_at: dt.datetime


@dataclass(frozen=True)
class _Field:  # pylint: disable=too-many-instance-attributes  # One per fact of the field.
    """One field of a sequence, with what decides whether and how it teaches.

    Attributes:
        observation_field: The observation field that it asks.
        species: The species list of a species field, whose answers count in species groups;
            None for any other field.
        final_ranks: The ranks at which a species field is Final, the settled rank first; none
            for a field that is not Final as a value of the list.
        several_values: Whether it takes several values, which are judged one by one.
        final: Its Final verdict, or None when it teaches nothing.
        hard: Whether it reached the experts by escalation or names a sensitive species.
        final_group: The species group of its Final value, for a species answer without one.
        listed: Each value of its field's list, retired ones included, with the moment it
            joined the list.
    """

    observation_field: ObservationFieldId
    species: SpeciesList | None
    final_ranks: tuple[FinalRank, ...]
    several_values: bool
    final: _Verdict | None
    hard: bool
    final_group: SpeciesGroupId | None
    listed: tuple[ListedValue, ...]


@dataclass
class _Person:
    """One person's records while the reader walks the fields."""

    cells: dict[Cell, CellRecord] = field(default_factory=dict)
    roles: list[PeerGroup] = field(default_factory=list)
    answered: list[PeerGroup] = field(default_factory=list)

    def add(self, cell: Cell, worked: CellRecord) -> None:
        """Add her record on one field to her record on its group or field."""
        self.cells[cell] = self.cells.get(cell, CellRecord()) + worked

    def peers(self) -> PeerGroup:
        """Give the role group among which she is learned."""
        # A person whose checked answers carried both kinds of role is learned among the kind
        # that most of them carried, an expert's on a tie, since the vote weighs each answer by
        # the role it kept from its arrival (D-914). All her answers decide while no expert has
        # checked one, since her starting value still depends on her role (D-711).
        roles = self.roles or self.answered
        experts = roles.count(PeerGroup.EXPERTS)
        return PeerGroup.EXPERTS if experts * 2 >= len(roles) else PeerGroup.ANNOTATORS

    def whole(self) -> CellRecord:
        """Give her record on every group and field together, which the pull and the flag read."""
        return sum(self.cells.values(), CellRecord())


@dataclass(frozen=True)
class LearnedCalibration:
    """What the checked answers teach: each person's figures, the roles' pull and the flags.

    Attributes:
        records: Each person's record per species group or field.
        learned: Each person's learned reliability per species group or field.
        pulls: Each role's averages and strength (A123).
        flagged: The annotators who agree with the experts more often than chance explains.
        groups: The species groups, which tell a group's figure from a field's.
        peers: The role group of each person who answered: the one among which she is learned, or
            the one of most of her answers while no expert has checked any.
    """

    records: Mapping[tuple[PersonId, Cell], CellRecord]
    learned: Mapping[tuple[PersonId, Cell], Learned]
    pulls: Mapping[PeerGroup, Pull]
    flagged: frozenset[PersonId]
    groups: frozenset[SpeciesGroupId]
    peers: Mapping[PersonId, PeerGroup]

    @property
    def nothing_to_learn(self) -> bool:
        """Whether no expert has checked an answer yet (UC-47 E1)."""
        return not self.learned

    def values(self) -> CalibrationValues:
        """Give the reliabilities and the role averages that a calibration of these figures sets.

        Returns:
            The values, with no drawing weight and no model precision, which other parts learn.
        """
        groups: list[GroupReliability] = []
        fields: list[FieldReliability] = []
        for (person, cell), each in sorted(self.learned.items(), key=lambda item: str(item[0])):
            common: ReliabilityParts = {
                "person": person,
                "value": each.value,
                "easy_score": each.easy_score,
                "hard_score": each.hard_score,
                "at_bound": each.at_bound,
            }
            if cell in self.groups:
                groups.append(GroupReliability(**common, species_group=SpeciesGroupId(cell)))
            else:
                fields.append(FieldReliability(**common, field=ObservationFieldId(cell)))
        return CalibrationValues(
            group_reliabilities=tuple(groups),
            field_reliabilities=tuple(fields),
            role_averages=tuple(
                RoleAverage(
                    role=Role.EXPERT if peers is PeerGroup.EXPERTS else Role.ANNOTATOR,
                    average=pull.average,
                    easy_average=pull.easy_average,
                    hard_average=pull.hard_average,
                    pull_strength=pull.strength,
                )
                for peers, pull in sorted(self.pulls.items())
            ),
        )


def expert_confirms(
    evidence: FieldEvidence, judgement: FieldJudgement, read_others: Collection[ObservationId]
) -> bool:
    """Tell whether a field teaches the calibration, by the rule that ``CheckedAnswers`` learns by.

    Args:
        evidence: What the file holds for the field, whole or as it stood at an arrival.
        judgement: The judgement of that evidence.
        read_others: The answers whose author had seen the others' answers.

    Returns:
        True when the field is Final with a value, a number or not visible, and an expert who had
        not seen the others' answers is among those who agree (UC-47 pre, D-744).
    """
    if judgement.final_kind in (None, FinalKind.UNKNOWN):
        return False
    if evidence.shape.kind is FieldKind.INDIVIDUAL:
        return False
    return any(
        given.role in EXPERT_ROLES
        and given.answer not in read_others
        and confirms(
            given, evidence.shape, judgement, evidence.versions.newest().rule.count_tolerance_share
        )
        for given in evidence.current_answers()
    )


def confirms(
    given: CountedAnswer, shape: FieldShape, judgement: FieldJudgement, tolerance_share: float
) -> bool:
    """Tell whether an expert's answer confirms what a Final field holds.

    An expert who named only the genus confirms no species (UC-47 pre, D-293, D-744).

    Args:
        given: The expert's answer.
        shape: The observation field behind the field of the sequence.
        judgement: The judgement of the Final field.
        tolerance_share: The share of a count by which one raised by hand may miss it (D-693).

    Returns:
        True when both say the same and, on a species field, her answer reaches the settled rank.
    """
    return _confirms(
        _Verdict(given.kind, given.values, given.number, given.raised_by_hand),
        _verdict(judgement.final_kind, judgement.final_values, judgement.final_number),
        shape.species,
        judgement.final_ranks,
        tolerance_share,
    )


class CheckedAnswers:
    """Reads the checked answers of an organisation and learns from them."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def learn(self, organisation: OrganisationId, rule: RuleValues) -> LearnedCalibration:
        """Learn each person's reliability from the fields that experts confirmed.

        Args:
            organisation: The organisation.
            rule: The rule version in force, whose starting values each role starts from.

        Returns:
            What the checked answers teach.
        """
        group_of = {
            FieldValueId(uuid.UUID(str(value))): SpeciesGroupId(uuid.UUID(str(group)))
            for value, group in self._rows(_GROUPS)
        }
        fields = self._fields(organisation, group_of)
        people: dict[PersonId, _Person] = defaultdict(_Person)
        for field_id, answers in self._answers(organisation, group_of).items():
            _check(fields[field_id], answers, people, rule.count_tolerance_share)
        return self._learned(people, rule, frozenset(group_of.values()))

    @staticmethod
    def _learned(
        people: Mapping[PersonId, _Person], rule: RuleValues, groups: frozenset[SpeciesGroupId]
    ) -> LearnedCalibration:
        checked = {author: person for author, person in people.items() if person.roles}
        starting = {
            PeerGroup.ANNOTATORS: rule.annotator_starting_reliability,
            PeerGroup.EXPERTS: rule.expert_starting_reliability,
        }
        pulls = {
            peers: role_pull(
                (person.whole() for person in checked.values() if person.peers() is peers),
                starting[peers],
            )
            for peers in PeerGroup
        }
        records: dict[tuple[PersonId, Cell], CellRecord] = {}
        learned: dict[tuple[PersonId, Cell], Learned] = {}
        for author, person in checked.items():
            peers = person.peers()
            for cell, record in person.cells.items():
                if record.total.checked == 0:
                    continue
                records[(author, cell)] = record
                learned[(author, cell)] = learn(record, pulls[peers], RANGES[peers])
        annotators = {
            author: person.whole().total
            for author, person in checked.items()
            if person.peers() is PeerGroup.ANNOTATORS
        }
        return LearnedCalibration(
            records,
            learned,
            pulls,
            flagged_annotators(annotators),
            groups,
            {author: person.peers() for author, person in people.items()},
        )

    def _fields(  # pylint: disable=too-many-locals  # One name for each column that the step reads.
        self, organisation: OrganisationId, group_of: Mapping[FieldValueId, SpeciesGroupId]
    ) -> dict[FieldOfASequenceId, _Field]:
        finals: dict[FieldOfASequenceId, set[FieldValueId]] = defaultdict(set)
        for field_id, value in self._rows(_FINAL_VALUES, str(organisation)):
            finals[_field_of(field_id)].add(FieldValueId(uuid.UUID(str(value))))
        ranks = self._final_ranks(organisation)
        listed = self._listed(organisation)
        lists: dict[ObservationFieldId, SpeciesList] = {}
        found: dict[FieldOfASequenceId, _Field] = {}
        rows = self._rows(_FIELDS, str(organisation), FieldKind.INDIVIDUAL.value)
        for field_id, observation_field, kind, several, state, final_kind, *rest in rows:
            number, sensitive, escalated = rest
            the_field = _field_of(field_id)
            values = frozenset(finals[the_field])
            asked = ObservationFieldId(uuid.UUID(str(observation_field)))
            if kind == FieldKind.SPECIES.value and asked not in lists:
                lists[asked] = read_species_list(self._connection, asked)
            # Only a Final field teaches, and a field Final as unknown never does (D-241).
            teaches = state == FieldState.FINAL.value and final_kind != FinalKind.UNKNOWN.value
            found[the_field] = _Field(
                asked,
                species=lists.get(asked),
                final_ranks=ranks.get(the_field, ()),
                several_values=bool(several),
                final=_verdict(final_kind, values, number) if teaches else None,
                # A field that reached the experts by escalation, or that names a sensitive
                # species, is hard; every other confirmed field is easy (D-738).
                hard=bool(escalated) or bool(sensitive),
                final_group=_group(values, group_of),
                listed=listed.get(asked, ()),
            )
        return found

    def _final_ranks(
        self, organisation: OrganisationId
    ) -> dict[FieldOfASequenceId, tuple[FinalRank, ...]]:
        found: dict[FieldOfASequenceId, list[FinalRank]] = defaultdict(list)
        for field_id, rank, taxon, value in self._rows(_FINAL_RANKS, str(organisation)):
            found[_field_of(field_id)].append(
                FinalRank(
                    TaxonRank(str(rank)),
                    Taxon(str(taxon)),
                    None if value is None else FieldValueId(uuid.UUID(str(value))),
                )
            )
        return {
            the_field: tuple(sorted(ranks, key=lambda each: RANKS.index(each.rank)))
            for the_field, ranks in found.items()
        }

    def _listed(
        self, organisation: OrganisationId
    ) -> dict[ObservationFieldId, tuple[ListedValue, ...]]:
        listed: dict[ObservationFieldId, list[ListedValue]] = defaultdict(list)
        for observation_field, value, added_at in self._rows(_LISTED, str(organisation)):
            listed[ObservationFieldId(uuid.UUID(str(observation_field)))].append(
                ListedValue(FieldValueId(uuid.UUID(str(value))), _instant(added_at))
            )
        return {asked: tuple(values) for asked, values in listed.items()}

    def _answers(  # pylint: disable=too-many-locals  # One name for each column that the step reads.
        self, organisation: OrganisationId, group_of: Mapping[FieldValueId, SpeciesGroupId]
    ) -> dict[FieldOfASequenceId, list[_Answer]]:
        values: dict[str, set[FieldValueId]] = defaultdict(set)
        for answer, value in self._rows(_VALUES, str(organisation)):
            values[str(answer)].add(FieldValueId(uuid.UUID(str(value))))
        found: dict[tuple[FieldOfASequenceId, PersonId], _Answer] = {}
        rows = self._rows(
            _ANSWERS,
            COUNT_COLUMN,
            str(organisation),
            FieldKind.INDIVIDUAL.value,
            AnswerState.CURRENT.value,
        )
        # A count of one animal is never raised, so most organisations' answers need no second
        # read of the species.
        several = any(row[8] is not None and float(str(row[5] or 0)) > 1 for row in rows)
        animals = animals_of_species(self._connection, organisation) if several else {}
        for answer, field_id, author, role, kind, number, not_blind, made_at, on in rows:
            peers = _PEERS_OF_ROLE.get(str(role))
            # An answer keeps no role when its assignment was unknown at its arrival (D-914). Such
            # an answer names no role group to learn her among, so it teaches nothing.
            if peers is None:
                continue
            named = frozenset(values[str(answer)])
            person = PersonId(uuid.UUID(str(author)))
            found[_field_of(field_id), person] = _Answer(
                person,
                peers,
                replace(
                    _verdict(kind, named, number),
                    raised_by_hand=on is not None
                    and number is not None
                    and is_raised(
                        float(str(number)), animals.get((person, TrackId(uuid.UUID(str(on)))))
                    ),
                ),
                blind=not bool(not_blind),
                group=_group(named, group_of),
                made_at=_instant(made_at),
            )
        # The answers go in the order of their fields and authors, so the pull's sums add in one
        # order whatever order a computer's file returns its rows in, and a coordinator who
        # computes the calibration again on another computer sees the same figures (D-712).
        by_field: dict[FieldOfASequenceId, list[_Answer]] = defaultdict(list)
        for (field_id, _), given in sorted(found.items(), key=lambda item: str(item[0])):
            by_field[field_id].append(given)
        return by_field

    def _rows(self, statement: str, *parameters: str) -> list[tuple[object, ...]]:
        return self._connection.execute(statement, parameters).fetchall()


def _check(
    the_field: _Field,
    answers: list[_Answer],
    people: dict[PersonId, _Person],
    tolerance_share: float,
) -> None:
    # Count every current answer on one field into its author's record, with its checks when an
    # expert confirmed the field.
    final = the_field.final
    confirming = {
        answer.author
        for answer in answers
        if answer.peers is PeerGroup.EXPERTS
        and answer.blind
        and _confirms(
            answer.verdict, final, the_field.species, the_field.final_ranks, tolerance_share
        )
    }
    # A value takes part once a current answer names it, a not-blind answer's included, since
    # every counted answer votes; an answer names only values that its list already held (D-886).
    taking_part = frozenset(value for answer in answers for value in answer.verdict.values)
    for answer in answers:
        people[answer.author].answered.append(answer.peers)
        cell = _cell(the_field, answer)
        if cell is None:
            continue
        # An answer marked not blind is never checked, and an expert's answer is checked only
        # where another expert confirms the field, so no expert checks herself (D-744).
        checks = NO_CHECKS
        if answer.blind and confirming - {answer.author} and final is not None:
            checks = _judged(answer, final, the_field, taking_part, tolerance_share)
            people[answer.author].roles.append(answer.peers)
        people[answer.author].add(cell, _worked(checks, hard=the_field.hard))


def _cell(the_field: _Field, answer: _Answer) -> Cell | None:
    # A species answer counts in the group of the species she named, else in the Final value's
    # group; every other answer counts on its field (D-715, D-723).
    if the_field.species is None:
        return the_field.observation_field
    return answer.group or the_field.final_group


def _field_of(column: object) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(str(column)))


def _group(
    values: frozenset[FieldValueId], group_of: Mapping[FieldValueId, SpeciesGroupId]
) -> SpeciesGroupId | None:
    # A species answer names one species, so its group is that species' group; an answer that
    # names no species with a group, such as a blank, has none (D-715).
    return next((group_of[v] for v in sorted(values, key=str) if v in group_of), None)


def _instant(column: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(column))


def _verdict(kind: object, values: frozenset[FieldValueId], number: object) -> _Verdict:
    return _Verdict(AnswerKind(str(kind)), values, None if number is None else float(str(number)))


def _agrees(
    said: _Verdict,
    final: _Verdict | None,
    species: SpeciesList | None,
    final_ranks: tuple[FinalRank, ...],
    tolerance_share: float,
) -> bool:
    # A species answer agrees when it names the taxon of the Final field at the coarser of their
    # ranks: she who answered Leopardus was right about a Leopardus tigrinus (D-293). An answer
    # of not visible names no value, so it agrees with no taxon.
    if species is None or not final_ranks:
        return said.says(final, tolerance_share)
    return agrees_with(species.lineage_of(said.values), final_ranks)


def _confirms(
    said: _Verdict,
    final: _Verdict | None,
    species: SpeciesList | None,
    final_ranks: tuple[FinalRank, ...],
    tolerance_share: float,
) -> bool:
    # An expert who named only the genus confirms no species, so the annotators' species answers
    # stay unchecked until an expert answers at the settled rank or finer (UC-47 pre, D-744).
    if not _agrees(said, final, species, final_ranks, tolerance_share):
        return False
    if species is None or not final_ranks:
        return True
    return reaches(species.lineage_of(said.values).rank, final_ranks[0].rank)


def _judged(
    answer: _Answer,
    final: _Verdict,
    the_field: _Field,
    taking_part: frozenset[FieldValueId],
    tolerance_share: float,
) -> Tally:
    # A field that takes several values, such as the behaviour, is judged value by value when
    # both the answer and the Final field name values: each value that takes part is one check,
    # right when she named it present or absent as the Final field does (UC-47 step 2, D-688).
    # The vote gives an answer no vote on a value that joined the list after she gave it, so the
    # check skips that value too (D-886). Any other answer agrees when it gives the same kind,
    # the same values and the same number, so values named on a field Final as not visible, or
    # the reverse, make one wrong check.
    given = answer.verdict
    by_value = the_field.several_values and AnswerKind.VALUE == given.kind == final.kind
    if not by_value:
        agrees = _agrees(given, final, the_field.species, the_field.final_ranks, tolerance_share)
        return Tally(int(agrees), 1)
    judged = [
        listed.value
        for listed in the_field.listed
        if listed.value in taking_part and listed.added_at <= answer.made_at
    ]
    right = sum((value in given.values) == (value in final.values) for value in judged)
    return Tally(right, len(judged))


def _worked(checks: Tally, *, hard: bool) -> CellRecord:
    # One field she answered, with the checks of her answer on it, on the side of its kind.
    if hard:
        return CellRecord(hard=checks, hard_fields=1)
    return CellRecord(easy=checks, easy_fields=1)
