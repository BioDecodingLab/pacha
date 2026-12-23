"""What a version that a coordinator is setting would change, read from Annotation's own file.

Before a coordinator signs, the rule page shows the effect of the values she is setting (UC-37
main.2) and warns when the active people could no longer meet them (UC-37 E4, D-697). Both judge
every field of the organisation again as if the version she is setting arrived now, after every
version and calibration, since a signed version judges every answer again on arrival (D-694,
D-1095). Nothing is written: the judge returns its judgement and the stored state stays (C15 of
D-1066).

Example: version 7 asks 3 agreeing people, and she raises the minimum to 4. A species field
that three annotators made Final would then lead by 4.16 points with 3 people, so it leaves
Final. The three annotators hold the batch of that sequence, which would then need 4 people, so
it needs one more annotator.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import partial
from typing import Final

from pacha.annotation.answering import field_state
from pacha.annotation.batch_records import ASKED_FIELDS, answered_by
from pacha.annotation.consensus.calibrated import Weights
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.finality import finality_requirements, sureness
from pacha.annotation.consensus.judgement import FieldJudgement, RuleVersion
from pacha.annotation.consensus.proposed import ProposedVersion
from pacha.annotation.consensus.rule import EXPERT_ROLES, Rule
from pacha.annotation.domain import BatchAssignment
from pacha.annotation.rule_reading import values_of
from pacha.annotation.rule_records import RuleReads
from pacha.shared_kernel.dtos import (
    AssignmentEffect,
    BatchEffect,
    FeasibilityWarning,
    FieldEffect,
    RuleEffect,
    RuleParameters,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BatchState,
    FeasibilityKind,
    FieldKind,
    FieldState,
    FinalityCase,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import ActivePerson, ArrivalKey

_LAST_RECORD: Final = RecordId(uuid.UUID(int=(1 << 128) - 1))
"""The highest record identifier, which puts the proposed version after every record of its
instant, so it judges every answer that had arrived (D-1091)."""

_FIELDS: Final = (
    "SELECT f.id, f.sequence, f.field, f.state, o.kind FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field WHERE o.organisation = ?"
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

# The doubtful fields that a review batch still holds. A field that left the batch asks nothing
# more of its people, so only the held ones count toward its need (D-545).
_DOUBTFUL: Final = (
    "SELECT field_of_a_sequence FROM held_field WHERE review_batch = ? AND held = 1"
    " ORDER BY field_of_a_sequence"
)

_STILL_HELD: Final = (
    "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 1"
    " AND freed_because IS NULL ORDER BY sequence"
)

_TAKES: Final = (
    "SELECT a.id, a.holder, a.state, j.covered_sequences FROM assignment a"
    " JOIN batch_assignment j ON j.id = a.id WHERE j.batch = ? ORDER BY a.id"
)

# The fields that a batch asks of a sequence and that have no row there yet: a sequence gets a
# field's row only once an answer or a track gives it one (D-235). Such a field takes what an
# unanswered field takes, as the batch's limit counts it (UC-07 step 2).
_UNANSWERED: Final = (
    "SELECT f.observation_field FROM annotation_batch_asked_fields f WHERE f.annotation_batch = ?"
    " AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence s"
    "  WHERE s.sequence = ? AND s.field = f.observation_field)"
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
        sensitive_animal: Whether it names the individual of an animal of a species that the
            proposed version marks sensitive (D-727).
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
    ) -> RuleEffect:
        """Give the fields, held batches and assignments that the values would change.

        Args:
            organisation: The organisation whose rule the coordinator sets.
            parameters: The values she is setting, each inside its range.
            now: The trusted time, at which the proposed version would arrive.
            name_of: Gives a person's display name.

        Returns:
            The fields that would become Final or leave it, the held batches that would need
            more people or hold more than they need, and the assignments that would become
            Complete. Sequences done by an accepted rank, boxes, number fields ended by a
            narrowed range and stations stay empty (docs/design/annotation.md, UC-37).
        """
        proposed = self._proposed(organisation, parameters, now)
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
            sequences_done_changing=(),
            boxes_changing=(),
            number_fields_leaving_final=(),
            stations_changing=(),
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
        """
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
            for each in self._judge(organisation, self._proposed(organisation, parameters, now))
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

    def _proposed(
        self, organisation: OrganisationId, parameters: RuleParameters, now: dt.datetime
    ) -> FieldStates:
        # The species of the parameters are values of the species field, whose identifiers they
        # share, so they mark the field's values as a signed version marks them (D-696, D-948).
        values = values_of(parameters)
        # A signed version keeps the accepted rank of each group that it leaves out, such as a
        # group added after she read the rule (rule_records.ConsensusRuleHandler). The preview
        # keeps those ranks too, so it lists what her signature will change (UC-37 main.2).
        in_force = RuleReads(self._connection).in_force(organisation)
        kept = () if in_force is None else in_force.settings.accepted_ranks
        version = RuleVersion(
            Rule.of(values),
            frozenset(FieldValueId(species) for species in parameters.sensitive_species),
            {each.species_group: each.rank for each in (*kept, *parameters.accepted_ranks)},
        )
        weights = Weights(values.animal_answer_weight, values.blank_answer_weight)
        proposed = ProposedVersion(version, weights, ArrivalKey(now, _LAST_RECORD))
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
        doubtful = self._connection.execute(_DOUBTFUL, (batch,)).fetchall()
        asked = tuple(self._asked(str(row), review=True) for (row,) in doubtful)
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
                _state_under(judged, str(row), FieldState(str(stored))) for row, stored in rows
            ]
            if field_state(states) is not FieldState.FINAL and not answered_by(
                self._connection, holder, sequence
            ):
                return True
        return False


def _state_under(
    judged: Mapping[FieldOfASequenceId, _Judged] | None, row: str, stored: FieldState
) -> FieldState:
    field = None if judged is None else judged.get(FieldOfASequenceId(uuid.UUID(row)))
    return stored if field is None else field.after.state


def _judged_after(
    judged: Mapping[FieldOfASequenceId, _Judged], row: FieldOfASequenceId
) -> FieldJudgement | None:
    found = judged.get(row)
    return None if found is None else found.after


def _field_effect(judged: _Judged, parameters: RuleParameters) -> FieldEffect:
    # A field that names a sensitive species asks the sensitive target (D-741, D-948), and so does
    # the individual field of an animal of one (D-727). Every other field asks the ordinary one.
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
