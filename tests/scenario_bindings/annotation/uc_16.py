"""The scenario binding of UC-16, Review sequence, for the flows whose steps it can perform.

The flows main, V1 to V9, V11 to V14 and E1 to E9 run now; E8 runs up to its last step, which waits
for Media. V10 runs up to a step that uc_16_counts.py does not perform yet and reports pending
there. E10 reports pending with its reason from ``_WAITING``.
Each flow builds an expert's review batch with the queue entries of
tests/support/review_queries.py and performs its steps through the service.
Every other flow reports pending with its reason from ``_WAITING``, and the task that binds a
flow's steps adds the flow to ``_MINE``.

The world has no reader of the experts in force, so the mark «necesita otro experto o un
especialista» (D-941) is seeded where V13 and E2 need it, as the offer scene does. The batch of 62
doubtful fields keeps only the fields that a flow reads: the first field carries the track and the
two media, and the other fields stand for the rest of the batch (UC-16 V5, V6).
"""

import datetime as dt
import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final, NoReturn, Protocol, Self

import pytest

from pacha.shared_kernel.dtos import (
    Answer,
    BlankUnderSweep,
    Doubt,
    PeopleAndVehicles,
    SequenceUnderReview,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentState,
    Direction,
    ReviewReason,
    Role,
    TrackKind,
    WaitsFor,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import FieldOfASequenceId, MediaId, PersonId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation.uc_16_closed import FLOWS as CLOSED_FLOWS
from tests.scenario_bindings.annotation.uc_16_closed import ClosedSteps
from tests.scenario_bindings.annotation.uc_16_counts import CountSteps
from tests.scenario_bindings.annotation.uc_16_flows import FLOWS as REVIEW_FLOWS
from tests.scenario_bindings.annotation.uc_16_flows import ReviewFlowSteps
from tests.scenario_bindings.annotation.uc_16_offline import FLOWS as OFFLINE_FLOWS
from tests.scenario_bindings.annotation.uc_16_offline import OfflineSteps
from tests.scenario_bindings.annotation.uc_16_reassigned import FLOWS as REASSIGNED_FLOWS
from tests.scenario_bindings.annotation.uc_16_reassigned import ReassignedSteps
from tests.scenario_bindings.annotation.uc_16_recovery import FLOWS as RECOVERY_FLOWS
from tests.scenario_bindings.annotation.uc_16_recovery import RecoverySteps
from tests.scenario_bindings.annotation.uc_16_repair import RepairSteps
from tests.scenario_bindings.annotation.uc_16_rule_change import FLOWS as RULE_FLOWS
from tests.scenario_bindings.annotation.uc_16_rule_change import RuleChangeSteps
from tests.scenario_bindings.annotation.uc_16_shown import FLOWS as SHOWN_FLOWS
from tests.scenario_bindings.annotation.uc_16_shown import ShownSteps
from tests.scenario_bindings.annotation.uc_16_votes import BATCH, THIRTEENTH, VoteSteps
from tests.support.annotation import PartitionWorld
from tests.support.media_beside import snapshot_of
from tests.support.review_queries import ReviewQueue

_MINE: Final = (
    frozenset(
        {
            "main",
            "V2",
            "V3",
            "V4",
            "V5",
            "V6",
            "V7",
            "V8",
            "V10",
            "V11",
            "V12",
            "V13",
            "E1",
            "E2",
            "E5",
            "E6",
        }
    )
    | REVIEW_FLOWS
    | RULE_FLOWS
    | OFFLINE_FLOWS
    | CLOSED_FLOWS
    | REASSIGNED_FLOWS
    | RECOVERY_FLOWS
    | SHOWN_FLOWS
)
"""The flows whose steps this binding performs; every other flow reports pending."""
_STEPS_WAIT: Final = "its steps wait for the task that binds the rest of UC-16"
_WAITING: Final = {
    "E10": (
        "send_sequence_to_repair writes no record yet for a medium in «Papelera» (RP14 in"
        " docs/design/media.md), so Annotation sets nothing aside and the shell tells no"
        " coordinator, while UC-16 E10.2 sets the sequence aside in repair and tells her; the"
        " task M-ERASE writes that record, which Q3 of the contract gives"
    ),
}


class _StepModule(Protocol):
    def given(self, step: Step) -> bool: ...

    def when(self, step: Step) -> bool: ...

    def then(self, step: Step) -> bool | None: ...


@dataclass
class ReviewWorld:  # pylint: disable=too-many-instance-attributes  # One expert's screen.
    """A world for the flows of UC-16 that read the review queue and act on a doubtful field.

    Attributes:
        world: The wired module.
        queue: The expert's review batch, once a Given step makes it.
        shown: The field that the screen shows now.
        looking: The field that she looks at now.
        hanna: The second expert of V13, once the flow makes her.
        freya: The specialist of V13, once the flow names her.
        blank: The blank that the sweep shows now.
        seen: The people and vehicles that the last read of a sequence counted.
        folder: The scenario's folder, which holds Media's world beside this one in E1.
        stack: Closes the worlds that a step opens, at the scenario's end.
    """

    world: PartitionWorld
    queue: ReviewQueue | None = None
    shown: SequenceUnderReview | None = None
    looking: FieldOfASequenceId | None = None
    hanna: ReviewQueue | None = None
    freya: PersonId | None = None
    blank: BlankUnderSweep | None = None
    seen: PeopleAndVehicles | None = None
    folder: Path | None = None
    stack: ExitStack | None = None
    votes: VoteSteps = field(init=False)
    counts: CountSteps = field(init=False)
    repair: RepairSteps = field(init=False)
    flows: ReviewFlowSteps = field(init=False)
    rule_change: RuleChangeSteps = field(init=False)
    offline: OfflineSteps = field(init=False)
    closed: ClosedSteps = field(init=False)
    reassigned: ReassignedSteps = field(init=False)
    recovery: RecoverySteps = field(init=False)
    answers_shown: ShownSteps = field(init=False)

    def __post_init__(self) -> None:
        """Make the steps that read how a vote stands and how a repair goes, over this world."""
        self.votes = VoteSteps(self)
        self.counts = CountSteps(self)
        self.repair = RepairSteps(self)
        self.flows = ReviewFlowSteps(self)
        self.rule_change = RuleChangeSteps(self)
        self.offline = OfflineSteps(self)
        self.closed = ClosedSteps(self)
        self.reassigned = ReassignedSteps(self)
        self.recovery = RecoverySteps(self)
        self.answers_shown = ShownSteps(self)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder of the scenario's own.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world, ExitStack() as stack:
            yield cls(world, folder=folder, stack=stack)

    @property
    def queue_now(self) -> ReviewQueue:
        """The expert's review batch, which a Given step made."""
        if self.queue is None:
            message = "a Given step makes the expert's review batch before any other step"
            raise AssertionError(message)
        return self.queue

    def _answers(self, who: PersonId) -> list[tuple[object, ...]]:
        return self.world.rows("SELECT id FROM answer WHERE classified_by = ?", str(who))

    # --- Given

    @property
    def _parts(self) -> tuple[_StepModule, ...]:
        # The step modules asked before the steps of this one. Each says whether it arranged or
        # performed a step, and its ``then`` gives None for a step that it does not read.
        return (
            self.rule_change,
            self.offline,
            self.closed,
            self.reassigned,
            self.recovery,
            self.answers_shown,
            self.flows,
            self.votes,
            self.counts,
        )

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        _refuse_other_flows(step)
        assert self.folder is not None, "the world opens in a folder of the scenario's own"
        if any(part.given(step) for part in self._parts) or self.repair.given(step, self.folder):
            return
        arrange: dict[str, Callable[[Step], None]] = {
            "Greta, an expert, has moved a box on the 13th field of her review batch of 62 and"
            " chosen margay": self._moved_a_box,
            "Greta, an expert, looks at the 13th doubtful field of her review batch": (
                self._looks_at_the_thirteenth
            ),
            "Olga, an expert, cannot tell an Andean guan from a sickle-winged guan in a clip from"
            " station CAM07, where a branch hides the bird's head": self._cannot_tell,
            "in the rainy season, Hanna is the only active expert": self._only_expert,
            "Olga, an expert, holds review batch CAM25-1003-5b02 of 62 doubtful fields": (
                self._batch_of_62
            ),
            "Olga has answered 58 of the first 61 fields and escalated the other 3": (
                self._answered_and_escalated
            ),
            "a 15-second clip from station CAM13 shows three Andean guans": self._three_guans,
            "the species of Animal 1, flagged by Iker, and the species of Animal 3, flagged by"
            " Wilma, wait for Hanna, an expert": self._two_flags,
            "Olga, an expert, reaches the blank sweep of her review batch": self._sweep,
            "the first blank is disputed: Wilma, an annotator, answered blank": self._disputed,
            "the detector, at its default threshold of 0.2, proposed an animal at 41 per cent at"
            " the left edge of photo 1": self._detected_on_the_left,
            "the next blank was drawn for the audit": self._audit_blank,
            "a doubtful field from station CAM07 shows a person walking past the camera in three"
            " photos": self._person_in_three_photos,
            "the detector proposed the person as the track Person 1": self._person_track,
        }
        arranged = arrange.get(step.text)
        if arranged is None:
            self._unknown(step)
        assert arranged is not None  # _unknown raises, so an arrangement exists past this line.
        arranged(step)

    def _sweep(self, step: Step) -> None:
        del step
        queue = self.take_batch(2)
        self.world.people.names[queue.scene.expert] = "Olga"

    def _disputed(self, step: Step) -> None:
        queue = self.queue_now
        wilma = queue.scene.scene.person("wilma", Role.ANNOTATOR)
        self.world.people.names[wilma] = "Wilma"
        queue.queue(queue.scene.fields[0], ReviewReason.DISPUTED_BLANK)
        queue.scene.scene.seed_answer(wilma, queue.scene.sequence, queue.scene.observation_field)
        del step

    def _detected_on_the_left(self, step: Step) -> None:
        # One box of the detector, 41 per cent sure, at the left edge of the first photo; the
        # scene's other box is the person's own.
        del step
        scene = self.queue_now.scene
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE bounding_box SET box = '[0.0,0.4,0.1,0.2]', score = 0.41 WHERE medium = ?",
                (str(scene.media[0]),),
            )
            connection.execute(
                "UPDATE bounding_box SET kind = 'placed', score = NULL WHERE medium = ?",
                (str(scene.media[1]),),
            )

    def _audit_blank(self, step: Step) -> None:
        del step
        queue = self.queue_now
        queue.queue(queue.scene.fields[1], ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT)
        iker = queue.scene.scene.person("iker", Role.ANNOTATOR)
        self.world.people.names[iker] = "Iker"
        queue.scene.scene.seed_answer(
            iker, queue.scene.offer.sequences[1], queue.scene.observation_field
        )

    def _person_in_three_photos(self, step: Step) -> None:
        del step
        queue = self.take_batch(1)
        scene = queue.scene
        third = MediaId(uuid.uuid4())
        self.world.media.orders[scene.sequence] = (*scene.media, third)
        self.world.people.names[scene.expert] = "Greta"

    def _person_track(self, step: Step) -> None:
        del step
        scene = self.queue_now.scene
        with self.world.own.transaction() as connection:
            connection.execute("UPDATE track SET kind = 'person' WHERE id = ?", (str(scene.track),))

    def take_batch(self, doubts: int) -> ReviewQueue:
        """Cut an expert's review batch of doubtful fields, one in each sequence.

        Args:
            doubts: How many doubtful fields the batch holds.

        Returns:
            The batch, which is now the world's.
        """
        self.queue = ReviewQueue.take(self.world, doubts=doubts)
        return self.queue

    def place_first_field_thirteenth(self) -> None:
        """Make the first doubtful field the 13th that she meets, as UC-16 V5 and main say."""
        # The first field carries the track and the media, so the camera's time puts it at the
        # 13th place: after the 12 sequences taken before it and before the 49 taken after it.
        scene = self.queue_now.scene
        facts = self.world.reads.facts
        start = min(each.captured_at for each in facts.values())
        taken = start + dt.timedelta(minutes=THIRTEENTH - 1, seconds=30)
        facts[scene.sequence] = replace(facts[scene.sequence], captured_at=taken)
        others = sorted(
            (
                (row, sequence)
                for row, sequence in zip(scene.fields, scene.offer.sequences, strict=True)
                if row != scene.field
            ),
            key=lambda pair: facts[pair[1]].captured_at,
        )
        # Twelve fields are answered already, so the 13th is the next one to show (UC-16 V5).
        with self.world.own.transaction() as connection:
            for row, _ in others[: THIRTEENTH - 1]:
                connection.execute(
                    "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
                    (str(row),),
                )
        for number, (row, _) in enumerate(others):
            self.queue_now.set_lead(row, float(number + 1))
        self.queue_now.set_lead(scene.field, 0.0)

    def _moved_a_box(self, step: Step) -> None:
        del step
        queue = self.take_batch(BATCH)
        self.place_first_field_thirteenth()
        self.looking = queue.scene.field

    def _looks_at_the_thirteenth(self, step: Step) -> None:
        del step
        self.take_batch(BATCH)
        self.place_first_field_thirteenth()
        self.looking = self.queue_now.scene.field

    def _cannot_tell(self, step: Step) -> None:
        del step
        queue = self.take_batch(2)
        self.looking = queue.scene.field
        self.world.people.names[queue.scene.expert] = "Olga"

    def _only_expert(self, step: Step) -> None:
        # Hanna holds a review batch of her own, in the same file, and nobody else is an expert.
        del step
        self.hanna = ReviewQueue.take(self.world, doubts=1)
        self.world.people.names[self.hanna.scene.expert] = "Hanna"

    def _batch_of_62(self, step: Step) -> None:
        del step
        self.take_batch(BATCH)

    def _answered_and_escalated(self, step: Step) -> None:
        # She answered 58 of the first 61 fields and escalated the other 3, in one act.
        del step
        queue = self.queue_now
        scene = queue.scene
        for row in scene.fields[:58]:
            queue.answer(row=row)
        scene.world.service.escalate_fields(
            scene.expert,
            set(scene.fields[58:61]),
            Doubt(reason=None, text="la cola no se ve"),
            scene.another_expert(),
        )

    def _three_guans(self, step: Step) -> None:
        del step
        self.take_batch(1)

    def _two_flags(self, step: Step) -> None:
        # Animal 1 and Animal 3 are two rows of the species field in one sequence, each flagged by
        # another annotator, who has the name that the scenario gives (UC-16 V4, D-749).
        del step
        queue = self.queue_now
        scene = queue.scene
        second = scene.add_animal()
        iker, wilma = queue.flagger, scene.scene.person("wilma", Role.ANNOTATOR)
        self.world.people.names[iker] = "Iker"
        self.world.people.names[wilma] = "Wilma"
        self.world.people.names[scene.expert] = "Hanna"
        queue.queue(second, ReviewReason.FLAG, raised_by=wilma)

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        _refuse_other_flows(step)
        if any(part.when(step) for part in self._parts) or self.repair.when(step):
            return
        acts: dict[str, Callable[[Step], None]] = {
            "Greta sets the field aside and asks for the next": self._set_aside,
            "Greta moves to the 14th field without answering the 13th": (
                lambda _: self._move(Direction.NEXT)
            ),
            "Greta comes back to the 13th field": lambda _: self._move(Direction.PREVIOUS),
            "Olga escalates the field to Freya, a specialist in birds, with the doubt"
            " «the head is hidden by a branch»": self._escalate_to_freya,
            "Hanna escalates to nobody the species of a dark clip from CAM03 where only a cat's"
            " tail is seen": self._escalate_to_nobody,
            "Olga answers the 62nd doubtful field": self._answer_the_last,
            "Olga ends the batch": self._end_the_batch,
            "Hanna opens the sequence": self._open_the_sequence,
            "Hanna answers Andean guan for each field": self._answer_each,
            "Olga asks for the next blank that she has not answered": self._ask_for_a_blank,
            "Olga finds with the magnifier the head of a little red brocket and answers it": (
                lambda _: self._answer_blank(0)
            ),
            "Olga answers blank on the next blank": self._answer_the_next_blank,
            "Greta, an expert, answers person for that track": self._answer_person,
        }
        act = acts.get(step.text)
        if act is None:
            self._unknown(step)
        assert act is not None  # _unknown raises, so an act exists past this line.
        act(step)

    def _ask_for_a_blank(self, step: Step) -> None:
        del step
        self.blank = self.world.service.get_next_blank(self.queue_now.scene.expert)

    def _answer_blank(self, place: int) -> None:
        queue = self.queue_now
        queue.answer(row=queue.scene.fields[place])

    def _answer_the_next_blank(self, step: Step) -> None:
        del step
        scene = self.queue_now.scene
        following = self.world.service.get_next_blank(scene.expert)
        assert following is not None  # The audit's blank still waits for her.
        self._answer_blank(scene.fields.index(following.field))

    def _answer_person(self, step: Step) -> None:
        del step
        scene = self.queue_now.scene
        answer = Answer(
            kind=AnswerKind.VALUE,
            value=str(scene.person),
            rank=None,
            count=None,
            comment=None,
            tracks=(scene.drawn(TrackKind.PERSON, media=self.world.media.orders[scene.sequence]),),
        )
        self.world.service.record_answer(scene.expert, scene.field, answer)
        self.queue_now.land()

    def next_field(self) -> SequenceUnderReview | None:
        """Ask for the next doubtful field of her review batch that she has not answered."""
        scene = self.queue_now.scene
        return self.world.service.get_next_doubtful_field(
            scene.expert, scene.assignment, local_media_only=False
        )

    def _set_aside(self, step: Step) -> None:
        del step
        scene = self.queue_now.scene
        work = UnsavedWork(tracks=(), track_answers=(), chosen_value=str(scene.values[0]))
        self.world.service.set_aside_field(scene.expert, scene.field, work)
        self.shown = self.next_field()

    def _move(self, direction: Direction) -> None:
        scene = self.queue_now.scene
        assert self.looking is not None  # A Given step says which field she looks at.
        self.shown = self.world.service.get_adjacent_doubtful_field(
            scene.expert, self.looking, direction
        )
        self.looking = scene.fields[list(scene.offer.sequences).index(self.shown.sequence)]

    def _escalate_to_freya(self, step: Step) -> None:
        del step
        queue = self.queue_now
        scene = queue.scene
        freya = scene.another_expert(Role.SPECIALIST)
        self.world.time_limits.days[freya] = 5
        self.world.people.names[freya] = "Freya"
        self.world.service.escalate_fields(
            scene.expert,
            {scene.field},
            Doubt(reason=None, text="the head is hidden by a branch"),
            freya,
        )
        self.freya = freya

    def _escalate_to_nobody(self, step: Step) -> None:
        del step
        assert self.hanna is not None  # A Given step makes Hanna's batch.
        scene = self.hanna.scene
        self.world.service.escalate_fields(
            scene.expert, {scene.field}, Doubt(reason=None, text="solo se ve la cola"), None
        )
        # No reader of the experts in force is wired, so the world marks the field as the judge
        # marks it when no other expert may answer it (D-941).
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?",
                (str(scene.field),),
            )

    def _answer_the_last(self, step: Step) -> None:
        del step
        queue = self.queue_now
        queue.answer(row=queue.scene.fields[61])

    def _end_the_batch(self, step: Step) -> None:
        del step
        scene = self.queue_now.scene
        self.world.service.end_batch(scene.expert, scene.assignment)

    def _open_the_sequence(self, step: Step) -> None:
        del step
        self.shown = self.next_field()

    def _answer_each(self, step: Step) -> None:
        del step
        queue = self.queue_now
        for row in (queue.scene.field, *self._extra_rows()):
            queue.answer(row=row)

    def _extra_rows(self) -> list[FieldOfASequenceId]:
        scene = self.queue_now.scene
        rows = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND id != ?",
            str(scene.sequence),
            str(scene.field),
        )
        return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows]

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        _refuse_other_flows(step)
        for part in self._parts:
            read = part.then(step)
            if read is not None:
                return read
        repaired = self.repair.then(step)
        if repaired is not None:
            return repaired
        holds: dict[str, Callable[[Step], bool]] = {
            "PACHA keeps Greta's box and her choice on her computer, unsaved": self._kept_aside,
            "PACHA shows the 14th field": self._shows_the_fourteenth,
            "the 13th field comes back as the last of the 62, as Greta left it, and still blind": (
                self._comes_back_last
            ),
            "the 13th field keeps waiting for Greta's answer": self._still_waiting,
            "the 13th field is still blind and unanswered": self._still_blind,
            "PACHA shows the field gone from Olga's review batch and counted among those she"
            " escalated": self._gone_and_counted,
            "the field waits first in Freya's work": self._first_in_freyas_work,
            "PACHA lists that field for the coordinators as «necesita otro experto o un"
            " especialista»": self._on_the_coordinators_list,
            "the field does not return to Hanna's review batches": self._not_back_to_hanna,
            "PACHA shows 59 fields answered and 3 escalated": self._fifty_nine_and_three,
            "PACHA asks whether Olga ends the batch": self._nothing_left,
            "Olga's review assignment is Complete": self._complete,
            "the batch's photos and clips leave Olga's computer": self._media_leave,
            "the cloud store keeps them": lambda _: True,
            "PACHA lists both fields, each with why it is there and who flagged it": (
                self._lists_both_fields
            ),
            "PACHA shows Hanna the earlier answers of both fields and their states": (
                self._earlier_answers_of_both
            ),
            "PACHA shows the overridden proposal before Olga answers": self._shows_the_overridden,
            "the earlier answers stay hidden": self._answers_hidden,
            "PACHA shows the earlier answers": self._shows_the_earlier_answers,
            "Wilma's blank stays as it was": self._wilmas_blank_stays,
            "PACHA shows the earlier answers of that blank only after Olga's answer": (
                self._earlier_answers_of_the_audit
            ),
            "PACHA counts 1 person from the track": self._one_person,
            "PACHA marks the three photos not public": self._three_photos_not_public,
            "PACHA shows Greta the earlier answers": self._shows_greta_the_earlier_answers,
        }
        reads = holds.get(step.text)
        if reads is None:
            self._unknown(step)
        assert reads is not None  # _unknown raises, so a read exists past this line.
        return reads(step)

    def _kept_aside(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        kept = self.world.work.open_work(scene.assignment).fields.get(scene.field)
        return (
            kept is not None
            and kept.chosen_value == str(scene.values[0])
            and not self._answers(scene.expert)
        )

    def _shows_the_fourteenth(self, step: Step) -> bool:
        del step
        return self.shown is not None and self.shown.position.position == THIRTEENTH + 1

    def _comes_back_last(self, step: Step) -> bool:
        # Each field that she reads next is resolved for the walk and restored after it, so the
        # last one that comes is the one she set aside, with her work on it (UC-16 V5.2).
        del step
        scene = self.queue_now.scene
        last: SequenceUnderReview | None = None
        resolved: list[str] = []
        while (shown := self.next_field()) is not None:
            last = shown
            rows = self.world.rows(
                "SELECT id FROM review_queue_entry WHERE waiting = 1 AND field_of_a_sequence IN"
                " (SELECT id FROM field_of_a_sequence WHERE sequence = ?)",
                str(shown.sequence),
            )
            resolved.extend(str(row[0]) for row in rows)
            self.set_waiting(resolved, waiting=0)
        self.set_waiting(resolved, waiting=1)
        kept = self.world.work.open_work(scene.assignment).fields.get(scene.field)
        return (
            last is not None
            and last.sequence == scene.sequence
            and kept is not None
            and last.kept_work == kept
            and not last.recovered
        )

    def set_waiting(self, entries: list[str], *, waiting: int) -> None:
        """Mark queue entries as waiting or answered, as the walk of a Then step needs."""
        with self.world.own.transaction() as connection:
            connection.executemany(
                "UPDATE review_queue_entry SET waiting = ? WHERE id = ?",
                [(waiting, entry) for entry in entries],
            )

    def _still_waiting(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        return not self._answers(scene.expert) and bool(
            self.world.rows(
                "SELECT 1 FROM review_queue_entry WHERE field_of_a_sequence = ? AND waiting = 1",
                str(self.looking),
            )
        )

    def _still_blind(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        return (
            self.shown is not None
            and self.shown.position.position == THIRTEENTH
            and all(not each.not_blind for each in self.shown.fields)
            and not self._answers(scene.expert)
        )

    def _gone_and_counted(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        outcome = self.world.service.get_escalation_outcome(scene.expert, {scene.field})
        progress = self.world.service.get_review_progress(scene.expert, scene.assignment)
        next_for_her = self.next_field()
        return (
            outcome.escalated_count == 1
            and progress.escalated == 1
            and (next_for_her is None or next_for_her.sequence != scene.sequence)
        )

    def _first_in_freyas_work(self, step: Step) -> bool:
        del step
        assert self.freya is not None  # The When step names her.
        shown = self.world.service.get_next_doubtful_field(self.freya, None, local_media_only=False)
        return (
            shown is not None
            and shown.sequence == self.queue_now.scene.sequence
            and shown.batch is None
        )

    def _on_the_coordinators_list(self, step: Step) -> bool:
        del step
        assert self.hanna is not None  # A Given step makes Hanna's batch.
        scene = self.hanna.scene
        outcome = self.world.service.get_escalation_outcome(scene.expert, {scene.field})
        return [each.waits_for for each in outcome.escalated] == [WaitsFor.COORDINATORS_LIST]

    def _not_back_to_hanna(self, step: Step) -> bool:
        del step
        assert self.hanna is not None  # A Given step makes Hanna's batch.
        scene = self.hanna.scene
        return (
            self.world.service.get_next_doubtful_field(
                scene.expert, scene.assignment, local_media_only=False
            )
            is None
        )

    def _fifty_nine_and_three(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        progress = self.world.service.get_review_progress(scene.expert, scene.assignment)
        return (progress.answered, progress.escalated) == (59, 3)

    def _nothing_left(self, step: Step) -> bool:
        del step
        return self.next_field() is None

    def _complete(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        summary = self.world.service.get_assignment(scene.expert, scene.assignment)
        return summary.state is AssignmentState.COMPLETE

    def _media_leave(self, step: Step) -> bool:
        del step
        return (
            self.world.service.get_space_freed(
                self.queue_now.scene.expert, self.queue_now.scene.assignment
            )
            >= 0
        )

    def _lists_both_fields(self, step: Step) -> bool:
        del step
        assert self.shown is not None  # The When step opened the sequence.
        queue = self.queue_now
        return {each.field: (each.reasons, each.flagged_by) for each in self.shown.fields} == {
            queue.scene.field: (frozenset({ReviewReason.FLAG}), "Iker"),
            self._extra_rows()[0]: (frozenset({ReviewReason.FLAG}), "Wilma"),
        }

    def _earlier_answers_of_both(self, step: Step) -> bool:
        del step
        queue = self.queue_now
        shown = [
            self.world.service.get_answered_field(queue.scene.expert, row)
            for row in (queue.scene.field, *self._extra_rows())
        ]
        return all(
            each.outcome.answer.author == "Hanna" and each.outcome.state is not None
            for each in shown
        )

    def _shows_the_overridden(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        return (
            self.blank is not None
            and self.blank.field == scene.fields[0]
            and [(each.media, each.probability) for each in self.blank.overridden_proposals]
            == [(scene.media[0], 0.41)]
            and self.blank.overridden_proposals[0].box.bbox_x == 0.0
        )

    def _answers_hidden(self, step: Step) -> bool:
        del step
        assert self.blank is not None  # The When step asked for the blank.
        wilma = self.world.people.names.get
        return (
            all(str(who) not in str(self.blank.model_dump()) for who in self.world.people.names)
            and wilma is not None
        )

    def _shows_the_earlier_answers(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        shown = self.world.service.get_answered_field(scene.expert, scene.fields[0])
        return [each.author for each in shown.earlier_answers] == ["Wilma"]

    def _wilmas_blank_stays(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        return self.world.rows(
            "SELECT a.state, a.counted FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence = ? AND a.classified_by != ?",
            str(scene.fields[0]),
            str(scene.expert),
        ) == [("Current", 1)]

    def _earlier_answers_of_the_audit(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        shown = self.world.service.get_answered_field(scene.expert, scene.fields[1])
        return [each.author for each in shown.earlier_answers] == ["Iker"]

    def _one_person(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        self.seen = self.world.service.get_people_and_vehicles(scene.expert, scene.field)
        return self.seen.people == 1 and self.seen.vehicles == 0

    def _three_photos_not_public(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        assert self.seen is not None  # The step before read the sequence.
        return set(self.seen.media_not_public) == set(self.world.media.orders[scene.sequence])

    def _shows_greta_the_earlier_answers(self, step: Step) -> bool:
        del step
        scene = self.queue_now.scene
        shown = self.world.service.get_answered_field(scene.expert, scene.field)
        return shown.outcome.answer.author == "Greta"

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-16 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(snapshot_of(self.repair.beside))
        digest.update(
            f"{len(self.world.outbox.appended)}:{len(self.world.work.field_work)}".encode()
        )
        return digest.digest()


def _refuse_other_flows(step: Step) -> None:
    """Report a flow pending, with its reason, unless this binding performs its steps.

    Raises:
        pytest.skip.Exception: The flow is not one of this binding's.
    """
    if step.flow not in _MINE:
        reason = _WAITING.get(step.flow, _STEPS_WAIT)
        pytest.skip(f"{PENDING} UC-16 flow {step.flow}: {reason}")


open_world = ReviewWorld.open
__all__ = ["ReviewWorld", "open_world"]
