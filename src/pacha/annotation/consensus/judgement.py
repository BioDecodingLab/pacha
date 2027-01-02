"""The state of one field of a sequence, which the consensus rule derives from its answers.

The field is Unannotated with no current answer and Open from the first. It becomes Final when
every standing of its vote meets what the rule demands and nothing holds it for an expert
(D-246, D-691). The general rule demands the ordinary target and three agreeing people, an
expert counting as two. The following cases change what the rule demands:

- A species field where any current answer names a sensitive species needs the sensitive target
  and, among those who agree, two experts or one expert beside two annotators (D-741, D-948).
- The individual field of an animal whose species is sensitive needs the sensitive target too
  (D-727). It asks no mix of D-741, and the one expert of D-286 is not demanded yet.
- A blank needs four people who answer blank, no detection and no answer that reports an animal
  (D-277, D-978). An animal answer or a detection beside a leading blank holds the field for the
  expert of the blank sweep. A blank that was Final when the first dispute arrived stays Final,
  disputed, until an expert answers (D-247).
- An annotator's unknown holds the field as a flag does, and an expert's unknown is a vote, so
  two experts' unknown make the field Final as unknown (D-564, D-748).
- A species field votes at each rank of the taxonomy and becomes Final at the accepted rank of its
  species group or finer (D-293, D-294, pacha.annotation.consensus.ranks). An answer coarser than
  that rank holds the finer ranks for an expert as a flag does (UC-02 V3).
- While the organisation has no active expert, the expert that a flag or a sensitive species
  needs is waived, and the field needs the sensitive target alone (D-273). The waiver is judged
  with the experts on hand when each answer arrived, and a field made Final under it stays Final
  until an expert answers it (D-947).
- A field that is not Final once it holds the annotators' answers that the rule grants before
  the experts waits for them, while an expert is on hand (UC-06 V5, D-986).

The rule reads the answers, the detector's boxes, the versions of the rule and, in an individual
field, the merges of two individuals and their undoing in the arrival order that every computer
shares (D-694, D-1091), so a field's state follows from what had arrived by each arrival. Each
arrival reads the version in force at it, and a version's own arrival reads every answer again
under the new values (D-694, D-695, D-1095). A merge's arrival, and its undoing's, reads every
answer again under the codes that stand at it (UC-49 V1.1, V5.2, D-1015).

Beside the state, the judgement counts the further people that the field takes if every next
answer agrees with its leader: the annotators of an annotation batch and the experts of a review
batch. Those counts limit the people of a batch (D-541, D-545). Each further person counts at the
starting reliability of her role in the rule in force, so the counts never read what a
calibration learns of one person (UC-07 step 4). A field that is not Final also carries the
values or the number that its vote puts ahead, and a tie carries none (D-530). An export takes
them at the second and third evidence levels: Final fields with the fields an expert answered,
and every human answer.
"""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Final

from pacha.annotation.consensus.cases import (
    NO_WAIVER,
    NOTHING_NEEDED,
    Case,
    Need,
    Waiver,
    annotators_answering,
    names_sensitive_species,
)
from pacha.annotation.consensus.demand import Mix
from pacha.annotation.consensus.detector import NOTHING_DETECTED, Detector, DetectorFinding
from pacha.annotation.consensus.experts import Availability
from pacha.annotation.consensus.history import (
    NO_HISTORY,
    FieldHistory,
    FinerRankWait,
    Waits,
    latest_spell,
    waits_for_a_second_expert,
)
from pacha.annotation.consensus.ranks import (
    FinalRank,
    RankVote,
    agrees_with,
    annotators_agreeing,
    answers_disagree,
    complete_answer_leaves_species_open,
    final_ranks,
    rank_asked,
    rank_votes,
)
from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    CountedAnswer,
    FieldShape,
    NotCountedAnswer,
    OptionVote,
    Points,
    Rule,
    Standing,
    ahead_of,
    arrival_order,
    casts_vote,
    contest_of,
    current,
    deciding_options,
    final_kind_of,
)
from pacha.annotation.consensus.taxa import (
    NO_ACCEPTED_RANKS,
    RANKS,
    AcceptedRanks,
    SpeciesList,
)
from pacha.annotation.merges import OptionMove, Sent, follow_merges, sent_after
from pacha.shared_kernel.enumerations import AnswerKind, FieldState, FinalKind, TaxonRank
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId, ObservationId
from pacha.shared_kernel.values import ArrivalKey

_NO_LEAD: Final = Points(0)


