"""The subscriber of the Desktop shell, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import DerivedRows, HandlerFactory, Subscriber
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.values import ArrivalKey

# The map from record type to the maker of its handler. A new reaction is one handler class,
# one line here and its rows in REBUILT (C13 of D-1066). The reaction receives only the records
# that arrive after the update that adds it, unless that update changes the module's tables:
# the update then replaces the file, and the subscriber replays every record (S2 of D-1061).
HANDLERS: Final[Mapping[str, HandlerFactory[OwnFile]]] = MappingProxyType({})

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, the subscriber clears these rows and replays every arrived
# record, and every other row stays (pacha.shared_kernel.bus). The shell's own operations set a
# task's state and a notice's read mark without a record, so those changes must live outside
# these rows, which a replay rebuilds from records alone (D-1059).
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType({})


class DesktopShellSubscriber:
    """Reacts to the records that the Desktop shell subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in
    the module's own file. It catches up from the record files at every start and handles a
    record twice without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of
    each record type that the module owns (D-1093).

    Attributes:
        subscriber: The shared kernel's subscriber, which the bus calls.
    """

    def __init__(self, own: OwnFile) -> None:
        """Read the checkpoint and make the handlers of ``HANDLERS`` over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self.subscriber: Final = Subscriber.over(Module.DESKTOP_SHELL, own, HANDLERS, REBUILT)

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
