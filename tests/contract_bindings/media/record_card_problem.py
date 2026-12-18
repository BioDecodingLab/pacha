"""The contract binding of record_card_problem: a second card of a deployment was lost."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media.tables import CardFailureRow, CardMediumRow, CardRow
from pacha.shared_kernel.enumerations import CardProblem
from tests.contract_bindings.media.repair_scene import open_scene
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import RestoreScene

REASON = "se perdió en el camino"
"""The reason that the coordinator gives."""


class LostCardWorld:
    """A world with a card that holds no media."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Record the card that holds no media, then give the call."""
        del clause
        card = self.scene.know_empty_card("ST09_R1")
        world = self.scene.world
        return Call(
            world.service,
            {
                "coordinator": world.coordinator,
                "card": card.id,
                "problem": CardProblem.LOST,
                "reason": REASON,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3: the coordinator, the card, and a card with no media and no failure."""
        world = self.scene.world
        card = str(call.arguments["card"])
        with world.own.bound():
            known = CardRow.select().where(CardRow.id == card).exists()
            media = CardMediumRow.select().where(CardMediumRow.card == card).exists()
            failed = CardFailureRow.select().where(CardFailureRow.card == card).exists()
        return {
            "P1": call.arguments["coordinator"] == world.coordinator,
            "P2": known,
            "P3": not media and not failed,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q4: a failure of the card's own, with its kind and its reason."""
        card = str(call.arguments["card"])
        with self.scene.world.own.bound():
            rows = list(CardFailureRow.select().where(CardFailureRow.card == card))
        row = rows[0] if len(rows) == 1 else None
        return (
            result is None
            and row is not None
            and {
                "Q1": True,
                "Q2": row.kind == CardProblem.LOST.value,
                "Q3": row.reason == REASON,
                "Q4": row.card == card,
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[LostCardWorld]:
    """Open a world in the folder."""
    with open_scene(folder) as scene:
        yield LostCardWorld(scene)
