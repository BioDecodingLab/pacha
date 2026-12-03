"""The state of one field of a sequence, which the consensus rule derives from its answers.

The field is Unannotated with no current answer and Open from the first. It becomes Final when
every standing of its vote meets what the rule demands and nothing holds it for an expert
(D-246, D-691). The general rule demands the ordinary target and three agreeing people, an
expert counting as two. The following cases change what the rule demands:

- A species field where any current answer names a sensitive species needs the sensitive target
  and, among those who agree, two experts or one expert beside two annotators (D-741, D-948).
- A blank needs four people who answer blank, no detection and no answer that reports an animal
  (D-277, D-978). An animal answer or a detection beside a leading blank holds the field for the
  expert of the blank sweep. A blank that was Final when the first dispute arrived stays Final,
  disputed, until an expert answers (D-247).
- An annotator's unknown holds the field as a flag does, and an expert's unknown is a vote, so
  two experts' unknown make the field Final as unknown (D-564, D-748).
- While the organisation has no active expert, the expert that a flag or a sensitive species
  needs is waived, and the field needs the sensitive target alone (D-273). The waiver is judged
  with the experts on hand when each answer arrived, and a field made Final under it stays Final
  until an expert answers it (D-947).

The rule reads the answers and the detector's boxes in the arrival order that every computer
shares (D-694, D-1091), so a field's state follows from what had arrived by each arrival.

Beside the state, the judgement counts the further people that the field takes if every next
answer agrees with its leader: the annotators of an annotation batch and the experts of a review
batch. Those counts limit the people of a batch (D-541, D-545). Each further person counts at the
starting reliability of her role in the rule in force, so the counts never read what a
calibration learns of one person (UC-07 step 4).
"""

import dataclasses
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    PEOPLE_OF_AN_EXPERT,
    CountedAnswer,
    FieldShape,
    NotCountedAnswer,
    Points,
    Rule,
    Standing,
    arrival_order,
    casts_vote,
    contest_of,
    current,
    value_option,
)
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, FinalKind, Role
from pacha.shared_kernel.identifiers import ObservationId
from pacha.shared_kernel.values import ArrivalKey


class DetectorFinding(StrEnum):
    """Whether the detector ran on the sequence and found nothing, which a blank reads (D-1008)."""

    NOT_RUN = "not run"
    """No record says that it ran and found nothing, so it gives no vote."""
    NOTHING_FOUND = "nothing found"
    """It ran and found nothing, so its fixed vote goes to a blank."""


@dataclass(frozen=True)
class Detector:
    """What the detector gave the fields of one sequence (D-277, D-1008).

    Attributes:
        finding: Whether it ran on the sequence and found nothing.
        boxes: The arrival of each box it placed on the sequence, which is the arrival of the
            observation that the box belongs to. A box disputes a blank from that arrival on.
    """

    finding: DetectorFinding = DetectorFinding.NOT_RUN
    boxes: frozenset[ArrivalKey] = frozenset()


