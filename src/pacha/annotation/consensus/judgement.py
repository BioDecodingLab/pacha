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
- While the organisation has no active expert, the expert that a flag or a sensitive species
  needs is waived, and the field needs the sensitive target alone (D-273). The waiver is judged
  with the experts on hand when each answer arrived, and a field made Final under it stays Final
  until an expert answers it (D-947).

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

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

from pacha.annotation.consensus.demand import Demand, ExpertsDemand, Mix
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    CountedAnswer,
    FieldShape,
    NotCountedAnswer,
    OptionVote,
    Points,
    Rule,
    Standing,
    arrival_order,
    casts_vote,
    contest_of,
    current,
    deciding_options,
    value_option,
)
from pacha.annotation.merges import OptionMove, Sent, follow_merges, sent_after
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, FinalKind, Role
from pacha.shared_kernel.identifiers import FieldValueId, ObservationId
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
class Spell:
    """The latest stretch of a field's arrivals during which it waited for an expert for one reason.

    Attributes:
        since: The arrival at which the stretch began.
        holds: Whether the field still waits after the last arrival.
    """

    since: ArrivalKey
    holds: bool


@dataclass(frozen=True)
class FieldHistory:
    """What the review queue reads of a field's arrivals, in the order every computer shares.

    Attributes:
        final_since: The arrival at which the field last became Final, or None while it is
            not Final. The draw of the random check reads it (D-1085).
        flag: The latest spell in which a flag made the field wait for an expert, or None. The
            field waits while a flag stands and the field is not Final, even after an expert
            answered it (UC-06 V5), and while it stays Final under the waiver of the flag's
            expert, until an expert's or a specialist's answer arrives (D-251, D-273).
        sensitive: The latest spell in which a sensitive species' species made the field wait
            for the experts, or None. The field waits once the annotators who agree on it sent
            it to them (D-944), and while it stays Final under the waiver of the experts
            (D-273, UC-16 pre).
    """

    final_since: ArrivalKey | None = None
    flag: Spell | None = None
    sensitive: Spell | None = None


NO_HISTORY: Final = FieldHistory()
"""The history of a field with no arrival."""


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
        final_values: The values that a Final field reached (A84): its one value, or each value
            that its vote found present in a field that takes several (D-688). A number field
            keeps its number instead, and a field Final as not visible or unknown has none.
        final_blank: Whether it is Final as blank, which the blank sweep draws from (D-277).
        history: When it became Final and when a flag or a sensitive species called an expert.
        more_annotators: The further agreeing annotators that the field takes before it becomes
            Final or goes to the experts (D-541). A hold by a flag, an annotator's unknown or a
            disputed blank leaves 0, and so do a leading expert's unknown and a sensitive
            species' species that went to the experts (D-246, D-914, D-944). A flag or an
            annotator's unknown whose expert the rule waives holds nothing, so annotators count
            toward the stricter lead (D-273).
        more_experts: The further agreeing experts or specialists that would make the field
            Final, which limits a review batch (D-545); 0 for a Final field, which a review
            batch still gives its one expert.
        values_ahead: The values that the vote of a field that is not Final puts ahead, which
            an export at the second and third evidence levels takes (D-530). A field of one value
            carries its leader, and a field that takes several carries each value whose present
            leads its absent (D-688). A tie, a leading not visible or unknown, and a Final field
            carry none; a Final field keeps its final values instead.
        number_ahead: The number that leads the vote of a number field that is not Final, read
            as `final_number` is read for a Final field (D-530). None means one of five cases: a
            tie among the numbers or between numbers and not visible, a leading not visible or
            unknown, a field with no vote, a Final field, or a field that takes no number.
        mixes: The mixes of further agreeing experts and annotators that would each make the
            field Final, which UC-16 shows beside the field; none for a Final field.
        options: What each option of the contest that holds the field's lead back received, the
            leading option first, which UC-16 shows after an answer (main.4). The vote that
            decides the field adds them, so the screen never sums the points again (D-1046).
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


