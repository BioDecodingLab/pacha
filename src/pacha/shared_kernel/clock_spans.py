"""The stretches of a deployment whose times an import could not rebuild (D-981, UC-14 E4.3).

A camera's clock can fail at a moment that nobody knows. The import then keeps the camera's times
of the files after the failure and marks them «hora no recuperable». The nights from the last
confirmed time before those files to the next visit stay out of the effort (D-981).

A marked file's own time is wrong, so only the camera's numbering tells which confirmed time
stands before it and which after it. Example: a card holds photos up to 21 September, then photos
dated 1 January 2019, and the retrieval of 9 October takes it out. The stretch runs from 21
September to 9 October.
"""

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from operator import attrgetter

from pacha.shared_kernel.numbering import camera_numbering
from pacha.shared_kernel.values import Interval


class TimeStatus(Enum):
    """What a reading of the clock tells about the time of a file.

    Attributes:
        CONFIRMED: A reading places the time.
        UNCONFIRMED: No reading places it, and nothing shows it wrong.
        UNRECOVERABLE: The file is marked «hora no recuperable».
    """

    CONFIRMED = auto()
    UNCONFIRMED = auto()
    UNRECOVERABLE = auto()


@dataclass(frozen=True, kw_only=True)
class CardFileTime:
    """What tells the place and the time of one file of a card.

    Attributes:
        path: The file's path, whose name carries the camera's number.
        camera_time: The time that the camera wrote, which orders a folder whose counter wrapped.
        time: The time after the import's correction.
        status: What a reading of the clock tells about that time.
    """

    path: str
    camera_time: dt.datetime
    time: dt.datetime
    status: TimeStatus


@dataclass(frozen=True, kw_only=True)
class CardStay:
    """The files that one card holds of a deployment.

    Attributes:
        period: From the deployment's start to the visit that took the card out, whose end is
            None while the register holds no visit that can have done so.
        files: The card's files of the deployment, in any order.
    """

    period: Interval[dt.datetime]
    files: tuple[CardFileTime, ...]


@dataclass(frozen=True, kw_only=True)
class Stretch:
    """A stretch of a deployment whose times cannot be rebuilt.

    Attributes:
        start: The last confirmed time before it, or the deployment's start.
        end: The first confirmed time after it, or the visit that took the card out.
    """

    start: dt.datetime
    end: dt.datetime


def unrecoverable_stretches(cards: Iterable[CardStay]) -> list[Stretch]:
    """Give each stretch of a deployment whose times the import could not rebuild.

    A stretch opens at the last confirmed time before a marked file. It closes at the first
    confirmed time after it in the camera's numbering, or else at the visit that took the card
    out. A team sets the clock at a visit and only then takes its control photo (D-1036), so
    that confirmed time is the next visit's. A card that starts with marked files opens at the
    last confirmed time of the cards taken out before it, or else at the deployment's start.

    Args:
        cards: The cards that hold the deployment's media, in any order.

    Returns:
        The stretches that end after they start, in the order of time, with those that overlap
        as one. A card whose period has no end gives no stretch for its last files, since
        nothing ends it.
    """
    stretches: list[Stretch] = []
    earlier: list[dt.datetime] = []
    for card in sorted(cards, key=_taken_out):
        last = max(earlier, default=card.period.start)
        marked = False
        for file in _numbered(card.files):
            if file.status is TimeStatus.UNRECOVERABLE:
                marked = True
            elif file.status is TimeStatus.CONFIRMED:
                if marked:
                    stretches.append(Stretch(start=last, end=file.time))
                marked, last = False, file.time
        if marked and card.period.end is not None:
            stretches.append(Stretch(start=last, end=card.period.end))
        earlier += [file.time for file in card.files if file.status is TimeStatus.CONFIRMED]
    return _joined(stretch for stretch in stretches if stretch.end > stretch.start)


def _joined(stretches: Iterable[Stretch]) -> list[Stretch]:
    """Make one stretch of those that overlap, so that no night counts twice.

    The stretches are compared in the order of their starts. The order of the cards does not give
    that order, because a card without an end goes last whatever its times are.

    Two cards in a row give overlapping stretches when no confirmed time follows the failure on
    the first one and the second one starts with marked files. The second stretch can end before
    the first: a control photo of 09:55 on the second card closes it, while the visit that closed
    the first stretch was typed at 10:00. The joined stretch keeps the later end.
    """
    joined: list[Stretch] = []
    for stretch in sorted(stretches, key=attrgetter("start")):
        if joined and stretch.start < joined[-1].end:
            joined[-1] = Stretch(start=joined[-1].start, end=max(joined[-1].end, stretch.end))
        else:
            joined.append(stretch)
    return joined


def _taken_out(card: CardStay) -> tuple[bool, dt.datetime]:
    """Order the cards by the visit that took each out, with a card without that visit last."""
    return card.period.end is None, card.period.end or card.period.start


def _numbered(files: Sequence[CardFileTime]) -> list[CardFileTime]:
    """Order a card's files as the camera numbered them (MI16)."""
    order = camera_numbering({file.path: file.camera_time for file in files})
    place = {path: position for position, path in enumerate(order)}
    return sorted(files, key=lambda file: place[file.path])
