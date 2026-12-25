"""What a person's row holds before any record gives it a value (D-370, D-770).

The handler of the ``Person`` record starts a new row with these values. A replay resets the
row to them, so the two always agree (C52 of D-1079).
"""

import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.enumerations import InterfaceLanguage, PersonStatus
from pacha.shared_kernel.files import ColumnValue, to_column
from pacha.shared_kernel.identifiers import OrganisationId

PERSON_DEFAULTS: Final[Mapping[str, ColumnValue]] = MappingProxyType(
    {
        "display_name": None,
        "status": to_column(PersonStatus.ACTIVE),
        "anonymised": to_column(value=False),
        # Q4 of the contracts starts a language as the computer's when it is Spanish or English
        # and as English otherwise, so a record that names none starts English.
        "language": to_column(InterfaceLanguage.ENGLISH),
        "specialties": to_column(frozenset()),
        # No organisation has this identifier, and every record of a person names hers.
        "organisation": to_column(OrganisationId(uuid.UUID(int=0))),
    }
)
"""The columns of a person that records give, each with its value before any record gives one.

Her full name and contact stay out, since no record carries them (D-770)."""

ALWAYS_GIVEN: Final = "organisation"
"""The column that every record of a person fills. Once a replay handed every record, a row that
still holds its default is that of a person whom no record gives, such as one whom only a refused
record named."""
