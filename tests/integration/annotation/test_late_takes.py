"""A coordinator counts the answers of a take that came too late (CE-7, UC-10 E9, E23).

An expert takes a review batch offline and answers the two fields of its sequence. By the time her
records arrive, the batch was cancelled, another expert filled it, or her role had ended. The take
then keeps no assignment. The tests compare the preview of the decision with the rows that the
decision leaves, with the rows of a computer where everything arrived in time, and with those of a
new computer that hears the same acts at once. No decision counts the answers of a person who does
not hold the work, or who never held a role for it.
"""

import datetime as dt
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest

from pacha.annotation.rule_effect import NO_EFFECT
from pacha.annotation.subscriber import BatchAssignmentHandler
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.local_api.notice_audience import open_audience
from pacha.shared_kernel.dtos import Doubt, RuleEffect
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    FieldState,
    NoticeKind,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import Module, database_digest, to_column
from pacha.shared_kernel.identifiers import AssignmentId, FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import Record, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import FieldView, OwnerFile, PeopleView
from tests.support.annotation import PartitionWorld
from tests.support.bus import stamp_at
from tests.support.consensus import FoundedBatch, Voter, draw_nothing
from tests.support.desktop_shell import shell_in
from tests.support.exchanges_of_records import FakeExchanges
from tests.support.late_desk import LateDesk
from tests.support.take import Offer, Scene

_BOTH_FINAL: Final = [(FieldState.FINAL.value, 4.86)] * 2
_OTHER_BEHAVIOUR: Final = "Come"
_A_DAY: Final = dt.timedelta(days=1)
_BOTH_OPEN: Final = [(FieldState.OPEN.value, 1.39)] * 2


