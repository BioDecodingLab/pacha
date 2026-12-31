"""What a version that a coordinator is setting would change, read before she signs it.

Before a coordinator signs, the rule page shows the effect of the values she is setting (UC-37
main.2) and warns when the active people could no longer meet them (UC-37 E4, D-697). Both judge
every field of the organisation again as if the version she is setting arrived now, after every
version and calibration, since a signed version judges every answer again on arrival (D-694,
D-1095). Nothing is written: the judge returns its judgement and the stored state stays (C15 of
D-1066). The fields, the batches and the sequences come from Annotation's own file, and the
stations from the Field register's, through its station view (D-1038, D-1057).

Example: version 7 asks 3 agreeing people, and she raises the minimum to 4. A species field
that three annotators made Final would then lead by 4.16 points with 3 people, so it leaves
Final. The three annotators hold the batch of that sequence, which would then need 4 people, so
it needs one more annotator.

The effect also names each sequence that a changed species group or accepted rank would complete or
reopen, with its batch (D-702). For example, the answers of three annotators name one genus and two
species. Once she accepts the genus for the group of both, the species field is Final and the
sequence complete.

The effect names the stations of each species that she adds to the sensitive ones or takes out of
them. A station counts as protected from the first naming of a sensitive species there and stays
protected (D-949), so a species that leaves changes no position.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import partial
from typing import Final

from pacha.annotation.answering import field_state
from pacha.annotation.batch_records import ASKED_FIELDS, answered_by
from pacha.annotation.batch_recount import STATES_OF_SEQUENCE
from pacha.annotation.consensus.calibrated import LAST_RECORD, Weights
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.finality import finality_requirements, sureness
from pacha.annotation.consensus.judgement import FieldJudgement, RuleVersion
from pacha.annotation.consensus.proposed import ProposedVersion
from pacha.annotation.consensus.rule import EXPERT_ROLES, Rule
from pacha.annotation.domain import BatchAssignment
from pacha.annotation.doubt_reads import DoubtRows
from pacha.annotation.rule_reading import values_of
from pacha.annotation.rule_records import RuleReads
from pacha.annotation.sequence_fields import joined_no_other
from pacha.annotation.species_groups import NO_GROUPS, SpeciesGroups
from pacha.shared_kernel.dtos import (
    AssignmentEffect,
    BatchEffect,
    FeasibilityWarning,
    FieldEffect,
    RuleEffect,
    RuleParameters,
    SequenceDoneChange,
    StationPositionChange,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BatchState,
    FeasibilityKind,
    FieldKind,
    FieldState,
    FinalityCase,
    MembershipEnd,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
    SpeciesId,
)
from pacha.shared_kernel.sequence_states import is_complete
from pacha.shared_kernel.values import ActivePerson, ArrivalKey

# A field of a track that joined another holds no answer, and the vote reads the animal's field.
_FIELDS: Final = (
    "SELECT f.id, f.sequence, f.field,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " f.state, o.kind FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field WHERE o.organisation = ?"
    f" AND {joined_no_other('f')}"
    " ORDER BY f.sequence, f.field, f.id"
)

# The open batches of the organisation. An annotation batch is found through the fields that it
# asks, and a review batch through the doubtful fields that it holds, since it asks no field. A
# review batch follows the same rule, field by field (D-690, D-545).
_OPEN_BATCHES: Final = (
    "SELECT b.id, b.code, b.id IN (SELECT id FROM review_batch) FROM batch b"
    " WHERE b.state = ? AND b.id IN ("
    "  SELECT f.annotation_batch FROM annotation_batch_asked_fields f"
    "  JOIN observation_field o ON o.id = f.observation_field WHERE o.organisation = ?"
    "  UNION SELECT h.review_batch FROM held_field h"
    "  JOIN field_of_a_sequence s ON s.id = h.field_of_a_sequence"
    "  JOIN observation_field o ON o.id = s.field WHERE o.organisation = ?)"
    " ORDER BY b.code"
)

_STILL_HELD: Final = (
    "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 1"
    " AND freed_because IS NULL ORDER BY sequence"
)

_TAKES: Final = (
    "SELECT a.id, a.holder, a.state, j.covered_sequences FROM assignment a"
    " JOIN batch_assignment j ON j.id = a.id WHERE j.batch = ? ORDER BY a.id"
)

# The open annotation batches that a sequence completes or returns to: those that hold it, and those
# that freed it as complete, which hold it again once it is not (D-904,
# pacha.annotation.batch_recount). A stay that a coordinator's freeing or a withdrawal ended never
# comes back.
_BATCHES_OF_SEQUENCE: Final = (
    "SELECT b.id, b.code FROM batch_membership m JOIN batch b ON b.id = m.batch"
    " JOIN annotation_batch a ON a.id = b.id"
    " WHERE m.sequence = ? AND b.state = ? AND m.arrived = 1 AND a.arrived = 1"
    " AND (m.held = 1 OR m.freed_because = ?) ORDER BY b.code"
)

_ASKED_BY: Final = (
    "SELECT observation_field FROM annotation_batch_asked_fields WHERE annotation_batch = ?"
)

# The fields that a batch asks of a sequence and that have no arrived row there yet: a sequence
# gets a field's row only once an answer or a track gives it one (D-235), and ASKED_FIELDS reads
# that row from its arrival on. Such a field takes what an unanswered field takes (UC-07 step 2).
# The batch's limit differs in two cases: it also counts a field so once the animal of its one row
# was removed, and it spares the fields with no row of a sequence that the vote calls blank.
_UNANSWERED: Final = (
    "SELECT f.observation_field FROM annotation_batch_asked_fields f WHERE f.annotation_batch = ?"
    " AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence s"
    "  WHERE s.sequence = ? AND s.field = f.observation_field AND s.arrived_at IS NOT NULL)"
    " ORDER BY f.observation_field"
)

# A discarded answer counts as no answer (D-521), and each person counts once, so the answer that
# her newer one superseded adds nobody (D-419).
_ANSWERED: Final = (
    "SELECT DISTINCT a.classified_by, a.author_role FROM answer a"
    " JOIN observation o ON o.id = a.id WHERE o.field_of_a_sequence = ?"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
)

_EXPERT_ROLES: Final = frozenset(role.value for role in EXPERT_ROLES)
"""The roles that an answer of an expert or a specialist keeps, as the file holds them."""

_HOLDS: Final = frozenset({AssignmentState.ISSUED, AssignmentState.BEING_WORKED})
"""The states of an assignment whose person still holds its batch, even before she opens it
(D-518)."""

_FILLS_A_PLACE: Final = _HOLDS | {AssignmentState.COMPLETE}
"""The states of an assignment whose person fills a place of its batch: she works it or finished
it, while one who handed it back gave her place back (D-901, UC-05)."""


@dataclass(frozen=True)
class _Judged:
    """One field of a sequence, as the file holds it and as the proposed version would judge it.

    Attributes:
        row: The field of the sequence.
        sequence: Its sequence.
        field: Its observation field.
        kind: The kind of its observation field.
        before: The state that the file holds.
        after: The judgement under the proposed version.
        sensitive_animal: Whether it describes an animal of a species that the proposed version
            marks sensitive: its individual, its count, its sex or its life stage (D-727, D-948).
    """

    row: FieldOfASequenceId
    sequence: SequenceId
    field: ObservationFieldId
    kind: FieldKind
    before: FieldState
    after: FieldJudgement
    sensitive_animal: bool

    @property
    def leaves_final(self) -> bool:
        """Whether the field is Final now and would not be under the proposed version."""
        return self.before is FieldState.FINAL and self.after.state is not FieldState.FINAL

    @property
    def becomes_final(self) -> bool:
        """Whether the field is not Final now and would be under the proposed version."""
        return self.before is not FieldState.FINAL and self.after.state is FieldState.FINAL

    @property
    def sensitive_species_field(self) -> bool:
        """Whether it is a species field whose answers name a sensitive species (D-948)."""
        return self.kind is FieldKind.SPECIES and self.after.names_sensitive_species


@dataclass(frozen=True)
class _Take:
    """An arrived take of a batch: the assignment it made, as the file keeps it.

    Attributes:
        assignment: The assignment.
        holder: Its person.
        state: Its state.
        covered: The sequences that it covers.
    """

    assignment: AssignmentId
    holder: PersonId
    state: AssignmentState
    covered: frozenset[SequenceId]


@dataclass(frozen=True)
class _Asked:
    """A field of a sequence that a held batch asks, with how many people fill a place through it.

    Attributes:
        row: The field of the sequence.
        answered: How many people's answers on it stand: anyone's for an annotation batch, and
            only experts' and specialists' for a review batch (D-545).
    """

    row: FieldOfASequenceId
    answered: int


@dataclass(frozen=True)
class _HeldBatch:
    """An open batch that someone holds, with what it asks and who took it.

    Attributes:
        batch: The batch's identifier, as the file keeps it.
        code: The batch's code.
        review: Whether it is a review batch, whose doubtful fields take experts (D-545).
        sequences: The sequences it still holds; a review batch holds doubtful fields instead.
        asked: The rows that it asks of its sequences, or its doubtful fields.
        unanswered: The fields that it asks of a sequence with no row for them yet.
        takes: Its takes that arrived.
    """

    batch: str
    code: BatchCode
    review: bool
    sequences: tuple[SequenceId, ...]
    asked: tuple[_Asked, ...]
    unanswered: frozenset[ObservationFieldId]
    takes: tuple[_Take, ...]

    @property
    def places(self) -> int:
        """The people who fill a place of the batch, each counted once (D-541, D-901)."""
        return len({take.holder for take in self.takes if take.state in _FILLS_A_PLACE})

    def need(
        self,
        judgement: Callable[[FieldOfASequenceId], FieldJudgement | None],
        unanswered: Callable[[ObservationFieldId], FieldJudgement | None],
    ) -> int:
        """Give how many people the batch takes when everyone agrees, under one version.

        A field takes the people who answered it and the further agreeing people that its vote
        takes: annotators for an annotation batch, and experts for a review batch. The batch
        takes as many people as its neediest field (D-541, D-545).

        Args:
            judgement: Judges a row of the batch under the version.
            unanswered: Judges under the version a field that has no row yet.

        Returns:
            The people the batch takes; 0 when it asks nothing.
        """
        rows = (each.answered + self._more(judgement(each.row)) for each in self.asked)
        empty = (self._more(unanswered(field)) for field in self.unanswered)
        return max((*rows, *empty), default=0)

    def _more(self, judgement: FieldJudgement | None) -> int:
        # A field with no judgement belongs to no rule yet, so it takes nobody (D-541).
        if judgement is None:
            return 0
        return judgement.more_experts if self.review else judgement.more_annotators


class RuleEffects:
    """Judges every field of an organisation under the values that a coordinator is setting."""

    def __init__(self, connection: sqlite3.Connection, experts: ExpertsInForce | None) -> None:
        """Keep the connection to the module's own file and the reader of the experts on hand.

        Args:
            connection: The connection to Annotation's own file.
            experts: Reads the experts on hand at an instant, which the waiver of an absent
                expert reads (D-273, D-947); None where no reader is wired.
        """
        self._connection = connection
        self._experts = experts
        self._states = FieldStates(connection, experts)

    def effect(
        self,
        organisation: OrganisationId,
        parameters: RuleParameters,
        now: dt.datetime,
        name_of: Callable[[PersonId], str],
        *,
        positions_under: Callable[[SpeciesId], Iterable[StationPositionChange]],
    ) -> RuleEffect:
        """Give the fields, held batches, assignments and stations that the values would change.

        Args:
            organisation: The organisation whose rule the coordinator sets.
            parameters: The values she is setting, each inside its range.
            now: The trusted time, at which the proposed version would arrive.
            name_of: Gives a person's display name.
            positions_under: Gives the stations that a species would protect if its mark as
                sensitive started now, which the Field register holds.

        Returns:
            The fields that would become Final or leave it, the held batches that would need
            more people or hold more than they need, the assignments that would become Complete,
            the sequences that a changed species group would complete or reopen, and the stations
            of the species that join or leave the sensitive ones. Boxes and number fields ended by a
            narrowed range stay empty (docs/design/annotation.md, UC-37).

        Raises:
            InvalidInputError: The species groups break a rule of SpeciesGroups.
        """
        in_force = self._groups_in_force(organisation)
        groups = SpeciesGroups.of(parameters.accepted_ranks, organisation, in_force, made_at=now)
        proposed = self._proposed(parameters, groups, now)
        judged = {each.row: each for each in self._judge(organisation, proposed)}
        held = list(self._held_batches(organisation))
        changes = [
            change
            for batch in held
            if (change := self._batch_change(batch, judged, proposed)) is not None
        ]
        return RuleEffect(
            becoming_final=tuple(
                _field_effect(each, parameters) for each in judged.values() if each.becomes_final
            ),
            leaving_final=tuple(
                _field_effect(each, parameters) for each in judged.values() if each.leaves_final
            ),
            batches_needing_more=tuple(each for each in changes if each.people_difference > 0),
            batches_holding_more=tuple(each for each in changes if each.people_difference < 0),
            assignments_becoming_complete=tuple(self._completing(held, judged, name_of)),
            sequences_done_changing=()
            if _group_alike(groups, in_force)
            else tuple(self._done_changing(judged, self._proposed(parameters, in_force, now))),
            boxes_changing=(),
            number_fields_leaving_final=(),
            stations_changing=_stations_changing(
                marked=RuleReads(self._connection).sensitive_species(organisation),
                entered=parameters.sensitive_species,
                positions_under=positions_under,
            ),
        )

    def warning(
        self,
        organisation: OrganisationId,
        parameters: RuleParameters,
        now: dt.datetime,
        active: Iterable[ActivePerson],
    ) -> FeasibilityWarning | None:
        """Warn when the active people could no longer make some fields Final (D-697, D-941).

        Annotators alone cannot finish a field when more agreeing annotators are needed than
        are active. A sensitive species' species field cannot become Final when no mix of its
        requirement fits the active people: while an expert is active, the mixes with experts;
        while none is, the annotators that the waiver asks (D-273, D-947).

        Args:
            organisation: The organisation whose rule the coordinator sets.
            parameters: The values she is setting, each inside its range.
            now: The trusted time, at which the proposed version would arrive.
            active: The organisation's active people, with their roles in force.

        Returns:
            The warning, or None when the active people can meet the values.

        Raises:
            InvalidInputError: The species groups break a rule of SpeciesGroups.
        """
        groups = SpeciesGroups.of(
            parameters.accepted_ranks,
            organisation,
            self._groups_in_force(organisation),
            made_at=now,
        )
        annotators, experts = count_roles(active)
        requirements = {
            each.case: each.combinations for each in finality_requirements(values_of(parameters))
        }
        alone = any(
            mix.experts == 0 and mix.annotators <= annotators
            for mix in requirements[FinalityCase.ORDINARY_SPECIES]
        )
        case = (
            FinalityCase.SENSITIVE_SPECIES_SPECIES_WITH_EXPERT
            if experts
            else FinalityCase.SENSITIVE_SPECIES_SPECIES_WITHOUT_EXPERT
        )
        sensitive = any(
            mix.experts <= experts and mix.annotators <= annotators for mix in requirements[case]
        )
        if alone and sensitive:
            return None
        waiting = [
            each
            for each in self._judge(organisation, self._proposed(parameters, groups, now))
            if each.after.state is not FieldState.FINAL
        ]
        stuck = 0 if sensitive else sum(1 for each in waiting if each.sensitive_species_field)
        others = 0 if alone else len(waiting) - stuck
        # While an expert is active, a sensitive species' species field that no mix fits needs
        # another expert, who does not exist, so it waits on the coordinators' list (D-941).
        # While none is active, an expert's grant ends the waiver, so it waits for an expert as
        # the other fields do (D-273, D-697).
        return FeasibilityWarning(
            kind=FeasibilityKind.SENSITIVE_SPECIES_CANNOT_FINISH
            if alone
            else FeasibilityKind.ANNOTATORS_CANNOT_FINISH_FIELDS,
            fields_waiting_for_expert=others + (0 if experts else stuck),
            fields_waiting_on_coordinators_list=stuck if experts else 0,
        )

    def _groups_in_force(self, organisation: OrganisationId) -> SpeciesGroups:
        rule = RuleReads(self._connection).in_force(organisation)
        return NO_GROUPS if rule is None else rule.settings.groups

    def _proposed(
        self, parameters: RuleParameters, groups: SpeciesGroups, now: dt.datetime
    ) -> FieldStates:
        # The species of the parameters are values of the species field, whose identifiers they
        # share, so they mark the field's values as a signed version marks them (D-696, D-948).
        values = values_of(parameters)
        # The groups hold those that she leaves out too, since they pass on to a signed version
        # (rule_records.ConsensusRuleHandler), so the preview lists what her signature will change
        # (UC-37 main.2).
        version = RuleVersion(
            Rule.of(values),
            frozenset(FieldValueId(species) for species in parameters.sensitive_species),
            groups.accepted_ranks,
        )
        placement = {FieldValueId(each): group for each, group in groups.group_of.items()}
        weights = Weights(values.animal_answer_weight, values.blank_answer_weight)
        agreeing = {
            each.field: each.agreeing_answers for each in parameters.restricted_field_agreements
        }
        arrival = ArrivalKey(now, LAST_RECORD)
        proposed = ProposedVersion(version, weights, arrival, placement, agreeing)
        return FieldStates(self._connection, self._experts, proposed)

    def _judge(self, organisation: OrganisationId, proposed: FieldStates) -> list[_Judged]:
        judged: list[_Judged] = []
        for row, sequence, field, state, kind in self._connection.execute(
            _FIELDS, (str(organisation),)
        ).fetchall():
            identifier = FieldOfASequenceId(uuid.UUID(str(row)))
            reading = proposed.reading(identifier)
            if reading is None:
                continue
            judged.append(
                _Judged(
                    identifier,
                    SequenceId(uuid.UUID(str(sequence))),
                    ObservationFieldId(uuid.UUID(str(field))),
                    FieldKind(str(kind)),
                    FieldState(str(state)),
                    reading.judgement,
                    reading.sensitive_animal,
                )
            )
        return judged

    def _done_changing(
        self, judged: Mapping[FieldOfASequenceId, _Judged], with_groups_in_force: FieldStates
    ) -> Iterator[SequenceDoneChange]:
        # A sequence is listed when the groups decide it: its batch would find it complete, or not
        # complete, under her version, and it would not under her other values with the groups in
        # force. A sequence that a raised target alone reopens stays with the fields that leave
        # Final (D-702).
        moving = {
            each.sequence for each in judged.values() if each.becomes_final or each.leaves_final
        }
        for sequence in sorted(moving, key=str):
            rows = [
                (
                    FieldOfASequenceId(uuid.UUID(str(row))),
                    ObservationFieldId(uuid.UUID(str(field))),
                    FieldState(str(stored)),
                )
                for row, field, stored in self._connection.execute(
                    STATES_OF_SEQUENCE, (str(sequence),)
                )
            ]
            for batch, code in self._connection.execute(
                _BATCHES_OF_SEQUENCE,
                (str(sequence), BatchState.OPEN.value, MembershipEnd.COMPLETE.value),
            ).fetchall():
                asked = [
                    ObservationFieldId(uuid.UUID(str(field)))
                    for (field,) in self._connection.execute(_ASKED_BY, (str(batch),))
                ]
                done_now, done_as_proposed, done_with_groups_in_force = (
                    is_complete(asked, _states_by_field(rows, state_of))
                    for state_of in (
                        lambda _, stored: stored,
                        partial(_state_under, judged),
                        partial(_state_judged, with_groups_in_force),
                    )
                )
                if done_as_proposed not in (done_now, done_with_groups_in_force):
                    yield SequenceDoneChange(
                        sequence=sequence, becomes_done=done_as_proposed, batch=BatchCode(str(code))
                    )

    def _held_batches(self, organisation: OrganisationId) -> Iterator[_HeldBatch]:
        rows = self._connection.execute(
            _OPEN_BATCHES, (BatchState.OPEN.value, str(organisation), str(organisation))
        ).fetchall()
        for batch, code, review in rows:
            takes = tuple(self._takes(str(batch)))
            # A batch is held while one of its people still works it (UC-37 main.2, D-518).
            if not any(take.state in _HOLDS for take in takes):
                continue
            yield (
                self._review_batch(str(batch), BatchCode(str(code)), takes)
                if review
                else self._annotation_batch(str(batch), BatchCode(str(code)), takes)
            )

    def _review_batch(self, batch: str, code: BatchCode, takes: tuple[_Take, ...]) -> _HeldBatch:
        # A field that left the batch asks nothing more of its people, so only the held ones count
        # toward its need, each with the rows that held_by gives (D-545, UC-16 V4).
        held = DoubtRows(self._connection).held_by(BatchId(uuid.UUID(batch)))
        asked = tuple(self._asked(str(row.identifier), review=True) for row in held)
        return _HeldBatch(
            batch, code, review=True, sequences=(), asked=asked, unanswered=frozenset(), takes=takes
        )

    def _annotation_batch(
        self, batch: str, code: BatchCode, takes: tuple[_Take, ...]
    ) -> _HeldBatch:
        sequences = tuple(
            SequenceId(uuid.UUID(str(row[0])))
            for row in self._connection.execute(_STILL_HELD, (batch,))
        )
        # The rows are those of the batch's own rule, which leaves out a removed animal.
        asked = tuple(
            self._asked(str(row), review=False)
            for sequence in sequences
            for row, _ in self._connection.execute(ASKED_FIELDS, (str(sequence), batch))
        )
        unanswered = frozenset(
            ObservationFieldId(uuid.UUID(str(field)))
            for sequence in sequences
            for (field,) in self._connection.execute(_UNANSWERED, (batch, str(sequence)))
        )
        return _HeldBatch(
            batch,
            code,
            review=False,
            sequences=sequences,
            asked=asked,
            unanswered=unanswered,
            takes=takes,
        )

    def _asked(self, row: str, *, review: bool) -> _Asked:
        # A review batch takes experts and specialists only, so an annotator who answered its
        # field before the field went to the experts fills none of its places (D-545).
        people = {
            person
            for person, role in self._connection.execute(_ANSWERED, (row,))
            if not review or role in _EXPERT_ROLES
        }
        return _Asked(FieldOfASequenceId(uuid.UUID(row)), len(people))

    def _takes(self, batch: str) -> Iterator[_Take]:
        for assignment, holder, state, column in self._connection.execute(_TAKES, (batch,)):
            covered, arrived = BatchAssignment.read_column(str(column))
            # A take that still waits for its arrival is no assignment of the batch yet, so its
            # person neither holds the batch nor fills a place (UC-06 V8.2, D-370).
            if arrived is None:
                continue
            yield _Take(
                AssignmentId(uuid.UUID(str(assignment))),
                PersonId(uuid.UUID(str(holder))),
                AssignmentState(str(state)),
                covered,
            )

    def _batch_change(
        self,
        batch: _HeldBatch,
        judged: Mapping[FieldOfASequenceId, _Judged],
        proposed: FieldStates,
    ) -> BatchEffect | None:
        # The values change what a held batch needs, never who fills its places, so a batch
        # whose need stays the same is no change of the values (D-690). Its people difference
        # is its need under the values less its people: positive when it would need more people,
        # negative when it would hold more than it needs, and 0 when it would hold just enough.
        # Every row of the organisation was judged under the values already, so the new need
        # reads those judgements instead of judging each row again (QA-8).
        before = batch.need(self._states.judgement, self._states.unanswered)
        after = batch.need(partial(_judged_after, judged), proposed.unanswered)
        if after == before:
            return None
        return BatchEffect(batch=batch.code, people_difference=after - batch.places)

    def _completing(
        self,
        held: Iterable[_HeldBatch],
        judged: Mapping[FieldOfASequenceId, _Judged],
        name_of: Callable[[PersonId], str],
    ) -> Iterator[AssignmentEffect]:
        # An assignment becomes Complete when nothing is left for its person: each sequence it
        # covers that the batch still holds is complete, or she answered it (D-690). The rule
        # is the one that completes an assignment when a record arrives (batch_records). That
        # rule reads the sequences that a batch holds through its memberships, and a review
        # batch has none, so the preview lists no assignment of a review batch either.
        for batch in held:
            for take in batch.takes:
                if take.state not in _HOLDS:
                    continue
                sequences = [each for each in batch.sequences if each in take.covered]
                holder = str(take.holder)
                if self._left(batch, holder, sequences, None) and not self._left(
                    batch, holder, sequences, judged
                ):
                    yield AssignmentEffect(
                        assignment=take.assignment, batch=batch.code, person=name_of(take.holder)
                    )

    def _left(
        self,
        batch: _HeldBatch,
        holder: str,
        sequences: Iterable[SequenceId],
        judged: Mapping[FieldOfASequenceId, _Judged] | None,
    ) -> bool:
        # Without a judgement the file's states decide, as they decide now.
        for sequence in sequences:
            rows = self._connection.execute(ASKED_FIELDS, (str(sequence), batch.batch)).fetchall()
            states = [
                _state_under(
                    judged, FieldOfASequenceId(uuid.UUID(str(row))), FieldState(str(stored))
                )
                for row, stored in rows
            ]
            if field_state(states) is not FieldState.FINAL and not answered_by(
                self._connection, holder, sequence
            ):
                return True
        return False


def _group_alike(one: SpeciesGroups, other: SpeciesGroups) -> bool:
    return (one.accepted_ranks, one.group_of) == (other.accepted_ranks, other.group_of)


def _states_by_field(
    rows: Iterable[tuple[FieldOfASequenceId, ObservationFieldId, FieldState]],
    state_of: Callable[[FieldOfASequenceId, FieldState], FieldState],
) -> dict[ObservationFieldId, list[FieldState]]:
    states: dict[ObservationFieldId, list[FieldState]] = {}
    for row, field, stored in rows:
        states.setdefault(field, []).append(state_of(row, stored))
    return states


# No rule judges a row whose observation field this file lacks, so _state_judged and _state_under
# both keep the state that the file holds. That state decides when a batch asks a field whose
# creation has not arrived here yet: the row stays Unannotated, so the sequence is not done. The
# row of a deleted field decides nothing, since no open batch asks a field once its deletion
# arrived (D-370, D-904).
def _state_judged(states: FieldStates, row: FieldOfASequenceId, stored: FieldState) -> FieldState:
    judgement = states.judgement(row)
    return stored if judgement is None else judgement.state


def _state_under(
    judged: Mapping[FieldOfASequenceId, _Judged] | None,
    row: FieldOfASequenceId,
    stored: FieldState,
) -> FieldState:
    field = None if judged is None else judged.get(row)
    return stored if field is None else field.after.state


def _judged_after(
    judged: Mapping[FieldOfASequenceId, _Judged], row: FieldOfASequenceId
) -> FieldJudgement | None:
    found = judged.get(row)
    return None if found is None else found.after


def _field_effect(judged: _Judged, parameters: RuleParameters) -> FieldEffect:
    # A field that names a sensitive species asks the sensitive target (D-741, D-948), and so does
    # each field that depends on the species of such an animal (D-727). Every other field asks the
    # ordinary one.
    asked = (
        parameters.sensitive_target
        if judged.after.names_sensitive_species or judged.sensitive_animal
        else parameters.ordinary_target
    )
    return FieldEffect(
        sequence=judged.sequence,
        field=judged.field,
        sureness=sureness(judged.after.lead),
        asked=asked,
    )


def _stations_changing(
    *,
    marked: AbstractSet[SpeciesId],
    entered: AbstractSet[SpeciesId],
    positions_under: Callable[[SpeciesId], Iterable[StationPositionChange]],
) -> tuple[StationPositionChange, ...]:
    """Give the stations of the species that she adds to the sensitive ones or takes out of them.

    A station that another species protects already changes nothing when a species joins, so only
    the stations that go from about 1 to about 11 km are listed. A species that leaves takes no
    protection away (D-949). Its stations are listed at about 11 km twice, because the rule page
    names the stations that stay (UC-37 E5).

    Args:
        marked: The species that the version in force marks sensitive.
        entered: The species that the values she is setting mark sensitive.
        positions_under: Gives the stations that a species would protect from now on.

    Returns:
        Each station once, in the order of the codes.
    """
    joining = [each for species in entered - marked for each in positions_under(species)]
    leaving = [each for species in marked - entered for each in positions_under(species)]
    changes = {each.station: each for each in joining if each.from_km != each.to_km}
    stays = {each.station: each for each in leaving if each.from_km == each.to_km}
    return tuple(change for _, change in sorted({**stays, **changes}.items()))


def count_roles(active: Iterable[ActivePerson]) -> tuple[int, int]:
    """Count the active annotators and the active experts, a specialist among the experts.

    Args:
        active: The organisation's active people.

    Returns:
        The annotators, then the experts and specialists; a coordinator counts as neither.
    """
    # An expert or a specialist answers as an expert (D-270, D-786); a person who holds both an
    # annotator's and an expert's grant answers as an expert, so she counts once, as an expert.
    annotators = experts = 0
    for person in active:
        roles = set(person.roles_in_force)
        if roles & EXPERT_ROLES:
            experts += 1
        elif Role.ANNOTATOR in roles:
            annotators += 1
    return annotators, experts