@dataclass(frozen=True)
class FieldJudgement:  # pylint: disable=too-many-instance-attributes  # The derived attributes.
    """The state that the rule derives for one field of a sequence, with its derived attributes.

    Attributes:
        state: Unannotated, Open or Final.
        final_kind: How the field is Final, or None while it is not.
        final_number: The number that a Final number field reached, or None.
        lead: How far the leading option leads the next one. A field that takes several values
            gives the smallest lead among its values.
        answers_still_needed: How many more agreeing answers the rule needs.
        superseded: The answers that their author's own newer answer replaced (D-241).
        needs_another_expert: Whether the field waits for an expert and no expert on hand may
            answer it (D-914, D-941).
        final_under_waiver: Whether it became Final under the waiver of an absent expert and
            no expert has answered it since (D-273, D-947).
        names_sensitive_species: Whether any current answer names a sensitive species (D-948).
        disputed_blank: Whether it is Final as blank and an animal answer or a detector's box
            that arrived later disputes it (D-247, D-277).
        more_annotators: The further agreeing annotators that the field takes before it becomes
            Final or goes to the experts; 0 while it waits for an expert's answer (D-541).
        more_experts: The further agreeing experts or specialists that would make the field
            Final, which limits a review batch (D-545).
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
    more_annotators: int = 0
    more_experts: int = 0


@dataclass(frozen=True)
class ExpertsDemand:
    """The experts that a sensitive species' species field needs among those who agree (D-741).

    Attributes:
        experts: The agreeing experts that suffice alone; a specialist counts as one (D-786).
        annotators_beside_one_expert: The agreeing annotators that suffice beside one expert.
    """

    experts: int
    annotators_beside_one_expert: int

    def met_by(self, standing: Standing) -> bool:
        """Tell whether the experts and annotators who agree on the leader suffice.

        Args:
            standing: The standing of the field's vote.

        Returns:
            True with enough agreeing experts, or with one beside enough agreeing annotators.
        """
        beside = self.annotators_beside_one_expert
        return standing.experts >= self.experts or (
            standing.experts >= 1 and standing.annotators >= beside
        )

    def waits_for_expert(self, standing: Standing) -> bool:
        """Tell whether every mix of experts and annotators still needs one more expert.

        One expert beside enough annotators suffices, so once an expert or a specialist agrees
        on the leader, annotators can make the field Final beside her. The scenario of UC-16's
        main flow gives the expert's margay «a second expert or a specialist who answers margay,
        or two annotators who agree with her».

        Args:
            standing: The standing of the field's vote.

        Returns:
            True while fewer experts agree on the leader than the smaller mix needs.
        """
        return standing.experts < min(self.experts, 1)


@dataclass(frozen=True)
class Demand:
    """What the rule demands of a standing for its field to become Final.

    Attributes:
        target: The lead the leader needs.
        minimum_people: The people who must agree on the leader, an expert counting as two.
        per_annotator: What one more agreeing annotator adds to the lead.
        per_expert: What one more agreeing expert or specialist adds to the lead.
        experts: The experts a sensitive species' species field needs, or None.
    """

    target: Points
    minimum_people: int
    per_annotator: Points
    per_expert: Points
    experts: ExpertsDemand | None = None

    def met_by(self, standing: Standing) -> bool:
        """Tell whether a standing meets the demand.

        Args:
            standing: The standing of one contest of the field.

        Returns:
            True at or above the target, with enough people and, where the demand names them,
            enough experts.
        """
        enough = standing.lead >= self.target and standing.people >= self.minimum_people
        return enough and (self.experts is None or self.experts.met_by(standing))

    def still_for(self, standing: Standing) -> int:
        """Count the further agreeing answers that would make a standing meet the demand.

        Without experts in the demand, the count is of annotators, each at her starting
        reliability. A sensitive species' species field cannot become Final on annotators
        alone, so its count takes the fewer of the two mixes that D-741 allows: enough experts,
        or one expert beside enough annotators. UC-16 main.2 shows the expert both: «an
        expert's and an annotator's, or two from experts».

        Args:
            standing: The standing of one contest of the field.

        Returns:
            The fewest further agreeing answers; 0 when the standing meets the demand already.
        """
        if self.experts is None:
            return self._annotators_short(standing.lead, standing.people)
        experts = self.experts
        mixes = {max(experts.experts - standing.experts, 0), max(1 - standing.experts, 0)}
        return min(self._answers_with(added, standing, experts) for added in mixes)

    def annotators_for(self, standing: Standing) -> int:
        """Count the further agreeing annotators that an annotation batch takes for a standing.

        Without experts in the demand, the annotators alone make the field Final. A sensitive
        species' species field goes to the experts once enough annotators agree that one
        agreeing expert beside them makes it Final, so its count leaves that expert out (D-944).
        By the rule's defaults that is two annotators, as UC-07 step 3 says.

        Args:
            standing: The standing of one contest of the field.

        Returns:
            The annotators; 0 when the standing needs only experts or nothing more.
        """
        if self.experts is None:
            return self._annotators_short(standing.lead, standing.people)
        expert = max(1 - standing.experts, 0)
        return self._answers_with(expert, standing, self.experts) - expert

    def experts_for(self, standing: Standing) -> int:
        """Count the further agreeing experts that would make a standing meet the demand.

        A review batch takes experts and specialists, and a specialist's answer weighs as an
        expert's (D-511, D-545). Each further expert adds her points to the lead and counts as
        two agreeing people (D-990). A sensitive species' species field also needs its experts
        among those who agree: one beside enough annotators, or all that the rule asks (D-741).

        Args:
            standing: The standing of one contest of the field.

        Returns:
            The experts; 0 when the standing meets the demand already.
        """
        needed = max(
            _answers_for(self.target - standing.lead, self.per_expert),
            _answers_for(self.minimum_people - standing.people, PEOPLE_OF_AN_EXPERT),
        )
        if self.experts is None:
            return needed
        experts = self.experts
        beside = standing.annotators >= experts.annotators_beside_one_expert
        wanted = min(experts.experts, 1) if beside else experts.experts
        return max(needed, wanted - standing.experts)

    def _annotators_short(self, lead: Points, people: int) -> int:
        return max(
            _answers_for(self.target - lead, self.per_annotator), self.minimum_people - people
        )

    def _answers_with(self, added: int, standing: Standing, experts: ExpertsDemand) -> int:
        # The added experts agree too, so at least one expert agrees in either mix.
        lead = Points(standing.lead + added * self.per_expert)
        people = standing.people + PEOPLE_OF_AN_EXPERT * added
        beside = 0
        if standing.experts + added < experts.experts:
            beside = experts.annotators_beside_one_expert - standing.annotators
        return added + max(self._annotators_short(lead, people), beside)


@dataclass(frozen=True)
class _Waiver:
    """Which experts the rule waives for one reading, from the experts on hand (D-273)."""

    flag: bool
    sensitive: bool

    @classmethod
    def at(cls, on_hand: ExpertsOnHand | None) -> "_Waiver":
        """Read which experts the people on hand waive.

        Args:
            on_hand: The experts and specialists on hand, or None when PACHA does not know them.

        Returns:
            The waiver; PACHA waives nothing where it does not know who was on hand.
        """
        if on_hand is None:
            return _NO_WAIVER
        return cls(flag=on_hand.waive_flag(), sensitive=on_hand.waive_sensitive())


_NO_WAIVER: Final = _Waiver(flag=False, sensitive=False)


@dataclass(frozen=True)
class _Need:
    """What one reading of a field still needs if every next answer agrees with its leader.

    Attributes:
        answers: The fewest further agreeing answers, whatever their roles.
        annotators: The further agreeing annotators that an annotation batch takes.
        experts: The further agreeing experts or specialists that a review batch takes.
    """

    answers: int
    annotators: int
    experts: int


_NOTHING_NEEDED: Final = _Need(answers=0, annotators=0, experts=0)


@dataclass(frozen=True)
class _Weighing:
    """One reading of a field's current answers under one waiver."""

    final_kind: FinalKind | None
    number: float | None
    lead: Points
    need: _Need
    waits_for_expert: bool
    final_blank: bool
    disputed: bool


