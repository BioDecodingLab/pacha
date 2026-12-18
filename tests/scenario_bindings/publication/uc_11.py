"""The scenario binding of UC-11, Export the dataset, for the flows whose operations have bodies.

The binding performs the following flows over the real services of Publication, Annotation and
Media, which share one data folder (uc_11_world.py): V4 (the default licences), E1 (nothing in
the scope reaches the evidence level), E2 (the files of media showing people), E3 (the package
fails the validation), E4 (the metadata are incomplete or wrong), E5 (files that this computer
lacks) and E6 (the destination lacks room; its two examples of a retry report pending). The steps
of each flow are tables in uc_11_flows.py.

Flow V5 lifts the mark «not public» in Annotation's file alone, so its steps belong to the world
of uc_11_lift.py, which ``UC11World`` opens when the first step of V5 arrives. Every other flow
reports pending with the task that its steps wait for.
"""

import hashlib
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest

from pacha.publication.destination import FolderDestination
from pacha.publication.ports import ExportDestinationPort
from pacha.publication.staging import Staging
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.publication.uc_11_flows import FLOWS, Action, Flow, Table, find
from tests.scenario_bindings.publication.uc_11_lift import LiftWorld
from tests.scenario_bindings.publication.uc_11_world import ExportWorld
from tests.support.export_fakes import FakeDestination
from tests.support.scenario_worlds import unknown_step

_LIFT_FLOW: Final = "V5"
"""The flow whose steps belong to ``LiftWorld``."""
_FLOWS_ON_A_FAKE_DRIVE: Final = frozenset({"E6"})
"""The flows whose drive fills up, which a fake drive does at the step that says so."""
_WAITS: Final = {
    "main": (
        "P1-SPLIT (#724) and P1-NAMES (#725), which write the rows of «hora no "
        "recuperable» and the people's names"
    ),
    "V1": (
        "P1-CLIPS (#726), which copies a clip without its sound, and the window's "
        "task (#491), which synchronises first"
    ),
    "V2": (
        "the window's task (#491), which synchronises with the cloud store before a "
        "package for publication"
    ),
    "V3": (
        "the task that writes the files for R (#209): no operation writes analysis "
        "input files to a destination yet"
    ),
    "E7": (
        "the window's task (#491) and the refusal of export_package (B2 of its contract): no "
        "export yet refuses a package for publication without the cloud store, so no last run "
        "holds CloudStoreUnreachable"
    ),
    "E8": "the deployment note: no column of the package writes it and no operation restricts it",
}
"""The task that each flow waits for, by the flow of the scenario's tag."""


@dataclass
class ExportScenario:
    """The world of one scenario: it performs the steps of a bound flow and pends any other."""

    world: ExportWorld

    @classmethod
    @contextmanager
    def open(
        cls,
        folder: Path,
        *,
        destination: Callable[[Staging], ExportDestinationPort] = FolderDestination,
    ) -> Iterator[Self]:
        """Open the three modules over one data folder, and close them at the end.

        Args:
            folder: A folder of the scenario's own.
            destination: Makes the destination from the staging folder; a folder of the disk by
                default.

        Yields:
            The world.
        """
        with ExportWorld.open(folder, destination=destination) as world:
            yield cls(world)

    def given(self, step: Step) -> None:
        """Arrange what a Given step states.

        Args:
            step: The step.
        """
        self._perform(step, lambda flow: flow.given)

    def when(self, step: Step) -> None:
        """Carry out the act of a When step through the service layer.

        Args:
            step: The step.
        """
        self._perform(step, lambda flow: flow.when)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading through queries only.

        Args:
            step: The step.

        Returns:
            True when it holds.
        """
        flow = self._flow(step)
        row = find(flow.then, step)
        if row is None:
            unknown_step("UC-11", step)
        found, read = row
        return read(self.world, found)

    def snapshot(self) -> bytes:
        """Digest the files of the three modules and what the world's fakes kept."""
        return hashlib.sha256(self.world.snapshot()).digest()

    def _perform(self, step: Step, kind: Callable[[Flow], Table[Action]]) -> None:
        flow = self._flow(step)
        row = find(kind(flow), step)
        if row is None:
            unknown_step("UC-11", step)
        found, act = row
        act(self.world, found)

    @staticmethod
    def _flow(step: Step) -> Flow:
        flow = FLOWS.get(step.flow)
        if flow is None:
            waits = _WAITS.get(step.flow, "the task that binds it")
            pytest.skip(f"{PENDING} UC-11 flow {step.flow} waits for {waits}")
        return flow


class UC11World:
    """The world of every flow of UC-11, which hands each step to the world of its flow.

    A world opens when the first step of its flow arrives, in a folder of its own, so a scenario
    pays only for the modules that its flow reads.
    """

    def __init__(self, folder: Path, stack: ExitStack) -> None:
        """Keep the folder and the stack that closes the worlds opened later.

        Args:
            folder: A folder of the scenario's own.
            stack: The stack that closes each world that the scenario opened.
        """
        self._folder = folder
        self._stack = stack
        self._export: ExportScenario | None = None
        self._lift: LiftWorld | None = None
        self._current: ExportScenario | LiftWorld | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Start with no world open, and close every world that the scenario opened at its end.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with ExitStack() as stack:
            yield cls(folder, stack)

    def _world_of(self, step: Step) -> "ExportScenario | LiftWorld":
        if step.flow == _LIFT_FLOW:
            if self._lift is None:
                self._lift = self._stack.enter_context(LiftWorld.open(self._subfolder("lift")))
            self._current = self._lift
        else:
            if self._export is None:
                # The flows whose drive fills up or stops cannot use a real folder (UC-11 E6).
                drive = (
                    FakeDestination if step.flow in _FLOWS_ON_A_FAKE_DRIVE else FolderDestination
                )
                opened = ExportScenario.open(self._subfolder("export"), destination=drive)
                self._export = self._stack.enter_context(opened)
            self._current = self._export
        return self._current

    def _subfolder(self, name: str) -> Path:
        folder = self._folder / name
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def given(self, step: Step) -> None:
        """Arrange what a Given step states, in the world of its flow.

        Args:
            step: The step.
        """
        self._world_of(step).given(step)

    def when(self, step: Step) -> None:
        """Carry out the act of a When step, in the world of its flow.

        Args:
            step: The step.
        """
        self._world_of(step).when(step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, in the world of its flow.

        Args:
            step: The step.

        Returns:
            True when it holds.
        """
        return self._world_of(step).then(step)

    def snapshot(self) -> bytes:
        """Digest the world of the flow that the last step belonged to; empty before any step."""
        return b"" if self._current is None else self._current.snapshot()


open_world = UC11World.open
__all__ = ["ExportScenario", "UC11World", "open_world"]
