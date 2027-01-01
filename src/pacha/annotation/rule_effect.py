"""What a new version of the rule, or a decision on late answers, would change if signed.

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

A second preview, ``RuleEffects.effect_of_counting``, tells a coordinator what the answers that
arrived too late would change if she counted them (CE-7). It judges by the rule in force.
"""
# pylint: disable=too-many-lines  # Both previews read the fields and the held batches below.

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import partial
from typing import Final

from pacha.annotation.arrival_roles import RolesHeld
from pacha.annotation.batch_records import ASKED_FIELDS, answered_by
from pacha.annotation.batch_recount import STATES_OF_SEQUENCE
from pacha.annotation.consensus.calibrated import LAST_RECORD, Weights
from pacha.annotation.consensus.corrections import CorrectionQueue
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import AnswerRoles, FieldStates
from pacha.annotation.consensus.finality import finality_requirements, sureness
from pacha.annotation.consensus.judgement import FieldJudgement, RuleVersion
from pacha.annotation.consensus.limits import FieldNeeds, people_lacking
from pacha.annotation.consensus.proposed import ProposedVersion
from pacha.annotation.consensus.review_queue import ReviewQueue
from pacha.annotation.consensus.rule import EXPERT_ROLES, Rule
from pacha.annotation.domain import BatchAssignment, BatchPeople, ConsensusRule
from pacha.annotation.doubt_reads import DoubtRows
from pacha.annotation.late_answers import counted_for_now, with_left_out_answers
from pacha.annotation.matched_tracks import MatchedTracks
from pacha.annotation.ports import ModelReads, RolesOnArrival
from pacha.annotation.rule_reading import values_of
from pacha.annotation.rule_records import RuleReads
from pacha.annotation.species_groups import NO_GROUPS, SpeciesGroups
from pacha.annotation.voted_boxes import VotedBoxes
from pacha.shared_kernel.dtos import (
    AssignmentEffect,
    BatchEffect,
    BoxChange,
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
from pacha.shared_kernel.field_reading import joined_no_other
from pacha.shared_kernel.given_answers import STILL_ANSWERS
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
    SpeciesId,
)
from pacha.shared_kernel.sequence_states import field_state, is_complete
from pacha.shared_kernel.values import ActivePerson, ArrivalKey

# A field of a track that joined another holds no answer, and the vote reads the animal's field.
_FIELDS: Final = (
    "SELECT f.id, f.sequence, f.field,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " f.state, o.kind FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field WHERE o.organisation = ?"
    f" AND {joined_no_other('f')}"
    " ORDER BY f.sequence, f.field, f.id"
)