@dataclass(frozen=True)
class _Ground:
    """A Final reading that keeps the field Final while later readings are not.

    Attributes:
        weighing: The reading at which the field stood Final.
        under_waiver: Whether that reading was Final only under the waiver.
    """

    weighing: _Weighing
    under_waiver: bool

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


@dataclass(frozen=True)
class _Arrived:
    """What had arrived of a field by one arrival: its counted answers and the detector's boxes.

    Attributes:
        given: The counted answers that had arrived, in arrival order.
        boxed: Whether a box of the detector had arrived.
        expert_answered: Whether this arrival is an expert's or a specialist's answer.
    """

    given: tuple[CountedAnswer, ...]
    boxed: bool
    expert_answered: bool

    @property
    def waiver(self) -> _Waiver:
        """The waiver of this reading, which the newest answer's experts on hand decide (D-947)."""
        return _Waiver.at(self.given[-1].on_hand if self.given else None)


_NOTHING_ARRIVED: Final = _Arrived((), boxed=False, expert_answered=False)
NOTHING_DETECTED: Final = Detector()
"""No record of the detector on the sequence: no vote for a blank and no box."""


@dataclass(frozen=True)
class _Scales:
    """What every reading of one field shares: its shape, the rule in force and the detector.

    Attributes:
        shape: The observation field behind the field of the sequence.
        rule: The rule in force.
        finding: Whether the detector ran on the sequence and found nothing.
    """

    shape: FieldShape
    rule: Rule
    finding: DetectorFinding

    def weigh(self, arrived: _Arrived, waiver: _Waiver) -> _Weighing:
        """Weigh the current answers that had arrived by one arrival under one waiver.

        Args:
            arrived: What had arrived.
            waiver: The experts that the reading waives.

        Returns:
            The reading.
        """
        kept, _ = current(arrived.given)
        votes = [given for given in kept if casts_vote(given)]
        rule = self.rule
        contest = contest_of(self.shape, votes, _detector_vote(rule, self.finding))
        standings = contest.standings(votes, rule)
        leader = standings[0].option
        case = _Case.of(kept, self.shape, leader, waiver, boxed=arrived.boxed)
        demand = case.demand(rule, waiver)
        lead = Points(min(standing.lead for standing in standings))
        if votes and not case.hold and all(demand.met_by(standing) for standing in standings):
            number = next((s.number for s in standings if s.number is not None), None)
            return _Weighing(
                _final_kind(leader),
                number,
                lead,
                need=_NOTHING_NEEDED,
                waits_for_expert=False,
                final_blank=case.blank_leads,
                disputed=case.disputed,
            )
        # Only experts' unknown answers vote for unknown, so a leading unknown waits for an
        # expert (D-914). A sensitive species waits only while no expert agrees on the leader,
        # since annotators may then finish it beside her (D-741).
        waits = (
            case.hold
            or (demand.experts is not None and demand.experts.waits_for_expert(standings[0]))
            or leader == AnswerKind.UNKNOWN.value
        )
        return _Weighing(
            None,
            None,
            lead,
            case.need(demand, waiver, rule, standings),
            waits_for_expert=waits,
            final_blank=False,
            disputed=case.disputed,
        )

    def only_under_waiver(self, arrived: _Arrived, reading: _Weighing) -> bool:
        """Tell whether a Final reading needed the waiver of its arrival.

        Args:
            arrived: What had arrived.
            reading: The reading of what had arrived under the arrival's waiver.

        Returns:
            True when the reading is Final and the same answers without the waiver are not.
        """
        if reading.final_kind is None or arrived.waiver == _NO_WAIVER:
            return False
        return self.weigh(arrived, _NO_WAIVER).final_kind is None

    def ground(self, course: Sequence[_Arrived]) -> _Ground | None:
        """Follow the field through its arrivals and give the ground that stands after them.

        An expert's or a specialist's answer ends every ground, since her answer decides the
        field afresh (D-246, D-947). A Final reading under the waiver starts a ground of the
        waiver. Any other Final reading is the ground of a disputed blank, unless a ground of
        the waiver already stands (UC-37 post).

        Args:
            course: What had arrived by each arrival, in arrival order.

        Returns:
            The ground that keeps the field Final after the last arrival, or None.
        """
        ground: _Ground | None = None
        for arrived in course:
            if arrived.expert_answered:
                ground = None
            reading = self.weigh(arrived, arrived.waiver)
            if self.only_under_waiver(arrived, reading):
                ground = _Ground(reading, under_waiver=True)
            elif reading.final_kind is not None:
                if ground is None or not ground.under_waiver:
                    ground = _Ground(reading, under_waiver=False)
            elif ground is not None:
                ground = ground.after(reading)
        return ground


