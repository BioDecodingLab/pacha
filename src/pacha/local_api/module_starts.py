"""The starts of long work that the modules owe the running core, by the moment that calls them.

Each module's wiring may add starts, such as Media's erasure at PACHA's opening and its check of
the cloud store after a clock exchange. The core makes one registry for each composition of its
services and reads it once the composition is done, so the starts reach the core in its signature
and no wiring changes a list that every module shares (C10 of D-1066).
"""

from collections.abc import Callable, Mapping
from enum import Enum, auto
from types import MappingProxyType

type Start = Callable[[], object]
"""Starts one module's work; the core ignores what it answers."""


class StartMoment(Enum):
    """When the running core calls a module's start."""

    OPENING = auto()
    """Once PACHA is open and every subscriber has caught up (C52 of D-1079)."""

    ARRIVAL = auto()
    """After each exchange, once the bus handed the arrived records to the subscribers."""

    CALL = auto()
    """After each call of the window has returned. A start of this moment that finds nothing owed
    reads by index alone, since the next call waits behind it (D-1114)."""

    COMPLETED_EXCHANGE = auto()
    """After each exchange of the clock that completed, so the cloud store answers."""


class ModuleStarts:
    """Collects the starts that the wirings add while the core composes its services."""

    def __init__(self) -> None:
        """Begin with no start."""
        self._starts: dict[StartMoment, tuple[Start, ...]] = dict.fromkeys(StartMoment, ())

    def add(self, moment: StartMoment, start: Start) -> None:
        """Add a start of one module.

        Args:
            moment: When the core calls it.
            start: Starts the module's work. The core's thread runs it, so whatever waits for
                the network runs on a thread apart (D-1059).
        """
        self._starts[moment] = (*self._starts[moment], start)

    def made(self) -> Mapping[StartMoment, tuple[Start, ...]]:
        """Give the starts added so far.

        Returns:
            The starts of every moment, in the order of the wirings, which the core's
            composition keeps.
        """
        return MappingProxyType(dict(self._starts))