@dataclass(frozen=True)
class FieldJudgement:  # pylint: disable=too-many-instance-attributes  # The derived attributes.
    """The state that the rule derives for one field of a sequence, with its derived attributes.

    Attributes:
        state: Unannotated, Open or Final.
        final_kind: How the field is Final, or None while it is not.
        final_number: The number that a Final number field reached, or None.
        lead: How far the leading option leads the next one. A field that takes several values
            gives the smallest lead among its values. A species field that is not Final gives
            the lead at the coarsest rank that would make it Final, and a Final one the lead at
            its settled rank.
        answers_still_needed: How many more agreeing answers the rule needs.
        superseded: The answers that their author's own newer answer replaced (D-241).
        needs_another_expert: Whether the field waits for an expert and no expert on hand may
            answer it (D-914, D-941).
        final_under_waiver: Whether it became Final, or Final at its settled rank, under the
            waiver of an absent expert and no expert has answered it since (D-273, D-947).
        names_sensitive_species: Whether any current answer names a sensitive species (D-948).
        disputed_blank: Whether it is Final as blank and an animal answer or a detector's box
            that arrived later disputes it (D-247, D-277).
        final_values: The values that a Final field reached (A84): its one value, or each value
            that its vote found present in a field that takes several (D-688). A number field
            keeps its number instead, and a field Final as not visible or unknown has none. A
            species field gives the value of its settled rank, and none when the list holds only
            finer values of that taxon; `final_ranks` then names it.
        final_blank: Whether it is Final as blank, which the blank sweep draws from (D-277).
        history: When it became Final, when it last waited for an expert for each reason of the
            review queue, and whether an expert's answer took it out of Final.
        more_annotators: The further agreeing annotators that the field takes before it becomes
            Final or goes to the experts (D-541). A hold by a flag, an annotator's unknown or a
            disputed blank leaves 0, and so do a leading expert's unknown, an expert's answer that
            took the field out of Final and a sensitive species' species that went to the experts
            (D-246, D-914, D-943, D-944). A flag or an annotator's unknown whose expert the rule
            waives holds nothing, so annotators count toward the stricter lead (D-273).
        more_experts: The further agreeing experts or specialists that would make the field
            Final, which limits a review batch (D-545); 0 for a Final field, which a review
            batch still gives its one expert.
        values_ahead: The values that the vote of a field that is not Final puts ahead, which
            an export at the second and third evidence levels takes (D-530). A field of one value
            carries its leader, and a field that takes several carries each value whose present
            leads its absent (D-688). A species field carries the leader of the finest rank whose
            vote leads with a value of the list. Once a rank is Final, only a leader that agrees
            with its taxon counts, since the ranks nest (D-293). A tie, a leading not visible or
            unknown, and a Final field carry none; a Final field keeps its final values instead.
        number_ahead: The number that leads the vote of a number field that is not Final, read
            as `final_number` is read for a Final field (D-530). None means one of five cases: a
            tie among the numbers or between numbers and not visible, a leading not visible or
            unknown, a field with no vote, a Final field, or a field that takes no number.
        mixes: The mixes of further agreeing experts and annotators that would each make the
            field Final, which UC-16 shows beside the field; none for a Final field.
        options: What each option of the contest that holds the field's lead back received, the
            leading option first, which UC-16 shows after an answer (main.4). The vote that
            decides the field adds them, so the screen never sums the points again (D-1046).
        final_ranks: The ranks at which a species field is Final, the settled rank first (D-293,
            D-702). An Open field has them too, once a rank coarser than PACHA asks is Final.
        decided_lead: The lead of the answer that the rule decides on a field that is not Final.
            A species field gives the lead at the rank of its value ahead, or at its settled rank
            when that is finer (UC-47 V2). A species field with neither, and any other field,
            gives `lead`. A Final field gives 0, since its `lead` is already that of its answer.
    """

    state: FieldState
    final_kind: FinalKind | None
    final_number: float | None
    lead: Points
    answers_still_needed: int
    superseded: frozenset[ObservationId]
    needs_another_expert: bool = False
    final_under_waiver: bool = False
    names_sensitive_species: bool = False
    disputed_blank: bool = False
    final_values: frozenset[FieldValueId] = frozenset()
    final_blank: bool = False
    history: FieldHistory = NO_HISTORY
    more_annotators: int = 0
    more_experts: int = 0
    values_ahead: frozenset[FieldValueId] = frozenset()
    number_ahead: float | None = None
    mixes: tuple[Mix, ...] = ()
    options: tuple[OptionVote, ...] = ()
    final_ranks: tuple[FinalRank, ...] = ()
    decided_lead: Points = _NO_LEAD


@dataclass(frozen=True)
class DiscardedAnswers:
    """The answers that an act discards, read before the file holds its record (UC-07 V1.2).

    Attributes:
        answers: The answers.
        judged: Each field of a sequence that loses one of them, as the rule judges it without
            them.
    """

    answers: frozenset[ObservationId] = frozenset()
    judged: Mapping[FieldOfASequenceId, FieldJudgement] = MappingProxyType({})