@dataclass
class _Review:
    """A review batch over a sequence that one annotator answered.

    Attributes:
        world: The wired module.
        batch: The annotation batch whose fields the review asks again.
        annotator: Another annotator, who holds the annotation batch.
        offer: The review batch, which nobody took yet.
        coordinator: The coordinator who counts late acts.
    """

    world: PartitionWorld
    batch: FoundedBatch
    annotator: Voter
    offer: Offer
    coordinator: PersonId

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Found the batches in a new folder, with both fields Open at one answer's lead."""
        folder.mkdir()
        with PartitionWorld.open(folder) as world:
            batch = FoundedBatch.found(world)
            annotator = batch.take()
            batch.arrive_waiting()
            batch.answer(batch.take(), "Animal", "Camina")
            batch.arrive_waiting()
            offer = Scene(world).review_batch_over(
                ((batch.sequence, batch.kinds[0]), (batch.sequence, batch.behaviours[0])),
                ReviewReason.FLAG,
            )
            batch.arrive_waiting()
            coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
            yield cls(world, batch, annotator, offer, coordinator)

    def person(self, role: Role) -> PersonId:
        """Make a person with one role."""
        return self.world.people.give(PersonId(uuid.uuid4()), role)

    def end_role(self, person: PersonId, role: Role) -> None:
        """Let the removal of a person's role arrive before every later record."""
        self.world.minutes += 1
        stamp = stamp_at(self.world.minutes)
        self.world.people.removals[person, role] = ArrivalKey(stamp, new_record_id(stamp))

    def take(self, person: PersonId, offer: Offer | None = None) -> Record:
        """Make the take of the review batch, or of another one, without landing it."""
        return Scene(self.world).foreign_take(person, offer or self.offer)

    def naming(self, person: PersonId) -> Record:
        """Make the assignment by which the coordinator names a person on the review batch."""
        take, named_by = self.take(person), self.coordinator
        body = {**take.body, "assigned_by": str(named_by)}
        return take.model_copy(update={"author": named_by, "body": body})

    def voter(self) -> PersonId:
        """Give the annotator whose answers give both fields their lead."""
        [(voter,)] = self.world.rows("SELECT DISTINCT classified_by FROM answer")
        return PersonId(uuid.UUID(str(voter)))

    def cancel(self, offer: Offer) -> None:
        """Cancel a batch, whose answers so far stay, and let every record of the act arrive."""
        self.world.service.cancel_batch(
            self.coordinator, offer.batch, "wrong cut", AnswerDisposition.KEEP
        )
        self.batch.arrive_waiting()

    def escalate(self) -> tuple[PersonId, PersonId]:
        """Let an expert take the review batch and escalate both fields to a specialist.

        An annotator flags the observation type first, so that a field waits for the specialist.

        Returns:
            The specialist, who answers nothing yet, and the expert.
        """
        flagging = self.batch.take()
        self.batch.flag(flagging, "Camina")
        self.batch.arrive_waiting()
        specialist, expert = self.person(Role.SPECIALIST), self.person(Role.EXPERT)
        self.world.arrive(self.take(expert))
        fields = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field IN (?, ?)",
            str(self.batch.kinds[0]),
            str(self.batch.behaviours[0]),
        )
        self.world.service.escalate_fields(
            expert,
            {FieldOfASequenceId(uuid.UUID(str(field))) for (field,) in fields},
            Doubt(reason=None, text="which guan is this?"),
            specialist,
        )
        self.batch.arrive_waiting()
        return specialist, expert

    def digest(self) -> str:
        """Digest the file of this computer, to compare with that of a new one."""
        return database_digest(self.world.own.connection)

    def answers(
        self, author: PersonId, take: Record, *, signed_by: PersonId, behaviour: str = "Camina"
    ) -> list[Record]:
        """Make the records in which a person answers both fields through a take.

        The clock moves first, so the identifier of the take sorts before theirs, as the time in a
        real identifier makes it.
        """
        self.world.clock.advance(dt.timedelta(seconds=5))
        with self.world.outbox.held() as act:
            self.batch.answer(self.annotator, "Animal", behaviour)
        hers = {"classified_by": str(author), "assignment": str(AssignmentId(take.identifier))}
        return [
            each.model_copy(
                update={
                    "identifier": new_record_id(each.time),
                    "author": signed_by,
                    "body": {**each.body, **(hers if each.type == "Answer" else {})},
                }
            )
            for each in list(act)  # pylint: disable=not-an-iterable  # held() yields a list.
        ]

    def states(self) -> list[tuple[object, float]]:
        """Read the state and the rounded lead of each of the two fields."""
        return [(state, round(float(str(lead)), 2)) for state, lead in self.batch.states()]

    def foretold(self, effect: RuleEffect, before: Sequence[tuple[object, float]]) -> list[object]:
        """Give the state of each of the two fields once the preview's changes happen.

        Args:
            effect: The preview.
            before: The state and the lead of each field when the coordinator asked for it.
        """
        moved = {each.field: FieldState.FINAL.value for each in effect.becoming_final}
        moved |= {each.field: FieldState.OPEN.value for each in effect.leaving_final}
        fields = (self.batch.kinds[0], self.batch.behaviours[0])
        return [moved.get(field, state) for field, (state, _) in zip(fields, before, strict=True)]


def _count_the_list(review: _Review, late: Sequence[Record], *, refused: bool) -> RuleEffect:
    """Land late records, then preview and count every act that the coordinator's list shows.

    Args:
        review: The scene.
        late: The records, in arrival order.
        refused: Whether the arrival check refused them because their author's role had ended.

    Returns:
        The preview; no effect when the list shows nothing to decide.
    """
    with LateDesk.beside(review.world) as desk:
        for record in late:
            desk.arrive(record, refused=refused)
        listed = {act.record for group in desk.listed() for act in group.acts}
        assert listed or not refused
        if not listed:
            return NO_EFFECT
        effect = review.world.service.get_late_acts_effect(review.coordinator, listed)
        desk.arrive(desk.decide(*sorted(listed)))
        assert desk.listed() == []
    return effect