@dataclass(frozen=True)
class RuleVersion:
    """One version of the consensus rule, as the fields of one observation field read it.

    Attributes:
        rule: Its parameters, in points of the vote.
        sensitive_values: The values of the field that it marks as sensitive species, which
            ask the stricter rule (D-696, D-948).
    """

    rule: Rule
    sensitive_values: frozenset[FieldValueId] = frozenset()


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
        mixes: The mixes of experts and annotators that each make the field Final, which the
            review screen names without naming the value they would agree on (UC-16 main.2).
    """

    answers: int
    annotators: int
    experts: int
    mixes: tuple[Mix, ...] = ()


_NOTHING_NEEDED: Final = _Need(answers=0, annotators=0, experts=0)


@dataclass(frozen=True)
class _Weighing:  # pylint: disable=too-many-instance-attributes  # Each part a reading derives.
    """One reading of a field's current answers under one waiver.

    Its number and values are those that the vote puts ahead. A Final reading becomes Final with
    them, and a reading that is not Final gives those of each leader that is not tied (D-530).
    """

    final_kind: FinalKind | None
    number: float | None
    lead: Points
    need: _Need
    waits_for_expert: bool
    final_blank: bool
    disputed: bool
    values: frozenset[FieldValueId] = frozenset()
    flag_stands: bool = False
    sent_to_experts: bool = False
    options: tuple[OptionVote, ...] = ()


@dataclass(frozen=True)
class _Ground:
    """A Final reading that keeps the field Final while later readings are not.

    Attributes:
        weighing: The reading at which the field stood Final.
        waived: The experts whose waiver that reading needed to be Final, if any.
    """

    weighing: _Weighing
    waived: _Waiver

    @property
    def under_waiver(self) -> bool:
        """Whether the reading was Final only under the waiver of an absent expert."""
        return self.waived != _NO_WAIVER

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
        sent: Each option that a standing merge absorbed, with the option it went to.
    """

    given: tuple[CountedAnswer, ...]
    boxed: bool
    expert_answered: bool
    sent: Sent = ()

    @property
    def waiver(self) -> _Waiver:
        """The waiver of this reading, which the newest answer's experts on hand decide (D-947)."""
        return _Waiver.at(self.given[-1].on_hand if self.given else None)


_NOTHING_ARRIVED: Final = _Arrived((), boxed=False, expert_answered=False)


@dataclass(frozen=True)
class _Box:
    """The arrival of one box of the detector on the field's sequence, which may dispute a blank.

    The box has a type of its own, so no empty value stands for it in the course of a field (C7
    of D-1066).
    """


_BOX: Final = _Box()
NOTHING_DETECTED: Final = Detector()
"""No record of the detector on the sequence: no vote for a blank and no box."""


