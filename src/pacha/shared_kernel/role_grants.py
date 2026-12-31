"""The rules that tell a role grant's state at an instant, and whether it ever gave its role.

A grant gives a person a role from its first instant to its last, both included. A specialist's
grant ends on its end date, and every other grant stays open (D-270, D-278). A coordinator's
removal ends a grant from the removal's instant on (D-370). For example, a specialist granted
until 19 April 2027 at 23:59:59.999999 UTC still holds her role at that instant, and one
microsecond later her grant is Expired. The people view and the store of Synchronisation and
membership call ``role_grant_at``, so the enforcement point and every module that reads a role
apply this one rule (D-190). An act that a coordinator counts after its author's role ended needs
a role that she held by then, which ``role_was_given`` tells (CE-7, UC-10 E9).
"""

import datetime as dt
from dataclasses import dataclass

from pacha.shared_kernel.enumerations import RoleGrantState
from pacha.shared_kernel.values import Interval


@dataclass(frozen=True, slots=True)
class RoleGrantAt:
    """A role grant as it stands at one instant.

    Attributes:
        state: The conceptual model's state of the grant: Withdrawn once removed, Expired after
            its last instant, and Granted otherwise.
        in_force: Whether the grant's role counts at the instant: its state is Granted and the
            instant is not before the grant's first instant.
    """

    state: RoleGrantState
    in_force: bool


def role_grant_at(
    validity: Interval[dt.datetime], removed_at: dt.datetime | None, at: dt.datetime
) -> RoleGrantAt:
    """Give a grant's state at an instant, and whether its role counts then.

    The conceptual model derives the state from the removal first and the end date second, so a
    removal decides even after the end date has passed. Before its first instant a grant keeps
    the state Granted, and its role does not count yet.

    Args:
        validity: The grant's first and last instants, both included; the end is None while the
            grant has no end date.
        removed_at: The instant at which a coordinator removed the grant, or None while no
            removal ended it.
        at: The instant of the reading, which the trusted clock gives (D-371).

    Returns:
        The grant's state and whether its role counts at the instant.
    """
    if removed_at is not None and removed_at <= at:
        state = RoleGrantState.WITHDRAWN
    elif validity.end is not None and validity.end < at:
        state = RoleGrantState.EXPIRED
    else:
        state = RoleGrantState.GRANTED
    return RoleGrantAt(state, in_force=state is RoleGrantState.GRANTED and validity.start <= at)


def role_was_given(start: dt.datetime, removed: dt.datetime | None, by: dt.datetime) -> bool:
    """Tell whether a grant had given its role by an instant, whatever ended the grant since.

    Args:
        start: The grant's first instant.
        removed: When a removal ended the grant, or None when none had by then.
        by: The instant.

    Returns:
        True when the person held the role at the instant or earlier. A grant that was removed
        before its first instant never gave its role.
    """
    return start <= by and (removed is None or start <= removed)