@pytest.mark.parametrize("cause", ["cancelled", "full", "signed before", "signed after"])
def test_the_answers_of_a_take_that_did_not_count_vote_as_in_time_once_counted(
    tmp_path: Path, cause: str
) -> None:
    with _Review.open(tmp_path / "in time") as review:
        irene = review.person(Role.EXPERT)
        take = review.take(irene)
        review.world.arrive(take, *review.answers(irene, take, signed_by=irene))
        in_time = review.states()

    with _Review.open(tmp_path / "late") as review:
        irene, world = review.person(Role.EXPERT), review.world
        if cause == "cancelled":
            review.cancel(review.offer)
        elif cause == "full":
            world.limits.allowed[review.offer.batch] = 1
            world.arrive(review.take(review.person(Role.EXPERT)))
        elif cause == "signed after":
            # The time that a record carries decides nothing (UC-10 E19).
            world.clock.advance(stamp_at(world.minutes + 2) - world.clock.now())
        take = review.take(irene)
        answers = review.answers(irene, take, signed_by=irene)
        refused = cause.startswith("signed")
        if refused:
            review.end_role(irene, Role.EXPERT)
        before = review.states()

        effect = _count_the_list(review, [take, *answers], refused=refused)

        # The list shows a take only when the arrival check refused it, and the decision then
        # gives her the assignment too.
        held = world.rows("SELECT id FROM assignment WHERE holder = ?", str(irene))
        assert held == ([(str(take.identifier),)] if refused else [])
        assert before == _BOTH_OPEN
        assert review.foretold(effect, before) == [state for state, _ in review.states()]
        assert review.states() == in_time == _BOTH_FINAL


def test_an_annotators_late_answers_of_a_cancelled_annotation_batch_vote_as_an_annotators(
    tmp_path: Path,
) -> None:
    with _Review.open(tmp_path / "in time") as review:
        bea = review.person(Role.ANNOTATOR)
        take = review.take(bea, review.batch.offer)
        review.world.arrive(take, *review.answers(bea, take, signed_by=bea))
        in_time = review.states()

    with _Review.open(tmp_path / "late") as review:
        bea = review.person(Role.ANNOTATOR)
        take = review.take(bea, review.batch.offer)
        answers = review.answers(bea, take, signed_by=bea)
        review.cancel(review.batch.offer)
        before = review.states()

        effect = _count_the_list(review, [take, *answers], refused=False)

        # Two annotators agree, and a field needs a third one (D-691).
        assert (before, review.states()) == (_BOTH_OPEN, in_time)
        assert in_time == [(FieldState.OPEN.value, 2.77)] * 2
        assert review.foretold(effect, before) == [state for state, _ in in_time]
        assert _roles_of(review, answers) == {(1, Role.ANNOTATOR.value)}


@pytest.mark.parametrize("order", ["answers first", "folder by folder", "clock ahead"])
def test_a_take_that_counts_after_its_answers_gives_them_the_role_of_its_work(
    tmp_path: Path, order: str
) -> None:
    with _Review.open(tmp_path / "world") as review:
        irene, clock_ahead = review.person(Role.EXPERT), order == "clock ahead"
        if clock_ahead:
            review.world.clock.advance(_A_DAY)
        take = review.take(irene)
        answers = review.answers(irene, take, signed_by=irene)
        first, second = (each.identifier for each in answers if each.type == "Answer")
        review.end_role(irene, Role.EXPERT)
        earlier, later = {first, second}, {take.identifier}
        if order == "folder by folder":
            earlier, later = {second}, {take.identifier, first}

        with LateDesk.beside(review.world) as desk:
            if not clock_ahead:
                desk.computer.clock.advance(_A_DAY)
            for record in [take, *answers]:
                desk.arrive(record, refused=True)
            desk.arrive(desk.decide(*earlier))
            decision = desk.decide(*later)
            desk.arrive(decision)
            from_empty = desk.digest_from_empty(tmp_path / "new computer")

        # Both arrive at one stamp, and the identifier then gives their order.
        assert (take.identifier > decision.identifier) == clock_ahead
        assert review.states() == _BOTH_FINAL
        assert review.digest() == from_empty