@dataclass(frozen=True)
class RuleVersion:
    """One version of the consensus rule, as the fields of one observation field read it.

    Attributes:
        rule: Its parameters, in points of the vote.
        sensitive_values: The values of the field that it marks as sensitive species, which
            ask the stricter rule (D-696, D-948).
        accepted_ranks: The accepted rank that it gives each species group, at which PACHA stops
            asking (D-294, D-702).
        species: The species list in the groups of the version, for a field that votes at every
            rank (A67); None keeps the list of the field's shape as it stands.
    """

    rule: Rule
    sensitive_values: frozenset[FieldValueId] = frozenset()
    accepted_ranks: AcceptedRanks = NO_ACCEPTED_RANKS
    species: SpeciesList | None = None

    def read(self, shape: FieldShape) -> FieldShape:
        """Give the shape with this version's sensitive species, groups and accepted ranks."""
        return replace(
            shape,
            sensitive_values=self.sensitive_values,
            accepted_ranks=self.accepted_ranks,
            species=shape.species if self.species is None else self.species,
        )


@dataclass(frozen=True)
class RuleVersions:
    """The versions of an organisation's rule that arrived, each in force from its arrival.

    A version rules from its arrival until the next version's arrival (D-1095). Two coordinators'
    changes over one version leave only the first that arrived (D-698), so the versions follow
    each other in one line on every computer.

    Attributes:
        first: The version in force before every later one, which the founding gives (D-1098).
        later: Each later version with the key of its arrival, in any order.
    """

    first: RuleVersion
    later: tuple[tuple[ArrivalKey, RuleVersion], ...] = ()

    def newest(self) -> RuleVersion:
        """Give the version in force after the last arrival, which the screens that read a vote use.

        Returns:
            The later version with the latest arrival, or the first version when none arrived.
        """
        if not self.later:
            return self.first
        return max(self.later, key=lambda arrival: arrival_order(arrival[0]))[1]


@dataclass(frozen=True)
class _Weighing:  # pylint: disable=too-many-instance-attributes  # Each part a reading derives.
    """One reading of a field's current answers under one waiver.

    Its number and values are those that the vote puts ahead. A Final reading becomes Final with
    them, and a reading that is not Final gives those of each leader that is not tied (D-530). A
    flag, or an answer coarser than PACHA asks, marks a reading that is not Final as flagged, and
    the flag stands while the rule does not waive its expert.
    """

    final_kind: FinalKind | None
    number: float | None
    lead: Points
    need: Need
    waits_for_expert: bool
    final_blank: bool
    disputed: bool
    values: frozenset[FieldValueId] = frozenset()
    flagged: bool = False
    flag_stands: bool = False
    several_taxa: bool = False
    coarser_answer: bool = False
    sent_to_experts: bool = False
    # As many annotators as the rule asks before the experts answered, and the field is not Final.
    unsettled: bool = False
    options: tuple[OptionVote, ...] = ()
    final_ranks: tuple[FinalRank, ...] = ()
    decided_lead: Points = _NO_LEAD

    @property
    def settled_rank(self) -> TaxonRank | None:
        """The finest rank that is Final, or None where no rank is (D-293)."""
        return self.final_ranks[0].rank if self.final_ranks else None


@dataclass(frozen=True)
class _Ground:
    """A Final reading that keeps the field Final while later readings are not.

    Attributes:
        weighing: The reading at which the field stood Final.
        waived: The experts whose waiver that reading needed to be Final, if any.
    """

    weighing: _Weighing
    waived: Waiver

    @property
    def under_waiver(self) -> bool:
        """Whether the reading was Final only under the waiver of an absent expert."""
        return self.waived != NO_WAIVER

    def after(self, reading: _Weighing) -> "_Ground | None":
        """Tell whether the ground still stands after a reading that is not Final.

        A field made Final under the waiver stays Final until an expert answers it (D-947). A
        blank stays Final only while an animal answer or a detector's box disputes it, since
        any other answer that lowers its lead reopens it as it reopens every field (D-247).

        Args:
            reading: The reading of the answers and boxes that had arrived by a later arrival.

        Returns:
            This ground while it stands, or None.
        """
        if self.under_waiver or (self.weighing.final_blank and reading.disputed):
            return self
        return None

    def holds_finer_rank_than(self, reading: _Weighing) -> bool:
        """Tell whether a reading reaches only a coarser rank of what the waiver made Final.

        A species made Final under the waiver stays Final until an expert answers it (D-947). A
        later reading may find only its genus Final, as when an annotator answers after an expert
        joined and the hold of a coarser answer returns to the species.

        Args:
            reading: The reading of the answers that had arrived by a later arrival.

        Returns:
            True when the ground stands under the waiver, and the finest rank that is Final in
            the reading is a rank above the settled rank of the ground with the same taxon.
        """
        return (
            self.under_waiver
            and bool(reading.final_ranks)
            and reading.final_ranks[0] in self.weighing.final_ranks[1:]
        )


@dataclass(frozen=True)
class _Arrived:
    """What had arrived of a field by one arrival: its counted answers and the detector's boxes.

    Attributes:
        given: The counted answers that had arrived, in arrival order.
        boxed: Whether a box of the detector had arrived.
        expert_answered: Whether this arrival is an expert's or a specialist's answer.
        sent: Each option that a standing merge absorbed, with the option it went to.
    """

    given: tuple[CountedAnswer, ...]
    boxed: bool
    expert_answered: bool
    sent: Sent = ()

    @property
    def waiver(self) -> Waiver:
        """The waiver of this reading, which the newest answer's experts on hand decide (D-947)."""
        return Waiver.at(self.given[-1].on_hand if self.given else None)


