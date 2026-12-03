"""The Synchronisation service that each automatic exchange runs on.

The core in ``core.py`` composes its services again once a founding makes this computer's key
(D-580), so the automatic exchanges reach Synchronisation and membership through this class.
"""

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, cast

from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId

if TYPE_CHECKING:
    from pacha.synchronisation.service import Synchronisation


class SynchronisationInForce:
    """Runs each automatic exchange through the Synchronisation service in force.

    A founding makes this computer's key, and the core then composes its services again (D-580),
    so the automatic exchanges ask the core for the service at each exchange instead of keeping
    the first one.
    """

    def __init__(self, services: Callable[[], Mapping[Module, object]]) -> None:
        """Keep the core's reading of its services in force.

        Args:
            services: Gives the service of each module in the composition in force.
        """
        self._services = services

    def synchronise(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Run one exchange on the service of the composition in force.

        Args:
            member: The person who sees the exchange in her list of background work.
            trigger: What started the exchange.
            scope: Whether the exchange carries media too, or the records only.
        """
        service = cast("Synchronisation", self._services()[Module.SYNCHRONISATION])
        service.synchronise(member, trigger, scope)