@dataclass(frozen=True)
class _Scales:
    """What every reading of one field under one version shares.

    Attributes:
        shape: The observation field behind the field of the sequence, with the sensitive
            values of the version.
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
            The scales, whose shape marks the species that this version marks sensitive.
        """
        marked = replace(shape, sensitive_values=version.sensitive_values)
        return cls(marked, version.rule, finding)

    def weigh(self, arrived: _Arrived, waiver: _Waiver) -> _Weighing:
        """Weigh the current answers that had arrived by one arrival under one waiver.

        Args:
            arrived: What had arrived.
            waiver: The experts that the reading waives.

        Returns:
            The reading.
        """
        kept, _ = current(arrived.given)
        votes = [_after_merges(given, arrived.sent) for given in kept if casts_vote(given)]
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
        number, values = _ahead(standings)
        return _Weighing(
            None,
            number,
            lead,
            case.need(demand, rule, standings),
            waits_for_expert=waits,
            final_blank=False,
            disputed=case.disputed,
            values=values,
            flag_stands=case.flagged and not waiver.flag,
            sent_to_experts=_sent_to_experts(demand.experts, standings[0]),
            options=deciding_options(standings),
        )

    def only_under_waiver(self, arrived: _Arrived, reading: _Weighing) -> bool:
        """Tell whether a Final reading needed the waiver of its arrival.

        Args:
            arrived: What had arrived.
            reading: The reading of what had arrived under the arrival's waiver.

        Returns:
            True when the reading is Final and the same answers without the waiver are not.
        """
        return self.waived_for(arrived, reading) != _NO_WAIVER

    def waived_for(self, arrived: _Arrived, reading: _Weighing) -> _Waiver:
        """Name the experts whose waiver a Final reading needed (D-273, D-947).

        The review queue tells the two apart: a field made Final under the flag's waiver waits
        there with the reason «flag», and one made Final under the sensitive species' waiver
        waits with the reason «sensitive species» (D-251, UC-16 pre).

        Args:
            arrived: What had arrived.
            reading: The reading of what had arrived under the arrival's waiver.

        Returns:
            For each expert, whether the same answers without that expert's waiver are not Final;
            no waiver for a reading that is not Final.
        """
        waiver = arrived.waiver
        # Without a waiver no reading needs one, which spares two readings of most arrivals.
        if reading.final_kind is None or waiver == _NO_WAIVER:
            return _NO_WAIVER
        return _Waiver(
            flag=self.weigh(arrived, replace(waiver, flag=False)).final_kind is None,
            sensitive=self.weigh(arrived, replace(waiver, sensitive=False)).final_kind is None,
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
    afresh (D-246, D-947). A Final reading under the waiver starts a ground of the waiver. Any
    other Final reading is the ground of a disputed blank, unless a ground of the waiver already
    stands (UC-37 post). The field is Final after an arrival exactly when a ground stands after
    it, since every Final reading starts or keeps one. A version's or a merge's arrival ends no
    ground, so a field made Final under the waiver stays Final under a stricter version, or after
    the undoing of a merge, until an expert answers it (D-947).

    Args:
        course: Each arrival, in arrival order.

    Returns:
        One step per arrival, in arrival order.
    """
    ground: _Ground | None = None
    steps: list[_Step] = []
    for moment in course:
        scales, arrived = moment.scales, moment.arrived
        if arrived.expert_answered:
            ground = None
        reading = scales.weigh(arrived, arrived.waiver)
        waived = scales.waived_for(arrived, reading)
        if waived != _NO_WAIVER:
            ground = _Ground(reading, waived)
        elif reading.final_kind is not None:
            if ground is None or not ground.under_waiver:
                ground = _Ground(reading, _NO_WAIVER)
        elif ground is not None:
            ground = ground.after(reading)
        steps.append(_Step(moment.key, arrived, reading, ground))
    return tuple(steps)


@dataclass(frozen=True)
class _Step:
    """The field after one arrival: the reading of what had arrived and the ground that stands.

    Attributes:
        key: The arrival's key.
        arrived: What had arrived by then.
        reading: The reading under the arrival's waiver and version.
        ground: The ground that keeps the field Final, or None while it is not Final.
    """

    key: ArrivalKey
    arrived: _Arrived
    reading: _Weighing
    ground: _Ground | None

    @property
    def waived(self) -> _Waiver:
        """The experts whose waiver keeps the field Final after this arrival, if any."""
        return _NO_WAIVER if self.ground is None else self.ground.waived


def _history(steps: Sequence[_Step]) -> FieldHistory:
    # The spells follow the arrival order that every computer shares, so every computer that
    # holds the same records finds the same arrival for each, whatever order it received them in
    # (D-694, D-1091).
    final = _spell(steps, lambda step: step.ground is not None)
    return FieldHistory(
        final_since=final.since if final is not None and final.holds else None,
        flag=_spell(steps, _waits_for_flag),
        sensitive=_spell(steps, _waits_for_sensitive),
    )


def _waits_for_flag(step: _Step) -> bool:
    # A field that is not Final stays in the queue while a flag stands, even after an expert
    # answered it, since it leaves only when it becomes Final or when the answers that made it
    # doubtful are discarded (UC-06 V5, UC-16 postcondition). A Final field needs no expert any
    # more, unless it became Final only because the flag's expert was waived: it then waits for
    # the first expert, still Final (D-731, D-251, D-273).
    if step.ground is not None:
        return step.waived.flag
    return step.reading.flag_stands


def _waits_for_sensitive(step: _Step) -> bool:
    # A sensitive species' species made Final only because its experts were waived waits for
    # them likewise, still Final, with the reason «Especie sensible» (D-273, UC-16 pre).
    if step.ground is not None:
        return step.waived.sensitive
    return step.reading.sent_to_experts


def _spell(steps: Sequence[_Step], held: Callable[[_Step], bool]) -> Spell | None:
    # The latest spell begins at the first arrival of the last run of steps in which the field
    # waited; it still holds when that run reaches the last step.
    since: ArrivalKey | None = None
    holds = False
    for step in steps:
        now = held(step)
        if now and not holds:
            since = step.key
        holds = now
    return None if since is None else Spell(since, holds=holds)


def _sent_to_experts(experts: ExpertsDemand | None, leader: Standing) -> bool:
    # Once as many annotators as the rule asks beside one expert agree on a sensitive species'
    # species, the field goes to the experts with the reason «Especie sensible», and it waits
    # there until an expert agrees (D-944, D-741). A waived expert leaves no demand of experts,
    # so such a field waits for the experts only once it becomes Final under the waiver (D-273).
    return (
        experts is not None
        and leader.annotators >= experts.annotators_beside_one_expert
        and experts.waits_for_expert(leader)
    )


def judge(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per kind of arrival.
    answers: Iterable[CountedAnswer],
    shape: FieldShape,
    rule: Rule | RuleVersions,
    not_counted: Iterable[NotCountedAnswer] = (),
    detector: Detector = NOTHING_DETECTED,
    *,
    moves: Iterable[OptionMove] = (),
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

    Returns:
        The field's state and the attributes that come with it.
    """
    scales, steps = _follow(answers, detector, shape, rule, moves)
    return _judged(scales, steps, not_counted)


def _judged(
    scales: _Scales, steps: Sequence[_Step], not_counted: Iterable[NotCountedAnswer]
) -> FieldJudgement:
    # The newest reading decides the field, and an earlier arrival's ground may keep it Final.
    history = _history(steps)
    last = steps[-1].arrived if steps else _NOTHING_ARRIVED
    kept, superseded = current(last.given, not_counted)
    now = scales.weigh(last, last.waiver)
    sensitive = names_sensitive_species(kept, scales.shape)
    nobody = _nobody_may_answer(last.given[-1].on_hand if last.given else None, last.given)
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
            final_values=now.values,
            final_blank=now.final_blank,
            history=history,
            options=now.options,
        )
    stood = steps[-1].ground if steps else None
    if stood is not None:
        return replace(
            _standing_final(stood, now, superseded, sensitive=sensitive, nobody=nobody),
            history=history,
        )
    return FieldJudgement(
        FieldState.OPEN if kept else FieldState.UNANNOTATED,
        None,
        None,
        now.lead,
        now.need.answers,
        superseded,
        needs_another_expert=now.waits_for_expert and nobody,
        names_sensitive_species=sensitive,
        history=history,
        more_annotators=now.need.annotators,
        more_experts=now.need.experts,
        values_ahead=now.values,
        number_ahead=now.number,
        mixes=now.need.mixes,
        options=now.options,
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
        flagged: A flag or an annotator's unknown stands among the current answers, whether or not
            an expert has answered since. The field's queue entry waits while it stands and the
            field is not Final (UC-06 V5).
        hold: The field waits for an expert's answer before it may become Final.
        strict: A species field where a current answer names a sensitive species (D-948).
        sensitive_animal: The individual field of an animal whose species is sensitive (D-727).
    """

    blank_leads: bool
    disputed: bool
    flag: bool
    flagged: bool
    hold: bool
    strict: bool
    sensitive_animal: bool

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
        flagged = any(_flags(given) for given in kept)
        flag = not answered and flagged
        return cls(
            blank_leads=blank_leads,
            disputed=disputed,
            flag=flag,
            flagged=flagged,
            hold=(flag and not waiver.flag) or (disputed and blank_leads and not answered),
            strict=shape.kind is FieldKind.SPECIES and names_sensitive_species(kept, shape),
            sensitive_animal=shape.animal_is_sensitive,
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
        ordinary = Demand(rule.target, rule.minimum_people, rule.annotator, rule.expert)
        if self.strict and not waiver.sensitive:
            experts = ExpertsDemand(
                rule.sensitive.experts, rule.sensitive.annotators_beside_one_expert
            )
            return replace(ordinary, target=rule.sensitive.target, experts=experts)
        if self.strict or self.sensitive_animal or (self.flag and waiver.flag):
            # A waived expert leaves the stricter lead alone to make the field Final (D-273). A
            # sensitive animal's individual asks it too (D-727), without D-286's expert yet.
            return replace(ordinary, target=rule.sensitive.target)
        return ordinary

    def need(self, demand: Demand, rule: Rule, standings: Sequence[Standing]) -> _Need:
        """Count what a field that is not Final still needs if every next answer agrees.

        Every standing must meet the demand, so the neediest standing decides each count.

        Args:
            demand: What the rule demands in these cases, under this reading's waiver.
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
        # The first expert or specialist who agrees ends a flag and a hold, and with the flag the
        # stricter lead of a waived flag. Her answer also carries her grant, which ends the
        # waiver of a sensitive species' experts. Her count therefore reads the demand without
        # a waiver, which no flag and no hold change (D-246, D-273, D-947).
        settled = self.demand(rule, _NO_WAIVER)
        experts = max(settled.experts_for(standing) for standing in standings)
        # The field is not Final as it stands, so it needs at least one more answer and at least
        # one more expert. Three agreeing annotators beside a flag meet the rule, yet the field
        # waits for the expert who ends the hold (D-246).
        neediest = max(standings, key=demand.still_for)
        mixes = demand.mixes_for(neediest, annotators=annotators, experts=max(experts, 1))
        return _Need(max(still, 1), annotators, max(experts, 1), mixes)


def _standing_final(
    ground: _Ground,
    now: _Weighing,
    superseded: frozenset[ObservationId],
    *,
    sensitive: bool,
    nobody: bool,
) -> FieldJudgement:
    # The field keeps the kind, the number and the values it became Final with, and shows the
    # lead of its current answers. A disputed blank waits for the blank sweep's expert (D-277,
    # D-941).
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
    )


