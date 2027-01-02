"""The subscriber's derivation of each field's state from its answers (D-235, D-694).

A field of a sequence is judged again whenever something that the consensus rule reads changes:

- an answer arrives, and keeps the role that its assignment gave its author (D-914);
- a doubt flags an answer, whichever of the two records arrives first;
- a version of the rule arrives, which judges every field of its organisation again;
- a record creates a field of a sequence, such as the field of a new track;
- a merge of two individuals, or its undoing, arrives, which judges again the individual fields
  whose answers name either one (UC-49 V1, V5);
- two people's boxes show that two tracks are one animal, or no longer show it, which moves the
  answers of one track to the fields of the other (pacha.annotation.matched_tracks, UC-37).

Every computer runs the same rule over the same rows, so a replay in arrival order rebuilds the
same states (C52 of D-1079). The state columns of ``field_of_a_sequence``, the values of each
Final field in ``field_of_a_sequence_final_values`` and the values ahead of each field that is not
Final in ``field_of_a_sequence_values_ahead`` are a read model, and no record ever carries a
state. The review queue follows each judgement, and the draw of the random check follows each
sequence whose fields are all Final (pacha.annotation.consensus.review_queue). Beside the
answers, the rule reads every version of the rule with its arrival and its sensitive species,
the blank of «Tipo de observación», the detector's boxes on the sequence by their arrival and,
through Synchronisation and membership's view, the experts on hand when each answer arrived
(D-273, D-277, D-741, D-1095). An individual field also reads the merges that arrived, and gives
its answers no vote while the species field of its track is not Final (UC-48 E9, D-286). The judge
therefore judges the species of an animal first and then its individual, and marks which answers
on the individual count (pacha.annotation.consensus.named_individuals). The individual asks the
sensitive target when its species field is Final on a sensitive species (D-727).
"""

# pylint: disable=too-many-lines  # The judge's readers and selectors share the row helpers below.

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any, Final

from pacha.annotation.batch_recount import CompleteSequences
from pacha.annotation.consensus.calibrated import (
    LAST_RECORD,
    Calibrations,
    ProposedCalibration,
    VersionArrival,
    Weights,
)
from pacha.annotation.consensus.corrections import CorrectionQueue
from pacha.annotation.consensus.detector import Detector
from pacha.annotation.consensus.evidence import FieldEvidence, FieldPlace
from pacha.annotation.consensus.experts import (
    Availability,
    ExpertsInForce,
    ExpertsOnHand,
    experts_who_may_see,
)
from pacha.annotation.consensus.judgement import (
    DiscardedAnswers,
    FieldJudgement,
    RuleVersion,
    RuleVersions,
    judge,
)
from pacha.annotation.consensus.named_individuals import NamedIndividuals
from pacha.annotation.consensus.new_individuals import NewIndividuals, pooled_proposals
from pacha.annotation.consensus.proposed import ProposedVersion
from pacha.annotation.consensus.ranks import leaves_finer_rank_open
from pacha.annotation.consensus.restricted import (
    agreeing_answers_asked,
    readers_in_force,
    reopened,
)
from pacha.annotation.consensus.review_queue import ReviewQueue, sequences_of
from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldShape,
    ListedValue,
    NotCountedAnswer,
    Points,
    Rule,
    answer_points,
    arrival_order,
    casts_vote,
)
from pacha.annotation.consensus.species_list import (
    read_accepted_ranks,
    read_placement,
    read_species_list,
)
from pacha.annotation.consensus.taxa import NO_ACCEPTED_RANKS, NO_PLACEMENT
from pacha.annotation.defaults import RULE_PARAMETERS, RuleValues
from pacha.annotation.doubt_reads import passed_to_nobody
from pacha.annotation.emptied import EmptiedAssignments
from pacha.annotation.exchange_notes import ExchangeNotes
from pacha.annotation.experts_check import ExpertsChecks
from pacha.annotation.matched_tracks import MatchedTracks
from pacha.annotation.merges import OptionMove, arrived_moves
from pacha.annotation.ports import ExchangesOfRecords, ModelReads
from pacha.annotation.reopenings import Reopenings
from pacha.annotation.sequence_fields import read_sequence_field
from pacha.annotation.shown_records import lock_work_answer
from pacha.annotation.voted_boxes import VotedBoxes
from pacha.shared_kernel.bus import RecordHandler, reaction_name
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    AssignmentKind,
    BoxKind,
    FieldKind,
    FieldReaders,
    FieldState,
    Role,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.given_answers import COUNTS_ONCE_FINAL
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
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

ROLE_OF_WORK: Final = MappingProxyType(
    {AssignmentKind.ANNOTATION: Role.ANNOTATOR, AssignmentKind.REVIEW: Role.EXPERT}
)
"""The role in which a person answers, by the kind of her assignment.

An answer made in an annotation batch is an annotator's, even from an expert, since D-914 lists a
field she answered as an annotator among those that wait for another expert. Only experts take
review batches, because a specialist sees no batch (D-270). An escalation goes to an expert or a
specialist by name, so only the holder's grant tells her role, which ``RoleAtArrival`` reads.
"""