_SEQUENCES_OF_ANSWERS: Final = (
    "SELECT DISTINCT sequence FROM observation WHERE id IN (SELECT value FROM json_each(?))"
)
# Every field of some sequences. The species of an animal decides its individual, so a late answer
# to one field can move another field of its sequence (UC-48 E9). The species comes first in each
# sequence, since the individual votes only while the species is Final and needs the lead that this
# species asks (D-727). When the late answers join two tracks, the animal's field was Final before
# if either track's was, because the authors of both sets of answers knew it so (UC-37, D-943).
_FIELDS_OF_SEQUENCES: Final = (
    "SELECT f.id, f.sequence, f.field,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " CASE WHEN EXISTS (SELECT 1 FROM removal_record r JOIN field_of_a_sequence joined"
    "  ON joined.track = r.removed AND joined.field = f.field"
    "  WHERE r.counts_on = f.track AND joined.state = ?3) THEN ?3 ELSE f.state END,"
    " o.kind FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field"
    " WHERE f.sequence IN (SELECT value FROM json_each(?1))"
    f" AND {joined_no_other('f')}"
    " ORDER BY f.sequence, o.kind != ?2, f.field, f.id"
)
_VALUES_OF_ANSWERS: Final = (
    "SELECT v.field_value, b.sequence, b.classification_timestamp FROM observation b"
    " JOIN observation_values v ON v.observation = b.id"
    " JOIN field_of_a_sequence s ON s.id = b.field_of_a_sequence"
    " JOIN observation_field o ON o.id = s.field AND o.kind = ?"
    " WHERE b.id IN (SELECT value FROM json_each(?))"
)
_ORGANISATION_OF_ANSWERS: Final = (
    "SELECT o.organisation FROM observation b"
    " JOIN field_of_a_sequence s ON s.id = b.field_of_a_sequence"
    " JOIN observation_field o ON o.id = s.field"
    " WHERE b.id IN (SELECT value FROM json_each(?)) LIMIT 1"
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

# The batches that change once a field of some sequences does: those that hold a sequence or freed
# it as complete, and the review batches that hold a doubtful field of it.
_BATCHES_WITH_SEQUENCES: Final = (
    "SELECT batch FROM batch_membership WHERE sequence IN (SELECT value FROM json_each(?1))"
    " AND (held = 1 OR freed_because = ?2)"
    " UNION SELECT h.review_batch FROM held_field h"
    " JOIN field_of_a_sequence s ON s.id = h.field_of_a_sequence"
    " WHERE h.held = 1 AND s.sequence IN (SELECT value FROM json_each(?1))"
)

# A batch holds a sequence again once a complete one that it freed is complete no more (D-904).
_SEQUENCES_OF_BATCH: Final = (
    "SELECT sequence, freed_because IS NULL FROM batch_membership WHERE batch = ?"
    " AND (held = 1 AND freed_because IS NULL OR freed_because = ?) ORDER BY sequence"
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
    "SELECT DISTINCT a.classified_by, a.author_role"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " FROM answer a"
    " JOIN observation o ON o.id = a.id WHERE o.field_of_a_sequence = ?"
    f" AND {STILL_ANSWERS.format(answer='a')}"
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
        before: The state that the file holds. The field of an animal whose tracks late answers join
            counts as Final when the field of either track was.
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
        finished: Whether its completion arrived. Until then its person counts as a holder, as in
            the offer of the batch (D-370).
    """

    assignment: AssignmentId
    holder: PersonId
    state: AssignmentState
    covered: frozenset[SequenceId]
    finished: bool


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
        sequences: The sequences it still holds and those that it freed as complete, which come
            back once they are not; a review batch holds doubtful fields instead.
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
    def people(self) -> BatchPeople:
        """The people who fill a place of the batch, each counted once (D-541, D-901)."""
        return BatchPeople.of(
            (take.holder, take.finished) for take in self.takes if take.state in _FILLS_A_PLACE
        )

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


@dataclass(frozen=True)
class _AskedSequence:
    """A sequence that an open annotation batch asks, with the states that the file holds.

    Attributes:
        sequence: The sequence.
        batch: The batch's code.
        asked: The fields that the batch asks.
        rows: Each field of the sequence, with its observation field and its stored state.
    """

    sequence: SequenceId
    batch: BatchCode
    asked: tuple[ObservationFieldId, ...]
    rows: tuple[tuple[FieldOfASequenceId, ObservationFieldId, FieldState], ...]

    def is_done(self, state_of: Callable[[FieldOfASequenceId, FieldState], FieldState]) -> bool:
        """Tell whether the batch finds the sequence complete under the states given (D-904)."""
        return is_complete(self.asked, _states_by_field(self.rows, state_of))


@dataclass(frozen=True)
class _Targets:
    """The leads that a field asks: an ordinary one, and one that names a sensitive species."""

    ordinary: float
    sensitive: float


NO_EFFECT: Final = RuleEffect(
    becoming_final=(),
    leaving_final=(),
    batches_needing_more=(),
    batches_holding_more=(),
    assignments_becoming_complete=(),
    sequences_done_changing=(),
    boxes_changing=(),
    number_fields_leaving_final=(),
    stations_changing=(),
)
"""The effect of a change that moves nothing, such as counting a message."""


class RuleEffects:
    """Judges fields again under a rule that a coordinator is setting, or with late answers counted.

    ``effect`` serves the rule page (UC-37 main.2), and ``effect_of_counting`` the list of late
    acts (CE-7).
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        experts: ExpertsInForce | None,
        people: RolesOnArrival | None = None,
        models: ModelReads | None = None,
    ) -> None:
        """Keep the connection to the module's own file, the readers of the roles and the models.

        Args:
            connection: The connection to Annotation's own file.
            experts: Reads the experts on hand at an instant, which the waiver of an absent
                expert reads (D-273, D-947); None where no reader is wired.
            people: Reads who had held a role by an arrival, which tells the late answers that no
                decision counts (UC-10 E23). The rule page counts no answer, so it gives None.
            models: Reads the detectors' thresholds, which tell the boxes of the detector that a
                person saw and kept (UC-09 main.2); None where no reader is wired.
        """
        self._connection = connection
        self._experts = experts
        self._models = models
        self._roles = RolesHeld(people)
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
        """Give the fields, batches, assignments, stations and boxes that the values would change.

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
            the sequences that a changed species group would complete or reopen, the stations of the
            species that join or leave the sensitive ones, and the animals whose boxes would
            appear, disappear or move. Number fields ended by a narrowed range stay empty
            (docs/design/annotation.md, UC-37).

        Raises:
            InvalidInputError: The species groups break a rule of SpeciesGroups.
        """
        in_force = self._groups_in_force(organisation)
        groups = SpeciesGroups.of(parameters.accepted_ranks, organisation, in_force, made_at=now)
        proposed = self._proposed(parameters, groups, now)
        fields = self._connection.execute(_FIELDS, (str(organisation),)).fetchall()
        judged = {each.row: each for each in self._judge(fields, proposed)}
        held = list(self._held_batches(organisation))
        changes = [
            change
            for batch in held
            if (
                change := _batch_change(
                    batch,
                    before=batch.need(self._states.judgement, self._states.unanswered),
                    after=batch.need(partial(_judged_after, judged), proposed.unanswered),
                )
            )
            is not None
        ]
        targets = _Targets(parameters.ordinary_target, parameters.sensitive_target)
        return RuleEffect(
            becoming_final=tuple(
                _field_effect(each, targets) for each in judged.values() if each.becomes_final
            ),
            leaving_final=tuple(
                _field_effect(each, targets) for each in judged.values() if each.leaves_final
            ),
            batches_needing_more=tuple(each for each in changes if each.people_difference > 0),
            batches_holding_more=tuple(each for each in changes if each.people_difference < 0),
            assignments_becoming_complete=tuple(
                self._completing(self._unfinished(held), judged, name_of)
            ),
            sequences_done_changing=()
            if _group_alike(groups, in_force)
            else tuple(self._done_changing(judged, self._proposed(parameters, in_force, now))),
            boxes_changing=self._boxes_changing(
                organisation, proposed, parameters.box_match_overlap
            ),
            number_fields_leaving_final=(),
            stations_changing=_stations_changing(
                marked=RuleReads(self._connection).sensitive_species(organisation),
                entered=parameters.sensitive_species,
                positions_under=positions_under,
            ),
        )

    def effect_of_counting(  # pylint: disable=too-many-locals  # Each part of the effect has a name.
        self,
        acts: AbstractSet[RecordId],
        now: dt.datetime,
        name_of: Callable[[PersonId], str],
        *,
        positions_if_named: Callable[
            [SpeciesId, SequenceId, dt.datetime], Iterable[StationPositionChange]
        ],
    ) -> RuleEffect:
        """Give what the fields and the held batches would change if late answers counted (CE-7).

        The rule in force judges the sequences of the answers twice, without them and with them.
        The second reading holds the answers as a decision that arrived now would leave them, and
        the file keeps nothing of it (``counted_for_now``).

        Args:
            acts: The late acts. A take moves the fields of the answers in it that an earlier
                decision names, and any other act that is no answer, such as a message, moves none.
            now: The trusted time, at which the decision would arrive.
            name_of: Gives a person's display name.
            positions_if_named: Gives the stations that an answer would protect by the species that
                it names, which the Field register holds.

        Returns:
            The fields that would become Final or leave it, the held batches that would need more
            people or hold more than they need, the assignments that would become Complete, the
            sequences that would be done or no longer done, the animals whose boxes would appear,
            disappear or move, and the stations that a sensitive species of the answers would
            protect. Late answers change no range of a number field, so that part stays empty. A
            number field that leaves Final stands among the fields that leave it.
        """
        counting = with_left_out_answers(self._connection, acts)
        named = json.dumps(sorted(str(act) for act in counting))
        rule = self._rule_over(named)
        if rule is None:
            return NO_EFFECT
        sequences = {
            SequenceId(uuid.UUID(str(sequence)))
            for (sequence,) in self._connection.execute(_SEQUENCES_OF_ANSWERS, (named,))
        }
        held = self._batches_with(sequences, rule.organisation)
        # The file holds the answers as counted inside the block below, so what each batch lacks and
        # what is left for each holder without them is read first.
        lacked = [self._people_lacking(batch, self._states) for batch in held]
        unfinished = self._unfinished(held)
        voted = VotedBoxes(self._connection, self._models)
        boxes_before = voted.in_force(sequences)
        decided = ArrivalKey(now, LAST_RECORD)
        with counted_for_now(self._connection, self._roles, counting, decided):
            # Two late answers have no role until a decision counts them, and without one they add
            # no points: an escalated answer that came after its author's role ended (UC-36 V2),
            # and an answer of a take that did not count.
            roles = AnswerRoles(self._connection, self._experts)
            for act in counting:
                roles.keep(act, decided)
            # The counted answers may join two tracks of one animal, or part two that a person now
            # tells apart. The rows move before the rule reads them, as after the decision (UC-37).
            matched = MatchedTracks(self._connection, self._models)
            matched.keep(matched.animals_of(sequences, decided), decided)
            states = FieldStates(self._connection, self._experts)
            judged = self._derive(self._fields_in(sequences), states, decided)
            boxes_changing = voted.changes(boxes_before, states)
            # A Final field keeps its place in a review batch while an entry of the queue waits on
            # it, so the entries follow the judgements before the people are counted (UC-16 V14).
            after = {row: each.after for row, each in judged.items()}
            ReviewQueue(self._connection).keep_without_a_draw(after)
            CorrectionQueue(self._connection, self._experts, states.judged_before).keep(
                after, decided
            )
            lacking = [self._people_lacking(batch, states) for batch in held]
            completing = tuple(self._completing(unfinished, judged, name_of))
            done = {
                (each.sequence, each.batch)
                for each in self._sequences_moving(judged)
                if each.is_done(_as_stored)
            }
        changes = [
            BatchEffect(batch=batch.code, people_difference=after)
            for batch, before, after in zip(held, lacked, lacking, strict=True)
            if after != before
        ]
        targets = _Targets(rule.values.ordinary_target, rule.values.sensitive_target)
        return NO_EFFECT.model_copy(
            update={
                "becoming_final": tuple(
                    _field_effect(each, targets) for each in judged.values() if each.becomes_final
                ),
                "leaving_final": tuple(
                    _field_effect(each, targets) for each in judged.values() if each.leaves_final
                ),
                "batches_needing_more": tuple(c for c in changes if c.people_difference > 0),
                "batches_holding_more": tuple(c for c in changes if c.people_difference < 0),
                "assignments_becoming_complete": completing,
                "sequences_done_changing": tuple(
                    SequenceDoneChange(
                        sequence=each.sequence, becomes_done=becomes_done, batch=each.batch
                    )
                    for each in self._sequences_moving(judged)
                    if (becomes_done := (each.sequence, each.batch) in done)
                    is not each.is_done(_as_stored)
                ),
                "boxes_changing": boxes_changing,
                "stations_changing": self._newly_protected(named, positions_if_named),
            }
        )

    def _boxes_changing(
        self, organisation: OrganisationId, proposed: FieldStates, least_overlap: float
    ) -> tuple[BoxChange, ...]:
        """Give the animals whose boxes in force would change under the version being set."""
        voted = VotedBoxes(self._connection, self._models)
        in_force = voted.in_force(voted.boxed_sequences(organisation))
        return voted.changes(in_force, proposed, least_overlap)

    def _newly_protected(
        self,
        answers: str,
        positions_if_named: Callable[
            [SpeciesId, SequenceId, dt.datetime], Iterable[StationPositionChange]
        ],
    ) -> tuple[StationPositionChange, ...]:
        """Give each station that a species of some answers would protect, in the codes' order."""
        found = {
            change.station: change
            for value, sequence, given_at in self._connection.execute(
                _VALUES_OF_ANSWERS, (FieldKind.SPECIES.value, answers)
            ).fetchall()
            for change in positions_if_named(
                SpeciesId(uuid.UUID(str(value))),
                SequenceId(uuid.UUID(str(sequence))),
                dt.datetime.fromisoformat(str(given_at)),
            )
        }
        return tuple(change for _, change in sorted(found.items()))

    def _rule_over(self, answers: str) -> ConsensusRule | None:
        """Give the rule in force that judges some answers, or None when the acts hold no answer.

        Args:
            answers: The acts, as a JSON list of their identifiers.
        """
        found = self._connection.execute(_ORGANISATION_OF_ANSWERS, (answers,)).fetchone()
        if found is None:
            return None
        return RuleReads(self._connection).in_force(OrganisationId(uuid.UUID(str(found[0]))))

    def _fields_in(self, sequences: AbstractSet[SequenceId]) -> list[tuple[object, ...]]:
        """Give the rows of ``_FIELDS_OF_SEQUENCES``, which leave out each track that joined one."""
        named = json.dumps(sorted(str(each) for each in sequences))
        return self._connection.execute(
            _FIELDS_OF_SEQUENCES, (named, FieldKind.SPECIES.value, FieldState.FINAL.value)
        ).fetchall()

    def _batches_with(
        self, sequences: AbstractSet[SequenceId], organisation: OrganisationId
    ) -> list[_HeldBatch]:
        """Give each held batch of the organisation that a change of some sequences may touch."""
        named = json.dumps(sorted(str(each) for each in sequences))
        found = {
            str(batch)
            for (batch,) in self._connection.execute(
                _BATCHES_WITH_SEQUENCES, (named, MembershipEnd.COMPLETE.value)
            )
        }
        return [batch for batch in self._held_batches(organisation) if batch.batch in found]

    def _people_lacking(self, batch: _HeldBatch, states: FieldStates) -> int:
        """Count the further people that a batch takes, as its offer would count them (D-541).

        Args:
            batch: The batch, with the people who held it before the late answers counted.
            states: The reader of the states that the file holds now.

        Returns:
            The further people; below 0, how many people hold the batch beyond its need.
        """
        return people_lacking(
            FieldNeeds(self._connection, states, closed_too=True),
            BatchId(uuid.UUID(batch.batch)),
            batch.people,
            review=batch.review,
        )

    def _derive(
        self, fields: Iterable[tuple[object, ...]], states: FieldStates, decided: ArrivalKey
    ) -> dict[FieldOfASequenceId, _Judged]:
        """Judge some fields and write each judgement, which ``counted_for_now`` takes back.

        The file gets the whole judgement, as after the decision, because what the preview reads
        next needs more than the state: an individual needs the final species of its animal, and a
        doubt of the audit needs the answers that a newer one superseded.

        Args:
            fields: The rows of ``_FIELDS_OF_SEQUENCES``, in the order of that statement.
            states: The judge of the fields.
            decided: The arrival of the decision.

        Returns:
            Each field that a rule judges, with its judgement.
        """
        judged: dict[FieldOfASequenceId, _Judged] = {}
        for row in fields:
            # Each field is written before the next one is judged, which may read it.
            for each in self._judge([row], states):
                states.derive(each.row, decided)
                judged[each.row] = each
        return judged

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
            for each in self._judge(
                self._connection.execute(_FIELDS, (str(organisation),)).fetchall(),
                self._proposed(parameters, groups, now),
            )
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

    def _judge(self, fields: Iterable[tuple[object, ...]], states: FieldStates) -> list[_Judged]:
        judged: list[_Judged] = []
        for row, sequence, field, state, kind in fields:
            identifier = FieldOfASequenceId(uuid.UUID(str(row)))
            reading = states.reading(identifier)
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
        for held in self._sequences_moving(judged):
            done_as_proposed = held.is_done(partial(_state_under, judged))
            done_with_groups_in_force = held.is_done(partial(_state_judged, with_groups_in_force))
            if done_as_proposed not in (held.is_done(_as_stored), done_with_groups_in_force):
                yield SequenceDoneChange(
                    sequence=held.sequence, becomes_done=done_as_proposed, batch=held.batch
                )

    def _sequences_moving(
        self, judged: Mapping[FieldOfASequenceId, _Judged]
    ) -> Iterator[_AskedSequence]:
        """Give each sequence with a field that becomes or leaves Final, once per open batch."""
        moving = {
            each.sequence for each in judged.values() if each.becomes_final or each.leaves_final
        }
        for sequence in sorted(moving, key=str):
            rows = tuple(
                (
                    FieldOfASequenceId(uuid.UUID(str(row))),
                    ObservationFieldId(uuid.UUID(str(field))),
                    FieldState(str(stored)),
                )
                for row, field, stored in self._connection.execute(
                    STATES_OF_SEQUENCE, (str(sequence),)
                )
            )
            for batch, code in self._connection.execute(
                _BATCHES_OF_SEQUENCE,
                (str(sequence), BatchState.OPEN.value, MembershipEnd.COMPLETE.value),
            ).fetchall():
                asked = tuple(
                    ObservationFieldId(uuid.UUID(str(field)))
                    for (field,) in self._connection.execute(_ASKED_BY, (str(batch),))
                )
                yield _AskedSequence(sequence, BatchCode(str(code)), asked, rows)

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
        stays = {
            SequenceId(uuid.UUID(str(sequence))): bool(is_held)
            for sequence, is_held in self._connection.execute(
                _SEQUENCES_OF_BATCH, (batch, MembershipEnd.COMPLETE.value)
            )
        }
        still_held = [sequence for sequence, is_held in stays.items() if is_held]
        # The rows are those of the batch's own rule, which leaves out a removed animal.
        asked = tuple(
            self._asked(str(row), review=False)
            for sequence in still_held
            for row, _ in self._connection.execute(ASKED_FIELDS, (str(sequence), batch))
        )
        unanswered = frozenset(
            ObservationFieldId(uuid.UUID(str(field)))
            for sequence in still_held
            for (field,) in self._connection.execute(_UNANSWERED, (batch, str(sequence)))
        )
        return _HeldBatch(
            batch,
            code,
            review=False,
            sequences=tuple(stays),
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
                BatchAssignment.completion_arrived(str(column)),
            )

    def _unfinished(self, held: Iterable[_HeldBatch]) -> list[tuple[_HeldBatch, _Take]]:
        """Give each open assignment that has something left for its person, with its batch."""
        return [
            (batch, take)
            for batch in held
            for take in batch.takes
            if take.state in _HOLDS and self._left(batch, take, None)
        ]

    def _completing(
        self,
        unfinished: Iterable[tuple[_HeldBatch, _Take]],
        judged: Mapping[FieldOfASequenceId, _Judged],
        name_of: Callable[[PersonId], str],
    ) -> Iterator[AssignmentEffect]:
        # An assignment becomes Complete when nothing is left for its person: each sequence it
        # covers that the batch still holds is complete, or she answered it (D-690). The rule
        # is the one that completes an assignment when a record arrives (batch_records). That
        # rule reads the sequences that a batch holds through its memberships, and a review
        # batch has none, so the preview lists no assignment of a review batch either.
        for batch, take in unfinished:
            if not self._left(batch, take, judged):
                yield AssignmentEffect(
                    assignment=take.assignment, batch=batch.code, person=name_of(take.holder)
                )

    def _left(
        self,
        batch: _HeldBatch,
        take: _Take,
        judged: Mapping[FieldOfASequenceId, _Judged] | None,
    ) -> bool:
        # Without a judgement the file's states decide, as they decide now.
        for sequence in batch.sequences:
            if sequence not in take.covered:
                continue
            rows = self._connection.execute(ASKED_FIELDS, (str(sequence), batch.batch)).fetchall()
            states = [
                _state_under(
                    judged, FieldOfASequenceId(uuid.UUID(str(row))), FieldState(str(stored))
                )
                for row, stored in rows
            ]
            if field_state(states) is not FieldState.FINAL and not answered_by(
                self._connection, str(take.holder), sequence
            ):
                return True
        return False


def _batch_change(batch: _HeldBatch, *, before: int, after: int) -> BatchEffect | None:
    # The values change what a held batch needs, never who fills its places, so a batch
    # whose need stays the same is no change of the values (D-690). Its people difference
    # is its need under the values less its people: positive when it would need more people,
    # negative when it would hold more than it needs, and 0 when it would hold just enough.
    if after == before:
        return None
    return BatchEffect(batch=batch.code, people_difference=after - len(batch.people))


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


def _as_stored(_row: FieldOfASequenceId, stored: FieldState) -> FieldState:
    return stored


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


def _field_effect(judged: _Judged, targets: _Targets) -> FieldEffect:
    # A field that names a sensitive species asks the sensitive target (D-741, D-948), and so does
    # each field that depends on the species of such an animal (D-727). Every other field asks the
    # ordinary one.
    asked = (
        targets.sensitive
        if judged.after.names_sensitive_species or judged.sensitive_animal
        else targets.ordinary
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