def _follow(
    answers: Iterable[CountedAnswer],
    detector: Detector,
    shape: FieldShape,
    rule: Rule | RuleVersions,
    moves: Iterable[OptionMove],
) -> tuple[_Scales, tuple[_Step, ...]]:
    # Each version marks its own sensitive species (D-696, D-948), so one version that rules
    # every arrival marks the shape's own sensitive values. A version rules until the next
    # version's arrival (D-1095), so the scales that the course ends with read the field as it
    # stands after its last arrival.
    versions = (
        rule
        if isinstance(rule, RuleVersions)
        else RuleVersions(RuleVersion(rule, shape.sensitive_values))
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


def _after_merges(given: CountedAnswer, sent: Sent) -> CountedAnswer:
    # An answer on the individual field votes for the individual it names, or for the code that
    # the standing merges lead that individual to (UC-49 V1.1).
    table = dict(sent)
    return replace(given, values=frozenset(follow_merges(table, value) for value in given.values))


def _flags(given: CountedAnswer) -> bool:
    # An annotator's unknown is a flag that sends the field to an expert (D-564).
    return given.flagged or (given.kind is AnswerKind.UNKNOWN and given.role is Role.ANNOTATOR)


def _ahead(standings: Sequence[Standing]) -> tuple[float | None, frozenset[FieldValueId]]:
    # A tie stays out (D-530), so a standing that leads by nothing gives no number and no value.
    # Where the answers differ in kind, the kinds vote first, and a tie there leaves the whole
    # field out, since its vote cannot tell whether the field shows values at all. A field that
    # takes several values votes each value on its own, so a tie leaves only that value out
    # (D-688).
    first = standings[0]
    if first.option == AnswerKind.VALUE.value and first.lead == 0:
        return None, frozenset()
    leading = [standing for standing in standings if standing.lead > 0]
    number = next((s.number for s in leading if s.number is not None), None)
    return number, frozenset(value for standing in leading for value in standing.values)


def _final_kind(leader: str) -> FinalKind:
    if leader in {AnswerKind.NOT_VISIBLE.value, AnswerKind.UNKNOWN.value}:
        return FinalKind(leader)
    return FinalKind.VALUE


def _nobody_may_answer(on_hand: ExpertsOnHand | None, given: Iterable[CountedAnswer]) -> bool:
    # PACHA names no field as missing an expert where it does not know who was on hand.
    if on_hand is None:
        return False
    return not on_hand.who_may_answer(answer.author for answer in given)