# Every version of the organisation's rule with its arrival and its parameters. A version that
# lost on arrival keeps no row (UC-37 E3.1), so each row ruled from its arrival until the next
# row's arrival (D-1095). The parameters are the columns named as RuleValues names them, so the
# statement and the defaults share one list.
_VERSIONS: Final = (
    "SELECT id, arrived_at,"  # noqa: S608  # nosec B608  # The fields of RuleValues.
    " arrived_record, organisation_ruled IS NOT NULL, "
    + ", ".join(RULE_PARAMETERS)
    + " FROM consensus_rule WHERE organisation = ?"
)
# Only an answer that arrived takes part in the vote (D-370, D-235). A late answer votes from the
# arrival of the decision that counted it, so no field became Final by it before then (CE-7).
_ARRIVED_ANSWERS: Final = (
    "SELECT o.id,"  # nosec B608  # The joined parts are module constants.
    " a.classified_by, COALESCE(a.counted_later_at, o.arrived_at),"
    " a.author_role, a.answer_kind, a.flagged,"
    " o.number_value, o.classification_timestamp, o.named_individual FROM observation o"
    " JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = ? AND o.arrived_at IS NOT NULL"
)
# An answer that the animal's species stops is read too, since the species of this judgement
# decides again whether it counts (UC-48 E2, E9).
_COUNTED_ANSWERS: Final = f"{_ARRIVED_ANSWERS} AND {COUNTS_ONCE_FINAL.format(answer='a')}"
# The answers that counted at an earlier arrival: those that count now, those that the species
# stops now, and the listed ones, which a coordinator discarded after it.
_ANSWERS_COUNTED_THEN: Final = (
    f"{_ARRIVED_ANSWERS}"  # noqa: S608  # nosec B608  # Fixed text, no value.
    f" AND ({COUNTS_ONCE_FINAL.format(answer='a')}"
    " OR o.id IN (SELECT value FROM json_each(?)))"
)
# Of those answers, the experts' corrections: the answers that came through no assignment (I-19).
_CORRECTIONS_COUNTED_THEN: Final = f"{_ANSWERS_COUNTED_THEN} AND a.assignment IS NULL"
# Each answer of a field that a coordinator discarded, with the arrival of the discard. The discard
# is the one act that stops an answer from counting once the rule has read it (CE-7, D-967).
_DISCARDS: Final = (
    "SELECT d.answer, c.arrived_stamp, c.id FROM observation o"
    " JOIN discard_discarded_answers d ON d.answer = o.id JOIN discard c ON c.id = d.discard"
    " WHERE o.field_of_a_sequence = ?"
)
# The species of each individual that an answer on a field names.
_SPECIES_NAMED: Final = (
    "SELECT DISTINCT i.id, i.species FROM observation o JOIN individual i"
    " ON i.id = o.named_individual WHERE o.field_of_a_sequence = ?"
)
# Her own correction that still waits, in the columns of the counted answers, with the arrival
# that the reading gives it.
_WAITING_CORRECTION: Final = (
    "SELECT o.id, a.classified_by, ?, 'expert', a.answer_kind, a.flagged, o.number_value,"
    " o.classification_timestamp, o.named_individual FROM observation o"
    " JOIN answer a ON a.id = o.id WHERE o.id = ?"
)
# An answer that arrived and does not count gives no vote, yet her newer counted answer still
# supersedes it, newer by the time she wrote it (D-241, D-371).
_NOT_COUNTED_ANSWERS: Final = (
    "SELECT o.id, a.classified_by, o.arrived_at, o.classification_timestamp FROM observation o"
    " JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = ? AND a.counted = 0 AND a.stopped_by_species IS NOT 1"
    " AND o.arrived_at IS NOT NULL"
)
# The sighting of an individual is its track once the individual field of the track is Final on it
# (A79), so the track takes that Final value, or none while the field has none.
_NAME_TRACK: Final = (
    "UPDATE track SET individual = (SELECT field_value FROM field_of_a_sequence_final_values"
    " WHERE field_of_a_sequence = ?) WHERE id = (SELECT f.track FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field WHERE f.id = ? AND o.kind = ?)"
)
# The species field of the animal that a track shows: the rule acts on the individual only once
# that field is Final (UC-48 E9, D-286).
_SPECIES_STATE: Final = (
    "SELECT f.id, f.state FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " WHERE f.track = ? AND o.kind = ?"
)
# The species field of the animal whose individual a field names.
_SPECIES_OF_THE_ANIMAL: Final = (
    "SELECT s.id FROM field_of_a_sequence f"
    " JOIN field_of_a_sequence s ON s.track = f.track"
    " JOIN observation_field o ON o.id = s.field AND o.kind = ?"
    " WHERE f.id = ?"
)
# The species that the version in force marks sensitive, as Species.sensitive derives it for that
# version (D-696, D-948, pacha.annotation.rule_records.mark_species). A species field's values
# share these identifiers, and an individual field compares them with its animal's species, so
# the read takes no field's list.
_SENSITIVE_SPECIES: Final = "SELECT id FROM species WHERE sensitive = 1"
# The state of the species field of the same animal, for a field that depends on the species. A
# field that depends on no species, or whose animal has no species field yet, gives no row. The
# «+» before a track, here and in the two statements below, keeps SQLite on the sequence's index:
# the rows of a library that name no track are many, and each judgement would read them all.
_SPECIES_IT_DEPENDS_ON: Final = (
    "SELECT s.id, s.state FROM field_of_a_sequence f"
    " JOIN observation_field_dependents d ON d.dependents = f.field"
    " JOIN observation_field o ON o.id = d.depends_on AND o.kind = ?"
    " JOIN field_of_a_sequence s ON s.field = d.depends_on AND s.sequence = f.sequence"
    " AND +s.track IS f.track"
    " WHERE f.id = ?"
)
# The species field that a field depends on, and whether an answer on it names a sensitive
# species, which makes the count, the sex and the life stage ask the stricter lead (D-727, D-948).
_SENSITIVE_ANIMAL: Final = (
    "SELECT s.id, s.names_sensitive_species FROM field_of_a_sequence f"
    " JOIN observation_field_dependents d ON d.dependents = f.field"
    " JOIN observation_field o ON o.id = d.depends_on AND o.kind = ?"
    " JOIN field_of_a_sequence s ON s.field = d.depends_on AND s.sequence = f.sequence"
    " AND +s.track IS f.track"
    " WHERE f.id = ?"
)
# The fields that a change of a species may move. The condition on the track only spares work: the
# fields of another animal in the sequence would be judged again and keep their rows.
_DEPENDENTS_OF_SPECIES: Final = (
    "SELECT other.id FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field AND o.kind = ?"
    " JOIN field_of_a_sequence other ON other.sequence = f.sequence AND +other.track IS f.track"
    " JOIN observation_field theirs ON theirs.id = other.field"
    " WHERE f.id = ? AND (theirs.kind = ? OR other.field IN (SELECT dependents"
    " FROM observation_field_dependents WHERE depends_on = f.field)) ORDER BY other.id"
)
# The species that an earlier version marked sensitive. Each version marks its own sensitive
# species in its settings (D-696, D-948), and Species.sensitive followed them only while that
# version ruled, from its arrival until the next version's arrival (D-1095).
_SENSITIVE_IN_VERSION: Final = (
    "SELECT species FROM species_consensus_setting WHERE consensus_rule = ? AND sensitive = 1"
)
# The species that the species field of an animal's track is Final on. Only a Final field keeps
# final values, so the read needs no state (D-727).
_ANIMAL_SPECIES: Final = (
    "SELECT v.field_value FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " JOIN field_of_a_sequence_final_values v ON v.field_of_a_sequence = f.id"
    " WHERE f.track = ? AND o.kind = ?"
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
    """One reading of a field: its judgement and the lead asked.

    Attributes:
        judgement: The state and the attributes that the rule derives, with what each option
            received.
        target: The lead in points that the leading option needs over the next one.
        votes: What each current answer that votes adds to the vote, by the answer.
        sensitive_animal: Whether the field describes an animal of a sensitive species, by the
            species that the newest version marks (D-727, D-948): its individual, its count, its
            sex or its life stage.
        left_open: The current answers that name a coarser rank than PACHA asks, whose finer
            ranks it sent to the experts by itself (UC-02 V3).
        blank_ahead: Whether the field is Final as blank, or the vote puts the blank ahead while it
            is not, so its sequence shows no animal to describe (D-277).
        waits_for_species: Whether the field names the individual of an animal whose species is
            not Final yet, which leaves every answer on it without a vote (UC-48 E9, D-286).
    """

    judgement: FieldJudgement
    target: Points
    votes: Mapping[ObservationId, Points]
    sensitive_animal: bool
    left_open: frozenset[ObservationId] = frozenset()
    blank_ahead: bool = False
    waits_for_species: bool = False


@dataclass(frozen=True)
class _AnsweredField:
    """The field of a sequence whose answers a reading takes from the file.

    Attributes:
        identifier: The field of the sequence.
        organisation: The organisation whose experts on hand each answer reads.
        individual: Whether the field asks which individual the animal is, where a proposal of a
            new individual joins the first one and «not identifiable» votes (UC-48 V1, UC-02 V15).
    """

    identifier: FieldOfASequenceId
    organisation: OrganisationId
    individual: bool = False


@dataclass(frozen=True)
class _GivenAnswers:
    """The answers on a field that arrived, parted by what each does in the vote.

    Attributes:
        voting: The answers that vote.
        not_counted: The answers without a vote, those on an individual of another species among
            them.
        waiting: The answers on an individual whose animal's species is not Final yet, which
            vote once it is.
    """

    voting: tuple[CountedAnswer, ...]
    not_counted: tuple[NotCountedAnswer, ...]
    waiting: tuple[CountedAnswer, ...]


@dataclass(frozen=True)
class _Reading:
    """What every field of one observation field shares: its shape and the line of its rule.

    Attributes:
        shape: The observation field behind the fields.
        versions: The versions of the rule in force at each arrival, with the calibrations.
        signed: The versions that arrived, before any calibration joined them.
        agreeing_answers: The agreeing answers that a restricted field asks, or None for a field
            that every member reads (D-955).
    """

    shape: FieldShape
    versions: RuleVersions
    signed: tuple[VersionArrival, ...]
    agreeing_answers: int | None = None


class FieldStates:
    """Reads a field's answers and its rule from Annotation's file, and writes the field's state.

    One instance serves the handling of one record. It reads the shape and the versions of each
    observation field once, so a version's arrival, which judges every field of the organisation
    again, reads them once per observation field and not once per field of a sequence (QA-8).
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        experts: ExpertsInForce | None = None,
        proposed: ProposedVersion | ProposedCalibration | None = None,
    ) -> None:
        """Keep the connection to the module's own file, inside the subscriber's transaction.

        Args:
            connection: The connection to Annotation's own file.
            experts: Reads the experts on hand at an instant; None where no reader is wired,
                and then the rule waives no expert and names no field as missing one.
            proposed: A version that a coordinator is setting, or a calibration that she has not
                signed, which every judgement then reads after everything that arrived; only the
                previews of the rule page and of the calibration pass one.
        """
        self._connection = connection
        self._experts = experts
        self._proposed = proposed
        self._readings: dict[ObservationFieldId, _Reading | None] = {}
        self._versions: dict[OrganisationId, list[_Version]] = {}
        self._calibrations = Calibrations(
            connection, proposed if isinstance(proposed, ProposedCalibration) else None
        )

    def derive(
        self, field: FieldOfASequenceId, arrival: ArrivalKey | None = None
    ) -> FieldJudgement | None:
        """Judge one field of a sequence again, and write its state and the marks of its answers.

        Judge the species of an animal before its individual, whose answers count by the state
        that the species then has (UC-48 E2, E9).

        Args:
            field: The identifier of the field of the sequence.
            arrival: The arrival of the record that made PACHA judge, at which the active experts
                are read; None while the record waits.

        Returns:
            The judgement written, or None when the file holds no such field or its organisation
            has no rule yet. The founding's rule judges every field once it arrives (D-1098).

        Raises:
            ValueError: The instance judges under a version or a calibration that nobody signed.
        """
        # A version or a calibration is valid only once a coordinator signs it, so a state judged
        # under one that she still reviews is never written (CE-6, UC-37 main.2, UC-47 main.2).
        if self._proposed is not None:
            message = "a version or calibration that no coordinator signed writes no field's state"
            raise ValueError(message)
        judgement = self.judgement(field, arrival)
        if judgement is not None:
            self._write(field, judgement)
            # The species was judged before its dependents, so the marks follow the state that it
            # now has. A waiting record changes no state, and so no mark (D-370).
            if arrival is not None:
                NamedIndividuals(self._connection).mark(field, arrival, self._experts)
        return judgement

    def mark_without_expert(self, field: FieldOfASequenceId, arrival: ArrivalKey) -> None:
        """Write again whether a field needs an expert whom the organisation does not have.

        Args:
            field: The identifier of the field of the sequence.
            arrival: The arrival at which the active experts are read.
        """
        judgement = self.judgement(field, arrival)
        if judgement is not None:
            self._connection.execute(
                "UPDATE field_of_a_sequence SET needs_another_expert = ? WHERE id = ?",
                (judgement.needs_another_expert, str(field)),
            )

    def dependents_of(self, species: FieldOfASequenceId) -> list[FieldOfASequenceId]:
        """Give the fields of the same animal that depend on a species field.

        The individual is one of them, since it gives no vote while the species is not Final
        (UC-48 E9).

        Args:
            species: A field of a sequence.

        Returns:
            The dependent fields, or none when the field is no species field.
        """
        rows = self._connection.execute(
            _DEPENDENTS_OF_SPECIES,
            (FieldKind.SPECIES.value, str(species), FieldKind.INDIVIDUAL.value),
        )
        return [_field_of(field) for (field,) in rows]

    def judgement(
        self,
        field: FieldOfASequenceId,
        arrival: ArrivalKey | None = None,
        *,
        without: frozenset[ObservationId] = frozenset(),
    ) -> FieldJudgement | None:
        """Judge one field of a sequence from what the file holds, and write nothing.

        The judgement serves a reader that must leave the row as it stands, such as the limit of
        a batch, which counts the people that each field still takes (D-541).

        Args:
            field: The identifier of the field of the sequence.
            arrival: The arrival at which to read the active experts, or None.
            without: The answers to judge as if they did not count.

        Returns:
            The judgement, or None when the file holds no such field or its organisation has no
            rule yet.
        """
        reading = self.reading(field, without, arrival=arrival)
        return None if reading is None else reading.judgement

    def reading(
        self,
        field: FieldOfASequenceId,
        without: frozenset[ObservationId] = frozenset(),
        *,
        arrival: ArrivalKey | None = None,
        waiting: ObservationId | None = None,
    ) -> "FieldReading | None":
        """Judge one field of a sequence and add the lead asked and each answer's points.

        The review screen reads it after an answer, to show how the vote stands (UC-16 main.4). The
        rule preview reads whether the animal of an individual field is sensitive (UC-37 main.2).
        The places of a batch read a field as an act will leave it, without the answers that the
        same act discards (UC-07 V1.2).

        Args:
            field: The identifier of the field of the sequence.
            without: The answers to judge as if they did not count; one that this field lacks
                changes nothing.
            arrival: The arrival at which to read the active experts, or None.
            waiting: A correction of the reader whose record still waits, to count as well.

        Returns:
            The judgement, whose options hold what each option received, the lead that the rule
            asks and the points of each answer, or None when the file holds no such field or its
            organisation has no rule yet.
        """
        evidence = self.evidence(field, without)
        if evidence is None:
            return None
        if waiting is not None:
            evidence = self._with_waiting(evidence, field, waiting)
        shape, newest = evidence.shape, evidence.versions.newest()
        # The points of an answer, the lead asked and the ranks that it leaves open are what the
        # version in force now gives them, with the species that this version marks sensitive
        # (D-696, D-1095).
        rule = newest.rule
        marked = newest.read(shape)
        target = rule.sensitive.target if marked.animal_is_sensitive else rule.target
        voting = [given for given in evidence.current_answers() if casts_vote(given)]
        judged = self._as_its_species_allows(
            field,
            evidence.judged(self._availability(field, evidence.place, arrival)),
            without,
        )
        return FieldReading(
            judged,
            target,
            answer_points(voting, rule, shape),
            marked.animal_is_sensitive,
            frozenset(each.answer for each in voting if leaves_finer_rank_open(each, marked)),
            judged.final_blank or shape.blank_value in judged.values_ahead,
            evidence.waits_for_species,
        )

    def _availability(
        self,
        field: FieldOfASequenceId,
        place: FieldPlace,
        arrival: ArrivalKey | None,
    ) -> Availability | None:
        # The people are read at the record's arrival, so every computer reads the same ones
        # (D-941, D-1091).
        if self._experts is None or arrival is None:
            return None
        readers = readers_in_force(self._connection, place.observation_field)
        return Availability(
            experts_who_may_see(self._experts, place.organisation, readers, arrival),
            passed_to_nobody(self._connection, field),
        )

    def waits_as_correction(self, answer: ObservationId) -> bool:
        """Tell whether an answer is an expert's correction whose record still waits.

        Args:
            answer: The answer.

        Returns:
            True when it names no assignment and has no arrival yet (I-19, D-1091).
        """
        found = self._connection.execute(
            "SELECT 1 FROM observation o JOIN answer a ON a.id = o.id"
            " WHERE o.id = ? AND a.assignment IS NULL AND o.arrived_at IS NULL",
            (str(answer),),
        ).fetchone()
        return found is not None

    def _with_waiting(
        self, evidence: "FieldEvidence", field: FieldOfASequenceId, answer: ObservationId
    ) -> "FieldEvidence":
        # Her copy shows the vote with her own waiting correction counted, placed after every
        # answer that arrived; no waiting record changes the stored state (UC-18 V8, D-370).
        stamps = [each.arrival.stamp for each in evidence.answers]
        made_at = self._connection.execute(
            "SELECT classification_timestamp FROM observation WHERE id = ?", (str(answer),)
        ).fetchone()[0]
        after = max([*stamps, _instant(made_at)]) + dt.timedelta(microseconds=1)
        rows = self._connection.execute(_WAITING_CORRECTION, (to_column(after), str(answer)))
        # An expert's «not identifiable» votes on a field of any kind, and a proposal that waits
        # joins no pool, so her correction reads alike on an individual field.
        asked = _AnsweredField(field, evidence.place.organisation)
        added = self._counted(rows.fetchall(), asked)
        return replace(evidence, answers=(*evidence.answers, *added))

    def judgement_once_arrived(
        self, field: FieldOfASequenceId, undoings: Sequence[OptionMove]
    ) -> FieldJudgement | None:
        """Judge one field as it will stand once the waiting undoings of merges arrive.

        No waiting record changes a field's state (D-370), so the judgement serves only a read
        that must show what the undoing gives back, and the caller never writes it (UC-49 V5.2).

        Args:
            field: The identifier of the field of the sequence.
            undoings: The undoings that wait, each placed after every record that arrived.

        Returns:
            The judgement, or None when the file holds no such field or its organisation has no
            rule yet.
        """
        evidence = self.evidence(field)
        if evidence is None:
            return None
        return replace(evidence, moves=(*evidence.moves, *undoings)).judged()

    def final_before(self, field: FieldOfASequenceId, answer: ObservationId) -> bool | None:
        """Tell whether a field met the rule with only the answers that arrived before one answer.

        The review screen says «the field had become Final» when an expert answers a field that
        was already Final (UC-16 E6, D-235). No record that arrives later changes what this
        method tells, not even a discard of an earlier answer. An answer whose record still waits
        has no place in the arrival order yet, and every answer that arrived came before it, so the
        field's state now answers for it.

        Args:
            field: The identifier of the field of the sequence.
            answer: The answer that marks the instant.

        Returns:
            True when the earlier answers made the field Final, False when they did not, and None
            when the file holds no such field or answer, or its organisation has no rule yet.
        """
        found = self._connection.execute(
            "SELECT arrived_at FROM observation WHERE id = ? AND field_of_a_sequence = ?",
            (str(answer), str(field)),
        ).fetchone()
        if found is None:
            return None
        judgement = (
            self.judgement(field)
            if found[0] is None
            else self.judged_before(field, _arrival(found[0], answer))
        )
        return None if judgement is None else judgement.state is FieldState.FINAL

    def judged_before(
        self, field: FieldOfASequenceId, instant: ArrivalKey
    ) -> FieldJudgement | None:
        """Judge one field with only the records that had arrived before one arrival.

        The field of an animal reads its species at the same instant, so a species that later
        became sensitive, or left Final, changes nothing here (D-727, D-865). A restricted field
        reads the agreeing answers that ruled then (D-955). An answer that a coordinator discarded
        afterwards still counts here, since it counted then (D-967).

        Args:
            field: The identifier of the field of the sequence.
            instant: The arrival, which stays out with everything after it.

        Returns:
            The judgement just before the arrival, or None when the file holds no such field or
            its organisation has no rule yet.
        """
        evidence = self._evidence_before(field, instant)
        if evidence is None:
            return None
        judgement = evidence.judged()
        if judgement.state is not FieldState.FINAL:
            return judgement
        species = self._species_it_depends_on(field)
        if not species or self._final_before(species, instant):
            return judgement
        return reopened(judgement)

    def _evidence_before(
        self, field: FieldOfASequenceId, instant: ArrivalKey
    ) -> FieldEvidence | None:
        now = self.evidence(field)
        if now is None:
            return None
        observation_field = now.place.observation_field
        individual = now.shape.kind is FieldKind.INDIVIDUAL
        asked = _AnsweredField(field, now.place.organisation, individual=individual)
        then = replace(
            now,
            answers=self._counted_before(_ANSWERS_COUNTED_THEN, asked, instant),
            agreeing_answers=agreeing_answers_asked(self._connection, observation_field, instant),
        ).before(instant)
        if not individual:
            species = self._species_judged_before(_SENSITIVE_ANIMAL, str(field), instant)
            sensitive = any(each.names_sensitive_species for each in species)
            return replace(then, shape=replace(now.shape, names_sensitive_animal=sensitive))
        species = self._species_judged_before(_SPECIES_OF_THE_ANIMAL, str(field), instant)
        final = [each for each in species if each.state is FieldState.FINAL]
        # No answer on the individual gave a vote while the species was not Final, one that names
        # no animal included (UC-48 E9, D-286).
        if not final:
            return replace(then, answers=())
        named = frozenset(value for each in final for value in each.final_values)
        # Nor did one that names an individual of a species that the animal had left, as
        # NAMES_ANOTHER_SPECIES tells for the rows of today (D-865). A species that was Final as
        # unknown names none, so the experts' corrections then tell which species it had left.
        given_species = [named] if named else self._species_corrected_to(field, instant, now.place)
        strangers = {
            _value_of(individual)
            for individual, its_species in self._connection.execute(_SPECIES_NAMED, (str(field),))
            if any(_value_of(its_species) not in each for each in given_species)
        }
        return replace(
            then,
            shape=replace(now.shape, animal_species=named),
            answers=tuple(each for each in then.answers if not each.values & strangers),
        )

    def _species_corrected_to(
        self, individual: FieldOfASequenceId, instant: ArrivalKey, place: FieldPlace
    ) -> list[frozenset[FieldValueId]]:
        # The species that each correction of the same animal named, for the corrections that
        # counted before the instant. One that names none, such as an unknown, gives the animal no
        # other species.
        rows = self._connection.execute(
            _SPECIES_OF_THE_ANIMAL, (FieldKind.SPECIES.value, str(individual))
        ).fetchall()
        return [
            each.values
            for (species,) in rows
            for each in self._counted_before(
                _CORRECTIONS_COUNTED_THEN,
                _AnsweredField(_field_of(species), place.organisation, individual=False),
                instant,
            )
            if each.values and arrival_order(each.arrival) < arrival_order(instant)
        ]

    def _counted_before(
        self, statement: str, asked: "_AnsweredField", instant: ArrivalKey
    ) -> tuple[CountedAnswer, ...]:
        # A discard counts from its own arrival, so an answer that a later one took out counted
        # until then. An expert's correction would otherwise lose the Final value that it met, and
        # its wait for another expert (D-184, D-996).
        discarded_later = frozenset(
            ObservationId(uuid.UUID(str(answer)))
            for answer, stamp, discard in self._connection.execute(
                _DISCARDS, (str(asked.identifier),)
            )
            if arrival_order(_arrival(stamp, discard)) >= arrival_order(instant)
        )
        rows = self._connection.execute(
            statement, (str(asked.identifier), _json_list(discarded_later))
        )
        return tuple(self._counted(rows.fetchall(), asked))

    def _species_judged_before(
        self, statement: str, field: str, instant: ArrivalKey
    ) -> list[FieldJudgement]:
        rows = self._connection.execute(statement, (FieldKind.SPECIES.value, field)).fetchall()
        judged = (self.judged_before(_field_of(row[0]), instant) for row in rows)
        return [each for each in judged if each is not None]

    def _final_before(
        self, species: Iterable[tuple[FieldOfASequenceId, bool]], instant: ArrivalKey
    ) -> bool:
        judged = (self.judged_before(row, instant) for row, _ in species)
        return any(each is not None and each.state is FieldState.FINAL for each in judged)

    def final_without(
        self, field: FieldOfASequenceId, answers: frozenset[ObservationId]
    ) -> bool | None:
        """Tell whether a field would stay Final if some answers no longer counted.

        A coordinator reads it before she excludes a person's answers, which return the fields
        that stop being Final to the people who answer them again (UC-36 V12.1, D-914). The replay
        judges the answers that remain under the versions of the rule in force now and writes
        nothing.

        Args:
            field: The identifier of the field of the sequence.
            answers: The answers that would be excluded; one that this field lacks changes nothing.

        Returns:
            True when the remaining answers make the field Final, False when they do not, and None
            when the file holds no such field or its organisation has no rule yet.
        """
        judgement = self.judgement(field, without=answers)
        return None if judgement is None else judgement.state is FieldState.FINAL

    def without(self, answers: frozenset[ObservationId]) -> DiscardedAnswers:
        """Judge again each field of a sequence that loses one of some answers.

        Args:
            answers: The answers that an act discards.

        Returns:
            The answers with the judgements. A field that the rule cannot judge yet has none.
        """
        rows = self._connection.execute(
            "SELECT DISTINCT field_of_a_sequence FROM observation"
            " WHERE id IN (SELECT value FROM json_each(?))",
            (_json_list(answers),),
        )
        fields = [_field_of(row) for (row,) in rows]
        readings = {field: self.reading(field, answers) for field in fields}
        return DiscardedAnswers(
            answers,
            {field: each.judgement for field, each in readings.items() if each is not None},
        )

    def evidence(
        self, field: FieldOfASequenceId, without: frozenset[ObservationId] = frozenset()
    ) -> FieldEvidence | None:
        """Read what judging one field reads, so that a caller may replay it at an instant.

        Args:
            field: The identifier of the field of the sequence.
            without: The answers to leave out, as if they did not count.

        Returns:
            Its shape, the versions of the rule, its answers and the detector's boxes, or None
            when the file holds no such field or its organisation has no rule yet.
        """
        found = self._connection.execute(
            "SELECT o.kind, o.several_values, o.organisation, o.id, f.sequence, f.track"
            " FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field WHERE f.id = ?",
            (str(field),),
        ).fetchone()
        if found is None:
            return None
        *_, organisation_text, observation_field, sequence, track = found
        place = FieldPlace(
            OrganisationId(uuid.UUID(str(organisation_text))),
            ObservationFieldId(uuid.UUID(str(observation_field))),
            SequenceId(uuid.UUID(str(sequence))),
        )
        reading = self._reading(place.observation_field, found[0], found[1], place.organisation)
        if reading is None:
            return None
        individual = reading.shape.kind is FieldKind.INDIVIDUAL
        # The rule acts on the individual only after the animal's species is Final, so until then
        # each individual answer stays in the history and gives no vote (UC-48 E9, D-286).
        silent = individual and not self._species_is_final(track, without)
        given = self._given(
            _AnsweredField(field, place.organisation, individual=individual), without, silent=silent
        )
        # A field that describes an animal of a sensitive species asks the sensitive target
        # (D-727). The individual reads the species that its animal is Final on.
        if individual:
            shape = replace(reading.shape, animal_species=self._animal_species(track))
        else:
            shape = replace(
                reading.shape, names_sensitive_animal=self._sensitive_animal(field, without)
            )
        return FieldEvidence(
            place,
            shape,
            reading.versions,
            given.voting,
            given.not_counted,
            self._detector(str(sequence)),
            tuple(arrived_moves(self._connection)) if individual else (),
            silent,
            reading.agreeing_answers,
            given.waiting,
        )

    def as_known(self, evidence: FieldEvidence, instant: ArrivalKey) -> FieldEvidence:
        """Put a field back to what PACHA knew at an arrival, under the version in force now.

        The validation report decides each field with the answers and the calibration that had
        arrived when the field became Final, and with the version of the rule that rules now
        (UC-47 V2, D-740).

        Args:
            evidence: The field's evidence, which this instance read.
            instant: The arrival at which the field became Final.

        Returns:
            The evidence, whose one version rules every arrival.
        """
        reading = self._readings[evidence.place.observation_field]
        assert reading is not None  # noqa: S101  # nosec B101  # evidence() read it first.
        known = self._calibrations.known_at(
            evidence.place.organisation,
            evidence.place.observation_field,
            reading.shape.kind,
            reading.signed[-1],
            instant,
        )
        return replace(evidence.until(instant), versions=RuleVersions(known))

    def _as_its_species_allows(
        self,
        field: FieldOfASequenceId,
        judgement: FieldJudgement,
        without: frozenset[ObservationId],
    ) -> FieldJudgement:
        # A field that depends on the species counts as Final only while the species of its animal
        # is Final (UC-18 V4 and V7, D-510, D-865). The answers keep their votes, so the field
        # becomes Final again with the same values once the species does.
        if judgement.state is not FieldState.FINAL:
            return judgement
        species = self._species_it_depends_on(field)
        # An animal with no species field yet has nothing to wait for: the field is judged again
        # when the species gets its row.
        if not species or any(
            self._is_final_species(row, without, stored=stored) for row, stored in species
        ):
            return judgement
        return reopened(judgement)

    def _species_it_depends_on(
        self, field: FieldOfASequenceId
    ) -> list[tuple[FieldOfASequenceId, bool]]:
        # The species field of the same animal, with whether its row says that it is Final.
        rows = self._connection.execute(
            _SPECIES_IT_DEPENDS_ON, (FieldKind.SPECIES.value, str(field))
        )
        return [(_field_of(row), state == FieldState.FINAL.value) for row, state in rows.fetchall()]

    def _is_final_species(
        self, species: FieldOfASequenceId, without: frozenset[ObservationId], *, stored: bool
    ) -> bool:
        # The row holds the state at the arrival being handled, since the subscriber handles
        # records in arrival order. Two readings judge the species itself: one without some
        # answers, and a preview, or a field would wait on a species that the proposed values make
        # Final (UC-36 V12.1, UC-37 main.2).
        if self._proposed is None and not without:
            return stored
        return bool(self.final_without(species, without))

    def _sensitive_animal(
        self, field: FieldOfASequenceId, without: frozenset[ObservationId]
    ) -> bool:
        # A preview writes no mark, and neither does a reading without some answers, so both judge
        # the species itself. A species that the proposed values mark sensitive would otherwise
        # ask no stricter lead (UC-37 main.2).
        rows = self._connection.execute(_SENSITIVE_ANIMAL, (FieldKind.SPECIES.value, str(field)))
        if self._proposed is None and not without:
            return any(named for _, named in rows)
        read = (self.reading(_field_of(species), without) for species, _ in rows.fetchall())
        return any(each is not None and each.judgement.names_sensitive_species for each in read)

    def _species_is_final(self, track: object, without: frozenset[ObservationId]) -> bool:
        # The state of the species field as the last judgement left it, which is the state at
        # the arrival being handled, since the subscriber handles records in arrival order. A
        # reading without some answers judges the species without them too.
        rows = self._connection.execute(_SPECIES_STATE, (str(track), FieldKind.SPECIES.value))
        return any(
            self.final_without(_field_of(species), without)
            if without
            else state == FieldState.FINAL.value
            for species, state in rows.fetchall()
        )

    def _animal_species(self, track: object) -> frozenset[FieldValueId]:
        rows = self._connection.execute(_ANIMAL_SPECIES, (str(track), FieldKind.SPECIES.value))
        return frozenset(_value_of(value) for (value,) in rows)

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
        organisation = OrganisationId(uuid.UUID(str(organisation_text)))
        reading = self._reading(observation_field, kind, several, organisation)
        if reading is None:
            return None
        return judge((), reading.shape, reading.versions)

    def _reading(
        self,
        observation_field: ObservationFieldId,
        kind: object,
        several: object,
        organisation: OrganisationId,
    ) -> _Reading | None:
        # The handler of the record wrote its rows before the judge runs, and the judge writes
        # no field, value or version, so what this instance read stays true while it lives.
        if observation_field not in self._readings:
            versions = self._versions_of(organisation)
            self._readings[observation_field] = (
                None
                if not versions
                else self._read(observation_field, kind, several, versions, organisation)
            )
        return self._readings[observation_field]

    def _read(
        self,
        observation_field: ObservationFieldId,
        kind: object,
        several: object,
        versions: list["_Version"],
        organisation: OrganisationId,
    ) -> _Reading:
        text = str(observation_field)
        # A species field of one value for each answer votes at every rank (D-293). A field that
        # takes several species votes on each value alone, present or absent (D-688).
        ranked = FieldKind(str(kind)) is FieldKind.SPECIES and not several
        shape = FieldShape(
            FieldKind(str(kind)),
            bool(several),
            self._listed(observation_field),
            sensitive_values=self._sensitive(_SENSITIVE_SPECIES),
            blank_value=self._value_termed(text, "blank"),
            animal_value=self._value_termed(text, "animal"),
            species=read_species_list(self._connection, observation_field) if ranked else None,
        )
        # Each version marks its own sensitive species (D-696, D-948) and rules from its arrival
        # until the next version's arrival (D-1095). Species.sensitive holds the marks of the
        # version that rules now, so an earlier version's marks come from its own settings. Each
        # version also places the species in its own groups (A67), which rule for as long.
        placements = [
            read_placement(self._connection, version.identifier)
            if shape.kind is FieldKind.SPECIES
            else NO_PLACEMENT
            for version in versions
        ]
        read = [
            RuleVersion(
                version.rule,
                shape.sensitive_values
                if version.ruling
                else self._sensitive(_SENSITIVE_IN_VERSION, version.identifier),
                # Each version sets the accepted rank of each species group too (D-294, A207).
                read_accepted_ranks(self._connection, version.identifier)
                if ranked
                else NO_ACCEPTED_RANKS,
                None if shape.species is None else shape.species.placed_in(placement),
            )
            for version, placement in zip(versions, placements, strict=True)
        ]
        # Each calibration that counted rules from its arrival too, in the same line (D-731).
        arrivals = [
            VersionArrival(
                version.arrival,
                each,
                version.weights,
                RecordId(uuid.UUID(version.identifier)),
                placement,
            )
            for version, each, placement in zip(versions, read, placements, strict=True)
        ]
        line = self._calibrations.follow(organisation, observation_field, shape.kind, arrivals)
        agreeing = agreeing_answers_asked(self._connection, observation_field)
        if not isinstance(self._proposed, ProposedVersion):
            return _Reading(shape, line, tuple(arrivals), agreeing)
        if agreeing is not None:
            # The coordinator sees what the number that she is setting would do (UC-37 main.2).
            agreeing = self._proposed.agreeing_answers.get(observation_field, agreeing)
        # A signed version reads the calibration in force from its arrival (D-731), so the
        # version being set joins the line last and reads it too. Otherwise a field that a
        # calibration reopened would show as becoming Final under a version that changes nothing.
        arrivals.append(self._proposed.arriving_after(line, shape.species))
        line = self._calibrations.follow(organisation, observation_field, shape.kind, arrivals)
        return _Reading(shape, line, tuple(arrivals), agreeing)

    def _sensitive(self, statement: str, *values: str) -> frozenset[FieldValueId]:
        rows = self._connection.execute(statement, values).fetchall()
        return frozenset(_value_of(value) for (value,) in rows)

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

    def _versions_of(self, organisation: OrganisationId) -> list["_Version"]:
        if organisation not in self._versions:
            rows = self._connection.execute(_VERSIONS, (str(organisation),)).fetchall()
            versions = [_Version.of(row) for row in rows]
            # Every computer orders the versions by their arrival keys, as it orders the answers
            # (D-694, D-1091).
            versions.sort(key=lambda version: arrival_order(version.arrival))
            self._versions[organisation] = versions
        return self._versions[organisation]

    def _listed(self, observation_field: ObservationFieldId) -> tuple[ListedValue, ...]:
        rows = self._connection.execute(
            "SELECT id, added_at FROM field_value WHERE field = ? ORDER BY id",
            (str(observation_field),),
        ).fetchall()
        return tuple(
            ListedValue(FieldValueId(uuid.UUID(str(value))), _instant(added_at))
            for value, added_at in rows
        )

    def _given(
        self, asked: "_AnsweredField", without: frozenset[ObservationId], *, silent: bool
    ) -> "_GivenAnswers":
        # An answer that names an individual of another species gives no vote, as a discarded one
        # gives none, and stays in the history (UC-48 E2).
        rows = self._connection.execute(_COUNTED_ANSWERS, (str(asked.identifier),)).fetchall()
        answers = [each for each in self._counted(rows, asked) if each.answer not in without]
        not_counted = self._not_counted(asked.identifier)
        if silent:
            return _GivenAnswers((), tuple(not_counted), tuple(answers))
        strangers = (
            NamedIndividuals(self._connection).of_another_species(asked.identifier)
            if asked.individual
            else frozenset()
        )
        not_counted.extend(
            NotCountedAnswer(each.answer, each.author, each.arrival, each.made_at)
            for each in answers
            if each.answer in strangers
        )
        voting = tuple(each for each in answers if each.answer not in strangers)
        return _GivenAnswers(voting, tuple(not_counted), ())

    def _counted(
        self, rows: Sequence[tuple[Any, ...]], asked: "_AnsweredField"
    ) -> list[CountedAnswer]:
        pooled = pooled_proposals(self._connection, asked.identifier) if asked.individual else {}
        chosen: dict[str, set[FieldValueId]] = {}
        for answer, value in self._connection.execute(
            "SELECT v.observation, v.field_value FROM observation_values v"
            " JOIN observation o ON o.id = v.observation WHERE o.field_of_a_sequence = ?",
            (str(asked.identifier),),
        ):
            chosen.setdefault(str(answer), set()).add(FieldValueId(uuid.UUID(str(value))))
        return [
            CountedAnswer(
                answer=ObservationId(uuid.UUID(str(answer))),
                author=PersonId(uuid.UUID(str(author))),
                arrival=_arrival(arrived_at, answer),
                role=None if role is None else Role(str(role)),
                kind=AnswerKind(str(kind)),
                values=frozenset(chosen.get(str(answer), ())) | self._named(named, pooled),
                number=None if number is None else float(number),
                flagged=bool(flagged),
                made_at=_instant(made_at),
                on_hand=self._on_hand(asked.organisation, _arrival(arrived_at, answer)),
                unknown_votes=asked.individual,
            )
            for answer, author, arrived_at, role, kind, flagged, number, made_at, named in rows
        ]

    @staticmethod
    def _named(
        individual: object, pooled: Mapping[FieldValueId, FieldValueId]
    ) -> frozenset[FieldValueId]:
        # An answer on the individual field votes for the individual it names, whose identifier
        # is the vote's option, as a value's identifier is the option of a list field. The merges
        # that had arrived by each arrival send the vote on to the code kept (UC-49 V1, V5). A
        # proposed individual votes for the first proposed for the animal (UC-48 V1).
        if individual is None:
            return frozenset()
        named = _value_of(individual)
        return frozenset({pooled.get(named, named)})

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
            " final_stamp = ?, final_record = ?, final_blank = ?, number_ahead = ?,"
            " reopened_by_expert = ? WHERE id = ?",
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
                judgement.history.reopened_by_expert,
                str(field),
            ),
        )
        # The values of a Final field, and the values ahead of one that is not, lie beside its
        # state, so a query or another module's view reads them and never repeats the vote
        # (D-1046, D-530). Each judgement rewrites every list in the same transaction, so a field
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
        # Every read of sightings reads the track, so the judge keeps it in the same transaction.
        self._connection.execute(_NAME_TRACK, (str(field), str(field), FieldKind.INDIVIDUAL.value))
        self._connection.execute(
            "DELETE FROM field_of_a_sequence_values_ahead WHERE field_of_a_sequence = ?",
            (str(field),),
        )
        self._connection.executemany(
            "INSERT INTO field_of_a_sequence_values_ahead (field_of_a_sequence, field_value)"
            " VALUES (?, ?)",
            [(str(field), str(value)) for value in judgement.values_ahead],
        )
        # Each rank of a species field becomes Final on its own (D-702), so an Open field may keep
        # the genus that its answers already agree on.
        self._connection.execute(
            "DELETE FROM field_of_a_sequence_final_ranks WHERE field_of_a_sequence = ?",
            (str(field),),
        )
        self._connection.executemany(
            "INSERT INTO field_of_a_sequence_final_ranks"
            " (field_of_a_sequence, rank, taxon, field_value) VALUES (?, ?, ?, ?)",
            [
                (
                    str(field),
                    final.rank.value,
                    final.taxon,
                    None if final.value is None else str(final.value),
                )
                for final in judgement.final_ranks
            ],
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


@dataclass(frozen=True)
class _Version:
    """One row of ``consensus_rule``, as the judge reads it.

    Attributes:
        identifier: The version's identifier, which its settings name.
        arrival: The arrival of its record, from which it ruled.
        ruling: Whether it rules the organisation now.
        rule: Its parameters, in points of the vote.
        weights: The weights of an animal and a blank answer, which turn a calibration's
            figures into points (D-731).
    """

    identifier: str
    arrival: ArrivalKey
    ruling: bool
    rule: Rule
    weights: Weights

    @classmethod
    def of(cls, row: tuple[object, ...]) -> "_Version":
        """Read one row of the statement ``_VERSIONS``.

        Args:
            row: The version, its arrival stamp and record, whether it rules now, and then its
                parameters in the order of RULE_PARAMETERS.

        Returns:
            The version.
        """
        identifier, arrived_at, arrived_record, ruling, *parameters = row
        named: dict[str, Any] = dict(zip(RULE_PARAMETERS, parameters, strict=True))
        named["individual_needs_expert"] = bool(named["individual_needs_expert"])
        return cls(
            str(identifier),
            _arrival(arrived_at, arrived_record),
            bool(ruling),
            Rule.of(RuleValues(**named)),
            Weights(float(named["animal_answer_weight"]), float(named["blank_answer_weight"])),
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

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One port per outside service.
        self,
        inner: RecordHandler,
        own: OwnFile,
        touched: TouchedFields,
        experts: ExpertsInForce | None = None,
        *,
        models: ModelReads | None = None,
        exchanges: ExchangesOfRecords | None = None,
    ) -> None:
        """Keep the handler, the module's file, the reader of the touched fields and the views.

        Args:
            inner: The handler that derives the record's own rows.
            own: The module's own file.
            touched: Names the fields of a sequence that the record changed.
            experts: Reads the experts on hand at an instant, or None where none is wired.
            models: Reads the detectors' thresholds, or None where no reader is wired.
            exchanges: Tells which exchange brought a record, for the notes that the report of an
                exchange reads, or None where none is wired.
        """
        self._inner = inner
        self._connection = own.connection
        self._touched = touched
        self._experts = experts
        self._models = models
        self._notes = ExchangeNotes(own.connection, exchanges)

    @classmethod
    def over(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One port per outside service.
        cls,
        factory: Callable[[OwnFile], RecordHandler],
        touched: TouchedFields,
        own: OwnFile,
        *,
        experts: ExpertsInForce | None = None,
        models: ModelReads | None = None,
        exchanges: ExchangesOfRecords | None = None,
    ) -> "FieldJudge":
        """Make the handler over the module's file, then compose it with the rule.

        The subscriber's table of handlers binds the first two arguments, and the subscriber
        gives the file and the readers of the experts and of the exchanges when it starts
        (pacha.annotation.subscriber).

        Args:
            factory: The maker of the handler that derives the record's own rows.
            touched: Names the fields of a sequence that the record changed.
            own: The module's own file.
            experts: Reads the experts on hand at an instant, or None where none is wired.
            models: Reads the detectors' thresholds, or None where no reader is wired.
            exchanges: Tells which exchange brought a record, or None where none is wired.

        Returns:
            The composed handler.
        """
        return cls(factory(own), own, touched, experts, models=models, exchanges=exchanges)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the handler, the rule and what it reads."""
        kind = type(self)
        reading = "" if self._experts is None else f" with {_qualified(type(self._experts))}"
        return (
            f"{reaction_name(self._inner)} judged by {kind.__module__}.{kind.__qualname__}"
            f" matching by {_qualified(MatchedTracks)}"
            f" boxing by {_qualified(VotedBoxes)}"
            f" queued by {_qualified(ReviewQueue)}"
            f" corrected by {_qualified(CorrectionQueue)}"
            f" freeing by {_qualified(CompleteSequences)}"
            f" completing by {_qualified(EmptiedAssignments)}"
            f" noting by {_qualified(Reopenings)} and {_qualified(ExchangeNotes)}"
            f" marking by {_qualified(NamedIndividuals)}"
            f" entering by {_qualified(NewIndividuals)}"
            f" checking by {_qualified(ExpertsChecks)}"
            f" with {_qualified(judge)} over {self._touched.__name__}{reading}"
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the record's rows, then the state and the queue entries of each field it touched.

        Args:
            record: The record.
            arrival: The record's arrival key, or None while the record waits.
        """
        # The author's open escalations are read before the record takes a field (UC-19 E7.1).
        emptied = EmptiedAssignments(self._connection, self._experts)
        hers = emptied.escalations_with_work(record.author, arrival)
        matched = MatchedTracks(self._connection, self._models)
        sequences = matched.sequences_of(record)
        self._inner.handle(record, arrival)
        # The answers of two tracks of one animal meet on one field before the rule reads them
        # (UC-37 main.1, UC-09 main.2, D-366).
        animals = matched.work_out(record, sequences, arrival)
        states = FieldStates(self._connection, self._experts)
        touched = _with_dependents(
            states,
            [
                *self._touched(self._connection, record, arrival),
                *matched.fields_of(animals, arrival),
            ],
        )
        # Who had work left is read before the states change, since only a record that takes the
        # last of it completes an assignment (UC-16 V6 and V14). The author's own act on a field
        # took it when the record's rows were written, so the judgement alone ends these waits.
        working = emptied.with_work_left(touched, arrival)
        # The states are read before the match moves the answers of a Final field to a field that
        # may stay Open, whose authors are then told (D-943).
        reopenings = Reopenings(self._connection, self._experts)
        were_final = reopenings.final_among(touched)
        matched.keep(animals, arrival)
        # The match may have made the species of an animal just now. The fields that depend on it
        # are then judged after it, as every other dependent field is (D-865).
        judged = self._judge(states, _with_dependents(states, touched), arrival)
        # A sequence whose asked fields are all Final is complete, and its open batch frees it,
        # once the record that changed the fields has arrived (D-904, D-370).
        CompleteSequences(self._connection).judge_fields(judged, arrival)
        if arrival is not None:
            emptied.complete(working, record, arrival, hers=hers)
            # The vote reads the records that arrived, so only an arrival takes a field out of
            # Final, and every computer notes the same authors to tell (D-943). The author of an
            # answer on an individual that waits for its species has a notice of its own (UC-48 E9).
            reopenings.note(
                were_final - NamedIndividuals(self._connection).waiting_for_species(were_final),
                arrival,
            )
            # A state counts from an arrival, so a record that waits here belongs to no exchange.
            self._notes.note(judged, record, arrival)
            of_judged = sequences_of(self._connection, judged)
            # The vote on the boxes reads the answers on the tracks that the match just wrote. A
            # box touches no field, so the sequence that its record names votes too (D-366, D-687).
            VotedBoxes(self._connection, self._models).keep({*sequences, *of_judged}, states)
            # A field that becomes Final may bring the Final sequences to the number at which the
            # experts' check starts, and a record that waits brings none (UC-47 V6, D-726).
            ExpertsChecks(self._connection, self._experts).follow(of_judged, arrival)

    def _judge(
        self,
        states: FieldStates,
        touched: Iterable[FieldOfASequenceId],
        arrival: ArrivalKey | None,
    ) -> list[FieldOfASequenceId]:
        """Derive the state and the queue entries of each field, and give the fields judged."""
        queue = ReviewQueue(self._connection)
        judged: dict[FieldOfASequenceId, FieldJudgement] = {}
        for field in touched:
            judgement = states.derive(field, arrival)
            if judgement is not None:
                queue.keep(field, judgement)
                judged[field] = judgement
                # Only an arrival gives a code, since every computer handles the arrivals in one
                # order and a waiting record changes no catalogue (UC-48 V1.2, D-1091).
                if arrival is not None:
                    self._enter_new_individuals(states, field, judgement, arrival)
        CorrectionQueue(self._connection, self._experts, states.judged_before).keep(judged, arrival)
        if arrival is not None:
            # A field's change may make its sequence Final or take it out of Final, so the draw of
            # each sequence runs once its fields are judged. A record that waits is on this
            # computer alone, so a draw for it would give an entry that no other computer holds
            # (D-1085, D-370).
            queue.draw_sequences_of(judged)
        return list(judged)

    def _enter_new_individuals(
        self,
        states: FieldStates,
        field: FieldOfASequenceId,
        judgement: FieldJudgement,
        arrival: ArrivalKey,
    ) -> None:
        new = NewIndividuals(self._connection)
        proposed = new.without_a_code(judgement.final_values)
        # The voters are read only for a field that is Final on a proposed individual, which few
        # fields are, since reading them again costs as much as the judgement.
        if proposed and (evidence := states.evidence(field)) is not None:
            new.enter(proposed, evidence.current_answers(), arrival)


def _with_dependents(
    states: FieldStates, touched: Iterable[FieldOfASequenceId]
) -> list[FieldOfASequenceId]:
    # A species that changes moves the fields that depend on it, so they are judged after every
    # field that the record touched, the species among them (D-865).
    fields = list(dict.fromkeys(touched))
    dependents = dict.fromkeys(
        dependent for field in fields for dependent in states.dependents_of(field)
    )
    return [*(field for field in fields if field not in dependents), *dependents]


class ExpertsLeft:
    """Hands a record to its handler, then marks again who has no expert left to take a field.

    The record may change who may still take a field, as the end of a holding, a doubt or a record
    of who is an expert does. The mark «necesita otro experto o un especialista» moves, and the
    field keeps its state (UC-19 V4, D-941). Its queue entries stay too, except the wait of an
    expert's correction, which the queue holds only while another expert may answer (UC-18 E2).
    The record may also leave an escalation with nothing to answer, which then completes (UC-19
    E7, E8.2).
    """

    def __init__(
        self,
        inner: RecordHandler,
        own: OwnFile,
        rows: TouchedFields,
        experts: ExpertsInForce | None = None,
    ) -> None:
        """Keep the record's handler, the module's file, the rows it names and the experts' reader.

        Args:
            inner: The handler that derives the record's own rows.
            own: The module's own file.
            rows: Names the fields of a sequence that the record may leave to nobody.
            experts: Reads the experts of an arrival, or None where none is wired.
        """
        self._inner = inner
        self._connection = own.connection
        self._rows = rows
        self._experts = experts

    @classmethod
    def over(
        cls,
        factory: Callable[[OwnFile], RecordHandler],
        rows: TouchedFields,
        own: OwnFile,
        experts: ExpertsInForce | None = None,
    ) -> "ExpertsLeft":
        """Make the record's handler over the module's file, then add the step of the mark.

        Args:
            factory: The maker of the handler that derives the record's own rows.
            rows: Names the fields of a sequence that the record may leave to nobody.
            own: The module's own file.
            experts: Reads the experts of an arrival, or None.

        Returns:
            The composed handler.
        """
        return cls(factory(own), own, rows, experts)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the handler and each step after it."""
        kind = type(self)
        reading = "" if self._experts is None else f" with {_qualified(type(self._experts))}"
        return (
            f"{reaction_name(self._inner)} then {kind.__module__}.{kind.__qualname__}"
            f" corrected by {_qualified(CorrectionQueue)}"
            f" completing by {_qualified(EmptiedAssignments)} over {self._rows.__name__}{reading}"
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the record's rows, then the marks and the completion that its arrival makes.

        Args:
            record: The record.
            arrival: The record's arrival key, or None while the record waits.
        """
        emptied = EmptiedAssignments(self._connection, self._experts)
        hers = emptied.escalations_with_work(record.author, arrival)
        self._inner.handle(record, arrival)
        if arrival is None:
            return
        states = FieldStates(self._connection, self._experts)
        fields = list(self._rows(self._connection, record, arrival))
        for field in fields:
            states.mark_without_expert(field, arrival)
        # A corrected field that waited on the coordinators' list joins the review queue once
        # another expert is active, and leaves it once none is (UC-18 E2, D-941).
        corrections = CorrectionQueue(self._connection, self._experts, states.judged_before)
        corrections.keep_corrections(fields, arrival)
        # This step judges no field, so only the author's own act took the last one from her.
        emptied.complete((), record, arrival, hers=hers)


class RoleAtArrival:
    """Hands an answer to its handler, locks work that locks, and keeps the author's role (D-914).

    An answer made through a review or an escalation assignment locks at once, at the first
    handing on the author's computer, since she sees the earlier answers when she saves it
    (D-737). At its arrival the answer keeps a role, once, so a later grant or removal of a role
    changes none of its weight (``AnswerRoles``). The step runs before the judge derives the field's
    state, so the query of the touched field only reads.
    """

    def __init__(
        self, inner: RecordHandler, own: OwnFile, experts: ExpertsInForce | None = None
    ) -> None:
        """Keep the answer's handler, the module's file and the reader of the experts.

        Args:
            inner: The handler that derives the answer's own rows.
            own: The module's own file.
            experts: Reads the experts and specialists of an arrival, which tells the role of an
                escalated answer; None where no reader is wired, so such an answer keeps no role.
        """
        self._inner = inner
        self._connection = own.connection
        self._roles = AnswerRoles(own.connection, experts)

    @classmethod
    def over(
        cls,
        factory: Callable[[OwnFile], RecordHandler],
        own: OwnFile,
        experts: ExpertsInForce | None = None,
    ) -> "RoleAtArrival":
        """Make the answer's handler over the module's file, then add the step of the role.

        Args:
            factory: The maker of the handler that derives the answer's own rows.
            own: The module's own file.
            experts: Reads the experts and specialists of an arrival, or None.

        Returns:
            The composed handler.
        """
        return cls(factory(own), own, experts)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the answer's handler and this step."""
        kind = type(self)
        # A change of the role that an answer keeps changes this text, so every file replays once
        # and gives the escalated answers already handled their role (C52 of D-1079).
        return (
            f"{reaction_name(self._inner)} with {kind.__module__}.{kind.__qualname__},"
            " an escalated answer in the role of its holder's grant,"
            " or at its issue once a decision counts it"
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the answer's rows, lock review work, then keep the role once the answer arrives.

        Args:
            record: The answer's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        self._inner.handle(record, arrival)
        # The lock needs no arrival: a waiting answer already shows its author the earlier ones,
        # and its file may wait a day in the outbox (QA-2, D-737).
        lock_work_answer(self._connection, ObservationId(record.identifier))
        if arrival is not None:
            self._roles.keep(RecordId(record.identifier), arrival)


type AnswersOfAct = Callable[[sqlite3.Connection, RecordId], Iterable[RecordId]]
"""Names the answers whose role one record may give, after its handler ran."""


class RoleOfLateAnswers:
    """Hands a record to its handler, then keeps the role of each late answer that it reaches.

    Annotation may have kept an answer without a role, and two records give it one (CE-7):

    - The decision that counts the answer. The role of the author's escalation had ended when the
      answer arrived, or the take of her batch did not count.
    - The take, when a decision counted the answer before the take arrived.
    """

    def __init__(
        self,
        inner: RecordHandler,
        own: OwnFile,
        answers: AnswersOfAct,
        experts: ExpertsInForce | None = None,
    ) -> None:
        """Keep the record's handler, the module's file and the two readers.

        Args:
            inner: The handler that derives the record's own rows.
            own: The module's own file.
            answers: Names the answers whose role the record may give.
            experts: Reads the experts and specialists of an arrival, or None.
        """
        self._inner = inner
        self._connection = own.connection
        self._answers = answers
        self._roles = AnswerRoles(own.connection, experts)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the handler, this step and the answers it reads."""
        # A change of how a decision counts an answer renames its handler, so every file replays
        # once and counts the answers by the new rule (C52 of D-1079).
        kind = type(self)
        return (
            f"{reaction_name(self._inner)} with {kind.__module__}.{kind.__qualname__}"
            f" over {self._answers.__name__}"
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the record's rows, then keep the role of each answer that it reaches.

        Args:
            record: The record: a decision on late acts, or a take.
            arrival: The record's arrival key, or None while the record waits.
        """
        self._inner.handle(record, arrival)
        if arrival is None:
            return
        for answer in self._answers(self._connection, record.identifier):
            self._roles.keep(answer, arrival)


class AnswerRoles:
    """Gives each answer that arrived the role in which it votes, once and for good (D-914).

    A review answer keeps the role of its assignment's kind, and an escalated answer the role of
    its holder's grant (D-270, D-371). A take that did not count has no assignment, so an answer
    that a coordinator counts there takes the role of the take's work (CE-7).
    """

    def __init__(self, connection: sqlite3.Connection, experts: ExpertsInForce | None) -> None:
        """Keep the connection to the module's file and the reader of the experts.

        Args:
            connection: The connection to Annotation's own file.
            experts: Reads the experts and specialists of an arrival, or None where no reader is
                wired, so an escalated answer keeps no role.
        """
        self._connection = connection
        self._experts = experts

    def keep(self, answer: RecordId, arrival: ArrivalKey) -> None:
        """Keep the role of an answer that has none yet.

        Only the holder's answer takes the role of an assignment (UC-10 E23). A late answer that a
        coordinator's decision counted votes in the role for which the escalation chose its author,
        although her grant ended before the answer arrived (CE-7). One whose take did not count
        votes in the role of the take's work, if the person of the take had held such a role. Any
        other answer without a grant at its arrival keeps no role (UC-36 V2).

        Args:
            answer: The answer.
            arrival: The arrival from which the answer counts: its own, or that of the decision.
        """
        found = self._connection.execute(
            "SELECT a.assignment, m.kind, m.holder, m.issued_at, a.counted_later_at FROM answer a"
            " LEFT JOIN assignment m ON m.id = a.assignment AND m.holder = a.classified_by"
            " WHERE a.id = ? AND a.author_role IS NULL",
            (str(answer),),
        ).fetchone()
        if found is None:
            # The answer has its role already.
            return
        assignment, work, held_by, issued_at, counted_later_at = found
        if assignment is None:
            # Only an expert corrects, so a correction carries her role (I-19, D-914).
            self._write_role(answer, Role.EXPERT)
            return
        if work is None:
            self._keep_from_uncounted_take(answer)
            return
        kind = AssignmentKind(str(work))
        role = ROLE_OF_WORK.get(kind)
        if kind is AssignmentKind.ESCALATION:
            holder = PersonId(uuid.UUID(str(held_by)))
            role = self._granted_role(holder, arrival)
            if role is None and counted_later_at is not None:
                issued = ArrivalKey(dt.datetime.fromisoformat(str(issued_at)), LAST_RECORD)
                role = self._granted_role(holder, issued)
        if role is not None:
            self._write_role(answer, role)

    def _keep_from_uncounted_take(self, answer: RecordId) -> None:
        # The answer has its role already, another person holds its assignment, or its take did not
        # count and left none. Only the person of the take, who had held a role for its work, votes
        # in the role of that work, so a former annotator's answer never weighs as an expert's
        # (UC-10 E23). The test of ``qualified`` is a second guard: ``late_answers`` keeps the
        # answers of a person without such a role from counting at all.
        taken = self._connection.execute(
            "SELECT t.kind FROM answer a JOIN arrived_take t"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " ON t.id = a.assignment AND t.holder = a.classified_by"
            " WHERE a.id = ? AND a.author_role IS NULL AND t.qualified = 1"
            f" AND {COUNTS_ONCE_FINAL.format(answer='a')}",
            (str(answer),),
        ).fetchone()
        if taken is not None:
            self._write_role(answer, ROLE_OF_WORK[AssignmentKind(str(taken[0]))])

    def _write_role(self, answer: RecordId, role: Role) -> None:
        self._connection.execute(
            "UPDATE answer SET author_role = ? WHERE id = ?", (role.value, str(answer))
        )

    def _granted_role(self, holder: PersonId, arrival: ArrivalKey) -> Role | None:
        # Her grant when the answer arrived fixes its weight, and a later grant or removal changes
        # nothing. A person who holds both grants answers as an expert (D-270, D-371).
        if self._experts is None:
            return None
        organisation = self._experts.organisation_of(holder)
        if organisation is None:
            return None
        on_hand = self._experts.experts_at(organisation, arrival)
        if holder in on_hand.experts:
            return Role.EXPERT
        return Role.SPECIALIST if holder in on_hand.specialists else None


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

    A new field has no answer yet, and the rule gives it the answers it still needs from the
    start (D-235). The answer of the same act may come first, since their identifiers sort at
    random inside their file (D-1091), and the rule then reads that answer here.

    Args:
        connection: The connection to Annotation's own file, which the name does not read.
        record: The field's record.
        arrival: The record's arrival key, which the field does not read.

    Returns:
        The field of a sequence that the record creates, or nothing when its body was unread.
    """
    del connection, arrival  # The record's body alone names the field.
    body = read_sequence_field(record)
    return [] if body is None else [body.identifier]


def field_of_the_version(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the rows of a field whose readers a version changed, once the version arrives.

    Args:
        connection: The connection to Annotation's own file.
        record: The record of a version of an observation field.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence that answer the observation field, or nothing while it waits or
        when the version leaves the readers as they were.
    """
    if arrival is None:
        return []
    rows = connection.execute(
        "SELECT f.id FROM field_of_a_sequence f JOIN field_version v ON v.entity = f.field"
        " LEFT JOIN field_version earlier ON earlier.id = v.supersedes"
        " WHERE v.id = ? AND json_extract(v.body, '$.readers')"
        # A version that replaces the founding's field, which no record versioned, replaces a
        # field that every member reads.
        " IS NOT COALESCE(json_extract(earlier.body, '$.readers'), ?) ORDER BY f.id",
        (str(record.identifier), FieldReaders.EVERY_MEMBER.value),
    ).fetchall()
    return [_field_of(field) for (field,) in rows]


def fields_of_the_setting(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the rows of the field whose agreeing answers a record sets, once the record arrives.

    Args:
        connection: The connection to Annotation's own file.
        record: The record of a field's agreeing answers.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence that answer the restricted field, or nothing while it waits.
    """
    if arrival is None:
        return []
    rows = connection.execute(
        "SELECT id FROM field_of_a_sequence WHERE field = ? ORDER BY id",
        (str(record.body.get("field")),),
    ).fetchall()
    return [_field_of(field) for (field,) in rows]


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


def versioned_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give every field of the organisation once a new version of its rule comes into force.

    The version's arrival reads every answer again under the new values (D-694). A version that
    waits, that does not count or that lost to an earlier change keeps no row, so it changes no
    reading and names no field (UC-37 E3.1).

    Args:
        connection: The connection to Annotation's own file.
        record: The version's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence of the organisation, or nothing.
    """
    kept = connection.execute(
        "SELECT 1 FROM consensus_rule WHERE id = ?", (str(record.identifier),)
    ).fetchone()
    return [] if kept is None else ruled_fields(connection, record, arrival)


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