def test_a_late_take_gives_the_role_that_its_holder_gained_before_the_decision(
    tmp_path: Path,
) -> None:
    # The take counts from the decision, by which she had become an expert, and finds no place.
    with _Review.open(tmp_path / "world") as review:
        review.world.limits.allowed[review.offer.batch] = 0
        bea = review.person(Role.ANNOTATOR)
        take = review.take(bea)
        answers = review.answers(bea, take, signed_by=bea)
        review.end_role(bea, Role.ANNOTATOR)
        with LateDesk.beside(review.world) as desk:
            for record in [take, *answers]:
                desk.arrive(record, refused=True)
            review.world.people.give(bea, Role.EXPERT)
            late = {act.record for group in desk.listed() for act in group.acts}
            before = review.states()
            effect = review.world.service.get_late_acts_effect(review.coordinator, late)
            desk.arrive(desk.decide(*sorted(late)))
            from_empty = desk.digest_from_empty(tmp_path / "new computer")

        assert review.world.rows("SELECT 1 FROM assignment WHERE holder = ?", str(bea)) == []
        assert review.foretold(effect, before) == [state for state, _ in review.states()]
        assert _roles_of(review, answers) == {(1, Role.EXPERT.value)}
        assert review.states() == _BOTH_FINAL
        assert review.digest() == from_empty


def test_a_refused_take_that_completes_an_escalation_tells_both_of_its_people(
    tmp_path: Path,
) -> None:
    # A decision counted the answers before their take arrived. The take stays refused, but it
    # shows that the answers are an expert's, so both fields become Final at its arrival.
    with _Review.open(tmp_path / "world") as review, shell_in(tmp_path) as shell:
        draw_nothing(review.world)
        both = review.escalate()
        irene = review.person(Role.EXPERT)
        take = review.take(irene)
        answers = review.answers(irene, take, signed_by=irene)
        review.end_role(irene, Role.EXPERT)
        with LateDesk.beside(review.world) as desk:
            members = OwnerFile.of(desk.computer.folder, Module.SYNCHRONISATION)
            people = PeopleView(members, desk.computer.clock)
            with open_audience(review.world.folder, people) as audience:
                review.world.bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)
                for answer in answers:
                    desk.arrive(answer, refused=True)
                late = {act.record for group in desk.listed() for act in group.acts}
                desk.arrive(desk.decide(*sorted(late)))
                before = [state for state, _ in review.states()]

                desk.arrive(take, refused=True)

        told = shell.own.connection.execute(
            "SELECT person FROM notice WHERE kind = ? AND record = ?",
            (NoticeKind.COMPLETED.value, str(take.identifier)),
        ).fetchall()
        assert before == [FieldState.OPEN.value] * 2
        assert [state for state, _ in review.states()] == [FieldState.FINAL.value] * 2
        assert sorted(told) == sorted((str(person),) for person in both)


def test_the_exchange_that_brings_a_late_take_lists_the_fields_that_the_take_finishes(
    tmp_path: Path,
) -> None:
    exchanges = FakeExchanges()
    with _Review.open(tmp_path / "world") as review:
        review.world.exchanges = exchanges
        irene = review.person(Role.EXPERT)
        take = review.take(irene)
        acts = review.answers(irene, take, signed_by=irene)
        review.end_role(irene, Role.EXPERT)
        with LateDesk.beside(review.world) as desk:
            for act in acts:
                desk.arrive(act, refused=True)
            desk.arrive(desk.decide(*[act.identifier for act in acts if act.type == "Answer"]))
            before = review.states()
            taken_in = exchanges.bring(take)

            desk.arrive(take, refused=True)

        annotation = OwnerFile.of(review.world.folder, Module.ANNOTATION)
        report = FieldView(annotation).changed_by([taken_in], irene, frozenset({Role.EXPERT}))

        # The take gives her counted answers the role in which they vote.
        assert before == _BOTH_OPEN
        assert [change.state for change in report] == [FieldState.FINAL] * 2


def _decide_on_her_answers_first(
    review: _Review, desk: LateDesk, former: Role, named: int
) -> tuple[PersonId, Record]:
    """Land a refused take with its two answers, and let a decision count some of the answers.

    Args:
        review: The scene.
        desk: The coordinator's computer.
        former: The role of the person of the take, which ended before her records arrived.
        named: How many of her answers the decision names.

    Returns:
        The person and her take.
    """
    person = review.person(former)
    take = review.take(person)
    answers = review.answers(person, take, signed_by=person)
    review.end_role(person, former)
    for record in [take, *answers]:
        desk.arrive(record, refused=True)
    desk.arrive(desk.decide(*[e.identifier for e in answers if e.type == "Answer"][:named]))
    return person, take


