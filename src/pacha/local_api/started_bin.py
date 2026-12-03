"""The register's «Papelera» as the core opens it, with the erasure of the answers that are due.

The core opens the bin once per start, apart from the modules' services, since the bin's erasure
writes no record and needs no key (D-580, D-1056). The function keeps a file of its own so that
``core.py`` stays under Pylint's limit of 1,000 lines without a silenced check.
"""

from contextlib import suppress
from pathlib import Path

from pacha.field_register.recycle_bin import RecycleBin
from pacha.shared_kernel.files import Module, OwnRows
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.views import OrganisationView, OwnerFile
from pacha.synchronisation.ports import TimeSourceError


def started_bin(folder: Path, own: OwnRows, clock: TrustedClock) -> RecycleBin:
    """Make the register's «Papelera» over its own file, and erase what is due at the start.

    Args:
        folder: The data folder, whose Synchronisation file gives the organisation's settings.
        own: The Field register's own file, which keeps the bin's answers.
        clock: PACHA's trusted time, which dates each answer's days in the bin (D-371).

    Returns:
        The bin, which the core asks again before each call to erase what is due.
    """
    recycle_bin = RecycleBin(
        own, clock, OrganisationView(OwnerFile.of(folder, Module.SYNCHRONISATION))
    )
    erase_due(recycle_bin)
    return recycle_bin


def erase_due(recycle_bin: RecycleBin) -> None:
    """Erase the register's kept answers whose days in «Papelera» have passed (UC-51 V6).

    Args:
        recycle_bin: The register's bin.
    """
    # The clock refuses while no check has given the time since the start and no earlier check
    # kept an error, so the erasure waits for the trusted time and the call goes on (D-371).
    with suppress(TimeSourceError):
        recycle_bin.erase_due()
