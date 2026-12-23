"""The steps of UC-49, Manage the catalogue of individuals.

The world is the expert's review batch of tests/support/identification_queries.py with a
catalogue. The experts' catalogue acts go through the service and land as they would arrive.
Sightings that no act of the scenario makes are arranged as the rows that the judge leaves
(tests/support/catalogue_scene.py). Where a scenario turns on the vote, other people's answers
are seeded and the consensus rule judges them. Flows E5 and E7 wait for the tier that reads a
given photo and refuses an unreadable one (boundary failure B1 of the photo acts), which no
task built. Every person, station and figure is invented (D-1082, C32 of D-1070).

Each step is a function that a decorator registers under its keyword and the pattern of its
text. A Then step reads the state through queries only, as the harness requires.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest

from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.scenario_bindings.annotation import (
    uc_49_exceptions,
    uc_49_main,
    uc_49_merges,
    uc_49_variants,
)
from tests.scenario_bindings.annotation.uc_49_steps import CatalogueFlows
from tests.support.annotation import PartitionWorld
from tests.support.scenario_worlds import digest_of

_STEP_MODULES: Final = (uc_49_main, uc_49_variants, uc_49_merges, uc_49_exceptions)
"""The modules whose import registers the steps of the flows."""
_WAITING = dict.fromkeys(
    ("E5", "E7"),
    "the tier that reads a given photo and refuses an unreadable one, which no task built",
)


@dataclass
class Uc49World:
    """The world of the scenarios of UC-49, built at the first step of a flow.

    Attributes:
        folder: The data folder of the scenario.
        world: The Annotation world.
        flows: The catalogue and what the steps did, once the first step ran.
    """

    folder: Path
    world: PartitionWorld
    flows: CatalogueFlows | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in the scenario's folder.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world, closed at the end of the block.
        """
        with PartitionWorld.open(folder / "annotation") as world:
            yield cls(folder, world)

    def given(self, step: Step) -> None:
        """Build the state that a Given step states."""
        self._flows(step).run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer."""
        self._flows(step).run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Tell whether the outcome that a Then step states holds."""
        return self._flows(step).run(Keyword.THEN, step)

    def snapshot(self) -> bytes:
        """Digest what a step could change."""
        return digest_of(self.world)

    def _flows(self, step: Step) -> CatalogueFlows:
        if step.flow in _WAITING:
            pytest.skip(f"{PENDING} flow {step.flow} of UC-49 waits for {_WAITING[step.flow]}")
        if self.flows is None:
            self.flows = CatalogueFlows.on(self.folder, self.world)
        return self.flows


open_world = Uc49World.open