def _count_the_take(review: _Review, desk: LateDesk, take: Record) -> list[object]:
    """Count a take alone, and give the states of the two fields that the preview foretold."""
    before, acts = review.states(), {take.identifier}
    effect = review.world.service.get_late_acts_effect(review.coordinator, acts)
    desk.arrive(desk.decide(*acts))
    return review.foretold(effect, before)


def test_a_late_take_brings_in_the_answer_that_an_earlier_decision_named(tmp_path: Path) -> None:
    # She had never been an expert when the decision named one of her two answers, so that answer
    # stayed out. Once she is one, the take brings it in, and the other answer still waits.
    with _Review.open(tmp_path / "world") as review, LateDesk.beside(review.world) as desk:
        bea, take = _decide_on_her_answers_first(review, desk, Role.ANNOTATOR, named=1)
        before = review.states()
        review.world.people.give(bea, Role.EXPERT)

        foretold = _count_the_take(review, desk, take)

        assert before == _BOTH_OPEN
        assert review.states() == [_BOTH_FINAL[0], _BOTH_OPEN[1]]
        assert foretold == [state for state, _ in review.states()]
        assert review.digest() == desk.digest_from_empty(tmp_path / "new computer")


def test_a_late_take_brings_back_no_answer_that_a_coordinator_discarded(tmp_path: Path) -> None:
    with _Review.open(tmp_path / "world") as review, LateDesk.beside(review.world) as desk:
        irene, take = _decide_on_her_answers_first(review, desk, Role.EXPERT, named=2)
        counted = review.states()
        review.world.service.exclude_person_answers(review.coordinator, irene, Role.EXPERT)
        review.batch.arrive_waiting()

        foretold = _count_the_take(review, desk, take)

        assert (counted, review.states()) == (_BOTH_FINAL, _BOTH_OPEN)
        assert foretold == [FieldState.OPEN.value] * 2


@pytest.mark.parametrize("gained_since", [False, True])
def test_a_late_take_brings_in_no_answer_that_a_revoked_key_signed(
    tmp_path: Path, *, gained_since: bool
) -> None:
    # A decision counted her two answers before her take and the revocation of her key landed on
    # this computer. No decision counts what arrived after a revocation (UC-10 E18).
    with _Review.open(tmp_path / "world") as review, LateDesk.beside(review.world) as desk:
        if gained_since:
            # Another expert made both fields Final, and the late answers contradict one of them.
            nora = review.person(Role.EXPERT)
            hers = review.take(nora)
            review.world.arrive(hers, *review.answers(nora, hers, signed_by=nora))
        former = Role.ANNOTATOR if gained_since else Role.EXPERT
        irene = review.person(former)
        take = review.take(irene)
        late = review.answers(irene, take, signed_by=irene, behaviour=_OTHER_BEHAVIOUR)
        review.end_role(irene, former)
        review.world.minutes += 1
        arrival_of_the_take = review.world.minutes
        for record in late:
            desk.arrive(record, refused=True)
        desk.arrive(desk.decide(*[each.identifier for each in late if each.type == "Answer"]))
        desk.refuse_for_key(*[each.identifier for each in late])
        desk.arrive(take, minute=arrival_of_the_take, refused=True)
        if gained_since:
            review.world.people.give(irene, Role.EXPERT)
        listed = [act.record for group in desk.listed() for act in group.acts]
        before = review.states()

        foretold = _count_the_take(review, desk, take)

        assert listed == [take.identifier]
        assert before == review.states() == (_BOTH_FINAL if gained_since else _BOTH_OPEN)
        assert foretold == [state for state, _ in review.states()]
        assert _roles_of(review, late) == {(0, None)}
        assert review.digest() == desk.digest_from_empty(tmp_path / "new computer")


