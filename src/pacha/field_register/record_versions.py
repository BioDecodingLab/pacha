"""The versions of the Field register's records, and how each older one is read (D-1093).

Two types have a second version. The record of an Epicollect entry gained the answers as
imported, with the offset that placed their times (D-656, D-647). The record of a visit gained
the mark of a change that a coordinator confirmed (D-371). Every other type has one version.
A next version adds one line to the table of adapters and changes no other code.
"""

import dataclasses
import types
from collections.abc import Callable, Mapping
from typing import Final

from pydantic import JsonValue

RECORD_VERSION: Final = 1
"""The first version of every record type, and the only one of most types."""

CHANGE_CONFIRMED: Final = "change_confirmed"
"""The key of a visit's record that marks a change the coordinator confirmed (D-1114)."""

# The columns that an entry gained with its second version, which the first one never writes.
_IMPORTED_COLUMNS: Final = frozenset(
    {
        "imported_moment",
        "imported_action",
        "imported_camera_on",
        "imported_clock_found_wrong",
        "imported_camera_time_before_correction",
        "imported_camera",
        "imported_utc_offset",
    }
)


@dataclasses.dataclass(frozen=True)
class Reading:
    """What one version of a record asks of the handler besides writing its body (D-1093).

    Attributes:
        confirmed: Whether the record names a change that a coordinator confirmed.
        unwritten: The columns that the version does not know, which an existing row keeps.
        registered_visit: The visit whose registered answers its entry takes as imported, or
            None for a version that carries them.
    """

    confirmed: bool = False
    unwritten: frozenset[str] = frozenset()
    registered_visit: str | None = None


def _as_written(body: dict[str, JsonValue]) -> Reading:
    """Read a record whose body is the row's, as every type with one version writes it."""
    del body  # Nothing to complete or take out.
    return Reading()


def _first_visit(body: dict[str, JsonValue]) -> Reading:
    """Read a visit's first version, whose entry takes the registered answers from the row."""
    # The handler checks the columns after this adapter and names a record that lacks one, so
    # a missing key must not raise here.
    return Reading(registered_visit=str(body.get("id")))


def _second_visit(body: dict[str, JsonValue]) -> Reading:
    """Take the mark of a confirmed change, which is no column of the row, out of a visit."""
    return Reading(confirmed=body.pop(CHANGE_CONFIRMED, False) is True)


def _first_entry(body: dict[str, JsonValue]) -> Reading:
    """Complete an entry's first version, which keeps no answer as imported."""
    body |= dict.fromkeys(_IMPORTED_COLUMNS - body.keys())
    return Reading(unwritten=_IMPORTED_COLUMNS, registered_visit=str(body.get("visit")))


# One adapter for each version of the types that have more than one (D-1093).
_ADAPTERS: Final[Mapping[tuple[str, int], Callable[[dict[str, JsonValue]], Reading]]] = (
    types.MappingProxyType(
        {
            ("Visit", 1): _first_visit,
            ("Visit", 2): _second_visit,
            ("EpicollectEntry", 1): _first_entry,
            ("EpicollectEntry", 2): _as_written,
        }
    )
)


def latest_version(kind: str) -> int:
    """Give the version that this PACHA writes of a record type.

    Args:
        kind: The record's type, without «ForCoordinators».

    Returns:
        The highest version that has an adapter, or the first one for a type without any.
    """
    return max((version for name, version in _ADAPTERS if name == kind), default=RECORD_VERSION)


def read_version(kind: str, version: int, body: dict[str, JsonValue]) -> Reading:
    """Read a record's body as its version wrote it, completing the body for its row.

    Args:
        kind: The record's type, without «ForCoordinators».
        version: The record's version.
        body: The record's body, which the adapter completes or takes the mark out of.

    Returns:
        What the handler does besides writing the body.
    """
    return _ADAPTERS.get((kind, version), _as_written)(body)