def judge(
    answers: Iterable[CountedAnswer],
    shape: FieldShape,
    rule: Rule,
    not_counted: Iterable[NotCountedAnswer] = (),
    detector: Detector = NOTHING_DETECTED,
) -> FieldJudgement:
    """Derive the state of one field of a sequence from its counted answers.

    The rule reads the answers and the detector's boxes in their arrival order. The newest
    reading decides the field, under the waiver of the newest answer's experts on hand (D-947).
    When that reading is not Final, the field may still stand Final from an earlier arrival:
    under the waiver, or as a blank that was Final when an animal answer or a box disputed it.
    Such a field stays Final until an expert's or a specialist's answer arrives (D-247, D-947,
    UC-37 post).

    Args:
        answers: The counted answers that arrived, superseded ones included.
        shape: The observation field behind the field of the sequence.
        rule: The rule in force.
        not_counted: The answers that arrived and do not count, which give no vote and which
            their author's newer counted answer still supersedes.
        detector: What the detector gave the field's sequence.

    Returns:
        The field's state and the attributes that come with it.
    """
    scales = _Scales(shape, rule, detector.finding)
    course = _course(answers, detector.boxes)
    last = course[-1] if course else _NOTHING_ARRIVED
    kept, superseded = current(last.given, not_counted)
    now = scales.weigh(last, last.waiver)
    sensitive = names_sensitive_species(kept, shape)
    on_hand = last.given[-1].on_hand if last.given else None
    nobody = _nobody_may_answer(on_hand, last.given)
    if now.final_kind is not None:
        return FieldJudgement(
            FieldState.FINAL,
            now.final_kind,
            now.number,
            now.lead,
            0,
            superseded,
            final_under_waiver=scales.only_under_waiver(last, now),
            names_sensitive_species=sensitive,
        )
    stood = scales.ground(course)
    if stood is not None:
        return _standing_final(stood, now, superseded, sensitive=sensitive, nobody=nobody)
    return FieldJudgement(
        FieldState.OPEN if kept else FieldState.UNANNOTATED,
        None,
        None,
        now.lead,
        now.need.answers,
        superseded,
        needs_another_expert=now.waits_for_expert and nobody,
        names_sensitive_species=sensitive,
        more_annotators=now.need.annotators,
        more_experts=now.need.experts,
    )


