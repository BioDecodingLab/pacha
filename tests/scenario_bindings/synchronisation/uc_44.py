"""The scenario binding of UC-44, Sign up: a world of several computers and the parts that bind it.

The world of uc_44_world.py opens Celia's computer, which founds the organisation, and the
computer of each person who signs up, all over one fake cloud store. Each part of the binding,
a module ``uc_44_<part>.py``, fills a table with the handlers of its flows; a task that binds
more flows adds its part's import and its table to ``_PARTS``. The following parts exist:

- uc_44_invited binds the main flow and V7, her computer's disk is not locked.
- uc_44_join binds V4, she already has a record and signs in on another computer; V5, PACHA finds
  the folders of several organisations; and V6, another organisation shares its folder later.
- uc_44_refusals binds E2, her account matches no member; E3, the storage has no accounts; and
  E15, her key registration comes from an account that is not her contact.
- uc_44_folders binds E5, the founding record carries no valid signature of its founder; and E12,
  no shared folder with a founding record matches her join code.
- uc_44_names binds E13, two members took the same display name, and orders the clash by the
  record series (D-933).
- uc_44_access binds V3, she has no join code; E4, no organisation's folder is shared with her
  account; E10, the storage refuses the access; E11, the code is missing or not valid; and E14,
  the client is full.
- uc_44_form binds V2, she withdraws or declines the commitment; and E6, the full name is empty or
  the display name is in use.
- uc_44_logins binds E7, the computer login belongs to another person or to another account.
- uc_44_coordinator binds V8, she is invited as a coordinator.

uc_44_checks.py holds the readings and checks that several parts share. E1, a store written by a
newer PACHA, is the one flow that no part binds, and it reports pending.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from tests.scenario_bindings.synchronisation import (
    uc_44_access,
    uc_44_coordinator,
    uc_44_folders,
    uc_44_form,
    uc_44_invited,
    uc_44_join,
    uc_44_logins,
    uc_44_names,
    uc_44_refusals,
)
from tests.scenario_bindings.synchronisation.uc_44_world import SignUpWorld, Steps

_PARTS: Final[tuple[Steps, ...]] = (
    uc_44_invited.INVITED,
    uc_44_join.JOIN,
    uc_44_refusals.REFUSALS,
    uc_44_folders.FOLDERS,
    uc_44_names.NAMES,
    uc_44_access.ACCESS,
    uc_44_form.FORM,
    uc_44_logins.LOGINS,
    uc_44_coordinator.COORDINATOR,
)
"""The tables of the parts of the binding."""

_UNBOUND: Final = (
    "a binding on the world of uc_44_world.py, which needs the download of a newer version and its"
    " install at the next start; no task on the board writes it"
)
"""What E1 waits for, the one flow that no part binds."""


@contextmanager
def open_world(folder: Path) -> Iterator[SignUpWorld]:
    """Open the world of one scenario of UC-44, and close its computers' files at the end.

    Args:
        folder: The scenario's own folder.

    Yields:
        The world, which opens each computer at its first use.
    """
    with SignUpWorld.open(folder, _PARTS, _UNBOUND) as world:
        yield world
