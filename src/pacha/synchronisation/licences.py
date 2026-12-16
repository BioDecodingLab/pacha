"""The organisation's default licences, which Publication's licence record sets (UC-11 V4).

A coordinator sets the two licences that every later export starts with, one for the data and one
for the media. Publication and analysis writes the act as a «LicenceRecord», and this module sets
both licences in the organisation's row, since only this module writes the organisation (D-1057).
The licences change once the record arrives and counts, as the contract's subscriber row says, so
a record that waits during an outage or that the arrival check refuses changes nothing (D-370).
The bus hands arrived records in arrival order, which every computer shares, so the record that
arrived last gives the licences on every computer and after every replay (D-694, D-1091).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import AnyHandlerFactory
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation import records
from pacha.synchronisation.store import MembershipRows

# Synchronisation may not import Publication (C14 of D-1066), so it names Publication's record
# type, its version and the fields of its body by the texts that the record carries.
LICENCE_RECORD: Final = "LicenceRecord"
"""The type of Publication's record of the organisation's default licences."""

_READ_VERSION: Final = 1
"""The only version of the licence record so far; an older one would get an adapter (D-1093)."""


class _LicenceBody(FrozenModel):
    """The body of a licence record, as this module reads it.

    Attributes:
        default_data_licence: The licence of the data, or None for none.
        default_media_licence: The licence of the media files, or None for none.
    """

    default_data_licence: str | None
    default_media_licence: str | None


class LicenceHandler:
    """Sets the organisation's default licences from each licence record that counts."""

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Set both licences of a record that arrived and counts; a repeat sets the same.

        A body that does not read sets nothing, since a handler that raised would hold every
        later record of the subscriber back for good.

        Args:
            record: The licence record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if arrival is None or record.verdict is not Verdict.COUNTS:
            return
        if record.version != _READ_VERSION:
            return
        try:
            body = records.read_body(_LicenceBody, record)
        except ValueError:  # Pydantic's ValidationError is a ValueError.
            return
        MembershipRows(self._own.connection).put_default_licences(
            body.default_data_licence, body.default_media_licence
        )


HANDLERS: Final[Mapping[str, AnyHandlerFactory[OwnFile]]] = MappingProxyType(
    {LICENCE_RECORD: LicenceHandler}
)
"""The handler of Publication's licence record."""
