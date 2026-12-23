"""The steps of UC-16 that put points on a vote: the main flow and the flows that count answers.

An expert answers a field, and PACHA shows how the vote stands: each option's points, the lead
that the rule asks and the answers still needed (UC-16 main.4). The other people's answers are
seeded as their computers would send them (tests/support/review_votes.py); the expert's own
answer goes through ``record_answer`` and arrives as every record does.
"""

import uuid
from dataclasses import replace
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.errors import AnswerLocked
from pacha.shared_kernel.dtos import (
    AnsweredFieldView,
    AnswerLock,
    AnswerMix,
    AnswerView,
    FieldOutcome,
    MessageDraft,
    SequenceUnderReview,
)
from pacha.shared_kernel.enumerations import AnswerKind, FieldState, ReviewReason, Role, TaxonRank
from pacha.shared_kernel.identifiers import ModelId, PersonId
from tests.acceptance.steps.scenario import Step
from tests.support.copied_world import copied_world, final_ranks_of
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes, seed_vote

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"main", "V3", "V12"})
"""The flows whose steps this module performs."""
BATCH: Final = 62
"""The doubtful fields of the review batch in the scenarios of main, V5 and V6."""
THIRTEENTH: Final = 13
"""The place of the field that carries the track in main, V5 and V11."""
MILLIONTHS: Final = 1_000_000
"""How many millionths make one point, which the rule keeps its votes in (D-1044)."""
_DOUBT: Final = "tigrillo or margay, the tail looks long"
_COMMENT: Final = "the spots look small"


_REMARK: Final = "perhaps tigrillo after all"


def points(each: int) -> float:
    """Round a vote's millionths to the two decimals that the scenarios state."""
    return round(each / MILLIONTHS, 2)