_NOTHING_ARRIVED: Final = _Arrived((), boxed=False, expert_answered=False)


@dataclass(frozen=True)
class _Box:
    """The arrival of one box of the detector on the field's sequence, which may dispute a blank.

    The box has a type of its own, so no empty value stands for it in the course of a field (C7
    of D-1066).
    """


_BOX: Final = _Box()


@dataclass(frozen=True)
class _Reading:
    """What one reading of a field reads beside its vote: the current answers, rule and waiver.

    Attributes:
        kept: The current answers.
        shape: The observation field, with the marks of the version in force.
        rule: The parameters of the version in force.
        waiver: The experts that the reading waives.
        boxed: Whether a box of the detector on the field's sequence had arrived.
        agreed: The most annotators who agree on one taxon where PACHA stops asking about it,
            whatever leads; 0 on a field without ranks, whose leader alone counts.
    """

    kept: Sequence[CountedAnswer]
    shape: FieldShape
    rule: Rule
    waiver: Waiver
    boxed: bool
    agreed: int = 0

    def of_contests(
        self, standings: Sequence[Standing], rank: TaxonRank = TaxonRank.SPECIES
    ) -> _Weighing:
        """Tell whether the standings of a field, or of one rank of it, meet the rule.

        Args:
            standings: The standings of the contests, the leading contest first.
            rank: The rank of a species field that the standing is of; a field without ranks
                ignores it.

        Returns:
            The reading.
        """
        rule, waiver = self.rule, self.waiver
        leader = standings[0].option
        case = Case.of(self.kept, self.shape, leader, waiver, boxed=self.boxed, rank=rank)
        demand = case.demand(rule, waiver)
        lead = Points(min(standing.lead for standing in standings))
        # A field with no vote has no person who agrees, and the rule asks for one at least.
        if not case.hold and all(demand.met_by(standing) for standing in standings):
            number = next((s.number for s in standings if s.number is not None), None)
            return _Weighing(
                final_kind_of(leader),
                number,
                lead,
                need=NOTHING_NEEDED,
                waits_for_expert=False,
                final_blank=case.blank_leads,
                disputed=case.disputed,
                # Each standing names the values of its leading option, so together they hold
                # the one value, or each value found present (A84, D-688).
                values=frozenset(value for standing in standings for value in standing.values),
                options=deciding_options(standings),
            )
        # Only experts' unknown answers vote for unknown, so a leading unknown waits for an
        # expert (D-914). A sensitive species waits only while no expert agrees on the leader,
        # since annotators may then finish it beside her (D-741).
        waits = (
            case.hold
            or (demand.experts is not None and demand.experts.waits_for_expert(standings[0]))
            or leader == AnswerKind.UNKNOWN.value
        )
        number, values = ahead_of(standings)
        sent = demand.experts is not None and demand.experts.takes_over(standings[0], self.agreed)
        # Once the field holds the answers of as many annotators as the rule grants before the
        # experts, it waits for them and no annotation batch asks it (UC-06 V5, D-692, D-986).
        # With no expert on hand nobody would answer it, so it stays with the annotators (D-947).
        unsettled = not waiver.flag and (
            annotators_answering(self.kept) >= rule.answers_before_experts
        )
        need = case.need(demand, rule, standings)
        return _Weighing(
            None,
            number,
            lead,
            # Annotators add nothing to a field that is with the experts (D-944, D-986).
            replace(need, annotators=0) if sent or unsettled else need,
            waits_for_expert=waits or unsettled,
            final_blank=False,
            disputed=case.disputed,
            values=values,
            flagged=case.flagged,
            flag_stands=case.flagged and not waiver.flag,
            sent_to_experts=sent,
            unsettled=unsettled,
            options=deciding_options(standings),
            decided_lead=lead,
        )


def _across_ranks(
    readings: Sequence[tuple[RankVote, _Weighing]], species: SpeciesList
) -> _Weighing:
    # Each rank becomes Final on its own (D-702), and the settled rank is the finest that is
    # Final (D-293). The field takes the reading of its settled rank once PACHA stops asking
    # there (D-294). Until then the field stays Open and shows what the rank asked still needs.
    # No leader whose family the list leaves out makes a family Final (UC-43 V2).
    final = [vote for vote, reading in readings if reading.final_kind is not None and vote.placed]
    ranks = final_ranks(final, species)
    at_rank = {vote.rank: reading for vote, reading in readings}
    if final and final[0].suffices:
        return replace(at_rank[final[0].rank], final_ranks=ranks)
    asked = rank_asked([vote for vote, _ in readings], final)
    # An export at the lower evidence levels takes the most precise value that leads, so a field
    # that only holds answers at the genus still gives the genus (D-530). A species of another
    # genus may lead while two species split the votes of the genus that is Final. The export
    # records that genus until its species is Final (D-293), so the species stays out.
    ahead = {
        vote.rank: reading.values
        for vote, reading in readings
        if reading.values and (not ranks or agrees_with(species.lineage_of(reading.values), ranks))
    }
    # The rule decides the finer of the value ahead and the taxon that is Final. The rank asked may
    # lead by more or by less, so the decision keeps the lead of its own rank (UC-47 V2).
    decided = min((*ahead, *(each.rank for each in ranks)), key=RANKS.index, default=asked)
    # An answer may leave open a rank finer than the one shown. The field waits for the experts
    # all the same while that answer stands (UC-06 V5).
    return replace(
        at_rank[asked],
        values=next(iter(ahead.values()), frozenset()),
        flagged=any(reading.flagged for _, reading in readings),
        flag_stands=any(reading.flag_stands for _, reading in readings),
        final_ranks=ranks,
        decided_lead=at_rank[decided].lead,
    )


