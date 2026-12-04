"""The draw of the random check and the blank sweep, which every computer makes alike.

PACHA stores no record of the draw (D-1085). Each computer hashes three texts
that every computer holds, joined by «|» (D-1092):

1. the sequence's identifier as a canonical lower-case UUID;
2. the number of the rule version in force when the record that made the sequence's last field
   Final arrived, as a decimal number (D-1095);
3. that record's arrival stamp in UTC, in the RFC 3339 form at the precision of the notary token.

The first 8 bytes of the SHA-256, read as an unsigned big-endian integer and divided by 2^64,
give a value from 0 up to 1. The sequence enters the random check when the value falls below the
rule's share, 10% by default (D-721), and a Final blank enters the blank sweep when the value falls
below the blank share (D-277). Nobody can tell before answering which sequences the draw takes,
since the arrival stamp exists only once the notaries stamp the record.

For example, sequence ``0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57`` under version 3, stamped at
14:05:09 UTC on 4 May 2026, hashes the text
``0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57|3|2026-05-04T14:05:09Z``. The first 8 bytes,
``0x404d88fd879e1b5b``, give 0.2512, so the sequence stays out of a random check of 10% and
enters one of 30%.
"""

import datetime as dt
import hashlib
from typing import Final

from pacha.shared_kernel.identifiers import SequenceId

DRAW_SCALE: Final = 2**64
"""The number of values that 8 bytes hold, which turns the integer into a share of 1."""

_DRAWN_BYTES: Final = 8


def draw_text(sequence: SequenceId, version: int, stamp: dt.datetime) -> str:
    """Write the three texts that the draw hashes, joined by «|» (D-1092).

    Args:
        sequence: The sequence's identifier.
        version: The number of the rule version in force when the record arrived.
        stamp: The arrival stamp of the record that made the sequence's last field Final.

    Returns:
        The text, such as ``0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57|3|2026-05-04T14:05:09Z``.

    Raises:
        ValueError: When the stamp carries no time zone, since it could then be any instant.
    """
    if stamp.utcoffset() is None:
        message = f"the draw needs an arrival stamp with its time zone, not {stamp!r}"
        raise ValueError(message)
    return f"{str(sequence).lower()}|{version:d}|{notary_form(stamp)}"


def notary_form(stamp: dt.datetime) -> str:
    """Write an instant in UTC as the notary token writes its time (D-1092, ADR-0031).

    RFC 3161, section 2.4.2, ends the token's time with «Z», drops the trailing zeros of its
    fraction of a second, and drops the fraction when it is zero. The module's file keeps the
    token's time to the microsecond, so writing it back this way gives the token's own precision
    on every computer, whatever zone a caller passes.

    Args:
        stamp: An instant with its time zone.

    Returns:
        The RFC 3339 text, such as ``2026-05-04T14:05:09Z`` or ``2026-11-16T14:05:09.12Z``.
    """
    instant = stamp.astimezone(dt.UTC)
    seconds = instant.replace(tzinfo=None).isoformat(timespec="seconds")
    fraction = f"{instant.microsecond:06d}".rstrip("0")
    return seconds + (f".{fraction}" if fraction else "") + "Z"


def draw(sequence: SequenceId, version: int, stamp: dt.datetime) -> float:
    """Give the sequence's value in the draw, from 0 up to 1 (D-1085, D-1092, D-1095).

    Args:
        sequence: The sequence's identifier.
        version: The number of the rule version in force when the record arrived.
        stamp: The arrival stamp of the record that made the sequence's last field Final.

    Returns:
        The value, which the caller compares with the rule's share.
    """
    digest = hashlib.sha256(draw_text(sequence, version, stamp).encode("utf-8")).digest()
    return int.from_bytes(digest[:_DRAWN_BYTES], "big", signed=False) / DRAW_SCALE
