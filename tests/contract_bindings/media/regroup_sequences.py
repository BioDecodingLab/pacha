"""The contract binding of regroup_sequences: a card of four photos, regrouped with 60 seconds.

The photos lie 10, 50 and 10 seconds apart, so 30 seconds made two sequences of two at the import
and 60 seconds makes one of four. For X1, an answer holds one of the two sequences.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.domain import Card
from pacha.shared_kernel.enumerations import CaptureMethod
from pacha.shared_kernel.identifiers import SequenceId
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst

CARD: Final = "/cards/CAM03_R4"
WIDER: Final = dt.timedelta(seconds=60)


class RegroupWorld:
    """A world with one imported card, read after the call through the module's own rows."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world; ``arrange`` imports the card."""
        self.world = world
        self.before: set[str] = set()

    def arrange(self, clause: Clause) -> Call:
        """Import the card; X1 lets an answer hold its first sequence."""
        world = self.world
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 50, 10]))
        world.import_card(CARD)
        # The coordinator acts after the import, so the act's record of each medium places it
        # later than the import's grouping did, which the medium's row follows (MI19).
        world.shell.later()
        self.before = {row.id for row in world.sequences()}
        if clause.identifier == "X1":
            world.hold("Answer", SequenceId(uuid.UUID(min(self.before))))
        return Call(
            world.service,
            {
                "coordinator": world.coordinator,
                "card": Card.id_of("CAM03_R4"),
                "grouping_interval": WIDER,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4 in the arranged state."""
        checks: dict[str, Callable[[], bool]] = {
            "P1": lambda: call.arguments["coordinator"] == self.world.coordinator,
            "P2": lambda: any(str(call.arguments["card"]) == c.id for c in self.world.cards()),
            "P3": lambda: dt.timedelta(0) < WIDER,
            "P4": lambda: all(
                m.capture_method == CaptureMethod.ACTIVITY_DETECTION.value
                for m in self.world.card_media()
            ),
        }
        return checks[precondition.identifier]()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q4 from the card, sequence and medium rows."""
        del call
        world = self.world
        media = world.card_media()
        after = {row.id for row in world.sequences()}
        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: world.cards()[0].grouping_interval == 60_000_000,
            "Q2": lambda: len(after) == 1 and not after & self.before,
            "Q3": lambda: {m.sequence for m in media} == after,
            "Q4": lambda: not after & self.before,
        }
        return result is None and checks[clause.identifier]()

    def snapshot(self) -> bytes:
        """Digest the module's file and the waiting records, leaving the list of tasks apart."""
        return self.world.snapshot(with_list=False)


@contextmanager
def open_world(folder: Path) -> Iterator[RegroupWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield RegroupWorld(world)
