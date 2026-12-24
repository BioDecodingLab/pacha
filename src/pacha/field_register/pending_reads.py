"""What the Field register's own file holds of the work that waits for a coordinator (UC-51 V6).

Once a year PACHA asks the coordinators whether the register's typed notes and recorded audio are
still needed. A signed answer closes the line for every coordinator, and PACHA asks again a year
later (D-900, D-968). The local API's adapter of ``PendingWorkView`` asks this module (D-1038).
"""

import datetime as dt
import json
import sqlite3
from typing import Final

from pacha.field_register.recycle_bin import OUT_OF_USE
from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import PendingItemKind

_KEPT_IN_USE: Final = (
    "SELECT COUNT(*) FROM kept_answer WHERE file_state NOT IN (SELECT value FROM json_each(?))"
)
_LEAP_DAY: Final = (2, 29)


def yearly_notes_line(
    connection: sqlite3.Connection, answered_at: dt.datetime | None, now: dt.datetime
) -> list[PendingItem]:
    """Give the yearly line on the register's typed notes and recorded audio while it is due.

    Args:
        connection: A connection to the Field register's own file, which the read never writes.
        answered_at: When a coordinator last answered the line, or None before the first answer.
        now: The trusted time (D-371). Both instants are in UTC, as the trusted clock gives them,
            so every computer counts the year from the same day.

    Returns:
        One item that counts the notes and recordings in use; none while the register holds none
        of them, or before a year has passed since the last answer. The item names no subject,
        since it opens a question and no single visit.
    """
    due = None if answered_at is None else _a_year_after(answered_at.date())
    today = now.date()
    if due is not None and today < due:
        return []
    states = json.dumps(sorted(OUT_OF_USE))
    ((kept,),) = connection.execute(_KEPT_IN_USE, (states,)).fetchall()
    if not kept:
        return []
    return [
        PendingItem(
            kind=PendingItemKind.REGISTER_NOTES_YEARLY_LINE,
            count=int(kept),
            waited_days=None if due is None else (today - due).days,
            time_limit=None,
            subject=None,
            warning=None,
        )
    ]


def _a_year_after(day: dt.date) -> dt.date:
    # A year without 29 February asks a day earlier, so the line never skips its month.
    if (day.month, day.day) == _LEAP_DAY:
        return day.replace(year=day.year + 1, day=28)
    return day.replace(year=day.year + 1)
