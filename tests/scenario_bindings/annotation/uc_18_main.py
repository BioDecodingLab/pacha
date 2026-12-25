"""The steps of the main flow of UC-18: a correction that breaks the rule reopens the field.

Nadia, a coordinator who also holds the expert role, finds a tapir's sequence by its name in
Consult sequences and corrects its Final life stage. Four annotators had answered it in
assignments that are Complete.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from typing import Final

from pacha.shared_kernel.dtos import AnswerMix, AnswerView, ConsultScope, SequenceFilters
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    FieldState,
    Role,
    SequenceOrder,
)
from pacha.shared_kernel.identifiers import (
    PersonId,
    SequenceId,
    StationId,
)
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.consult_scene import NO_FILTERS
from tests.support.described_sequences import described

_SEEN: Final = dt.datetime(2030, 1, 5, 6, 30, tzinfo=dt.UTC)
_CODE: Final = "ST03_R1-0412"
_REASON: Final = "the coat still shows the stripes of a calf"
_POINT: Final = 1_000_000  # The vote counts in whole millionths of a point (D-1044).


class MainFlowSteps:
    """The scenario of the main flow, over the correction scene.

    Attributes:
        scene: The correction scene, which holds the people and the fields.
    """

    def __init__(self, scene: CorrectionScene) -> None:
        """Keep the correction scene.

        Args:
            scene: The correction scene.
        """
        self.scene = scene
        self._found: tuple[SequenceId, ...] = ()

    def given_step(self, text: str) -> Callable[[], None] | None:
        """Give the act that arranges the state of a Given step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            '"Nadia", a coordinator who also holds the expert role, and the experts "Henrik" and'
            ' "Greta" are active': self._experts,
            f'the life stage of the tapir in the sequence "{_CODE}" is Final as adult from four'
            " annotators' answers holding 5.55 points": self.scene.tapir_life_stage,
            "the assignments of the four annotators are Complete": self._complete_assignments,
        }
        return steps.get(text)

    def when_step(self, text: str) -> Callable[[], None] | None:
        """Give the act of a When step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            f'"Nadia" finds the sequence "{_CODE}" by its name': self._find,
            f'"Nadia" answers calf for its life stage, with the reason "{_REASON}"': (
                lambda: self.scene.correct("Nadia", value="calf", comment=_REASON)
            ),
        }
        return steps.get(text)

    def then_step(self, text: str) -> Callable[[], bool] | None:
        """Give the check of a Then step, or None when the correction scene has it."""
        steps: dict[str, Callable[[], bool]] = {
            'PACHA shows the answer of "Nadia" saved': self._saved,
            "the four adult answers lead by 2.07 points, less than the 4.18 the rule asks": (
                lambda: self._leads() == (2.07, 4.18)
            ),
            "PACHA shows the life stage Open again": (
                lambda: self.scene.outcome("Nadia").state is FieldState.OPEN
            ),
            "PACHA shows what the field still needs: one more expert answering adult, which would"
            " lead by 5.55 points, or both other experts answering calf, which would lead by"
            " 4.88": self._still_needs,
            'PACHA puts the life stage back in the review queue for "Henrik" and "Greta"': (
                self._waits_for_the_others
            ),
            "each annotator sees the reopened field and the annotator's own answer, and cannot"
            " change it": self._annotators_see_their_own,
            "the four adult answers stay as they were": self._adults_stay,
        }
        return steps.get(text) or self.scene.then_step(text)

    # --- Arranging and acting

    def _experts(self) -> None:
        self.scene.person("Nadia", Role.COORDINATOR, Role.EXPERT)
        self.scene.person("Henrik", Role.EXPERT)
        self.scene.person("Greta", Role.EXPERT)

    def _complete_assignments(self) -> None:
        with self.scene.queue.world.own.transaction() as connection:
            for annotator in self.scene.annotators:
                assignment = str(uuid.uuid4())
                connection.execute(
                    "INSERT INTO assignment (id, issued_at, opened_at, time_limit, kind,"
                    " last_answer_at, completed_at, state, holder, assigned_by)"
                    " VALUES (?, ?, NULL, NULL, ?, ?, ?, 'Complete', ?, ?)",
                    (
                        assignment,
                        _SEEN.isoformat(),
                        AssignmentKind.ANNOTATION.value,
                        _SEEN.isoformat(),
                        _SEEN.isoformat(),
                        str(annotator),
                        str(annotator),
                    ),
                )
                connection.execute(
                    "UPDATE answer SET assignment = ? WHERE classified_by = ?",
                    (assignment, str(annotator)),
                )

    def _find(self) -> None:
        world = self.scene.queue.world
        sequence, station = self.scene.queue.scene.sequence, StationId(uuid.uuid4())
        world.consult.descriptions[sequence] = described(sequence, _CODE, _SEEN, station=station)
        scope = ConsultScope(
            surveys=frozenset(),
            stations=frozenset({station}),
            deployments=frozenset(),
            prioritised_set=None,
            period_start=None,
            period_end=None,
        )
        world.consult.covered[scope] = frozenset({sequence})
        filters: SequenceFilters = NO_FILTERS.model_copy(update={"code": _CODE})
        listing = world.service.get_sequence_listing(
            self.scene.people["Nadia"], scope, filters, SequenceOrder.CAMERA_ORDER
        )
        self._found = tuple(line.sequence for line in listing.lines)
        assert self._found == (sequence,), "Consult finds the sequence by its name"

    # --- Reading

    def _answers(self, person: PersonId) -> list[AnswerView]:
        return self.scene.queue.world.service.list_answers_on_field(
            person, self.scene.field_of(None)
        )

    def _saved(self) -> bool:
        return any(
            view.author == "Nadia" and view.counted_as_vote and view.comment == _REASON
            for view in self._answers(self.scene.people["Nadia"])
        )

    def _leads(self) -> tuple[float, float]:
        # The lead of the adult answers, and the lead that the rule asks of this field.
        standing = self.scene.standing("Nadia")
        asked = self.scene.outcome("Nadia").standing.retirement_threshold
        return round(standing["adult"] - standing["calf"], 2), round(asked / _POINT, 2)

    def _still_needs(self) -> bool:
        # One more expert answering adult meets the lead of 4.18, and so do the two other experts
        # answering calf. PACHA counts the further people; the leads follow from the points.
        outcome = self.scene.outcome("Nadia")
        points = {option.value: option.points for option in outcome.standing.options}
        adult, calf = (points[str(self.scene.values[name])] for name in ("adult", "calf"))
        expert = outcome.answer.points
        assert expert is not None, "her saved answer counts, so it has points"
        leads = (adult + expert - calf, calf + 2 * expert - adult)
        mixes = {
            AnswerMix(experts_or_specialists=1, annotators=0),
            AnswerMix(experts_or_specialists=0, annotators=2),
        }
        shown = tuple(round(lead / _POINT, 2) for lead in leads)
        return set(outcome.answers_needed) == mixes and shown == (5.55, 4.88)

    def _waits_for_the_others(self) -> bool:
        # Nadia answered the field, so it is offered to the two other experts (D-914).
        outcome = self.scene.outcome("Nadia")
        return (
            self.scene.waiting() == ["answers disagree"]
            and outcome.in_review_queue
            and not outcome.waits_for_another_expert
        )

    def _annotators_see_their_own(self) -> bool:
        # Each annotator reads the field as Open with an answer of their own, and no act of theirs
        # changes it: the assignment is Complete, so the answer is locked, and only an expert
        # corrects (I-19).
        service, row = self.scene.queue.world.service, self.scene.field_of(None)
        authors: set[str | None] = set()
        for annotator in self.scene.annotators:
            outcome = service.get_field_outcome(annotator, row)
            lock = service.get_answer_lock(annotator, row)
            if not (
                outcome.state is FieldState.OPEN
                and outcome.answer in self._answers(annotator)
                and lock.locked
            ):
                return False
            authors.add(outcome.answer.author)
        return len(authors) == len(self.scene.annotators) > 0 and "Nadia" not in authors

    def _adults_stay(self) -> bool:
        views = self._answers(self.scene.people["Nadia"])
        adults = [view for view in views if view.author != "Nadia" and view.counted_as_vote]
        return len(adults) == 4 and self.scene.earlier_answers_stay()


__all__ = ["MainFlowSteps"]
