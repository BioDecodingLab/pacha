"""The world of UC-05 V2, V5 and E2: hand-backs of experts, a media problem and a closed batch.

One world wires the real service over a file. People take batches through the commands, and the
world lands each act's records as one file that reaches the module, as the cloud store hands a file
back (D-370). The flows read the hand-back's facts through the queries of UC-05; the notice of the
Desktop shell that tells the coordinators has no reaction to a person's own hand-back yet, so the
steps that tell them read what the record carries and whether it counted, which is what that
notice reads (D-1056).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import datetime as dt
import hashlib
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, NoReturn

from pacha.annotation.domain import HandBack
from pacha.annotation.errors import AssignmentNoLongerOpen
from pacha.shared_kernel.dtos import BatchNaming, ClosingView, HandBackResult, NamedPerson
from pacha.shared_kernel.enumerations import (
    HandBackReason,
    Role,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from pacha.shared_kernel.records import Record
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.clock import START
from tests.support.offer_scene import OfferScene
from tests.support.take import Offer, Scene

if TYPE_CHECKING:
    from collections.abc import Callable

_REASONS: Final = {reason.value: reason for reason in HandBackReason}
_NOTHING: Final = (
    "an organisation with the default consensus rule",
    "nobody else has answered the batch",
)
_HELD: Final = re.compile(r'annotator "(?P<who>\w+)" (?:holds|held) batch "(?P<code>[\w-]+)"')
_REVIEW_TAKEN: Final = re.compile(
    r'expert "(?P<who>\w+)" took a review batch of (?P<doubts>\d+) doubtful fields'
)
_ACTIVE: Final = re.compile(r'expert "(?P<who>\w+)" is active')
_ANSWERED: Final = re.compile(r"(?P<who>\w+) has answered (?P<done>\d+) of the fields")
_HANDS_BACK: Final = re.compile(
    r"(?P<who>\w+) hands the batch back with the reason \"(?P<reason>[^\"]+)\""
    r"(?: and the note \"(?P<note>[^\"]+)\")?"
)
_HANDS_BACK_OTHER: Final = re.compile(
    r"(?P<who>\w+), a month later, hands back another review batch with the reason"
    r" \"(?P<reason>[^\"]+)\" and the note \"(?P<note>[^\"]+)\""
)
_TOO_HARD_BEFORE: Final = re.compile(
    r'annotator "(?P<who>\w+)" already handed back batch "(?P<code>[\w-]+)" as too hard, and that'
    r" first hand-back told nobody"
)
_LATER_TOO_HARD: Final = re.compile(r"(?P<who>\w+), a week later, hands the batch back as too hard")
_REPLACED: Final = re.compile(
    r'two weeks ago Alma replaced (?P<who>\w+) with annotator "(?P<other>\w+)"'
)
_COMES_BACK: Final = re.compile(
    r"(?P<who>\w+) comes back after a month and asks to hand back the batch"
)
_CANCELLED_FIRST: Final = re.compile(
    r"the cancellation of the assignment of (?P<who>\w+) by Alma reached the cloud store at"
    r" (?P<time>[\d:]+)"
)
_CONFIRMS: Final = re.compile(
    r"(?P<who>\w+) confirms the hand-back of the batch at (?P<time>[\d:]+)"
)
_SPECIALIST: Final = re.compile(
    r'PACHA handed back the birds review batch of specialist "(?P<who>\w+)" at the time limit'
)
_ASKS_NEXT_DAY: Final = re.compile(r"(?P<who>\w+) asks the next day to hand back the batch")
_WEIGHT: Final = re.compile(
    r"the (?P<done>\d+) answers of (?P<who>\w+) count at an expert's weight"
)
_ON_OFFER: Final = re.compile(
    r"the batch is on the experts' offer, since the (?P<left>\d+) fields.*"
)
_CLOSED_AS: Final = re.compile(
    r"PACHA says that the assignment of (?P<who>\w+) (?:is already closed|closed) as"
    r" (?P<state>Reassigned|Cancelled|Handed back)(?: at (?P<time>[\d:]+))?"
    r"(?P<ran_out>, because the time ran out)?(?:, and nothing changes)?"
)
TIME_LIMIT: Final = dt.timedelta(days=14)
"""The specialist's time limit of E2."""
SIZE: Final = 1_000
"""The bytes of a batch's media on the computer."""


