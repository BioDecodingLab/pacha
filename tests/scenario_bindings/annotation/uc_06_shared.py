"""What the steps of V3, V7 and V11 of UC-06 share: their table of steps and the arrivals."""

import re
from collections.abc import Callable, Iterable
from typing import Final

from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.annotation import PartitionWorld

StepTable = Iterable[tuple[Keyword, re.Pattern[str], Callable[[re.Match[str]], None]]]
"""Each step's keyword, the pattern of its text and the method that performs it."""

__all__: Final = ("StepTable", "land_written", "run_step")


def run_step(steps: StepTable, keyword: Keyword, step: Step) -> bool:
    """Perform a step, if the table holds it.

    Args:
        steps: The table of one flow.
        keyword: Whether the step arranges, acts or reads.
        step: The step.

    Returns:
        True when the table performed it, False for a step of the background.
    """
    for kind, pattern, method in steps:
        if kind is keyword and (found := pattern.fullmatch(step.text)) is not None:
            method(found)
            return True
    return False


def land_written(world: PartitionWorld) -> None:
    """Let the cloud store receive each record that this computer has not yet exchanged.

    Args:
        world: The wired module.
    """
    landed = {item.record.identifier for item in world.history.arrivals.values()}
    world.arrive(
        *(
            record
            for records in world.outbox.appended
            for record in records
            if record.identifier not in landed
        )
    )
