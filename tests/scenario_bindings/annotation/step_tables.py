"""Steps found by their text in three tables, which some bindings of review flows share.

A binding lists the text of each Given, When and Then step of its flows beside the method that
performs it, and ``TabledSteps`` finds the method.
"""

import re
from collections.abc import Callable
from typing import Any, ClassVar

from tests.acceptance.steps.scenario import Step

type Acts = tuple[tuple[re.Pattern[str], Callable[[Any], None]], ...]
type Checks = tuple[tuple[re.Pattern[str], Callable[[Any], bool]], ...]


class TabledSteps:
    """Performs the steps of the flows that a child class names, from its three tables.

    A child class gives ``FLOWS``, ``_GIVEN``, ``_WHEN`` and ``_THEN``. A method of the first two
    tables acts, and a method of the third answers whether its statement holds.
    """

    FLOWS: ClassVar[frozenset[str]]
    _GIVEN: ClassVar[Acts]
    _WHEN: ClassVar[Acts]
    _THEN: ClassVar[Checks]

    def given(self, step: Step) -> bool:
        """Build the state of a Given step.

        Args:
            step: The step.

        Returns:
            True when the child class arranged it.
        """
        return self._perform(self._GIVEN, step)

    def when(self, step: Step) -> bool:
        """Carry out a When step through the service layer.

        Args:
            step: The step.

        Returns:
            True when the child class performed it.
        """
        return self._perform(self._WHEN, step)

    def then(self, step: Step) -> bool | None:
        """Tell whether what a Then step states holds.

        Args:
            step: The step.

        Returns:
            True or False for a step of the child class, else None.
        """
        check = _method_of(self._THEN, self.FLOWS, step)
        return None if check is None else check(self)

    def _perform(self, table: Acts, step: Step) -> bool:
        act = _method_of(table, self.FLOWS, step)
        if act is None:
            return False
        act(self)
        return True


def _method_of[Method](
    table: tuple[tuple[re.Pattern[str], Method], ...], flows: frozenset[str], step: Step
) -> Method | None:
    if step.flow not in flows:
        return None
    return next((method for text, method in table if text.fullmatch(step.text)), None)
