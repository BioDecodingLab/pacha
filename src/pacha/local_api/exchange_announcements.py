"""Names the exchange to every window, so the pill reads its standing again (UC-10, D-1114).

The outbox calls the announcer when records enter it, and ``AnnouncedExchange`` calls it at the
start and at the end of each exchange. Every call follows work that is already done or about to
be done, so a name that fails to leave is only logged.
"""

import logging
from collections.abc import Callable
from typing import Final

from pacha.desktop_shell.changes import ListChanges, ShellList
from pacha.shared_kernel.dtos import RecordFileRef
from pacha.shared_kernel.enumerations import (
    FolderKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.exchange_sources import ExchangeRun

_LOG: Final = logging.getLogger(__name__)


def exchange_announcer(changes: ListChanges) -> Callable[[], None]:
    """Make the call that names the exchange to every window.

    Args:
        changes: Where the core names what changed.

    Returns:
        A call that names the exchange and never raises.
    """

    def announce() -> None:
        try:
            changes.announce(ShellList.EXCHANGE)
        # The records or the exchange stand, and an error raised here would report the act as
        # failed, so the window misses one reading at worst (D-1114).
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # A lost name must never fail the act.
            _LOG.warning("the window did not hear of the exchange: %s", type(failure).__name__)

    return announce


class AnnouncedExchange(ExchangeRun):
    """Runs the exchange of another ``ExchangeRun`` and names it at its start and at its end."""

    def __init__(self, exchange: ExchangeRun, announce: Callable[[], None]) -> None:
        """Keep the exchange that runs and the call that names it.

        Args:
            exchange: Does every exchange, bundle and removal.
            announce: Names the exchange to every window, and never raises.
        """
        self._exchange = exchange
        self._announce = announce

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Run one exchange, named at its start and, however it ends, at its end.

        Args:
            member: The person whose act started the exchange.
            trigger: What started the exchange.
            scope: Whether the exchange carries media too, or the records only.
        """
        self._announce()
        try:
            self._exchange.run(member, trigger, scope)
        finally:
            self._announce()

    def remove_misplaced_copy(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Remove a misplaced copy.

        The wrapper names nothing here, because the outbox names the exchange when the record of
        the removal enters it (D-1114).

        Args:
            coordinator: The coordinator whose computer removes the copy.
            misplaced_copy: The file that the copy's first line names.
            found_in: The folder that holds the copy.
        """
        self._exchange.remove_misplaced_copy(coordinator, misplaced_copy, found_in)

    def pack_bundles(self, coordinator: PersonId) -> None:
        """Pack the past weeks.

        The wrapper names nothing here, because the outbox names the exchange when the record of
        each bundle enters it (D-1114).

        Args:
            coordinator: The coordinator whose computer packs.
        """
        self._exchange.pack_bundles(coordinator)

    def packs_for(self, member: PersonId) -> bool:
        """Say whether this computer packs for the person, as the exchange says.

        Args:
            member: The person.

        Returns:
            The exchange's answer.
        """
        return self._exchange.packs_for(member)