@dataclass(frozen=True)
class _Scales:
    """What every reading of one field under one version shares.

    Attributes:
        shape: The observation field behind the field of the sequence, with the sensitive
            values and the accepted ranks of the version.
        rule: The version's parameters.
        finding: Whether the detector ran on the sequence and found nothing.
    """

    shape: FieldShape
    rule: Rule
    finding: DetectorFinding

    @classmethod
    def under(cls, version: RuleVersion, shape: FieldShape, finding: DetectorFinding) -> "_Scales":
        """Give the scales of one version for one field.

        Args:
            version: The version in force.
            shape: The observation field behind the field of the sequence.
            finding: Whether the detector ran on the sequence and found nothing.

        Returns:
            The scales, whose shape is the one that the version reads.
        """
        return cls(version.read(shape), version.rule, finding)

    def weigh(self, arrived: _Arrived, waiver: Waiver) -> _Weighing:
        """Weigh the current answers that had arrived by one arrival under one waiver.

        Args:
            arrived: What had arrived.
            waiver: The experts that the reading waives.

        Returns:
            The reading.
        """
        kept, votes = _voting(arrived)
        species = self.shape.species
        if species is not None:
            accepted = self.shape.accepted_ranks
            return replace(
                _across_ranks(self._weigh_ranks(arrived, waiver, species), species),
                several_taxa=answers_disagree(votes, species, accepted),
                coarser_answer=complete_answer_leaves_species_open(votes, species, accepted),
            )
        contest = contest_of(self.shape, votes, _detector_vote(self.rule, self.finding))
        reading = _Reading(kept, self.shape, self.rule, waiver, boxed=arrived.boxed)
        return reading.of_contests(contest.standings(votes, self.rule))

    def weigh_again(self, arrived: _Arrived, ground: _Ground) -> _Weighing:
        """Weigh the current answers again at the rank at which the field became Final.

        Args:
            arrived: What had arrived.
            ground: The ground on which the field stands Final.

        Returns:
            The reading of the ground's settled rank on a species field with ranks, and of the
            whole field otherwise.
        """
        species, rank = self.shape.species, ground.weighing.settled_rank
        if species is None or rank is None:
            return self.weigh(arrived, arrived.waiver)
        readings = self._weigh_ranks(arrived, arrived.waiver, species)
        return next(reading for vote, reading in readings if vote.rank is rank)

    def _weigh_ranks(
        self, arrived: _Arrived, waiver: Waiver, species: SpeciesList
    ) -> list[tuple[RankVote, _Weighing]]:
        kept, votes = _voting(arrived)
        accepted = self.shape.accepted_ranks
        agreed = annotators_agreeing(votes, species, accepted)
        reading = _Reading(kept, self.shape, self.rule, waiver, arrived.boxed, agreed)
        return [
            (vote, reading.of_contests([vote.standing], vote.rank))
            for vote in rank_votes(votes, species, accepted, self.rule)
        ]

    def only_under_waiver(self, arrived: _Arrived, reading: _Weighing) -> bool:
        """Tell whether a Final reading needed the waiver of its arrival.

        Args:
            arrived: What had arrived.
            reading: The reading of what had arrived under the arrival's waiver.

        Returns:
            True when the reading is Final and the same answers without the waiver are not, or
            are Final only at a coarser rank.
        """
        return self.waived_for(arrived, reading) != NO_WAIVER

    def waived_for(self, arrived: _Arrived, reading: _Weighing) -> Waiver:
        """Name the experts whose waiver a Final reading needed (D-273, D-947).

        The review queue tells the two apart: a field made Final under the flag's waiver waits
        there with the reason «flag», and one made Final under the sensitive species' waiver
        waits with the reason «sensitive species» (D-251, UC-16 pre).

        Args:
            arrived: What had arrived.
            reading: The reading of what had arrived under the arrival's waiver.

        Returns:
            For each expert, whether the same answers without that expert's waiver are not Final,
            or are Final only at a coarser rank; no waiver for a reading that is not Final.
        """
        waiver = arrived.waiver
        # Without a waiver no reading needs one, which spares two readings of most arrivals.
        if reading.final_kind is None or waiver == NO_WAIVER:
            return NO_WAIVER

        def needed(without: Waiver) -> bool:
            # A coarser answer holds the species and leaves its genus free, so the genus may be
            # Final where only the waiver makes the species Final (UC-02 V3).
            other = self.weigh(arrived, without)
            return other.final_kind is None or other.settled_rank is not reading.settled_rank

        return Waiver(
            flag=needed(replace(waiver, flag=False)),
            sensitive=needed(replace(waiver, sensitive=False)),
        )


