"""An act that PACHA takes back, in a world that holds no exchange of its own (UC-01 E6).

``take_back`` and ``take_back_from_outbox`` do to an act what an exchange does once it finds that
the act never reached the cloud store: the rows go first, and then whoever listens to the sends
hears it. Tests of the exchange itself lose the connection of a real one
(tests/unit/synchronisation/test_unsent_acts.py).
"""

from collections.abc import Callable
from dataclasses import dataclass

from pacha.shared_kernel.bus import NeverReached, RecordBus, WaitingRecord
from pacha.shared_kernel.services import RecordOutbox
from pacha.synchronisation.unsent_acts import drop_lines_taken_back
from tests.support.bus import Waiting


def take_back(waiting: Waiting, bus: RecordBus, act: Callable[[], None]) -> None:
    """Make an act and take it back, in a world that keeps its waiting records in a list.

    Args:
        waiting: The records that this computer made, which the bus reads as waiting.
        bus: The world's bus, on which the module's subscriber and its notes listen.
        act: Calls the service.
    """
    before = len(waiting.made)
    act()
    records = waiting.made[before:]
    assert records, "the act wrote no record, so nothing could go back"
    del waiting.made[before:]
    bus.take_back([WaitingRecord.stored(record) for record in records])
    bus.tell_taken_back({record.identifier: NeverReached(writes=None) for record in records})


@dataclass(frozen=True)
class RivalChanges:
    """Her change of an object that a colleague wrote last, and that colleague's next change of it.

    Attributes:
        read: Opens the object for her, as the screen does before she changes it.
        hers: Makes her change.
        theirs: Makes the colleague's next change.
        shown: Reads the part of the object that both changes write.
        before: The part before her change.
        after: The part as her change leaves it.
        refusal: The exception that the contract gives for a change by someone else.
    """

    read: Callable[[], object]
    hers: Callable[[], None]
    theirs: Callable[[], None]
    shown: Callable[[], object]
    before: object
    after: object
    refusal: type[Exception]

    def take_hers_back(self, waiting: Waiting, bus: RecordBus, *, reads_first: bool) -> None:
        """Let her make her change in vain, since PACHA takes it back.

        Args:
            waiting: The records that this computer made, which the bus reads as waiting.
            bus: The world's bus.
            reads_first: Whether she opened the object before she changed it.
        """
        if reads_first:
            self.read()
        take_back(waiting, bus, self.hers)
        assert self.shown() == self.before


def take_back_from_outbox(outbox: RecordOutbox, bus: RecordBus, act: Callable[[], None]) -> None:
    """Make an act and take it back, in a world that keeps the real outbox.

    Args:
        outbox: The outbox, which marks the act as one that needs the cloud store.
        bus: The world's bus, on which the module's subscriber and its notes listen.
        act: Calls the service.
    """
    with outbox.act_needing_store():
        act()
    taken = outbox.take_back(outbox.undecided_acts())
    assert taken.acts, "the act wrote no record, so nothing could go back"
    drop_lines_taken_back(outbox, bus)
    bus.tell_taken_back(
        {
            record.identifier: NeverReached(writes=None)
            for gone in taken.acts
            for record in gone.records
        }
    )


__all__ = ["RivalChanges", "take_back", "take_back_from_outbox"]
