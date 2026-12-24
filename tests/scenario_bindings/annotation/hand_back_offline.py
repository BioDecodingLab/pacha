"""The world of UC-05 V1, in which an annotator hands back a batch without a connection.

The enforcement point of the local API refuses the hand-back before it reaches Annotation's
service (CE-4). The harness asks each step to call the operation that its row names
(tests/acceptance/steps/scenario.py), so a second computer whose store answers makes the same
hand-back at that step. There it goes through, which shows that the silent store alone stops hers.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NoReturn, Self

from pacha.shared_kernel.enumerations import AssignmentKind
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.hand_back_flows import HandBackMain
from tests.support.store_connection import StoreConnection

_ANSWERED: Final = 31
"""The answers that the world gives Nora, as in the main flow, since V1 states no number."""
_OPEN, _FIRST_ASIDE, _SECOND_ASIDE = 20, 6, 11
"""The places, from 0, of the open sequence and of the two set aside, as in the main flow."""


@dataclass
class HandBackOffline:
    """Nora's computer, whose connection drops, and a second one that keeps its connection.

    Attributes:
        nora: Nora's computer.
        online: The computer whose store answers, with the same batch and the same answers.
        connection: The connection of Nora's computer.
        needs_store: Whether the point refused her hand-back because the store does not answer.
        written: How many records her outbox held before she confirmed the hand-back.
    """

    nora: HandBackMain
    online: HandBackMain
    connection: StoreConnection
    needs_store: bool = False
    written: int = 0

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open both computers in a folder, and close their files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with (
            HandBackMain.open(folder / "nora") as nora,
            HandBackMain.open(folder / "online") as online,
        ):
            yield cls(nora, online, StoreConnection(nora.world.folder, nora.world.people))

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        match step.text:
            case "an organisation with the default consensus rule" | (
                'coordinator "Alma" is identified'
            ):
                return  # The hand-back reads neither the rule nor the coordinator.
            case 'annotator "Nora" holds batch "KUY26-0518-3c9e"':
                for computer in (self.nora, self.online):
                    computer.given(step)
                    computer.answer_and_set_aside(_OPEN, _FIRST_ASIDE, _SECOND_ASIDE)
            case "on Friday Nora is at a field station with no internet":
                self.connection.drop()
            case _:
                self._unknown(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states.

        Args:
            step: The step to perform.
        """
        match step.text:
            case "Nora asks to hand back the batch":
                assert not self._refused("get_hand_back_preview")
                self.nora.ask()
            case 'Nora gives the reason "no time" and confirms':
                self.written = len(self.nora.world.outbox.appended)
                self.needs_store = self._refused("hand_back_assignment")
                self.online.hand_back()
            case "Nora is back online on Monday and hands the batch back":
                self.connection.restore()
                assert not self._refused("hand_back_assignment")
                self.nora.ask()
                self.nora.hand_back()
            case _:
                self._unknown(step)

    def _refused(self, operation: str) -> bool:
        return self.connection.refuses(operation, self.nora.scene.holder)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        checks: dict[str, Callable[[], bool]] = {
            "PACHA shows what the hand-back keeps and loses": self._keeps_and_loses,
            "PACHA says that a hand-back needs a connection": (
                lambda: self.needs_store and self.online.closed_as_handed_back()
            ),
            "no hand-back is recorded, and the batch stays with Nora": self._stays_with_nora,
            "the assignment of Nora closes as Handed back": self.nora.closed_as_handed_back,
        }
        check = checks.get(step.text)
        return self._unknown(step) if check is None else check()

    def _keeps_and_loses(self) -> bool:
        shown, sequences = self.nora.preview, self.nora.scene.act.offer.sequences
        return (
            shown is not None
            and shown.answered == _ANSWERED
            and shown.open_sequence == sequences[_OPEN]
            and shown.set_aside == (sequences[_FIRST_ASIDE], sequences[_SECOND_ASIDE])
        )

    def _stays_with_nora(self) -> bool:
        world, holder = self.nora.world, self.nora.scene.holder
        held = world.service.get_open_assignment(holder, AssignmentKind.ANNOTATION)
        return (
            len(world.outbox.appended) == self.written
            and not world.rows("SELECT 1 FROM hand_back")
            and held is not None
            and held.assignment == self.nora.scene.assignment
        )

    def snapshot(self) -> bytes:
        """Digest the state of both computers."""
        return self.nora.snapshot() + self.online.snapshot()

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-05 V1 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)


__all__ = ["HandBackOffline"]
