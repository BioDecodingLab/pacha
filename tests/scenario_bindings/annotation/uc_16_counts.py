"""The steps of UC-16 where two experts answer one field and the vote's count decides.

The flows V2, V10, E2, E5 and E6 put several experts on one field, a field that an expert
flagged as an annotator, or a count that breaks a consistency rule. Each flow arranges what no
command writes yet by seeding Annotation's own rows (tests/support/review_votes.py).
"""

from dataclasses import replace
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import Answer, BrokenRule, FieldOutcome
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldState,
    NoticeKind,
    Role,
    Severity,
)
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId, PersonId
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_16_votes import points
from tests.support.notice_audience import COORDINATOR_ONE, COORDINATOR_TWO
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes
from tests.support.scenario_worlds import ShellBeside

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

_COUNT_OF_ZERO: Final = "an animal with a count of zero"
FLOWS: Final = frozenset({"V2", "V10", "E2", "E5", "E6"})
"""The flows whose steps this module performs."""
_ANSWERERS: Final = 5
"""The people who answered the field of E6 before Greta: Nadia, Wilma, Oskar V., Hanna and Olga."""


class CountSteps:  # pylint: disable=too-many-instance-attributes  # One scene of each flow.
    """Performs the steps of the flows where several experts answer one field."""

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the world whose review batch the steps work on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._votes: ReviewVotes | None = None
        self.hanna: PersonId | None = None
        self.olga: PersonId | None = None
        self.greta: PersonId | None = None
        self.count: FieldOfASequenceId | None = None
        self.life_stage: FieldOfASequenceId | None = None
        self.juvenile: FieldValueId | None = None
        self.adult: FieldValueId | None = None
        self.life_stage_authors: list[PersonId] = []
        self.draft: Answer | None = None
        self.row: FieldOfASequenceId | None = None
        self._shell: ShellBeside | None = None
        self._hannas_rows: list[tuple[object, ...]] = []

    @property
    def _queue(self) -> ReviewQueue:
        return self._world.queue_now

    @property
    def votes(self) -> ReviewVotes:
        """The votes that the scenario seeds on the world's review batch."""
        if self._votes is None:
            self._votes = ReviewVotes(self._queue)
        return self._votes

    def _name(self, person: PersonId, name: str) -> None:
        self._world.world.people.names[person] = name

    def _station(self, code: str, *, row: int = 0) -> None:
        scene = self._queue.scene
        facts = self._world.world.reads.facts
        sequence = scene.offer.sequences[row]
        facts[sequence] = replace(facts[sequence], station_code=code)

    def _annotator(self, name: str) -> PersonId:
        person = self._queue.scene.scene.person(name.lower(), Role.ANNOTATOR)
        self._name(person, name)
        return person

    # --- Given

    def given(self, step: Step) -> bool:
        """Arrange a Given step of these flows.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the other steps.
        """
        arrange: dict[str, Callable[[], None]] = {
            "Hanna, an expert, opens a doubtful field of review batch CAM13-0921-3c7a": (
                self._hanna_opens_a_field
            ),
            "the field is the species of two foggy night photos from CAM13, which Nadia flagged": (
                self._foggy_and_flagged
            ),
            "Hanna, with her annotator role, flagged the life stage of a deer in batch"
            " CAM26-0625-a71f": self._hanna_flagged_it,
            "that field reaches the review batch Hanna now holds as an expert": self._it_reaches,
            "in the rainy season Hanna is the only active expert": self._only_expert,
            "a sequence has 1 track": self._one_track,
            "Olga and Hanna, experts, hold review batch CAM16-1010-8d14": self._two_experts_hold,
            "its 20th field is the species of a sequence from CAM16, which is not on the"
            " organisation's sensitive list": self._not_sensitive,
            "Nadia and Wilma, annotators, answered little red brocket, 2.77 points": (
                self._two_annotators_for_the_brocket
            ),
            "Oskar V., an annotator, answered white-tailed deer, 1.39 points": self._oskar_deer,
            "Greta is another active expert who never opened the field's answers as coordinator": (
                self._greta
            ),
            "Olga looks at the 20th field": self._olga_looks,
            "white-tailed deer is not on the organisation's sensitive list": self._deer_plain,
            "Nadia, Oskar V. and Wilma, annotators, made the life stage of a sequence from station"
            " CAM16 Final as adult": self._life_stage_final,
            "Olga is another active expert": self._another_expert,
        }
        arranged = arrange.get(step.text) if step.flow in FLOWS else None
        if arranged is None:
            return False
        arranged()
        return True

    def _hanna_opens_a_field(self) -> None:
        queue = self._world.take_batch(1)
        self.hanna = queue.scene.expert
        self._name(self.hanna, "Hanna")
        self.olga = queue.scene.scene.person("olga", Role.EXPERT)
        self._name(self.olga, "Olga")
        self.votes.hold_as_expert(self.olga)

    def _foggy_and_flagged(self) -> None:
        queue = self._queue
        self._station("CAM13")
        self._name(queue.flagger, "Nadia")
        self.votes.flag(queue.flagger, "the photos are foggy")

    def _hanna_flagged_it(self) -> None:
        # Hanna flagged the first field as an annotator, in a batch of her own, so her flagged
        # answer is an annotator's and the queue's entry names her as the one who raised it.
        queue = self._world.take_batch(2)
        self.hanna = queue.scene.expert
        self._name(self.hanna, "Hanna")
        self.row = queue.scene.field
        self.votes.flag(self.hanna, "the animal's age is unclear")

    def _it_reaches(self) -> None:
        scene = self._queue.scene
        with self._world.world.own.transaction() as connection:
            connection.execute(
                "UPDATE review_queue_entry SET raised_by = ? WHERE field_of_a_sequence = ?",
                (str(self.hanna), str(scene.field)),
            )

    def _only_expert(self) -> None:
        if self.hanna is None:
            # V13's Given: Hanna holds a batch of her own and nobody else is an expert.
            return
        self.votes.mark_needs_another_expert(self._queue.scene.field)

    def _one_track(self) -> None:
        queue = self._world.take_batch(1)
        self.hanna = queue.scene.expert
        self._name(self.hanna, "Hanna")
        self.count = self.votes.add_count()

    def _two_experts_hold(self) -> None:
        # The first field is the flagged one, whose entry ends once an expert answers, so the
        # scene works on the second field, which waits for the experts as answers disagree.
        queue = self._world.take_batch(20)
        self.olga = queue.scene.expert
        self._name(self.olga, "Olga")
        self.hanna = queue.scene.scene.person("hanna", Role.EXPERT)
        self._name(self.hanna, "Hanna")
        self.votes.hold_as_expert(self.hanna)
        self.row = queue.scene.fields[1]

    def _not_sensitive(self) -> None:
        self._station("CAM16", row=1)
        scene = self._queue.scene
        self.votes.make_species(sensitive=(), plain=scene.values)

    def _two_annotators_for_the_brocket(self) -> None:
        scene = self._queue.scene
        for name in ("Nadia", "Wilma"):
            self.votes.cast(
                self._annotator(name), scene.values[0], role=Role.ANNOTATOR, row=self.row
            )

    def _oskar_deer(self) -> None:
        scene = self._queue.scene
        self.votes.cast(
            self._annotator("Oskar V."), scene.values[1], role=Role.ANNOTATOR, row=self.row
        )

    def _greta(self) -> None:
        self.greta = self._queue.scene.another_expert()
        self._name(self.greta, "Greta")

    def _olga_looks(self) -> None:
        # Where she looks changes no state of the file; the next steps name the field.
        assert self.row is not None  # An earlier Given step chose the field.

    def _deer_plain(self) -> None:
        queue = self._world.take_batch(2)
        self.hanna = queue.scene.expert
        self._name(self.hanna, "Hanna")
        self.votes.make_species(sensitive=(), plain=queue.scene.values)

    def _life_stage_final(self) -> None:
        self._station("CAM16")
        row, (adult, juvenile) = self.votes.add_list_field(held=False)
        self.life_stage, self.juvenile, self.adult = row, juvenile, adult
        for name in ("Nadia", "Oskar V.", "Wilma"):
            self.life_stage_authors.append(self._annotator(name))
            self.votes.cast(self.life_stage_authors[-1], adult, role=Role.ANNOTATOR, row=row)
        self.votes.settle(row)
        stand = self._world.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(row)
        )
        assert stand == [(FieldState.FINAL.value,)], stand

    def _another_expert(self) -> None:
        olga = self._queue.scene.another_expert()
        self._name(olga, "Olga")

    # --- When

    def when(self, step: Step) -> bool:
        """Carry out a When step of these flows.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the other steps.
        """
        act: dict[str, Callable[[], None]] = {
            "Hanna raises the brightness and zooms in": self._adjust_the_picture,
            "Hanna answers unknown with the comment «only a shadow is seen»": self._hanna_unknown,
            "Olga, an expert, answers unknown too": self._olga_unknown,
            "Hanna asks for the next doubtful field": self._ask,
            "Hanna, an expert, answers little red brocket and lowers the count to 0": (
                self._lower_the_count
            ),
            "Hanna raises the count to 2": self._raise_the_count,
            "Hanna saves again": self._save_again,
            "Hanna's answer of little red brocket arrives": self._hanna_brocket,
            "Olga answers white-tailed deer": self._olga_deer,
            "Hanna, an expert, answers the sequence's species: white-tailed deer": (
                self._hanna_deer
            ),
            "Hanna also answers the life stage, blind: juvenile": self._answer_the_life_stage,
        }
        performed = act.get(step.text) if step.flow in FLOWS else None
        if performed is None:
            return False
        performed()
        return True

    def _adjust_the_picture(self) -> None:
        # Brightness and zoom live in the window; no operation of the core takes part.
        assert self.hanna is not None  # An earlier Given step made her.

    def _answer(
        self, person: PersonId, answer: Answer, row: FieldOfASequenceId | None = None
    ) -> None:
        self._world.world.service.record_answer(person, row or self._queue.scene.field, answer)
        self._queue.land()

    def _hanna_unknown(self) -> None:
        assert self.hanna is not None  # An earlier Given step made her.
        scene = self._queue.scene
        answer = scene.kind_answer(AnswerKind.UNKNOWN, comment="only a shadow is seen")
        self._answer(self.hanna, answer)

    def _olga_unknown(self) -> None:
        assert self.olga is not None  # An earlier Given step made her.
        self._answer(self.olga, self._queue.scene.kind_answer(AnswerKind.UNKNOWN))

    def _ask(self) -> None:
        self._world.shown = self._world.next_field()

    def _lower_the_count(self) -> None:
        self.draft = self._queue.counted_answer(0)

    def _raise_the_count(self) -> None:
        self.draft = self._queue.counted_answer(2)

    def _save_again(self) -> None:
        assert self.hanna is not None  # E5's Given steps made them.
        assert self.count is not None
        self._answer(self.hanna, self._queue.scene.value_answer())
        saved = Answer(
            kind=AnswerKind.VALUE, value=None, rank=None, count=2, comment=None, tracks=()
        )
        self._answer(self.hanna, saved, self.count)

    def _hanna_brocket(self) -> None:
        assert self.hanna is not None  # Earlier Given steps made them.
        assert self.row is not None
        self._answer(self.hanna, self._queue.scene.value_answer(), self.row)

    def _olga_deer(self) -> None:
        assert self.olga is not None  # Earlier Given steps made them.
        assert self.row is not None
        scene, world = self._queue.scene, self._world.world
        # The shell stands beside the world before her answer arrives, so it reads the reopening.
        shell = self._open_shell()
        shell.audience.coordinator_set = frozenset({COORDINATOR_ONE, COORDINATOR_TWO})
        self._hannas_rows = self._rows_of_hanna()
        world.service.record_answer(self.olga, self.row, scene.value_answer(value=scene.values[1]))
        self._queue.land()

    def _open_shell(self) -> ShellBeside:
        stack, folder = self._world.stack, self._world.folder
        assert stack is not None, "the world opens with a folder and a stack"
        assert folder is not None
        self._shell = stack.enter_context(ShellBeside.beside(self._world.world, folder / "shell"))
        return self._shell

    def _rows_of_hanna(self) -> list[tuple[object, ...]]:
        return self._world.world.rows(
            "SELECT a.id, a.state, a.counted FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE a.classified_by = ? AND o.field_of_a_sequence = ?",
            str(self.hanna),
            str(self.row),
        )

    def _hanna_deer(self) -> None:
        self._answer(self._queue.scene.expert, self._queue.scene.value_answer())

    def _answer_the_life_stage(self) -> None:
        # No review batch of hers holds the Final life stage, so the answer is a correction of
        # UC-18. The shell opens beside the module first, because its notices follow the arrival.
        assert self.life_stage is not None  # A Given step made them.
        assert self.juvenile is not None
        shell = self._open_shell()
        coordinator = self._queue.scene.scene.person("coordinator", Role.COORDINATOR)
        shell.audience.coordinator_set = frozenset({coordinator})
        juvenile = self._queue.scene.value_answer(value=self.juvenile)
        self._answer(self._queue.scene.expert, juvenile, self.life_stage)

    def _life_stage_outcome(self) -> FieldOutcome:
        assert self.life_stage is not None  # A Given step made it.
        service = self._world.world.service
        return service.get_field_outcome(self._queue.scene.expert, self.life_stage)

    def _life_stage_points(self) -> dict[str, float]:
        standing = self._life_stage_outcome().standing
        return {option.value: points(option.points) for option in standing.options}

    def _hannas_answer_counts(self) -> bool:
        return self._life_stage_outcome().answer.counted_as_vote

    def _adult_leads_by_little(self) -> bool:
        threshold = self._life_stage_outcome().standing.retirement_threshold
        expected = {str(self.adult): 4.16, str(self.juvenile): 3.48}
        return self._life_stage_points() == expected and points(threshold) == 2.94

    def _life_stage_is_open(self) -> bool:
        return self._life_stage_outcome().state is FieldState.OPEN

    def _goes_to_the_other_experts(self) -> bool:
        outcome = self._life_stage_outcome()
        return outcome.in_review_queue and not outcome.waits_for_another_expert

    def _authors_and_coordinators_told(self) -> bool:
        assert self._shell is not None  # The When step opened it.
        told = (*self.life_stage_authors, *self._shell.audience.coordinator_set)
        return all(
            any(
                notice.kind is NoticeKind.FIELD_REOPENED
                for notice in self._shell.notices_of(person)
            )
            for person in told
        )

    def _shows_what_it_needs(self) -> bool:
        return bool(self._life_stage_outcome().answers_needed)

    def _three_answers_still_count(self) -> bool:
        rows = self._world.world.rows(
            "SELECT a.classified_by FROM observation o JOIN answer a ON a.id = o.id"
            " JOIN observation_values v ON v.observation = o.id"
            " WHERE o.field_of_a_sequence = ? AND v.field_value = ? AND a.counted = 1"
            " AND a.state = 'Current'",
            str(self.life_stage),
            str(self.adult),
        )
        return {str(author) for (author,) in rows} == {
            str(each) for each in self.life_stage_authors
        }

    # --- Then

    def then(self, step: Step) -> bool | None:
        """Read a Then step of these flows.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        reads: dict[str, Callable[[], bool]] = {
            "PACHA counts again with Hanna's answer": self._hannas_answer_counts,
            "adult leads by 0.68 points, 4.16 against 3.48, less than the 2.94 the rule asks": (
                self._adult_leads_by_little
            ),
            "the life stage returns to Open": self._life_stage_is_open,
            "the life stage goes to the other experts, Olga among them": (
                self._goes_to_the_other_experts
            ),
            "PACHA tells Nadia, Oskar V., Wilma and the coordinators": (
                self._authors_and_coordinators_told
            ),
            "the life stage shows what it still needs": self._shows_what_it_needs,
            "the three annotators' answers stay as they were and still count": (
                self._three_answers_still_count
            ),
            "PACHA counts Hanna's unknown as a vote for unknown": self._unknown_is_a_vote,
            "PACHA shows Hanna the earlier answers": self._hanna_sees_the_flag,
            "Hanna's unknown is locked": self._hannas_unknown_is_locked,
            "the field stays Open for another expert or for escalation": self._open_for_another,
            "the field becomes Final as unknown": self._final_as_unknown,
            "PACHA says another expert must review the life stage": self._another_must_review,
            "PACHA leaves the life stage out of the fields left for Hanna and shows the next"
            " one": self._next_one_comes,
            "the life stage waits, and the coordinators' list shows it as «necesita otro experto o"
            " un especialista»": self._on_the_coordinators_list,
            "PACHA names the rule «an animal with a count of zero» and saves nothing": (
                self._names_the_zero_rule
            ),
            "PACHA asks Hanna to look again": self._asks_to_look_again,
            "PACHA keeps the count of 2": self._keeps_two,
            "little red brocket leads by 4.86 points, 6.25 against 1.39, above the 2.94 the rule"
            " asks": self._brocket_leads_by_486,
            "the field becomes Final": self._field_is_final,
            "PACHA says the field had become Final": self._had_become_final,
            "PACHA saves and counts Olga's answer and counts again": self._olga_counts,
            "little red brocket leads by 1.39, 6.25 against 4.86, below 2.94, so the field returns"
            " to Open": self._back_to_open,
            "PACHA shows Olga the earlier answers, and her answer is locked": (
                self._olga_sees_and_is_locked
            ),
            "the field goes to the other experts, Greta among them": self._goes_to_greta,
            "PACHA tells Hanna, Nadia, Wilma, Oskar V. and the coordinators": self._notice,
            "Hanna's answer stays as it was and still counts": self._hanna_stays,
        }
        read = reads.get(step.text) if step.flow in FLOWS else None
        return None if read is None else read()

    def _outcome(
        self, person: PersonId | None, row: FieldOfASequenceId | None = None
    ) -> FieldOutcome:
        assert person is not None  # An earlier step made her.
        return self._world.world.service.get_field_outcome(person, row or self._queue.scene.field)

    def _options(self, outcome: FieldOutcome) -> dict[str, float]:
        return {each.value: points(each.points) for each in outcome.standing.options}

    def _unknown_is_a_vote(self) -> bool:
        outcome = self._outcome(self.hanna)
        return (
            outcome.answer.kind is AnswerKind.UNKNOWN
            and outcome.answer.counted_as_vote
            and self._options(outcome) == {AnswerKind.UNKNOWN.value: 3.48}
        )

    def _hanna_sees_the_flag(self) -> bool:
        assert self.hanna is not None  # An earlier step made her.
        shown = self._world.world.service.get_answered_field(self.hanna, self._queue.scene.field)
        return [each.author for each in shown.earlier_answers] == ["Nadia"]

    def _hannas_unknown_is_locked(self) -> bool:
        assert self.hanna is not None  # An earlier step made her.
        lock = self._world.world.service.get_answer_lock(self.hanna, self._queue.scene.field)
        return lock.locked

    def _open_for_another(self) -> bool:
        assert self.hanna is not None  # An earlier step made her.
        outcome = self._outcome(self.hanna)
        lock = self._world.world.service.get_answer_lock(self.hanna, self._queue.scene.field)
        return (
            outcome.state is FieldState.OPEN and lock.may_escalate and bool(outcome.answers_needed)
        )

    def _final_as_unknown(self) -> bool:
        outcome = self._outcome(self.olga)
        leader = outcome.standing.options[0]
        return outcome.state is FieldState.FINAL and leader.value == AnswerKind.UNKNOWN.value

    def _another_must_review(self) -> bool:
        return self._outcome(self.hanna, self.row).waits_for_another_expert

    def _next_one_comes(self) -> bool:
        scene = self._queue.scene
        shown = self._world.shown
        return (
            shown is not None
            and shown.sequence == scene.offer.sequences[1]
            and self.row not in {each.field for each in shown.fields}
        )

    def _on_the_coordinators_list(self) -> bool:
        outcome = self._outcome(self.hanna, self.row)
        return outcome.waits_for_another_expert and outcome.in_review_queue

    def _breaks(self, answer: Answer | None) -> list[BrokenRule]:
        assert self.hanna is not None
        assert self.count is not None
        assert answer is not None  # The When step before made the draft.
        return self._world.world.service.list_broken_consistency_rules(
            self.hanna, self.count, answer
        )

    def _names_the_zero_rule(self) -> bool:
        assert self.hanna is not None  # An earlier step made her.
        part = self._world.world.rows(
            "SELECT field FROM field_of_a_sequence WHERE id = ?", str(self.count)
        )
        broken = self._breaks(self.draft)
        saved = self._world.world.rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(self.hanna)
        )
        return (
            [(each.rule, each.severity) for each in broken] == [(_COUNT_OF_ZERO, Severity.ERROR)]
            and str(broken[0].part) == str(part[0][0])
            and not saved
        )

    def _asks_to_look_again(self) -> bool:
        broken = self._breaks(self.draft)
        return [each.severity for each in broken] == [Severity.WARNING]

    def _keeps_two(self) -> bool:
        return self._outcome(self.hanna, self.count).answer.count == 2

    def _brocket_leads_by_486(self) -> bool:
        outcome = self._outcome(self.hanna, self.row)
        scene = self._queue.scene
        options = self._options(outcome)
        brocket, deer = options[str(scene.values[0])], options[str(scene.values[1])]
        return (
            (brocket, deer) == (6.25, 1.39)
            and round(brocket - deer, 2) == 4.86
            and points(outcome.standing.retirement_threshold) == 2.94
        )

    def _field_is_final(self) -> bool:
        return self._outcome(self.hanna, self.row).state is FieldState.FINAL

    def _had_become_final(self) -> bool:
        return self._outcome(self.olga, self.row).was_final_when_answered

    def _olga_counts(self) -> bool:
        answer = self._outcome(self.olga, self.row).answer
        return (
            answer.counted_as_vote and answer.points is not None and points(answer.points) == 3.48
        )

    def _back_to_open(self) -> bool:
        outcome = self._outcome(self.olga, self.row)
        scene = self._queue.scene
        options = self._options(outcome)
        brocket, deer = options[str(scene.values[0])], options[str(scene.values[1])]
        return (
            (brocket, deer) == (6.25, 4.86)
            and round(brocket - deer, 2) == 1.39
            and outcome.state is FieldState.OPEN
        )

    def _olga_sees_and_is_locked(self) -> bool:
        assert self.olga is not None  # Earlier steps made them.
        assert self.row is not None
        service = self._world.world.service
        shown = service.get_answered_field(self.olga, self.row)
        return bool(shown.earlier_answers) and service.get_answer_lock(self.olga, self.row).locked

    def _goes_to_greta(self) -> bool:
        # The field waits for the experts again, and Greta, who answered nothing on it, may still
        # answer it: the five people who did answer are the two experts and the three annotators.
        outcome = self._outcome(self.olga, self.row)
        answered = self._world.world.rows(
            "SELECT DISTINCT a.classified_by FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence = ?",
            str(self.row),
        )
        authors = {str(each[0]) for each in answered}
        return (
            outcome.in_review_queue
            and outcome.state is FieldState.OPEN
            and len(authors) == _ANSWERERS
            and str(self.greta) not in authors
        )

    def _notice(self) -> bool:
        assert self._shell is not None
        named = {name: person for person, name in self._world.world.people.names.items()}
        authors = all(
            [
                each.field
                for each in self._shell.notices_of(named[name])
                if each.kind is NoticeKind.FIELD_REOPENED
            ]
            == [self.row]
            for name in ("Hanna", "Nadia", "Wilma", "Oskar V.")
        )
        # Each coordinator reads how many fields left Final.
        return authors and all(
            [
                each.text
                for each in self._shell.notices_of(coordinator)
                if each.kind is NoticeKind.FIELD_REOPENED
            ]
            == ["1"]
            for coordinator in (COORDINATOR_ONE, COORDINATOR_TWO)
        )

    def _hanna_stays(self) -> bool:
        return (
            self._rows_of_hanna() == self._hannas_rows
            and self._outcome(self.hanna, self.row).answer.counted_as_vote
        )
