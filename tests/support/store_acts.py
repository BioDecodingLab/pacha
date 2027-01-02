"""A computer of the exchange world whose acts wait for their send, as the core's do (UC-01 E6)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import NeverReached
from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.records import Record
from pacha.synchronisation.unsent_acts import ActSends
from tests.support.exchange_world import SHARED, Computer

_NO_ARGUMENTS: Final[Mapping[str, object]] = MappingProxyType({})


@dataclass
class Desk:
    """A person's computer with the part of the core that sends an act before its answer.

    Attributes:
        computer: The computer.
        sends: What the core asks after each call.
        told: What the local API heard of each act: why PACHA took it back, or None for an act
            that it kept.
    """

    computer: Computer
    sends: ActSends = field(init=False)
    told: list[NeverReached | None] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Join the sends to the computer's exchange, as the core does."""
        self.sends = ActSends(self.computer.outbox)
        self.computer.bus.listen_to_sends(self.sends)

    def save(
        self, operation: str, *records: Record, arguments: Mapping[str, object] = _NO_ARGUMENTS
    ) -> list[Record]:
        """Save the records of one call, as its service does.

        Args:
            operation: The catalog's name of the operation.
            *records: The records of the act.
            arguments: The call's arguments by parameter name, for an act whose fate depends on
                them.

        Returns:
            The records, in order.
        """
        self.sends.forget_last_act()
        with self.sends.act_of(operation, arguments):
            self.computer.outbox.append(*records)
            self.computer.bus.hand_on_waiting(records)
        return list(records)

    def send(self) -> None:
        """Run the exchange after the last call, and hold the answer of an act that needs it."""
        if not self.sends.owed:
            self._exchange()
            return
        send_held(self.sends, self._exchange, self.told.append)

    def waiting(self) -> list[Record]:
        """List the records that wait in the outbox, whether or not a file carries them."""
        return self.computer.outbox.records_for(SHARED)

    def _exchange(self) -> None:
        self.computer.synchronise(SynchronisationTrigger.URGENT_ACT)


def send_held(
    sends: ActSends, exchange: Callable[[], object], decided: Callable[[NeverReached | None], None]
) -> None:
    """Hold the last call's act, run its exchange and settle the act, as the core's thread does.

    Args:
        sends: The part of the core that holds the act.
        exchange: Runs the act's exchange.
        decided: Hears once why PACHA took the act back, or None for an act that it kept.
    """
    held = sends.hold(decided)
    assert held is not None, "the last call marked no act that needs the cloud store"
    try:
        exchange()
    finally:
        sends.settle(held)


__all__ = ["Desk", "send_held"]
