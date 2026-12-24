"""The steps of UC-02 E2: the power goes off while Nora works on a clip, and PACHA starts again.

The world keeps unsaved work in a fake, which no power cut touches. These steps therefore wire the
service to the real tables of unsaved work, over a connection of their own to the world's file.
The connection closes when the power goes off, and a new one opens when Nora starts PACHA again,
so she finds only what was committed to the disk (D-577).
"""

import datetime as dt
from dataclasses import replace
from typing import TYPE_CHECKING, Final

from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.service import Annotation
from pacha.annotation.tables import open_own_file
from tests.acceptance.steps.scenario import Step
from tests.support.answers import AnswerScene

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

SIZES: Final = {"E2": 2}
"""The sequences of the batch in E2: the clip, and one that the model is less sure of."""
_FLOW: Final = "E2"
_ON_SCREEN: Final = dt.timedelta(minutes=4)
"""How long the clip was on Nora's screen when she made her last change."""
_POWER_OFF: Final = dt.timedelta(hours=2)
"""How long the power stayed off, which her answer must not count."""


class RecoverySteps:
    """Performs the steps of E2 over the world of one scenario."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world whose clip Nora works on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._work: LocalWorkTables | None = None

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    def make_the_clip_the_surest(self) -> None:
        """Make the model less sure of the batch's other sequence than of the clip.

        The least sure sequence comes first (UC-02 main.2), so only her kept work can put the clip
        before the other one.
        """
        facts = self._world.world.reads.facts
        for sequence in self._scene.offer.sequences:
            sure = 0.9 if sequence == self._scene.sequence else 0.1
            facts[sequence] = replace(facts[sequence], confidence=sure)

    def when(self, step: Step) -> bool:
        """Carry out a When step of E2.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        acts: dict[str, Callable[[], None]] = {
            "the power goes off before the answer is saved": self._lose_the_power,
            "Nora opens PACHA again": self._start_again,
        }
        if step.flow != _FLOW or step.text not in acts:
            return False
        acts[step.text]()
        return True

    def _lose_the_power(self) -> None:
        # The window keeps her work after her last change, and nothing runs between that change
        # and the cut: neither a save nor a set-aside.
        scene, world = self._scene, self._world.world
        given = {track: tuple(answers.values()) for track, answers in self._world.draft.items()}
        partial = scene.answer_tracks(given).model_copy(update={"time_on_screen": _ON_SCREEN})
        with open_own_file(world.folder) as own:
            self._service_over(LocalWorkTables(own)).keep_partial_answer(
                scene.holder, scene.assignment, scene.sequence, partial
            )
        world.clock.advance(_POWER_OFF)

    def _start_again(self) -> None:
        scene, stack = self._scene, self._world.stack
        assert stack is not None, "the world opens with a stack that closes what a step opens"
        own = stack.enter_context(open_own_file(self._world.world.folder))
        self._work = LocalWorkTables(own)
        service = self._service_over(self._work)
        self._world.shown = service.get_next_sequence(scene.holder, scene.assignment)
        self._world.asked = service.list_fields_to_answer(scene.holder, scene.assignment)

    def _service_over(self, work: LocalWorkTables) -> Annotation:
        return self._world.world.wired(self._world.world.media, work)

    def then(self, step: Step) -> bool | None:
        """Read a Then step of E2.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        reads: dict[str, Callable[[], bool]] = {
            "the clip comes first, with the two tracks and the label": self._clip_is_first,
            "PACHA says that it recovered the unsaved work": self._is_told_as_recovered,
            "the answer counts only the minutes the clip was on the screen of Nora": (
                self._counts_the_screen_only
            ),
        }
        read = reads.get(step.text) if step.flow == _FLOW else None
        return None if read is None else read()

    def _clip_is_first(self) -> bool:
        shown, draft = self._world.shown, self._world.draft
        if shown is None or shown.sequence != self._scene.sequence:
            return False
        hers = {each.track: each.field_answers for each in shown.tracks}
        labelled = [track for track, answers in hers.items() if answers]
        return len(labelled) == 1 and hers == {t: tuple(a.values()) for t, a in draft.items()}

    def _is_told_as_recovered(self) -> bool:
        # The module says it through two queries, and the window puts it in words. The tracks
        # carry answers of hers, while she has no saved answer on the sequence.
        shown, scene = self._world.shown, self._scene
        saved = self._world.world.service.get_current_answer(scene.holder, scene.sequence)
        return shown is not None and any(t.field_answers for t in shown.tracks) and saved is None

    def _counts_the_screen_only(self) -> bool:
        # The kept work carries the time so far, and the two hours without power add nothing.
        assert self._work is not None, "Nora opens PACHA again before the step reads her work"
        kept = self._work.open_work(self._scene.assignment).answers[self._scene.sequence]
        return kept.time_on_screen == _ON_SCREEN
