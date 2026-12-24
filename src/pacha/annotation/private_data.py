"""The check that keeps coordinates, phone numbers and e-mail addresses out of a message (UC-45 E6).

A message lives in the shared folder, where every member reads it, so PACHA looks for private data
in its text before it saves the message (D-1011). The check is a warning for a person who types a
spot, a phone number or an address by habit; it does not claim to find every spelling, and a
coordinator may erase the text of a message that slipped through (D-957).

Three kinds of data are refused:

- an e-mail address, such as ``ana@example.org``;
- a pair of coordinates, as decimal degrees (``-0.1807, -78.4678``) or as degrees and minutes
  (``0°10'50"S 78°28'W``);
- a phone number: seven digits or more with spaces, hyphens or brackets between them, a number
  that starts with a plus sign, or an unbroken run of nine digits or more. A UTM position, such as
  ``17M 780000 9980000``, falls to this rule, since its digits come in long groups.

A station code such as ``RIO03``, a file number such as ``04270139``, a time such as ``0:07`` and a
date are not private data, and the message may carry them.
"""

import re
from enum import Enum
from typing import Final

# A date has digits and hyphens as a phone number does, so it leaves the text before the phone
# check reads it. Both orders of day and year are common in the organisation's own notes.
_DATE: Final = re.compile(r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})\b")

_EMAIL: Final = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Decimal degrees with three decimals or more: a measure such as 2.5 or 1.25 is no position.
_DEGREES_NUMBER: Final = r"[-+]?\d{1,3}\.\d{3,}"
# The full stop that ends a sentence may follow the pair; a dot before more digits may not, since
# "1.234.567" is a number with thousands, not a position.
_DECIMAL_PAIR: Final = re.compile(
    rf"(?<![\w.])(?P<first>{_DEGREES_NUMBER})\s*[,;]?\s*(?P<second>{_DEGREES_NUMBER})(?!\w|\.\d)"
)
_LATITUDE_LIMIT: Final = 90.0
_LONGITUDE_LIMIT: Final = 180.0

# The minute sign is an apostrophe or the prime (U+2032), and the second sign a quotation mark or
# the double prime (U+2033).
_DEGREES_MINUTES: Final = (
    r"\d{1,3}\s*°\s*\d{1,2}(?:\.\d+)?\s*['\u2032](?:\s*\d{1,2}(?:\.\d+)?\s*[\"\u2033])?"
)
_HEMISPHERE: Final = r"\s*[NSEWOnsewo]?"
_DEGREES_PAIR: Final = re.compile(
    rf"{_DEGREES_MINUTES}{_HEMISPHERE}\s*[,;]?\s*{_DEGREES_MINUTES}{_HEMISPHERE}"
)

# A phone number starts at a digit, a bracket or a plus sign that no word runs into.
_PHONE: Final = re.compile(r"(?<![\w])\+?\(?\d[\d ()-]{4,}\d(?![\w])")
_PHONE_DIGITS: Final = 7
_PLAIN_PHONE_DIGITS: Final = 9


class PrivateData(Enum):
    """A kind of data that a message may not carry. The value names the kind in the refusal."""

    EMAIL_ADDRESS = "an e-mail address"
    COORDINATES = "a pair of coordinates"
    PHONE_NUMBER = "a phone number or a UTM position"


def refusal_for(text: str) -> str | None:
    """Word the refusal of a message's text, so that its author knows what to remove (UC-45 E6).

    Args:
        text: The words that the author wrote.

    Returns:
        The refusal, which names the kind of data found, or None for a text that PACHA may save.
    """
    found = private_data_in(text)
    if found is None:
        return None
    return (
        f"the text holds {found.value}, and every member reads a message in the shared folder, "
        "so remove it"
    )


def private_data_in(text: str) -> PrivateData | None:
    """Find the kind of private data that a message's text holds.

    The phone rule runs last, because the digits of two coordinates can look like a phone number.

    Example: "I saw it at -0.1807, -78.4678" holds a pair of coordinates, and "I saw it at
    station RIO16 at 0:07" holds none of the three kinds.

    Args:
        text: The words that the author wrote.

    Returns:
        The kind found, or None when the text holds none of the three.
    """
    if _EMAIL.search(text) is not None:
        return PrivateData.EMAIL_ADDRESS
    if _holds_coordinates(text):
        return PrivateData.COORDINATES
    if _holds_phone_number(_DATE.sub(" ", text)):
        return PrivateData.PHONE_NUMBER
    return None


def _holds_coordinates(text: str) -> bool:
    for pair in _DECIMAL_PAIR.finditer(text):
        # A latitude and a longitude lie within these limits; two larger numbers are no position.
        if (
            abs(float(pair["first"])) <= _LATITUDE_LIMIT
            and abs(float(pair["second"])) <= _LONGITUDE_LIMIT
        ):
            return True
    return _DEGREES_PAIR.search(text) is not None


def _holds_phone_number(text: str) -> bool:
    for found in _PHONE.finditer(text):
        number = found.group()
        digits = sum(each.isdigit() for each in number)
        if digits < _PHONE_DIGITS:
            continue
        # A run of digits with nothing between them may be a file number, so it takes more digits
        # than a number that someone wrote with spaces, hyphens, brackets or a plus sign.
        written_as_phone = number.startswith("+") or any(each in " ()-" for each in number)
        if written_as_phone or digits >= _PLAIN_PHONE_DIGITS:
            return True
    return False
