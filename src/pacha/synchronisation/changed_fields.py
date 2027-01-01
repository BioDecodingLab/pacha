"""The fields that the exchanges changed, as Synchronisation and membership reads them (D-1038).

Annotation owns the states of the fields, and another module reads them only through the owner's
read-only view (D-1057). The module names its one question behind a protocol of its own, so that a
test plugs in a fake (C12 of D-1066). The kernel's ``FieldView`` answers it.
"""

from collections.abc import Collection
from collections.abc import Set as AbstractSet
from typing import Protocol

from pacha.shared_kernel.dtos import FieldStateChange
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import ExchangeLog


class FieldsOfAnExchange(Protocol):
    """Lists the fields that the report of an exchange shows as changed."""

    def changed_by(
        self, exchanges: Collection[ExchangeLog], reader: PersonId, roles: AbstractSet[Role]
    ) -> list[FieldStateChange]:
        """List the fields whose state differs before the first exchange and after the last.

        Steps that call it: get_exchange_report 3.

        Args:
            exchanges: The exchanges that the report covers, which follow one another.
            reader: The person who reads the report.
            roles: The roles that she holds now.

        Returns:
            Each changed field that she may read, with its state now. A sequence that she still
            has to answer or to review shows her no Final value (D-955, D-1018).
        """
