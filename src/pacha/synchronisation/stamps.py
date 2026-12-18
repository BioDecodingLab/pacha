"""How a notary's stamp travels in a record file, and when a file counts as stamped.

A record file carries the answers of its two notaries in its last line, outside the signature
(D-581, D-371). Each stamp is a short JSON text with the notary's name, the time it certifies and
the notary's whole reply, which holds the notary's certificate, so anyone checks the stamp long
after the notary closes (D-599). The later of the two certified times fixes when the file
arrived, and with it the order in which every computer applies the file's records (D-694).
"""

import datetime as dt
from collections.abc import Sequence
from typing import Final

from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import StampAnswer
from pacha.synchronisation.ports import StampChecker

# Two notaries stamp each file, and the file counts as stamped once two valid stamps show (D-371,
# D-597). A file with one counts provisionally from it, a file with none waits until a witness
# dates it, and the author's next file carries both stamps (UC-10 E11, D-908).
STAMPS_NEEDED: Final = 2


class _StampText(FrozenModel):
    notary: str
    stamped_at: dt.datetime
    response: str


def encode_stamp(answer: StampAnswer) -> str:
    """Write a notary's answer as the text that a record file's last line carries.

    Args:
        answer: The answer of one notary.

    Returns:
        The stamp as JSON text, with the notary's reply in hexadecimal.
    """
    return _StampText(
        notary=answer.notary, stamped_at=answer.stamped_at, response=answer.response.hex()
    ).model_dump_json()


def decode_stamp(text: str) -> StampAnswer:
    """Read a stamp from its text in a record file's last line.

    Args:
        text: The stamp as ``encode_stamp`` wrote it.

    Returns:
        The notary's answer.

    Raises:
        ValueError: When the text is no stamp, or its reply is no hexadecimal.
    """
    parsed = _StampText.model_validate_json(text)
    return StampAnswer(
        notary=parsed.notary,
        stamped_at=parsed.stamped_at,
        response=bytes.fromhex(parsed.response),
    )


def arrival_of(
    checker: StampChecker, fingerprint: Fingerprint, stamps: Sequence[str]
) -> dt.datetime | None:
    """Find when a file arrived: the later time of its stamps, once two of them check out.

    A stamp that is no stamp or fails the check counts for nothing, and a notary that stamped
    twice counts once, by its first stamp that checks out. With fewer than two notaries, the
    stamps fix no arrival: the file counts from a lone stamp (``lone_stamp``) or a witness, or
    waits, until its author's next file carries both stamps (D-597, D-908).

    Args:
        checker: The check of a stamp against the file's fingerprint.
        fingerprint: The file's fingerprint, which the notaries stamped.
        stamps: The stamps that the file's last line carries.

    Returns:
        The later certified time in UTC, or None when fewer than two stamps of different
        notaries check out.
    """
    certified = _certified(checker, fingerprint, stamps)
    if len(certified) < STAMPS_NEEDED:
        return None
    return max(certified.values())


def lone_stamp(
    checker: StampChecker, fingerprint: Fingerprint, stamps: Sequence[str]
) -> dt.datetime | None:
    """Give the time of a file's one valid stamp, from which the file counts provisionally.

    A file that only one notary stamped stays marked stamp pending and counts from that stamp
    until the second comes (UC-10 E11.2, D-371). For example, Sectigo's stamp of 10:40 alone
    makes the file count from 10:40.

    Args:
        checker: The check of a stamp against the file's fingerprint.
        fingerprint: The file's fingerprint, which the notary stamped.
        stamps: The stamps that the file's last line carries.

    Returns:
        The certified time in UTC, or None unless exactly one notary's stamp checks out.
    """
    certified = _certified(checker, fingerprint, stamps)
    if len(certified) != 1:
        return None
    return next(iter(certified.values()))


def _certified(
    checker: StampChecker, fingerprint: Fingerprint, stamps: Sequence[str]
) -> dict[str, dt.datetime]:
    certified: dict[str, dt.datetime] = {}
    for text in stamps:
        try:
            answer = decode_stamp(text)
        except ValueError:  # Pydantic's ValidationError is a ValueError.
            continue
        time = checker.certified_time(fingerprint, answer)
        if time is not None:
            certified.setdefault(answer.notary, time)
    return certified


def forged_stamps(checker: StampChecker, fingerprint: Fingerprint, stamps: Sequence[str]) -> bool:
    """Tell whether a file carries a stamp that does not verify against the file's fingerprint.

    A missing stamp only leaves the file waiting (D-597). A stamp that is present and fails its
    notary's check was forged or altered, and the file counts as edited (UC-10 E16, D-599).

    Args:
        checker: The check of a stamp against the file's fingerprint.
        fingerprint: The file's fingerprint, which the notaries stamped.
        stamps: The stamps that the file's last line carries.

    Returns:
        True when one stamp is no stamp or fails the check.
    """
    for text in stamps:
        try:
            answer = decode_stamp(text)
        except ValueError:  # Pydantic's ValidationError is a ValueError.
            return True
        if checker.certified_time(fingerprint, answer) is None:
            return True
    return False
