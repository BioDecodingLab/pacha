"""The records that Publication and analysis writes, and the body of each type.

A command never writes the organisation's rows itself. It appends its record to the outbox, and
the module that owns the rows applies the record when the bus hands it over, on the author's
computer and on every other (D-1056, D-1057). Synchronisation and membership owns the
organisation, so it sets the default licences from the licence record; it reads the body by the
names of its fields and never imports this file (C14 of D-1066).
"""

import enum
import json
from typing import Final

from pydantic import JsonValue

from pacha.publication.domain import LicenceRecord
from pacha.shared_kernel.frozen import FrozenModel

RECORD_VERSION: Final = 1
"""The version of every record type that this module writes. A change of a body raises it, and
each reader keeps one adapter for each older version (D-1093)."""


class RecordType(enum.StrEnum):
    """The record types that Publication and analysis writes."""

    LICENCE = "LicenceRecord"


class LicenceBody(FrozenModel):
    """The body of a LicenceRecord: the two licences that every later export starts with.

    Attributes:
        default_data_licence: The licence of the data, such as «CC BY 4.0»; empty while the
            organisation has set none (C20 of the conceptual model).
        default_media_licence: The licence of the media files, such as «CC BY-NC 4.0»; empty
            while the organisation has set none.
    """

    default_data_licence: str | None
    default_media_licence: str | None


def licence_body(licence: LicenceRecord) -> dict[str, JsonValue]:
    """Give a licence record's body as the JSON values that the record carries.

    Args:
        licence: The licence record.

    Returns:
        The body, with both licences.
    """
    body = LicenceBody(
        default_data_licence=licence.default_data_licence,
        default_media_licence=licence.default_media_licence,
    )
    plain: dict[str, JsonValue] = json.loads(body.model_dump_json())
    return plain