@dataclass(frozen=True)
class _Moment:
    """One arrival of a field: its key, the version in force and what had arrived by then.

    Attributes:
        key: The arrival's key: an answer's, a detector's box's, a rule version's or a merge's.
        scales: The scales of the version in force at the arrival.
        arrived: What had arrived by then.
    """

    key: ArrivalKey
    scales: _Scales
    arrived: _Arrived


def _walk(course: Sequence[_Moment]) -> tuple["_Step", ...]:
    """Follow the field through its arrivals and give its reading and ground after each.

    An expert's or a specialist's answer ends every ground, since her answer decides the field
    afresh (D-246, D-947). A Final reading under the waiver starts a ground of the waiver, unless
    an earlier one holds a finer rank of the same species. Any other Final reading is the ground
    of a disputed blank, unless a ground of the waiver already stands (UC-37 post). The field is
    Final after an arrival exactly when a ground stands after it, since every Final reading starts
    or keeps one. A version's or a merge's arrival ends no ground, so a field made Final under the
    waiver stays Final under a stricter version, or after the undoing of a merge, until an expert
    answers it (D-947).

    Args:
        course: Each arrival, in arrival order.

    Returns:
        One step per arrival, in arrival order.
    """
    ground: _Ground | None = None
    steps: list[_Step] = []
    reopened = False
    for moment in course:
        scales, arrived = moment.scales, moment.arrived
        was_final = ground is not None
        if arrived.expert_answered:
            ground = None
        reading = scales.weigh(arrived, arrived.waiver)
        if ground is None or not ground.holds_finer_rank_than(reading):
            ground = _ground_after(ground, reading, scales.waived_for(arrived, reading))
        # A field that an expert's answer takes out of Final goes to the other experts until it is
        # Final again (D-943, UC-19 E7.1).
        reopened = ground is None and (reopened or (arrived.expert_answered and was_final))
        steps.append(_Step(moment.key, arrived, reading, ground, reopened=reopened))
    return tuple(steps)


def _ground_after(ground: _Ground | None, reading: _Weighing, waived: Waiver) -> _Ground | None:
    if waived != NO_WAIVER:
        return _Ground(reading, waived)
    if reading.final_kind is None:
        return None if ground is None else ground.after(reading)
    return ground if ground is not None and ground.under_waiver else _Ground(reading, NO_WAIVER)


@dataclass(frozen=True)
class _Step:
    """The field after one arrival: the reading of what had arrived and the ground that stands.

    Attributes:
        key: The arrival's key.
        arrived: What had arrived by then.
        reading: The reading under the arrival's waiver and version.
        ground: The ground that keeps the field Final, or None while it is not Final.
        reopened: Whether an expert's answer took the field out of Final, which it has not
            reached again.
    """

    key: ArrivalKey
    arrived: _Arrived
    reading: _Weighing
    ground: _Ground | None
    reopened: bool = False

    @property
    def waived(self) -> Waiver:
        """The experts whose waiver keeps the field Final after this arrival, if any."""
        return NO_WAIVER if self.ground is None else self.ground.waived


def _history(steps: Sequence[_Step]) -> FieldHistory:
    # The spells follow the arrival order that every computer shares, so all computers find the same
    # arrival for each spell (D-694, D-1091).
    keys = [step.key for step in steps]
    waits = list(_waits(steps))
    final = latest_spell((step.key, step.ground is not None) for step in steps)
    return FieldHistory(
        final_since=final.since if final is not None and final.holds else None,
        flag=latest_spell(zip(keys, (each.flag for each in waits), strict=True)),
        sensitive=latest_spell(zip(keys, (each.sensitive for each in waits), strict=True)),
        disagreement=latest_spell(zip(keys, (each.disagreement for each in waits), strict=True)),
        disputed=latest_spell(zip(keys, (each.disputed for each in waits), strict=True)),
        reopened_by_expert=bool(steps) and steps[-1].reopened,
    )