def names_sensitive_species(kept: Iterable[CountedAnswer], shape: FieldShape) -> bool:
    """Tell whether any current answer names a sensitive species (D-948).

    Args:
        kept: The current answers.
        shape: The observation field, with the values that the rule in force marks sensitive.

    Returns:
        True when one current answer names one sensitive value.
    """
    return any(not given.values.isdisjoint(shape.sensitive_values) for given in kept)


@dataclass(frozen=True)
class _Case:
    """Which of the rule's cases one reading of a field's current answers falls under.

    Attributes:
        blank_leads: The blank leads the vote.
        disputed: Someone answered blank, and an animal answer or a detection disputes it.
        flag: A flag or an annotator's unknown waits for an expert's answer.
        hold: The field waits for an expert's answer before it may become Final.
        strict: A species field where a current answer names a sensitive species (D-948).
    """

    blank_leads: bool
    disputed: bool
    flag: bool
    hold: bool
    strict: bool

    @classmethod
    def of(
        cls,
        kept: Sequence[CountedAnswer],
        shape: FieldShape,
        leader: str,
        waiver: _Waiver,
        *,
        boxed: bool,
    ) -> "_Case":
        """Read the cases of a field's current answers under one waiver.

        Args:
            kept: The current answers.
            shape: The observation field behind the field of the sequence.
            leader: The leading option of the field's vote.
            waiver: The experts that this reading waives.
            boxed: Whether a box of the detector on the field's sequence had arrived.

        Returns:
            The cases.
        """
        blank = shape.blank_value
        blank_leads = blank is not None and leader == value_option(blank)
        # An answer that reports an animal disputes a blank even when some of its values are
        # not visible, and so does any box of the detector (D-277, D-978).
        disputed = any(blank in given.values for given in kept) and (
            boxed or any(shape.animal_value in given.values for given in kept)
        )
        # An expert's or a specialist's own answer, with no doubt on it, ends the hold of a
        # flag and of a disputed blank; the rule then decides as usual (D-246).
        answered = any(given.role in EXPERT_ROLES and not given.flagged for given in kept)
        flag = not answered and any(_flags(given) for given in kept)
        return cls(
            blank_leads=blank_leads,
            disputed=disputed,
            flag=flag,
            hold=(flag and not waiver.flag) or (disputed and blank_leads and not answered),
            strict=shape.kind is FieldKind.SPECIES and names_sensitive_species(kept, shape),
        )

    def demand(self, rule: Rule, waiver: _Waiver) -> Demand:
        """Give what the rule demands of the field's standings in these cases.

        Args:
            rule: The rule in force.
            waiver: The experts that this reading waives.

        Returns:
            The target, the people and, for a sensitive species, the experts it demands.
        """
        if self.blank_leads:
            # A blank keeps its own minimum of people and its own weights (D-277, D-692). A
            # waived flag asks it the stricter lead, as it asks every field (D-273, UC-02 V4).
            target = rule.sensitive.target if self.flag and waiver.flag else rule.target
            blank = rule.blank
            return Demand(target, blank.minimum_people, blank.annotator, blank.expert)
        if self.strict and not waiver.sensitive:
            experts = ExpertsDemand(
                rule.sensitive.experts, rule.sensitive.annotators_beside_one_expert
            )
            return Demand(
                rule.sensitive.target, rule.minimum_people, rule.annotator, rule.expert, experts
            )
        if self.strict or (self.flag and waiver.flag):
            # A waived expert leaves the stricter lead alone to make the field Final (D-273).
            return Demand(rule.sensitive.target, rule.minimum_people, rule.annotator, rule.expert)
        return Demand(rule.target, rule.minimum_people, rule.annotator, rule.expert)

    def after_expert(self) -> "_Case":
        """Give the cases once an expert's or a specialist's answer without a doubt arrives.

        Her answer ends the hold of a flag and of a disputed blank, and with the flag it ends
        the stricter lead that a waived flag asks (D-246, D-273). An answer that agrees with the
        leader leaves the other cases as they are.

        Returns:
            The cases with no flag and no hold.
        """
        return dataclasses.replace(self, flag=False, hold=False)

    def need(
        self, demand: Demand, waiver: _Waiver, rule: Rule, standings: Sequence[Standing]
    ) -> _Need:
        """Count what a field that is not Final still needs if every next answer agrees.

        Every standing must meet the demand, so the neediest standing decides each count.

        Args:
            demand: What the rule demands in these cases.
            waiver: The experts that this reading waives.
            rule: The rule in force.
            standings: The standings of the field's contests, the leading contest first.

        Returns:
            The fewest further answers, the annotators that an annotation batch takes, and the
            experts that a review batch takes.
        """
        still = max(demand.still_for(standing) for standing in standings)
        # A held field and a leading unknown wait for an expert's answer, since an annotator's
        # unknown is a flag and no annotator ends a hold (D-246, D-564, D-914).
        annotators = 0
        if not self.hold and standings[0].option != AnswerKind.UNKNOWN.value:
            annotators = max(demand.annotators_for(standing) for standing in standings)
        # The first expert who agrees ends a flag and a hold as her answer arrives, so her count
        # reads what the rule demands once she has answered (D-246, D-273).
        settled = self.after_expert().demand(rule, waiver)
        experts = max(settled.experts_for(standing) for standing in standings)
        # The field is not Final as it stands, so it needs at least one more answer and at least
        # one more expert. Three agreeing annotators beside a flag meet the rule, yet the field
        # waits for the expert who ends the hold (D-246).
        return _Need(max(still, 1), annotators, max(experts, 1))


