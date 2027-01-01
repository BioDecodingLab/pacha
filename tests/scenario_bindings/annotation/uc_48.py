"""The scenario binding of UC-48, Identify an individual.

The world wires Annotation over a folder of its own. It adds the Desktop shell beside it where a
flow reads a notice, and Media's world where a flow repairs a file. Flow V4 runs in
``uc_48_escalation``, where an expert escalates and a specialist gives the animal back. Flow E7 runs
in ``uc_48_repair``, where a view fails to open, and flow E8 in ``uc_48_gone_file``, where a file
is in «Papelera» or erased. Flows main, V5, V6, V7, E1, E3, E4 and E5 run in
``uc_48_identifying``, which reads the animal, its candidates, her answer and the vote.
``uc_48_species`` adds the steps of V1, V2, V3, E2 and E9 to that world. Flows V7, E3 and E10
report pending, with the reasons that ``uc_48_identifying`` gives
(tests/acceptance/steps/scenario.py).
"""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from tests.acceptance.steps.scenario import Step

# pylint: disable-next=unused-import  # Importing it registers the steps of five flows.
from tests.scenario_bindings.annotation import uc_48_species  # noqa: F401  # As said above.
from tests.scenario_bindings.annotation.uc_48_escalation import BearWorld
from tests.scenario_bindings.annotation.uc_48_gone_file import GoneFileFlow
from tests.scenario_bindings.annotation.uc_48_identifying import IdentifyingFlows
from tests.scenario_bindings.annotation.uc_48_repair import RepairFlow
from tests.support.annotation import PartitionWorld
from tests.support.exchange_world import world_in
from tests.support.scenario_worlds import ShellBeside, digest_of


@dataclass
class Uc48World:
    """One world for a scenario of UC-48, whose steps the flow of the scenario decides.

    Attributes:
        world: The wired module.
        folder: A folder of the scenario's own.
        stack: Keeps the files that a flow opens beside the module open until the scenario ends.
        flows: The world of the scenario's flow, once its first step arrives.
    """

    world: PartitionWorld
    folder: Path
    stack: ExitStack
    flows: BearWorld | IdentifyingFlows | RepairFlow | GoneFileFlow | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with ExitStack() as stack, PartitionWorld.open(folder) as world:
            yield cls(world, folder, stack)

    def _of(self, step: Step) -> BearWorld | IdentifyingFlows | RepairFlow | GoneFileFlow:
        if self.flows is None:
            if step.flow == "V4":
                shell = self.stack.enter_context(
                    ShellBeside.beside(self.world, self.folder / "shell")
                )
                self.flows = BearWorld.on(self.world, shell)
            elif step.flow == "E7":
                self.flows = RepairFlow.on(self.world, self.folder, self.stack)
            elif step.flow == "E8":
                self.flows = GoneFileFlow.on(self.world, self.folder, self.stack)
            else:
                self.flows = IdentifyingFlows.on(self.world)
                if step.flow == "V1":
                    shared = self.folder / "shared"
                    shared.mkdir()
                    self.flows.exchange = self.stack.enter_context(world_in(shared))
                if step.flow in {"E2", "E9"}:
                    # The two flows read what PACHA tells the authors of the stopped answers.
                    self.flows.shell = self.stack.enter_context(
                        ShellBeside.beside(self.world, self.folder / "shell")
                    )
        return self.flows

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        flows = self._of(step)
        if isinstance(flows, RepairFlow | GoneFileFlow):
            flows.run(step)
        else:
            flows.given(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        flows = self._of(step)
        if isinstance(flows, RepairFlow | GoneFileFlow):
            flows.run(step)
        else:
            flows.when(step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        flows = self._of(step)
        return (
            bool(flows.run(step))
            if isinstance(flows, RepairFlow | GoneFileFlow)
            else flows.then(step)
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return digest_of(self.world)


open_world = Uc48World.open
