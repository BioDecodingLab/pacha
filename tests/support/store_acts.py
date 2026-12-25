"""A computer of the exchange world whose acts wait for their send, as the core's do (UC-01 E6)."""

from dataclasses import dataclass, field

from pacha.shared_kernel.bus import NeverReached
from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.records import Record
from pacha.synchronisation.unsent_acts import ActSends
from tests.support.exchange_world import SHARED, Computer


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
        self.sends = ActSends(self.computer.outbox, self._exchange)
        self.computer.bus.listen_to_sends(self.sends)

    def save(self, operation: str, *records: Record) -> list[Record]:
        """Save the records of one call, as its service does.

        Args:
            operation: The catalog's name of the operation.
            *records: The records of the act.

        Returns:
            The records, in order.
        """
        with self.sends.act_of(operation, {}):
            self.computer.outbox.append(*records)
            self.computer.bus.hand_on_waiting(records)
        return list(records)

    def send(self) -> None:
        """Run the send that the local API waits for."""
        self.sends.send(self.told.append)

    def waiting(self) -> list[Record]:
        """List the records that wait in the outbox, whether or not a file carries them."""
        return self.computer.outbox.records_for(SHARED)

    def _exchange(self) -> bool:
        self.computer.synchronise(SynchronisationTrigger.URGENT_ACT)
        return True


__all__ = ["Desk"]