def _standing_final(
    ground: _Ground,
    now: _Weighing,
    superseded: frozenset[ObservationId],
    *,
    sensitive: bool,
    nobody: bool,
) -> FieldJudgement:
    # The field keeps the kind and the number it became Final with, and shows the lead of its
    # current answers. A disputed blank waits for the blank sweep's expert (D-277, D-941).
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
    )


def _course(answers: Iterable[CountedAnswer], boxes: Iterable[ArrivalKey]) -> list[_Arrived]:
    # Every computer orders the answers and the detector's boxes by their arrival keys, so every
    # computer follows the field through the same arrivals (D-694, D-1091).
    arrivals: list[tuple[ArrivalKey, CountedAnswer | None]] = [
        *((given.arrival, given) for given in answers),
        *((box, None) for box in boxes),
    ]
    arrivals.sort(key=lambda arrival: arrival_order(arrival[0]))
    course: list[_Arrived] = []
    given: tuple[CountedAnswer, ...] = ()
    boxed = False
    for _, answer in arrivals:
        if answer is None:
            boxed = True
        else:
            given = (*given, answer)
        expert = answer is not None and answer.role in EXPERT_ROLES
        course.append(_Arrived(given, boxed, expert_answered=expert))
    return course


def _detector_vote(rule: Rule, finding: DetectorFinding) -> Points:
    # The detector votes for a blank only when it ran and found nothing (D-1008).
    return rule.blank.detector if finding is DetectorFinding.NOTHING_FOUND else Points(0)


def _flags(given: CountedAnswer) -> bool:
    # An annotator's unknown is a flag that sends the field to an expert (D-564).
    return given.flagged or (given.kind is AnswerKind.UNKNOWN and given.role is Role.ANNOTATOR)


def _final_kind(leader: str) -> FinalKind:
    if leader in {AnswerKind.NOT_VISIBLE.value, AnswerKind.UNKNOWN.value}:
        return FinalKind(leader)
    return FinalKind.VALUE


def _answers_for(missing: int, per_answer: int) -> int:
    # Integer division rounded up, so no floating point decides the count. The share is the
    # points of one answer for a lead, or the people of one answer for a minimum of people.
    return -(-max(0, missing) // per_answer)


def _nobody_may_answer(on_hand: ExpertsOnHand | None, given: Iterable[CountedAnswer]) -> bool:
    # PACHA names no field as missing an expert where it does not know who was on hand.
    if on_hand is None:
        return False
    return not on_hand.who_may_answer(answer.author for answer in given)
