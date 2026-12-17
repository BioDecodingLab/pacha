"""The text that a cell of a Camtrap DP table holds for each kind of value.

A table cell is text. The standard fixes how a moment, a number and a flag read, and the tables and
the descriptor write them all the same way, so one place holds the rules (QA-7).
"""

import datetime as dt
from decimal import Decimal


def instant_text(instant: dt.datetime, offset: dt.timedelta) -> str:
    """Write a moment in ISO 8601 with the deployment's UTC offset (QA-7).

    Camtrap DP's moments carry whole seconds, so the text drops the fraction without rounding up,
    which keeps a moment that came first from reading later than one that came after it.

    Args:
        instant: The moment, with its time zone.
        offset: The deployment's offset from UTC, such as -5 hours on the Ecuadorian mainland.

    Returns:
        The text, such as «2025-03-01T08:00:00-05:00».
    """
    return instant.astimezone(dt.timezone(offset)).replace(microsecond=0).isoformat()


def number_text(value: float) -> str:
    """Write a number in plain decimal notation, never in the exponent form.

    Args:
        value: The number.

    Returns:
        The shortest text that reads back as the same number, such as «-0.4512» or «0.00001».
    """
    return format(Decimal(repr(value)), "f")


def whole_text(value: float) -> str:
    """Write a number as a whole number, which Camtrap DP's integer columns require.

    Args:
        value: The number, such as a tilt measured in degrees.

    Returns:
        The nearest whole number, with half going to the even neighbour, as Python rounds.
    """
    return str(round(value))


def flag_text(value: bool) -> str:  # noqa: FBT001  # The one parameter is the value that the text spells.
    """Write a yes or no as Camtrap DP spells it.

    Args:
        value: The flag.

    Returns:
        «true» or «false».
    """
    return "true" if value else "false"