def test_a_second_handing_of_a_take_leaves_the_answers_that_came_after_it(tmp_path: Path) -> None:
    # A coordinator named her before she became an expert, and she answered once she was one.
    with _Review.open(tmp_path / "world") as review:
        bea, world = review.person(Role.ANNOTATOR), review.world
        named = review.naming(bea)
        world.arrive(named)
        world.people.give(bea, Role.ANNOTATOR, Role.EXPERT)
        world.arrive(*review.answers(bea, named, signed_by=bea))
        before = review.digest()
        (arrived,) = (
            each
            for each in world.history.arrivals.values()
            if each.record.identifier == named.identifier
        )

        with world.own.transaction():
            BatchAssignmentHandler(world.own, world.limits, world.people).handle(
                arrived.record, arrived.key
            )

        assert review.states() == _BOTH_FINAL
        assert review.digest() == before


@pytest.mark.parametrize("counted_first", [False, True])
@pytest.mark.parametrize("whose", ["another person's", "her own"])
def test_a_take_leaves_out_the_earlier_answers_that_no_decision_may_count(
    tmp_path: Path, *, whose: str, counted_first: bool
) -> None:
    # Before the take arrives, nothing shows whose work it is, so her answers stand in the list.
    with _Review.open(tmp_path / "world") as review:
        voter, irene = review.voter(), review.person(Role.EXPERT)
        take = review.take(voter if whose == "her own" else irene)
        forged = review.answers(voter, take, signed_by=voter)
        with LateDesk.beside(review.world) as desk:
            for record in forged:
                desk.arrive(record)
            listed = {act.record for group in desk.listed() for act in group.acts}
            if counted_first:
                desk.arrive(desk.decide(*sorted(listed)))

            desk.arrive(take)

            left = desk.listed()
            from_empty = desk.digest_from_empty(tmp_path / "new computer")
        rows = review.world.rows(
            "SELECT DISTINCT counted, not_counted_reason, counted_later_at, author_role FROM answer"
            " WHERE assignment = ?",
            str(take.identifier),
        )

        assert listed == {each.identifier for each in forged if each.type == "Answer"}
        assert (left, rows) == ([], [(0, None, None, None)])
        # Her counted answers had replaced those that she gave as an annotator, which vote again.
        assert review.states() == _BOTH_OPEN
        assert review.digest() == from_empty


def test_an_answer_forged_in_a_late_take_never_counts_once_the_take_does(tmp_path: Path) -> None:
    # The take counts from the arrival of the decision, so a new computer hears hers first.
    with _Review.open(tmp_path / "world") as review:
        irene, bea = review.person(Role.EXPERT), review.person(Role.ANNOTATOR)
        take = review.take(irene)
        forged = review.answers(bea, take, signed_by=bea)
        later = review.answers(bea, take, signed_by=bea)
        review.end_role(irene, Role.EXPERT)
        with LateDesk.beside(review.world) as desk:
            desk.arrive(take, refused=True)
            for record in forged:
                desk.arrive(record)
            desk.arrive(desk.decide(take.identifier))
            for record in later:
                desk.arrive(record)

            left = desk.listed()
            from_empty = desk.digest_from_empty(tmp_path / "new computer")

        assert review.world.rows("SELECT holder FROM assignment WHERE id = ?", str(take.identifier))
        assert (left, _roles_of(review, [*forged, *later])) == ([], {(0, None)})
        assert review.states() == _BOTH_OPEN
        assert review.digest() == from_empty


@pytest.mark.parametrize("cause", ["role missing", "batch cancelled", "role ended", "own take"])
def test_no_decision_counts_the_answers_of_a_person_who_never_held_a_role_for_the_work(
    tmp_path: Path, cause: str
) -> None:
    # Only a changed copy of PACHA names an annotator on a review batch (UC-10 E23).
    with _Review.open(tmp_path / "world") as review:
        own = cause == "own take"
        bea = review.voter() if own else review.person(Role.ANNOTATOR)
        work = review.take(bea) if own else review.naming(bea)
        answers = review.answers(bea, work, signed_by=bea)
        review.world.arrive(work)
        if cause == "batch cancelled":
            review.cancel(review.offer)
        refused = cause == "role ended"
        if refused:
            review.end_role(bea, Role.ANNOTATOR)

        effect = _count_the_list(review, answers, refused=refused)

        kept = "SELECT DISTINCT counted, not_counted_reason FROM answer WHERE assignment = ?"
        assert effect == NO_EFFECT
        assert review.world.rows(kept, str(work.identifier)) == [(0, None)]
        assert review.states() == _BOTH_OPEN


