"""The scenario binding of UC-05, Hand back a batch.

Five worlds run, each in a folder of its own, and each wires the real service, outbox, bus and
subscriber over a file, and plays the cloud store, which receives each record that the people sign
(tests/acceptance/steps/scenario.py):

- The main flow and E3, in ``HandBackMain``: an annotator hands back a batch for lack of time, and
  the preview and the result read her answers, her open sequence and the sequences she set aside;
  in E3 another reason needs its note.
- V1, in ``HandBackOffline``: the hand-back waits for the connection, and PACHA records nothing.
- V3, in ``HandBackWithdrawn``: she withdraws the hand-back and finishes the open sequence first.
- V4, in ``HandBackWorld``: PACHA hands back a specialist's review batch at her time limit. Its
  third Given has the specialist answer doubtful fields of a review batch, and this world does not
  arrange those answers, so V4 reports pending at that step.
- V2, V5 and E2, in ``HandBackOthers``: experts hand back review batches, a media problem holds an
  annotation batch, and a hand-back meets an assignment that closed another way. V5 reports pending
  at the hold, which no merged operation writes.

E1 waits for the summary of an annotator's answers (task Q-A6, #161).
"""

import datetime as dt
import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import database_digest
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation.hand_back_flows import HandBackMain
from tests.scenario_bindings.annotation.hand_back_offline import HandBackOffline
from tests.scenario_bindings.annotation.hand_back_others import HandBackOthers
from tests.scenario_bindings.annotation.hand_back_withdraw import HandBackWithdrawn
from tests.support.annotation import PartitionWorld
from tests.support.take import Scene

_NAMED: Final = re.compile(
    r"(?P<coordinator>\w+) named specialist \"(?P<name>\w+)\", a specialist in birds,"
    r" on the birds review batch, with (?P<days>\d+) days"
)
_HOLDS: Final = re.compile(r"the batch holds (?P<fields>\d+) doubtful fields")
_WAITING: Final = {
    "answered 5 of them and then travelled": (
        "the specialist's 5 answers on the review batch, which this world does not record yet"
    ),
}
"""The Given steps that need answers on a review batch, with what they wait for."""


_OTHERS: Final = frozenset({"V2", "V5", "E2"})
_WAITS: Final = {
    "E1": "get_answer_summary and list_person_answers of task Q-A6 (#161)",
}
_NOT_WRITTEN: Final = "its world is not written"


@dataclass
class HandBackWorld:
    """A world for the flow of UC-05 in which PACHA hands back at a specialist's time limit.

    Attributes:
        scene: The wired module with the people it made.
        naming: The coordinator, the specialist and her days, until the batch's step cuts it.
    """

    scene: Scene
    naming: tuple[str, str, int] | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(Scene(world))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        text = step.text
        waits = next((needed for end, needed in _WAITING.items() if text.endswith(end)), None)
        if waits is not None:
            pytest.skip(f"{PENDING} UC-05 flow {step.flow} waits for {waits}")
        if text == "an organisation with the default consensus rule":
            return  # A hand-back reads no rule, so the founding's rows add nothing here.
        if (named := re.fullmatch(r'coordinator "(?P<name>\w+)" is identified', text)) is not None:
            self.scene.person(named["name"], Role.COORDINATOR)
        elif (naming := _NAMED.fullmatch(text)) is not None:
            self.naming = (naming["coordinator"], naming["name"], int(naming["days"]))
        elif (holds := _HOLDS.fullmatch(text)) is not None and self.naming is not None:
            self._name_specialist(*self.naming, fields=int(holds["fields"]))
        else:
            self._unknown(step)

    def _name_specialist(self, coordinator: str, name: str, days: int, *, fields: int) -> None:
        # The coordinator names her once the batch's doubtful fields are known, and the cloud
        # store lands the naming.
        specialist = self.scene.person(name, Role.SPECIALIST)
        offer = self.scene.review_batch(doubts=fields)
        named = NamedPerson(person=specialist, time_limit=dt.timedelta(days=days))
        self.world.service.assign_batch(
            self.scene.people[coordinator],
            {BatchNaming(batch=offer.batch, people=frozenset({named}))},
        )
        self.world.arrive(*self.scene.written())

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self._unknown(step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return self._unknown(step)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        kept = (
            database_digest(self.world.own.connection),
            len(self.world.outbox.appended),
            len(self.world.history.arrivals),
        )
        return hashlib.sha256(repr(kept).encode()).digest()

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-05 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)


type _FlowWorld = (
    HandBackMain | HandBackOffline | HandBackWithdrawn | HandBackWorld | HandBackOthers
)
"""The world of one flow, which performs that flow's steps."""


@dataclass
class HandBackWorlds:
    """The worlds of the flows that run, each in a folder of its own.

    Attributes:
        main: The world of the main flow.
        offline: The world of V1.
        withdrawn: The world of V3.
        time_limit: The world of V4.
        others: The world of V2, V5 and E2.
    """

    main: HandBackMain
    offline: HandBackOffline
    withdrawn: HandBackWithdrawn
    time_limit: HandBackWorld
    others: HandBackOthers

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open the worlds, and close their files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The worlds.
        """
        for name in ("main", "v1", "v3", "v4", "others"):
            (folder / name).mkdir()
        with (
            HandBackMain.open(folder / "main") as main,
            HandBackOffline.open(folder / "v1") as offline,
            HandBackMain.open(folder / "v3") as held,
            HandBackWorld.open(folder / "v4") as time_limit,
            PartitionWorld.open(folder / "others") as world,
        ):
            yield cls(main, offline, HandBackWithdrawn(held), time_limit, HandBackOthers(world))

    def _world(self, step: Step) -> _FlowWorld:
        if step.flow in _WAITS:
            pytest.skip(f"{PENDING} UC-05 flow {step.flow} waits for {_WAITS[step.flow]}")
        if step.flow in _OTHERS:
            return self.others
        worlds: dict[str, _FlowWorld] = {
            "main": self.main,
            "V1": self.offline,
            "V3": self.withdrawn,
            "V4": self.time_limit,
            "E3": self.main,
        }
        if step.flow not in worlds:
            pytest.skip(f"{PENDING} UC-05 flow {step.flow}: {_NOT_WRITTEN}")
        return worlds[step.flow]

    def given(self, step: Step) -> None:
        """Build the state that a Given step states, in the world of the step's flow.

        Args:
            step: The step to arrange.
        """
        self._world(step).given(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, in the world of the step's flow.

        Args:
            step: The step to perform.
        """
        self._world(step).when(step)

    def then(self, step: Step) -> bool:
        """Tell whether a Then step holds, in the world of the step's flow.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return self._world(step).then(step)

    def snapshot(self) -> bytes:
        """Digest the state of every world."""
        return hashlib.sha256(
            self.main.snapshot()
            + self.offline.snapshot()
            + self.withdrawn.snapshot()
            + self.time_limit.snapshot()
            + self.others.snapshot()
        ).digest()


open_world = HandBackWorlds.open
__all__ = ["HandBackWorld", "HandBackWorlds", "open_world"]
