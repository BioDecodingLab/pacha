"""Rows of Synchronisation's table ``role_grant``, as its handler writes them, for tests.

A test that arranges people through ``ModuleFiles.arrange`` writes each grant with this helper,
because the people view reads a grant's validity and removal and never its stored state (D-278).
Each grant stands in its state at the fake clock's first instant, ``START``.
"""

import datetime as dt
from typing import Final

from pacha.shared_kernel.enumerations import Role, RoleGrantState
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.values import Interval
from tests.support.clock import START

GIVEN_AT: Final = START - dt.timedelta(days=365)
"""The first instant of every arranged grant, a year before the fake clock's start."""

ENDED_AT: Final = START - dt.timedelta(days=1)
"""The last instant of an Expired grant, and the removal of a Withdrawn one."""


def grant_row(
    person: PersonId, role: Role, state: RoleGrantState = RoleGrantState.GRANTED
) -> dict[str, object]:
    """Give the row of a grant that stands in a state at the fake clock's start.

    A Granted grant stays open, an Expired grant ended at ``ENDED_AT``, and a Withdrawn grant
    stays open but was removed at ``ENDED_AT``. The stored column ``state`` keeps what the
    handler writes: Withdrawn after a removal and Granted otherwise, since no handler writes
    Expired.

    Args:
        person: The person who holds the grant.
        role: The role it gives.
        state: The grant's state at ``START``.

    Returns:
        The row, from column to value, for ``ModuleFiles.arrange``.
    """
    removed = state is RoleGrantState.WITHDRAWN
    return {
        "person": person,
        "role": role,
        "validity": Interval(GIVEN_AT, ENDED_AT if state is RoleGrantState.EXPIRED else None),
        "removed_at": ENDED_AT if removed else None,
        "state": RoleGrantState.WITHDRAWN if removed else RoleGrantState.GRANTED,
    }