def _waits(steps: Sequence[_Step]) -> Iterator[Waits]:
    finer_rank = FinerRankWait()
    for step in steps:
        reading = step.reading
        disputed = Waits.for_the_blank_sweep(step.arrived.given, disputed=reading.disputed)
        if step.ground is not None:
            # A Final field waits for an expert only where the rule waived one, or where an animal
            # disputes a blank, which the blank sweep shows to an expert whatever the annotators
            # answer (D-731, D-251, D-273, D-277, UC-02 V6, UC-16 pre).
            finer_rank, waived = FinerRankWait(), step.waived
            yield Waits(waived.flag, waived.sensitive, disagreement=False, disputed=disputed)
            continue
        # The finer rank goes to the experts even where the rule waives them (UC-37 main.1).
        finer_rank = finer_rank.after(
            coarser_rank_final=bool(reading.final_ranks),
            several_taxa=reading.several_taxa,
            flagged=reading.flagged,
            coarser_answer=reading.coarser_answer,
        )
        # One reason is enough: a sensitive species, a disputed blank, a flag or a coarser answer
        # silences the disagreement beside it. Three people who answer the genus alone disagree on
        # nothing, so their species goes to the experts as after a flag (UC-02 V3).
        sent = reading.sent_to_experts
        for_doubt = finer_rank.flag or (finer_rank.coarser_answer and not finer_rank.disagreement)
        # A flag stands even after an expert answered (UC-06 V5).
        flag = reading.flag_stands or (for_doubt and not sent)
        disagreement = (finer_rank.disagreement or reading.unsettled or step.reopened) and not (
            flag or sent or disputed
        )
        yield Waits(flag, sensitive=sent, disagreement=disagreement, disputed=disputed)


def judge(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per kind of arrival.
    answers: Iterable[CountedAnswer],
    shape: FieldShape,
    rule: Rule | RuleVersions,
    not_counted: Iterable[NotCountedAnswer] = (),
    detector: Detector = NOTHING_DETECTED,
    *,
    moves: Iterable[OptionMove] = (),
    availability: Availability | None = None,
) -> FieldJudgement:
    """Derive the state of one field of a sequence from its counted answers.

    The rule reads the answers, the detector's boxes, the versions of the rule and the merges in
    their arrival order. Each arrival reads every answer that had arrived under the version in force
    at it, and a version's arrival reads them again under the new values (D-694, D-1095). A
    merge's arrival, and its undoing's, reads them again under the codes that stand (D-1015). The
    newest reading decides the field, under the waiver of the newest answer's experts on hand
    (D-947). When that reading is not Final, the field may still stand Final from an earlier
    arrival: under the waiver, or as a blank that was Final when an animal answer or a box
    disputed it. Such a field stays Final until an expert's or a specialist's answer arrives
    (D-247, D-947, UC-37 post).

    Args:
        answers: The counted answers that arrived, superseded ones included.
        shape: The observation field behind the field of the sequence.
        rule: The one version that rules every arrival, which marks the shape's sensitive values,
            or every version with its arrival, each of which marks its own.
        not_counted: The answers that arrived and do not count, which give no vote and which
            their author's newer counted answer still supersedes.
        detector: What the detector gave the field's sequence.
        moves: The merges of two individuals that arrived and counted, each version at its
            arrival; only an individual field reads them.
        availability: Who could still take the field now, which tells whether it needs another
            expert; None reads the experts on hand at the newest answer.

    Returns:
        The field's state and the attributes that come with it.
    """
    scales, steps = _follow(answers, detector, shape, rule, moves)
    return _judged(scales, steps, not_counted, availability)


def _judged(
    scales: _Scales,
    steps: Sequence[_Step],
    not_counted: Iterable[NotCountedAnswer],
    availability: Availability | None,
) -> FieldJudgement:
    # The newest reading decides the field, and an earlier arrival's ground may keep it Final.
    history = _history(steps)
    last = steps[-1].arrived if steps else _NOTHING_ARRIVED
    kept, superseded = current(last.given, not_counted)
    now = scales.weigh(last, last.waiver)
    sensitive = names_sensitive_species(kept, scales.shape)
    nobody = _nobody_may_answer(availability, last.given)
    # Another expert owes an answer to a field that an expert passed to nobody or took out of Final,
    # or whose sensitive species one expert alone agreed on (UC-19 V4.2, D-943, UC-07 V3).
    passed = availability is not None and bool(availability.passed)
    stood = steps[-1].ground if steps else None
    owed = passed or waits_for_a_second_expert(history, kept) or history.reopened_by_expert
    if now.final_kind is not None and not (stood and stood.holds_finer_rank_than(now)):
        return FieldJudgement(
            FieldState.FINAL,
            now.final_kind,
            now.number,
            now.lead,
            0,
            superseded,
            final_under_waiver=scales.only_under_waiver(last, now),
            names_sensitive_species=sensitive,
            final_values=now.values,
            final_blank=now.final_blank,
            history=history,
            options=now.options,
            final_ranks=now.final_ranks,
        )
    if stood is not None:
        again = scales.weigh_again(last, stood)
        return replace(
            _standing_final(stood, again, superseded, sensitive=sensitive, nobody=nobody),
            history=history,
        )
    return FieldJudgement(
        FieldState.OPEN if kept else FieldState.UNANNOTATED,
        None,
        None,
        now.lead,
        now.need.answers,
        superseded,
        needs_another_expert=(now.waits_for_expert or owed) and nobody,
        names_sensitive_species=sensitive,
        history=history,
        more_annotators=0 if history.reopened_by_expert else now.need.annotators,
        more_experts=now.need.experts,
        values_ahead=now.values,
        number_ahead=now.number,
        mixes=now.need.mixes,
        options=now.options,
        final_ranks=now.final_ranks,
        decided_lead=now.decided_lead,
    )