def test_a_former_annotators_answers_in_a_review_take_never_count(tmp_path: Path) -> None:
    # She never was an expert, so neither the take nor its answers gain her an expert's weight.
    with _Review.open(tmp_path / "world") as review:
        bea = review.person(Role.ANNOTATOR)
        take = review.take(bea)
        answers = review.answers(bea, take, signed_by=bea)
        review.end_role(bea, Role.ANNOTATOR)

        effect = _count_the_list(review, [take, *answers], refused=True)

        held = review.world.rows("SELECT 1 FROM assignment WHERE holder = ?", str(bea))
        roles = _roles_of(review, answers)
        states = review.states()

    assert held == []
    assert roles == {(0, None)}
    assert (effect, states) == (NO_EFFECT, _BOTH_OPEN)


@pytest.mark.parametrize(
    ("wrong", "text"), [("batch", None), ("holder", None), ("holder", "no identifier")]
)
def test_a_refused_take_whose_body_does_not_read_stops_no_later_record(
    tmp_path: Path, wrong: str, text: str | None
) -> None:
    # The arrival check refuses the take before anything reads its body.
    with _Review.open(tmp_path / "world") as review:
        irene = review.person(Role.EXPERT)
        take = review.take(irene)
        broken = review.take(review.person(Role.ANNOTATOR))
        body = {name: value for name, value in broken.body.items() if name != wrong}
        if text is not None:
            body[wrong] = text

        with LateDesk.beside(review.world) as desk:
            desk.arrive(broken.model_copy(update={"body": body}), refused=True)
            desk.arrive(take)
        held = review.world.rows("SELECT id FROM arrived_take WHERE holder = ?", str(irene))

    assert held == [(str(take.identifier),)]


@pytest.mark.parametrize("names_the_holder", [True, False])
def test_a_refused_answer_in_another_persons_uncounted_take_counts_by_no_decision(
    tmp_path: Path, *, names_the_holder: bool
) -> None:
    # The arrival check knows no take, so the forgery stands in the coordinator's list (UC-10 E23).
    with _Review.open(tmp_path / "world") as review:
        irene, bea = review.person(Role.EXPERT), review.person(Role.ANNOTATOR)
        review.world.limits.allowed[review.offer.batch] = 0
        take = review.take(irene)
        review.world.arrive(take)
        forged = review.answers(irene if names_the_holder else bea, take, signed_by=bea)
        review.end_role(bea, Role.ANNOTATOR)

        effect = _count_the_list(review, forged, refused=True)

        roles = _roles_of(review, forged)
        states = review.states()

    # Annotation keeps no row of an answer that names another person than its author.
    assert effect == NO_EFFECT
    assert roles == (set() if names_the_holder else {(0, None)})
    assert states == _BOTH_OPEN


@pytest.mark.parametrize("take_first", [True, False])
@pytest.mark.parametrize("names_the_holder", [True, False])
def test_an_answer_in_another_persons_uncounted_take_never_votes_as_hers(
    tmp_path: Path, *, names_the_holder: bool, take_first: bool
) -> None:
    with _Review.open(tmp_path / "world") as review:
        irene, bea = review.person(Role.EXPERT), review.person(Role.ANNOTATOR)
        review.world.limits.allowed[review.offer.batch] = 0
        take = review.take(irene)
        forged = review.answers(irene if names_the_holder else bea, take, signed_by=bea)
        with LateDesk.beside(review.world) as desk:
            for record in [take, *forged] if take_first else [*forged, take]:
                desk.arrive(record)
            listed = desk.listed()
        roles = _roles_of(review, forged)
        states = review.states()

    assert (listed, roles) == ([], set() if names_the_holder else {(0, None)})
    assert states == _BOTH_OPEN


def _roles_of(review: _Review, act: Sequence[Record]) -> set[tuple[object, ...]]:
    """Read whether each answer of an act counts, with the role in which it votes."""
    return {
        row
        for each in act
        if each.type == "Answer"
        for row in review.world.rows(
            "SELECT counted, author_role FROM answer WHERE id = ?", str(to_column(each.identifier))
        )
    }
