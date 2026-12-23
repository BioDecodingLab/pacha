"""The contract binding of list_backups_holding_field_answers (UC-43 E8).

A card is backed up onto one disk, and a coordinator blanks a field's answers after that run, so
the disk still holds them.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import RestoreScene, restore_scene_in

_FIELD: Final = ObservationFieldId(uuid.UUID(int=4308))


@dataclass
class BackupsHoldingBinding:
    """The state that the query reads: one disk that ran before the answers were blanked.

    Attributes:
        scene: The imported card on its disk.
    """

    scene: RestoreScene

    def arrange(self, clause: Clause) -> Call:
        """Back the card up, then blank the answers of a field a day later."""
        del clause  # Every clause of the query reads the same state.
        self.scene.back_up()
        world = self.scene.world
        world.queries.blanking_times[_FIELD] = world.shell.clock.now() + dt.timedelta(days=1)
        return Call(world.service, {"coordinator": world.coordinator, "field": _FIELD})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator or the blanking of the field's answers exists."""
        if precondition.identifier == "P1":
            return call.arguments["coordinator"] == self.scene.world.coordinator
        return call.arguments["field"] in self.scene.world.queries.blanking_times

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the result names the disk, which still holds the blanked answers."""
        del clause, call  # The query has one result clause.
        return result == ["Disco A"]

    def snapshot(self) -> bytes:
        """Digest what a query must leave alone."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[BackupsHoldingBinding]:
    """Open an imported card in a folder of the test's own."""
    with restore_scene_in(folder) as scene:
        yield BackupsHoldingBinding(scene)
