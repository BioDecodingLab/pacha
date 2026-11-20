"""The contract binding of move_media: one card moves whole and one card splits.

Card CAM03_R4 holds two photos 10 seconds apart, one sequence, and both move, so the card moves
with them to the visit that took it out in the other deployment. Card CAM03_R5 holds three photos
10 seconds apart, one sequence, and only its last photo moves: the two that stay make one
sequence in the first deployment, and the one that moves makes its own in the other.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.domain import Card
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, VisitId
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_world import DEPLOYMENT, FIRST_PHOTO, RETRIEVAL, MediaWorld, burst

WHOLE: Final = "/cards/CAM03_R4"
SPLIT: Final = "/cards/CAM03_R5"
TARGET: Final = DeploymentId(uuid.UUID(int=32))
TARGET_VISIT: Final = VisitId(uuid.UUID(int=52))


class MoveWorld:
    """A world with two imported cards, read after the call through the module's own rows."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world; ``arrange`` imports the cards."""
        self.world = world
        self.before: set[str] = set()
        self.selected: set[str] = set()

    def arrange(self, clause: Clause) -> Call:
        """Import both cards and select CAM03_R4's photos and CAM03_R5's last one."""
        del clause  # One state serves every clause of the contract.
        world = self.world
        world.source.add_card(WHOLE, burst(FIRST_PHOTO, [10]))
        world.source.add_card(SPLIT, burst(FIRST_PHOTO, [10, 10]))
        world.import_card(WHOLE)
        world.import_card(SPLIT)
        # The coordinator acts after the import, so the act's record of each medium places it
        # later than the import's grouping did, which the medium's row follows (MI19).
        world.shell.later()
        world.reads.taking[TARGET, Card.id_of("CAM03_R4")] = TARGET_VISIT
        self.before = {row.id for row in world.sequences()}
        split = str(Card.id_of("CAM03_R5"))
        self.selected = {
            m.id for m in world.card_media() if m.card != split or m.file_name == "IMG_0003.JPG"
        }
        media = {MediaId(uuid.UUID(identifier)) for identifier in self.selected}
        return Call(
            world.service,
            {"coordinator": world.coordinator, "media": media, "deployment": TARGET},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4 in the arranged state."""
        rows = {m.id: m for m in self.world.card_media()}
        selection = call.arguments["media"]
        assert isinstance(selection, set)  # arrange gives the media as a set.
        named = {str(medium) for medium in selection}
        checks: dict[str, Callable[[], bool]] = {
            "P1": lambda: call.arguments["coordinator"] == self.world.coordinator,
            "P2": lambda: named <= set(rows),
            "P3": lambda: (TARGET, Card.id_of("CAM03_R4")) in self.world.reads.taking,
            "P4": lambda: all(rows[i].deployment != str(TARGET) for i in named),
        }
        return checks[precondition.identifier]()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q6 from the card, sequence and medium rows."""
        del call
        world = self.world
        media = {(m.card, m.file_name): m for m in world.card_media()}
        whole, split = str(Card.id_of("CAM03_R4")), str(Card.id_of("CAM03_R5"))
        cards = {c.id: c for c in world.cards()}
        after = {row.id for row in world.sequences()}
        stays = {media[split, "IMG_0001.JPG"].sequence, media[split, "IMG_0002.JPG"].sequence}
        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: all(
                m.deployment == str(TARGET if m.id in self.selected else DEPLOYMENT)
                for m in media.values()
            ),
            "Q2": lambda: len(after) == 3 and not after & self.before,
            "Q3": lambda: (
                len(stays) == 1
                and media[split, "IMG_0003.JPG"].sequence not in stays
                and media[whole, "IMG_0001.JPG"].sequence == media[whole, "IMG_0002.JPG"].sequence
                and {m.sequence for m in media.values()} == after
            ),
            "Q4": lambda: not after & self.before,
            "Q5": lambda: (
                cards[whole].deployment == str(TARGET)
                and cards[split].deployment == str(DEPLOYMENT)
            ),
            "Q6": lambda: (
                cards[whole].taken_out_at == str(TARGET_VISIT)
                and cards[split].taken_out_at == str(RETRIEVAL)
            ),
        }
        return result is None and checks[clause.identifier]()

    def snapshot(self) -> bytes:
        """Digest the module's file and the waiting records, leaving the list of tasks apart."""
        return self.world.snapshot(with_list=False)


@contextmanager
def open_world(folder: Path) -> Iterator[MoveWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield MoveWorld(world)