def _standing_final(
    ground: _Ground,
    now: _Weighing,
    superseded: frozenset[ObservationId],
    *,
    sensitive: bool,
    nobody: bool,
) -> FieldJudgement:
    # The field keeps the kind, the number, the values and the ranks it became Final with, and
    # shows the lead of its current answers. A disputed blank waits for the blank sweep's expert
    # (D-277, D-941).
    weighing = ground.weighing
    disputed = weighing.final_blank and now.disputed
    return FieldJudgement(
        FieldState.FINAL,
        weighing.final_kind,
        weighing.number,
        now.lead,
        0,
        superseded,
        needs_another_expert=disputed and nobody,
        final_under_waiver=ground.under_waiver,
        names_sensitive_species=sensitive,
        disputed_blank=disputed,
        final_values=weighing.values,
        final_blank=weighing.final_blank,
        options=now.options,
        final_ranks=weighing.final_ranks,
    )


def _follow(
    answers: Iterable[CountedAnswer],
    detector: Detector,
    shape: FieldShape,
    rule: Rule | RuleVersions,
    moves: Iterable[OptionMove],
) -> tuple[_Scales, tuple[_Step, ...]]:
    # Each version marks its own sensitive species (D-696, D-948), so one version that rules
    # every arrival marks the shape's own sensitive values and accepted ranks. A version rules
    # until the next version's arrival (D-1095), so the scales that the course ends with read the
    # field as it stands after its last arrival.
    versions = (
        rule
        if isinstance(rule, RuleVersions)
        else RuleVersions(RuleVersion(rule, shape.sensitive_values, shape.accepted_ranks))
    )
    scales, course = _course(answers, detector, shape, versions, moves)
    return scales, _walk(course)


def _course(
    answers: Iterable[CountedAnswer],
    detector: Detector,
    shape: FieldShape,
    versions: RuleVersions,
    moves: Iterable[OptionMove],
) -> tuple[_Scales, list[_Moment]]:
    # Every computer orders the answers, the detector's boxes, the versions of the rule and the
    # merges by their arrival keys, so every computer follows the field through the same arrivals
    # (D-694, D-1091). A version's or a merge's arrival reads the same answers again under its
    # values or its codes.
    arrivals: list[tuple[ArrivalKey, CountedAnswer | _Scales | _Box | OptionMove]] = [
        *((given.arrival, given) for given in answers),
        *((box, _BOX) for box in detector.boxes),
        *(
            (key, _Scales.under(version, shape, detector.finding))
            for key, version in versions.later
        ),
        *((move.arrival, move) for move in moves),
    ]
    arrivals.sort(key=lambda arrival: arrival_order(arrival[0]))
    scales = _Scales.under(versions.first, shape, detector.finding)
    course: list[_Moment] = []
    arrived = _NOTHING_ARRIVED
    for key, item in arrivals:
        # Only an expert's or a specialist's answer is an expert's arrival, which ends the
        # grounds of the field (_walk), so every other arrival clears the mark.
        arrived = replace(arrived, expert_answered=False)
        if isinstance(item, _Scales):
            scales = item
        elif isinstance(item, _Box):
            arrived = replace(arrived, boxed=True)
        elif isinstance(item, OptionMove):
            arrived = replace(arrived, sent=sent_after(arrived.sent, item))
        else:
            given = (*arrived.given, item)
            arrived = replace(arrived, given=given, expert_answered=item.role in EXPERT_ROLES)
        course.append(_Moment(key, scales, arrived))
    return scales, course


def _detector_vote(rule: Rule, finding: DetectorFinding) -> Points:
    # The detector votes for a blank only when it ran and found nothing (D-1008).
    return rule.blank.detector if finding is DetectorFinding.NOTHING_FOUND else Points(0)


def _voting(arrived: _Arrived) -> tuple[Sequence[CountedAnswer], list[CountedAnswer]]:
    # The current answers of a field, and those among them that vote.
    kept, _ = current(arrived.given)
    return kept, [_after_merges(given, arrived.sent) for given in kept if casts_vote(given)]


def _after_merges(given: CountedAnswer, sent: Sent) -> CountedAnswer:
    # An answer on the individual field votes for the individual it names, or for the code that
    # the standing merges lead that individual to (UC-49 V1.1).
    table = dict(sent)
    return replace(given, values=frozenset(follow_merges(table, value) for value in given.values))


def _nobody_may_answer(availability: Availability | None, given: Sequence[CountedAnswer]) -> bool:
    # A reader without the experts of now reads those of the newest answer. PACHA names no field as
    # missing an expert where it does not know who was on hand.
    on_hand = availability.active if availability else given[-1].on_hand if given else None
    if on_hand is None:
        return False
    passed = availability.passed if availability else frozenset()
    return not on_hand.who_may_answer((answer.author for answer in given), passed)