class VoteSteps:
    """Performs the steps that read the standing of a vote, over the world of one scenario."""

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the world whose review batch the steps work on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self.votes: ReviewVotes | None = None
        self.nadia: PersonId | None = None
        self.oskar: PersonId | None = None
        self.answered: AnsweredFieldView | None = None
        self.lock: AnswerLock | None = None

    # --- Given

    def given(self, step: Step) -> bool:
        """Arrange a Given step of the flows that count votes.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        arrange: dict[str, Callable[[Step], None]] = {
            "Greta, an expert, holds a review batch of 62 doubtful fields": self._batch_of_62,
            "the 13th field is the species of a night sequence from CAM03, which Nadia, an"
            f" annotator, flagged with the doubt «{_DOUBT}»": self._flagged_by_nadia,
            "Oskar V., an annotator, answered tigrillo on that field": self._oskar_answered,
            "the model proposed tigrillo at 54%, with the detector's default threshold of 0.2": (
                self._model_proposed
            ),
            "Greta, an expert, answered margay on a field that is not Final": self._greta_answered,
            "PACHA now shows Nadia's doubt «tigrillo or margay, the tail looks long» and Oskar"
            " V.'s tigrillo with his comment": self._shows_the_doubt_and_the_comment,
            "the coordinator asks for the species of small cats": self._small_cats,
            "Olga, an expert, sees a small spotted cat at night at station CAM07": self._olga_sees,
        }
        arranged = arrange.get(step.text) if step.flow in FLOWS else None
        if arranged is None:
            return False
        arranged(step)
        return True

    @property
    def _queue(self) -> ReviewQueue:
        return self._world.queue_now

    def _batch_of_62(self, step: Step) -> None:
        del step
        queue = self._world.take_batch(BATCH)
        self.votes = ReviewVotes(queue)
        self._world.world.people.names[queue.scene.expert] = "Greta"

    def _flagged_by_nadia(self, step: Step) -> None:
        del step
        queue, votes = self._queue, self._votes
        scene = queue.scene
        self._world.place_first_field_thirteenth()
        facts = self._world.world.reads.facts
        facts[scene.sequence] = replace(facts[scene.sequence], station_code="CAM03")
        # Tigrillo and margay are both small cats on the organisation's sensitive list (D-696).
        votes.make_species(sensitive=scene.values, plain=())
        self.nadia = queue.flagger
        self._world.world.people.names[queue.flagger] = "Nadia"
        votes.flag(queue.flagger, _DOUBT)

    def _oskar_answered(self, step: Step) -> None:
        del step
        queue = self._queue
        self.oskar = queue.scene.scene.person("oskar", Role.ANNOTATOR)
        self._world.world.people.names[self.oskar] = "Oskar V."
        self._votes.cast(self.oskar, queue.scene.values[1], role=Role.ANNOTATOR)

    def _model_proposed(self, step: Step) -> None:
        del step
        queue = self._queue
        queue.propose(ModelId(uuid.uuid4()), 0.54, queue.scene.values[1])

    def _cats(self, doubts: int) -> ReviewQueue:
        # Nadia flagged the species of a small cat and Oskar V. answered tigrillo with a comment;
        # tigrillo and margay are both small cats on the organisation's sensitive list (D-696).
        queue = self._world.take_batch(doubts)
        self.votes = ReviewVotes(queue)
        scene = queue.scene
        self.nadia = queue.flagger
        self._world.world.people.names[queue.flagger] = "Nadia"
        self.votes.make_species(sensitive=scene.values, plain=())
        self.votes.flag(queue.flagger, _DOUBT)
        self.oskar = scene.scene.person("oskar", Role.ANNOTATOR)
        self._world.world.people.names[self.oskar] = "Oskar V."
        self.votes.cast(self.oskar, scene.values[1], role=Role.ANNOTATOR, comment=_COMMENT)
        return queue

    def _greta_answered(self, step: Step) -> None:
        del step
        queue = self._cats(2)
        self._world.world.people.names[queue.scene.expert] = "Greta"
        queue.answer(row=queue.scene.field)

    def _shows_the_doubt_and_the_comment(self, step: Step) -> None:
        del step
        scene = self._queue.scene
        shown = self._world.world.service.get_answered_field(scene.expert, scene.field)
        flag = next(each for each in shown.earlier_answers if each.author == "Nadia")
        oskar = next(each for each in shown.earlier_answers if each.author == "Oskar V.")
        assert flag.doubt is not None
        assert flag.doubt.text == _DOUBT
        assert (oskar.value, oskar.comment) == (str(scene.values[1]), _COMMENT)

    def _small_cats(self, step: Step) -> None:
        del step
        self._cats(2)

    def _olga_sees(self, step: Step) -> None:
        del step
        scene = self._queue.scene
        self._world.world.people.names[scene.expert] = "Olga"
        facts = self._world.world.reads.facts
        facts[scene.sequence] = replace(facts[scene.sequence], station_code="CAM07")

    @property
    def _votes(self) -> ReviewVotes:
        assert self.votes is not None  # The first Given step makes the batch and its votes.
        return self.votes

    # --- When

    def when(self, step: Step) -> bool:
        """Carry out a When step of the flows that count votes.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        act: dict[str, Callable[[Step], None]] = {
            "Greta asks for the next doubtful field that she has not answered": self._ask,
            "Greta answers margay": self._answer_margay,
            "Greta asks to change her answer to tigrillo": self._ask_to_change,
            "Olga answers the genus Leopardus, since she cannot tell a tigrillo from a margay": (
                self._answer_the_genus
            ),
            "Greta adds the comment «perhaps tigrillo after all»": self._add_the_comment,
        }
        performed = act.get(step.text) if step.flow in FLOWS else None
        if performed is None:
            return False
        performed(step)
        return True

    def _ask(self, step: Step) -> None:
        del step
        self._world.shown = self._world.next_field()

    def _answer_margay(self, step: Step) -> None:
        del step
        queue = self._queue
        queue.answer(row=queue.scene.field)

    def _ask_to_change(self, step: Step) -> None:
        del step
        scene = self._queue.scene
        self.lock = self._world.world.service.get_answer_lock(scene.expert, scene.field)

    def _answer_the_genus(self, step: Step) -> None:
        # The genus is a value of the species list, and the tigrillo and the margay belong to it.
        del step
        queue = self._queue
        scene = queue.scene
        genus = scene.value_answer(value=self._votes.add_genus(), rank=TaxonRank.GENUS)
        self._world.world.service.record_answer(scene.expert, scene.field, genus)
        queue.land()

    def _add_the_comment(self, step: Step) -> None:
        # A locked answer keeps its words and takes a comment as a message of the conversation
        # (UC-16 V12.2, D-737).
        del step
        scene = self._queue.scene
        draft = MessageDraft(
            sequence=scene.sequence,
            field=scene.observation_field,
            text=_REMARK,
            addressed_to=None,
            reply_to=None,
            reference=None,
        )
        self._world.world.service.write_message(scene.expert, draft)
        self._queue.land()

    # --- Then

    def then(self, step: Step) -> bool | None:
        """Read a Then step of the flows that count votes.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        reads: dict[str, Callable[[Step], bool]] = {
            "PACHA shows the 13th field with its photos, its deployment and the detector's box"
            " around the cat": self._shows_the_thirteenth,
            "PACHA shows why the field is there: a flag, set by Nadia": self._why_it_is_there,
            "PACHA shows that 2 more agreeing answers would make the field Final: an expert's or"
            " a specialist's and an annotator's, or two from experts or specialists": (
                self._two_more_answers
            ),
            "PACHA does not name the value those answers would agree on": self._names_no_value,
            "the doubt, the earlier answers, the model's proposal with its probability and the"
            " conversation stay hidden": self._stays_hidden,
            "PACHA shows Nadia's doubt, Oskar V.'s tigrillo, the model's proposal of tigrillo at"
            " 54% and the conversation": self._shows_the_earlier_answers,
            "the model's proposal is no vote": self._proposal_is_no_vote,
            "margay has Greta's 3.48 points against Oskar V.'s 1.39 for tigrillo": (
                self._points_of_both
            ),
            "Nadia's flagged answer, unknown, is not a vote": self._flag_is_no_vote,
            "Greta's answer is locked": self._locked,
            "the field, a sensitive species, needs a second expert or a specialist who answers"
            " margay, or two annotators who agree with Greta": self._needs_a_second_expert,
            "the field stays in the review queue, not Final": self._stays_in_the_queue,
            "Nadia's and Oskar V.'s answers stay as they were": self._others_stay,
            "PACHA says that her answer is locked now that she has seen the earlier answers": (
                self._says_locked
            ),
            "PACHA offers to add a comment or to escalate the field to another expert or a"
            " specialist": self._offers_comment_or_escalation,
            "PACHA counts Olga's answer at the genus and at every rank above it": self._ranks,
            "the field stays Open for another expert or a specialist": self._waits_for_an_expert,
            "PACHA shows Olga the earlier answers": self._shows_the_doubt_and_the_tigrillo,
            "Greta's answer stays margay with her comment": self._stays_with_her_comment,
        }
        read = reads.get(step.text) if step.flow in FLOWS else None
        return None if read is None else read(step)

    def _shown(self) -> SequenceUnderReview:
        shown = self._world.shown
        assert shown is not None  # The When step asked for the field.
        return shown

    def _shows_the_thirteenth(self, step: Step) -> bool:
        del step
        shown = self._shown()
        return (
            shown.position.position == THIRTEENTH
            and len(shown.media) == len(self._queue.scene.media)
            and shown.place.station == "CAM03"
            and [len(each.boxes) for each in shown.tracks] == [len(self._queue.scene.media)]
        )

    def _why_it_is_there(self, step: Step) -> bool:
        del step
        (field,) = self._shown().fields
        return field.reasons == {ReviewReason.FLAG} and field.flagged_by == "Nadia"

    def _two_more_answers(self, step: Step) -> bool:
        del step
        (field,) = self._shown().fields
        return field.answers_needed == (
            AnswerMix(experts_or_specialists=1, annotators=1),
            AnswerMix(experts_or_specialists=2, annotators=0),
        )

    def _names_no_value(self, step: Step) -> bool:
        del step
        scene = self._queue.scene
        text = self._shown().model_dump_json()
        return not any(str(value) in text for value in (*scene.values, scene.person))

    def _stays_hidden(self, step: Step) -> bool:
        del step
        text = self._shown().model_dump_json()
        return not any(
            hidden in text
            for hidden in (_DOUBT, "Oskar V.", "0.54", str(self._queue.scene.values[1]))
        )

    def _answered(self) -> AnsweredFieldView:
        if self.answered is None:
            scene = self._queue.scene
            self.answered = self._world.world.service.get_answered_field(scene.expert, scene.field)
        return self.answered

    def _earlier(self, author: str) -> AnswerView:
        return next(each for each in self._answered().earlier_answers if each.author == author)

    def _shows_the_earlier_answers(self, step: Step) -> bool:
        del step
        scene = self._queue.scene
        answered = self._answered()
        doubt = self._earlier("Nadia").doubt
        return (
            doubt is not None
            and doubt.text == _DOUBT
            and self._earlier("Oskar V.").value == str(scene.values[1])
            and [(each.value, each.probability) for each in answered.proposals]
            == [(str(scene.values[1]), 0.54)]
            and any(each.text == _DOUBT for each in answered.conversation)
        )

    def _outcome(self) -> FieldOutcome:
        return self._answered().outcome

    def _proposal_is_no_vote(self, step: Step) -> bool:
        del step
        scene = self._queue.scene
        options = {each.value: each for each in self._outcome().standing.options}
        # The proposal of tigrillo at 54% adds nothing: the option keeps Oskar V.'s one answer.
        return options[str(scene.values[1])].agreeing_people == 1

    def _points_of_both(self, step: Step) -> bool:
        del step
        scene = self._queue.scene
        options = {each.value: points(each.points) for each in self._outcome().standing.options}
        return options == {str(scene.values[0]): 3.48, str(scene.values[1]): 1.39}

    def _flag_is_no_vote(self, step: Step) -> bool:
        del step
        flag = self._earlier("Nadia")
        return flag.kind is AnswerKind.UNKNOWN and not flag.counted_as_vote and flag.points is None

    def _locked(self, step: Step) -> bool:
        del step
        scene = self._queue.scene
        return self._world.world.service.get_answer_lock(scene.expert, scene.field).locked

    def _needs_a_second_expert(self, step: Step) -> bool:
        del step
        return self._outcome().answers_needed == (
            AnswerMix(experts_or_specialists=0, annotators=2),
            AnswerMix(experts_or_specialists=1, annotators=0),
        )

    def _stays_in_the_queue(self, step: Step) -> bool:
        # A field leaves the queue and its review batches when it becomes Final or when the answers
        # that made it doubtful are discarded (UC-06 V5), so the outcome keeps it waiting here,
        # and the queue's line still names the answers it needs.
        del step
        outcome = self._outcome()
        return outcome.state is FieldState.OPEN and outcome.in_review_queue

    def _says_locked(self, step: Step) -> bool:
        # A changed answer would count the evidence of the earlier answers twice, so the save
        # is refused and writes nothing (D-737).
        del step
        scene = self._queue.scene
        assert self.lock is not None  # The When step asked for the lock.
        before = self._world.snapshot()
        tigrillo = scene.value_answer(value=scene.values[1])
        with pytest.raises(AnswerLocked):
            self._world.world.service.record_answer(scene.expert, scene.field, tigrillo)
        return self.lock.locked and self._world.snapshot() == before

    def _offers_comment_or_escalation(self, step: Step) -> bool:
        del step
        assert self.lock is not None  # The When step asked for the lock.
        return self.lock.may_add_comment and self.lock.may_escalate

    def _stays_with_her_comment(self, step: Step) -> bool:
        del step
        scene = self._queue.scene
        shown = self._world.world.service.get_answered_field(scene.expert, scene.field)
        comments = [each.author for each in shown.conversation if each.text == _REMARK]
        return shown.outcome.answer.value == str(scene.values[0]) and comments == ["Greta"]

    def _ranks(self, step: Step) -> bool:
        # A sensitive species needs an expert and two annotators (D-741). Beside Oskar V.'s
        # tigrillo, one more annotator's margay therefore makes the genus and every rank above it
        # Final only if Olga's answer counts there.
        del step
        scene = self._queue.scene
        with copied_world(self._world.world) as later:
            before = final_ranks_of(later, scene.field)
            seed_vote(
                later,
                PersonId(uuid.uuid4()),
                scene.values[0],
                role=Role.ANNOTATOR,
                row=scene.field,
            )
            with later.own.transaction() as connection:
                FieldStates(connection).derive(scene.field)
            after = final_ranks_of(later, scene.field)
        return (before, after) == (set(), {"genus", "family", "order", "class"})

    def _waits_for_an_expert(self, step: Step) -> bool:
        # Olga said nothing about the species, so Nadia's flag still waits for an expert there.
        outcome = self._outcome()
        return self._stays_in_the_queue(step) and all(
            mix.experts_or_specialists >= 1 for mix in outcome.answers_needed
        )

    def _shows_the_doubt_and_the_tigrillo(self, step: Step) -> bool:
        # The screen asks for the field again to show the answers, so the step reads it anew.
        del step
        self.answered = None
        doubt = self._earlier("Nadia").doubt
        oskar = self._earlier("Oskar V.")
        return (doubt is not None and doubt.text == _DOUBT) and (
            (oskar.value, oskar.comment) == (str(self._queue.scene.values[1]), _COMMENT)
        )

    def _others_stay(self, step: Step) -> bool:
        del step
        rows = self._world.world.rows(
            "SELECT state, counted FROM answer WHERE classified_by IN (?, ?)",
            str(self.nadia),
            str(self.oskar),
        )
        return rows == [("Current", 1), ("Current", 1)]
