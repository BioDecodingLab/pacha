"""One computer's connection to the cloud store, which a scenario drops and restores (CE-4).

The local API asks its enforcement point before it calls a service, and the point refuses an act
that needs the store while the store does not answer. A scenario calls the service itself, so
``StoreConnection`` asks the core's own point before the act. The point reads Synchronisation and
membership's file, where a dropped connection leaves the same finding as an exchange that met it.
"""

from dataclasses import dataclass
from pathlib import Path

from pacha.local_api.enforcement import (
    EnforcementPoint,
    LoggedRefusals,
    RolesInForce,
    ThisComputersStore,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import OwnerFile, StoreRoomView
from pacha.synchronisation.ports import CloudStoreUnreachableError
from pacha.synchronisation.role_matrix import ROLE_MATRIX
from pacha.synchronisation.store_silence import StoreSilence
from pacha.synchronisation.tables import open_own_file
from tests.support.annotation import KEY


@dataclass(frozen=True)
class StoreConnection:
    """The connection of one computer, over a data folder of the scenario's own.

    Attributes:
        folder: The computer's data folder.
        roles: The roles in force of the people who act there.
    """

    folder: Path
    roles: RolesInForce

    def drop(self) -> None:
        """Let the last exchange find that the store does not answer."""
        self._keep(silent=True)

    def restore(self) -> None:
        """Let an exchange reach the store again."""
        self._keep(silent=False)

    def _keep(self, *, silent: bool) -> None:
        with open_own_file(self.folder) as own:
            StoreSilence(own, KEY).keep(silent=silent)

    def refuses(self, operation: str, actor: PersonId) -> bool:
        """Tell whether the point refuses an act because the store does not answer.

        Args:
            operation: The catalog's name of the operation.
            actor: The person who acts.

        Returns:
            True when it refuses; False when it lets the act reach its service.
        """
        room = StoreRoomView(OwnerFile.of(self.folder, Module.SYNCHRONISATION))
        store = ThisComputersStore(room, lambda: KEY)
        point = EnforcementPoint(ROLE_MATRIX, self.roles, LoggedRefusals(), store)
        try:
            point.admit(operation, actor)
        except CloudStoreUnreachableError:
            return True
        return False


__all__ = ["StoreConnection"]
