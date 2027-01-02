"""The steps of UC-02 V18: the guide that Nora sees the first time and skips the next.

The guide has one part for each thing the screen shows, in the order of the screen. Nora closes it
after three parts, and it does not show again by itself (UC-02 V18.1). From the help she asks for
it with ``from_help``, which gives the parts again (D-1114).
"""

from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import GuidePart
from pacha.shared_kernel.enumerations import GuidePartName
from tests.acceptance.steps.scenario import Step
from tests.support.answers import AnswerScene

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

_FLOW: Final = "V18"
"""The flow that these steps belong to."""
_SKIP: Final = "Nora reads three parts and skips the rest"
_HELP: Final = "Nora opens the guide again from the help a week later"


class GuideSteps:
    """Performs the steps of V18 over the world of one scenario."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world whose guide the steps read.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self.shown: list[GuidePart] = []

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    def list_parts(self, *, from_help: bool) -> list[GuidePart]:
        """Ask the guide of Nora's assignment.

        Args:
            from_help: True as she opens it from the help, false as the screen asks for it when it
                opens a sequence.

        Returns:
            The parts that the guide shows now.
        """
        scene = self._scene
        return self._world.world.service.list_guide_parts(
            scene.holder, scene.assignment, from_help=from_help
        )

    def when(self, step: Step) -> bool:
        """Carry out a When step of V18.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow != _FLOW or step.text not in {_SKIP, _HELP}:
            return False
        if step.text == _SKIP:
            self._world.world.service.close_guide(self._scene.holder)
        else:
            self.shown = self.list_parts(from_help=True)
        return True

    def then(self, step: Step) -> bool | None:
        """Read a Then step of V18.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow != _FLOW:
            return None
        reads: dict[str, Callable[[], bool]] = {
            "PACHA shows, one at a time, the guide to the photos and the clip, the tracks, the"
            " model's proposals, the timeline and the answer": self._in_order,
            "each part of the guide points at its place on the screen with its key": self._keyed,
            "the guide does not show again": self._closed,
        }
        read = reads.get(step.text)
        if read is not None:
            return read()
        if step.text == "PACHA shows the guide":
            return self._from_the_help()
        return None

    def _in_order(self) -> bool:
        return [each.part for each in self.list_parts(from_help=False)] == list(GuidePartName)

    def _keyed(self) -> bool:
        shown = self.list_parts(from_help=False)
        return bool(shown) and all(each.line and each.key for each in shown)

    def _closed(self) -> bool:
        return self.list_parts(from_help=False) == []

    def _from_the_help(self) -> bool:
        # She closed the guide a week ago, so only a request from the help gives its parts, and it
        # gives the same five (UC-02 V18.1).
        parts = self.list_parts(from_help=True)
        return parts == self.shown and [each.part for each in parts] == list(GuidePartName)
