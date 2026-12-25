"""The composed core hands back a specialist's assignment once her time limit has passed.

The specialist's review batch comes from the scene of UC-05 (tests/support/closings.py), written
into the data folder before the core opens it. This computer's key belongs to the coordinator in
Synchronisation's file, so PACHA's hand-back names her, as in a running PACHA (D-580). The clock's
tick calls the core's hand-back after each exchange that completed, and
tests/unit/local_api/test_core_thread.py checks that order (UC-05 V4.1).
"""

import datetime as dt
import json
from contextlib import closing
from dataclasses import dataclass
from typing import Final

import pytest

from pacha.annotation.adapters import ExpertsInForceView
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, KernelPorts
from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.shared_kernel.enumerations import StoreWrites
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, TrustedClock
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.bus import History, Waiting
from tests.support.clock import FakeClock
from tests.support.closings import TIME_LIMIT, ClosingScene
from tests.support.module_files import ModuleFiles

_SECOND: Final = dt.timedelta(seconds=1)


@dataclass(frozen=True)
class _Overdue:
    """A specialist's assignment on a review batch, written into the data folder.

    Attributes:
        assignment: Her assignment.
        coordinator: The coordinator whose computer this is.
        limit: The last instant of her time limit.
        history: The records that arrived while the scene was written, which the core reads.
    """

    assignment: AssignmentId
    coordinator: PersonId
    limit: dt.datetime
    history: History


def _overdue_scene(module_files: ModuleFiles) -> _Overdue:
    """Name a specialist on a review batch with a limit, and give this computer's key a person.

    The core reads the scene's history and its rule reads the experts through the people view,
    as the world's does, so the core's start keeps the world's rows (D-1091, C13 of D-1066).
    """
    module_files.create(Module.SYNCHRONISATION)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    with PartitionWorld.open(module_files.folder, experts=ExpertsInForceView(people)) as world:
        scene = ClosingScene.open(world)
        overdue = _Overdue(
            scene.assignment, scene.coordinator, scene.issued_at + TIME_LIMIT, world.history
        )
    module_files.arrange(
        Module.SYNCHRONISATION,
        "computer_key",
        {"computer_key": KEY, "person": overdue.coordinator},
    )
    return overdue


def _hand_back_with(
    module_files: ModuleFiles, overdue: _Overdue, clock: TrustedClock
) -> list[dict[str, object]]:
    """Open the core over the data folder with a clock, hand back, and read the hand-backs."""
    history = overdue.history
    ports = KernelPorts(history, Waiting(history), OneFolder(SHARED_FOLDER), clock, KEY)
    with closing(Core.open(module_files.folder, ports, ChangeFeed())) as core:
        core.hand_back_overdue_assignments()
    outbox = module_files.folder / OUTBOX_FILE
    with closing(open_file(outbox, read_only=True)) as connection:
        lines = connection.execute("SELECT line FROM outbox_records ORDER BY position")
        records = [json.loads(line) for (line,) in lines]
    return [record for record in records if record["type"] == "HandBack"]


def test_the_core_hands_back_an_overdue_assignment_at_the_trusted_time(
    module_files: ModuleFiles,
) -> None:
    overdue = _overdue_scene(module_files)
    clock = FakeClock()
    clock.advance(overdue.limit + _SECOND - clock.now())

    [record] = _hand_back_with(module_files, overdue, clock)

    body = record["body"]
    assert isinstance(body, dict)
    assert record["author"] == str(overdue.coordinator)
    assert dt.datetime.fromisoformat(body.pop("closed_at")) == clock.now()
    assert body == {
        "assignment": str(overdue.assignment),
        "reason": "her time ran out",
        "note": None,
    }


@pytest.mark.parametrize("past", [dt.timedelta(0), None], ids=["at-the-limit", "no-trusted-time"])
def test_the_core_hands_back_nothing_before_the_limit_passes_or_without_a_trusted_time(
    module_files: ModuleFiles, past: dt.timedelta | None
) -> None:
    overdue = _overdue_scene(module_files)
    clock: TrustedClock = NoTrustedTime()
    if past is not None:
        fake = FakeClock()
        fake.advance(overdue.limit + past - fake.now())
        clock = fake

    assert _hand_back_with(module_files, overdue, clock) == []


@pytest.mark.parametrize(
    "writes", [StoreWrites.RESERVE_ONLY, StoreWrites.FULL, StoreWrites.REFUSED]
)
def test_the_core_hands_back_nothing_while_the_store_takes_no_such_write(
    module_files: ModuleFiles, writes: StoreWrites
) -> None:
    # The enforcement point refuses PACHA's hand-back as it refuses a person's (D-594, CE-4).
    overdue = _overdue_scene(module_files)
    module_files.arrange(
        Module.SYNCHRONISATION,
        "store_room",
        {"id": 1, "writes": writes, "writes_since": overdue.limit},
    )
    clock = FakeClock()
    clock.advance(overdue.limit + _SECOND - clock.now())

    assert _hand_back_with(module_files, overdue, clock) == []