@dataclass
class HandBackOthers:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # One world of three flows.
    """A world with a coordinator, annotators and experts who take and hand back batches.

    Attributes:
        world: The wired module.
        scene: The people and batches it made.
        coordinator: Alma.
        offers: Each batch, by the name of the person who holds it.
        assignments: Each person's assignment, by name.
        landed: How many acts of the outbox have reached the module.
        before: The digest of the module's file before the act that must change nothing.
        refusal: What the last preview refused, or None.
        answered: How many fields each person answered.
        offered: The batch's ``on_offer`` after the cancellation and after the hand-back.
        cancellation: The records of a cancellation that the cloud store has not handed back yet.
    """

    world: PartitionWorld
    scene: Scene = field(init=False)
    shown: OfferScene = field(init=False)
    coordinator: PersonId = field(init=False)
    offers: dict[str, Offer] = field(default_factory=dict)
    assignments: dict[str, AssignmentId] = field(default_factory=dict)
    landed: int = 0
    before: bytes = b""
    refusal: Exception | None = None
    answered: dict[str, int] = field(default_factory=dict)
    offered: list[int] = field(default_factory=list)
    cancellation: list[Record] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Make the scene of the people and the batches that the offer describes."""
        self.scene = Scene(self.world)
        self.shown = OfferScene(self.scene)

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        text = step.text
        if text in _NOTHING:
            return
        if text == 'coordinator "Alma" is identified':
            self.coordinator = self.scene.person("Alma", Role.COORDINATOR)
        elif (held := _HELD.fullmatch(text)) is not None:
            self._an_annotator_takes(held["who"], held["code"])
        elif (taken := _REVIEW_TAKEN.fullmatch(text)) is not None:
            self._an_expert_takes(taken["who"], int(taken["doubts"]))
        elif (active := _ACTIVE.fullmatch(text)) is not None:
            self.scene.person(active["who"], Role.EXPERT)
        elif (answered := _ANSWERED.fullmatch(text)) is not None:
            self._answers(answered["who"], int(answered["done"]))
        elif (replaced := _REPLACED.fullmatch(text)) is not None:
            self._reassign(replaced["who"], replaced["other"])
        elif (cancelled := _CANCELLED_FIRST.fullmatch(text)) is not None:
            self._cancel_first(cancelled["who"])
        elif (limit := _SPECIALIST.fullmatch(text)) is not None:
            self._specialist_runs_out_of_time(limit["who"])
        else:
            self._earlier_hand_back(step)

    def _earlier_hand_back(self, step: Step) -> None:
        if (before := _TOO_HARD_BEFORE.fullmatch(step.text)) is None:
            self._unknown(step)
        self._an_annotator_takes(before["who"], before["code"])
        self._hand_back(before["who"], HandBackReason.TOO_HARD, None)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        text = step.text
        if (hands := _HANDS_BACK.fullmatch(text)) is not None:
            self._hand_back(hands["who"], _REASONS[hands["reason"]], hands["note"])
        elif (other := _HANDS_BACK_OTHER.fullmatch(text)) is not None:
            self._second_review_batch_comes_back(
                other["who"], _REASONS[other["reason"]], other["note"]
            )
        elif (later := _LATER_TOO_HARD.fullmatch(text)) is not None:
            self.world.clock.advance(dt.timedelta(days=7))
            self._hand_back(later["who"], HandBackReason.TOO_HARD, None)
            # The expert who also annotates, whom Alma may name on the batch that stays on offer.
            self.scene.person("Edda", Role.EXPERT, Role.ANNOTATOR)
        elif (back := _COMES_BACK.fullmatch(text)) is not None:
            self.world.clock.advance(dt.timedelta(days=30))
            self._ask(back["who"])
        elif (confirms := _CONFIRMS.fullmatch(text)) is not None:
            self._hand_back_of_a_cancelled(confirms["who"])
        elif (asks := _ASKS_NEXT_DAY.fullmatch(text)) is not None:
            self.world.clock.advance(dt.timedelta(days=1))
            self._ask(asks["who"])
        else:
            self._unknown(step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        text = step.text
        checks: list[tuple[re.Pattern[str], Callable[[re.Match[str]], bool]]] = [
            (_WEIGHT, lambda m: self._answers_at_expert_weight(m["who"], int(m["done"]))),
            (_ON_OFFER, lambda m: self._on_offer_with(int(m["left"]))),
            (_CLOSED_AS, self._closed_as),
        ]
        for pattern, check in checks:
            if (found := pattern.fullmatch(text)) is not None:
                return check(found)
        return self._other(step)

    def _other(self, step: Step) -> bool:
        text = step.text
        exact: dict[str, Callable[[], bool]] = {
            "Selma sees the batch on the experts' offer": self._selma_sees_the_batch,
            "PACHA tells Alma and every other coordinator the batch and the reason of Petra": (
                lambda: self._told("Petra", HandBackReason.NO_TIME, None)
            ),
            "PACHA tells the coordinators the reason and the note of Selma": (
                lambda: self._told(
                    "Selma", HandBackReason.A_PROBLEM_WITH_THE_MEDIA, "two of its clips do not play"
                )
            ),
            "PACHA tells the coordinators at once which batch, who handed it back, the reason"
            " and the note": lambda: self._told(
                "Greta",
                HandBackReason.A_PROBLEM_WITH_THE_MEDIA,
                "the photos of a whole card show the wrong time",
            ),
            "the batch leaves the annotators' offer until a coordinator releases it": (
                self._greta_batch_is_off_the_offer
            ),
            "PACHA tells the coordinators at once": self._second_too_hard_is_told,
            'batch "KUY26-0625-a71f" stays on offer': self._too_hard_batch_stays,
            "Alma may give the batch to an expert who also holds the annotator role": (
                self._expert_annotator_may_take
            ),
            "that review batch stays on the experts' offer, because only an annotation batch"
            " leaves the offer after a hand-back for a media problem": self._review_stays,
            "the hand-back stays in the history, not counted, with its reason": (
                self._hand_back_stays_in_the_history
            ),
            "the coordinators get no hand-back notice": self._no_hand_back_counted,
            "the offer of the batch does not change": self._offer_does_not_change,
        }
        if text in exact:
            return exact[text]()
        return self._unknown(step)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        kept = (
            database_digest(self.world.own.connection),
            len(self.world.outbox.appended),
            len(self.world.history.arrivals),
        )
        return hashlib.sha256(repr(kept).encode()).digest()

    # -- what the persons do ------------------------------------------------------------------

    def _an_annotator_takes(self, name: str, code: str) -> None:
        person = self.scene.people.get(name) or self.scene.person(name, Role.ANNOTATOR)
        offer = self.offers.get("batch " + code) or self.shown.batch(sequences=3, size=SIZE)
        self.offers["batch " + code] = offer
        self.offers[name] = offer
        with self.world.own.transaction() as connection:
            connection.execute("UPDATE batch SET code = ? WHERE id = ?", (code, str(offer.batch)))
        self._take(name, person, offer)

    def _an_expert_takes(self, name: str, doubts: int) -> None:
        person = self.scene.person(name, Role.EXPERT)
        offer = self.shown.review(doubts=doubts)
        self.offers[name] = offer
        self._take(name, person, offer)

    def _take(self, name: str, person: PersonId, offer: Offer) -> None:
        self.world.media.sizes[offer.batch] = SIZE
        self.world.service.take_batch(person, offer.batch)
        self.assignments[name] = AssignmentId(self.scene.written()[-1].identifier)
        self._land()

    def _answers(self, name: str, done: int) -> None:
        offer, assignment = self.offers[name], self.assignments[name]
        for sequence in offer.sequences[:done]:
            answer = self.scene.seed_answer(
                self.scene.people[name], sequence, offer.fields[0], assignment=assignment
            )
            with self.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE answer SET author_role = ? WHERE id = ?", (Role.EXPERT.value, answer)
                )
        self.answered[name] = done

    def _hand_back(self, name: str, reason: HandBackReason, note: str | None) -> None:
        person, assignment = self.scene.people[name], self.assignments[name]
        self.world.service.get_hand_back_preview(person, assignment)
        self.world.service.hand_back_assignment(person, assignment, reason, note)
        self._land()

    def _second_review_batch_comes_back(self, name: str, reason: HandBackReason, note: str) -> None:
        self.world.clock.advance(dt.timedelta(days=30))
        offer = self.shown.review(doubts=3)
        self.offers["second review batch"] = offer
        self._take("second review batch", self.scene.people[name], offer)
        self.assignments[name] = self.assignments.pop("second review batch")
        self.offers[name] = offer
        self._hand_back(name, reason, note)

    def _reassign(self, name: str, other: str) -> None:
        self.world.clock.advance(dt.timedelta(days=14))
        replacement = self.scene.person(other, Role.ANNOTATOR)
        self.world.service.reassign_assignment(
            self.coordinator, self.assignments[name], replacement, "she is away", set()
        )
        self._land()

    def _ask(self, name: str) -> None:
        self.before = self.snapshot()
        try:
            self.world.service.get_hand_back_preview(
                self.scene.people[name], self.assignments[name]
            )
        except AssignmentNoLongerOpen as refusal:
            self.refusal = refusal
        else:
            self.refusal = None

    def _cancel_first(self, name: str) -> None:
        with self.world.outbox.held() as cancellation:
            self.world.service.cancel_assignment(
                self.coordinator, self.assignments[name], "wrong cut", set()
            )
        self.cancellation = list(cancellation)  # pylint: disable=not-an-iterable  # held() yields a list.

    def _hand_back_of_a_cancelled(self, name: str) -> None:
        # Her computer has not seen the cancellation, so it takes the hand-back; the cloud store
        # then stamps the cancellation first and the hand-back a minute later (UC-05 E2.1).
        person, assignment = self.scene.people[name], self.assignments[name]
        self.world.clock.advance(dt.timedelta(minutes=1))
        before = len(self.world.outbox.appended)
        self.world.service.hand_back_assignment(person, assignment, HandBackReason.NO_TIME, None)
        handed = [record for act in self.world.outbox.appended[before:] for record in act]
        self.before = self.snapshot()
        self._arrive_after_the_clock(*self.cancellation)
        self.offered.append(self._on_offer(name))
        self._arrive_after_the_clock(*handed)
        self.offered.append(self._on_offer(name))
        self.landed = len(self.world.outbox.appended)

    def _specialist_runs_out_of_time(self, name: str) -> None:
        specialist = self.scene.person(name, Role.SPECIALIST)
        offer = self.shown.review()
        self.offers[name] = offer
        named = NamedPerson(person=specialist, time_limit=TIME_LIMIT)
        self.world.service.assign_batch(
            self.coordinator, {BatchNaming(batch=offer.batch, people=frozenset({named}))}
        )
        self.assignments[name] = AssignmentId(self.scene.written()[-1].identifier)
        self._land()
        self.world.people.keys[self.world.key] = self.coordinator
        issued = self.world.rows(
            "SELECT issued_at FROM assignment WHERE id = ?", str(self.assignments[name])
        )
        moment = dt.datetime.fromisoformat(str(issued[0][0])) + TIME_LIMIT
        self.world.clock.advance(moment - self.world.clock.now() + dt.timedelta(seconds=1))
        self.world.service.hand_back_overdue_assignments(self.world.clock.now())
        self._land()

    # -- landing -------------------------------------------------------------------------------

    def _land(self) -> None:
        for act in self.world.outbox.appended[self.landed :]:
            self._arrive_after_the_clock(*act)
        self.landed = len(self.world.outbox.appended)

    def _arrive_after_the_clock(self, *records: Record) -> None:
        # A record reaches the cloud store after its act, so its stamp follows the clock that the
        # world moved forward (D-371).
        elapsed = (self.world.clock.now() - START) // dt.timedelta(minutes=1)
        self.world.minutes = max(self.world.minutes, elapsed)
        self.world.arrive_in_one_file(*records)

    # -- what the steps read -------------------------------------------------------------------

    def _result(self, name: str) -> HandBackResult:
        return self.world.service.get_hand_back_result(
            self.scene.people[name], self.assignments[name]
        )

    def _closing(self, name: str) -> ClosingView:
        return self.world.service.get_assignment_closing(
            self.scene.people[name], self.assignments[name]
        )

    def _answers_at_expert_weight(self, name: str, done: int) -> bool:
        counted = self.world.rows(
            "SELECT COUNT(*) FROM answer WHERE assignment = ? AND counted = 1 AND author_role = ?",
            str(self.assignments[name]),
            Role.EXPERT.value,
        )
        return self._result(name).answers_kept == done and counted == [(done,)]

    def _on_offer_with(self, left: int) -> bool:
        result = self._result("Petra")
        total = len(self.offers["Petra"].sequences)
        return result.batch_on_offer and total - self.answered["Petra"] == left

    def _selma_sees_the_batch(self) -> bool:
        shown = self.world.service.list_offered_review_batches(
            self.scene.people["Selma"], local_media_only=False
        )
        return self.offers["Petra"].batch in {each.batch for each in shown}

    def _told(self, name: str, reason: HandBackReason, note: str | None) -> bool:
        # The notice reads the hand-back that counted: who handed it back, from which batch, why.
        self._result(name)
        rows = self.world.rows(
            "SELECT h.reason, h.note, a.holder FROM hand_back h"
            " JOIN assignment_closing c ON c.id = h.id JOIN assignment a ON a.id = c.assignment"
            " WHERE a.id = ?",
            str(self.assignments[name]),
        )
        return rows == [(reason.value, note, str(self.scene.people[name]))]

    def _greta_batch_is_off_the_offer(self) -> bool:
        held = self.world.rows(
            "SELECT held_off_offer FROM annotation_batch WHERE id = ?",
            str(self.offers["Greta"].batch),
        )
        return held == [(1,)] and not self._result("Greta").batch_on_offer

    def _second_too_hard_is_told(self) -> bool:
        # The notice reads the hand-back that counted, and the batch's second one for the same
        # reason is what V5 tells at once.
        counted = self.world.rows(
            "SELECT COUNT(*) FROM hand_back h JOIN assignment_closing c ON c.id = h.id"
            " JOIN batch_assignment b ON b.id = c.assignment WHERE b.batch = ? AND h.reason = ?",
            str(self.offers["Iker"].batch),
            HandBackReason.TOO_HARD.value,
        )
        return counted == [(2,)] and self._told("Iker", HandBackReason.TOO_HARD, None)

    def _too_hard_batch_stays(self) -> bool:
        return self._result("Iker").batch_on_offer

    def _expert_annotator_may_take(self) -> bool:
        assignable = self.world.service.list_assignable_people(
            self.coordinator, {self.offers["Iker"].batch}
        )
        return self.scene.people["Edda"] in {each.person for each in assignable}

    def _review_stays(self) -> bool:
        return self._result("Selma").batch_on_offer

    def _closed_as(self, found: re.Match[str]) -> bool:
        name = found["who"]
        closing = self._closing(name)
        state_ok = closing.state.value == found["state"]
        if found["time"] is not None:
            state_ok = state_ok and closing.closed_at == self.cancellation[0].time
        if found["ran_out"] is not None:
            state_ok = state_ok and closing.reason == HandBackReason.HER_TIME_RAN_OUT.value
        refused = self.refusal is not None or name == "Tobias"
        unchanged = name == "Tobias" or self.before == self.snapshot()
        return state_ok and refused and unchanged

    def _hand_back_stays_in_the_history(self) -> bool:
        # The hand-back arrived, so the history holds it, yet no row counts it (UC-05 E2.1).
        kinds = [arrival.record.type for arrival in self.world.history.arrivals.values()]
        return (
            kinds.count(HandBack.record_type) == 1
            and self.world.rows("SELECT id FROM hand_back") == []
        )

    def _no_hand_back_counted(self) -> bool:
        # No counted hand-back exists, so no notice is owed to the coordinators.
        return self.world.rows("SELECT id FROM hand_back") == []

    def _on_offer(self, name: str) -> int:
        rows = self.world.rows(
            "SELECT on_offer FROM batch WHERE id = ?", str(self.offers[name].batch)
        )
        return int(str(rows[0][0]))

    def _offer_does_not_change(self) -> bool:
        return len(self.offered) == 2 and self.offered[0] == self.offered[1]

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-05 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)
