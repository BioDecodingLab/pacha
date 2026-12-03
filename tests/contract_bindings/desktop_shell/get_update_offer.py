"""The contract binding of get_update_offer: version 1.1 is out, and three records wait to be sent.

The folder offers version 1.1 to a PACHA that runs 1.0, and its files need 1.1 to be read. One
import runs and one task failed, so only the import counts as work running. P1 holds for the
person who opened PACHA, since the view of the people is not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import UpdateOffer
from pacha.shared_kernel.enumerations import TaskKind
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.releases import release

_NOTES = "The batch screen shows the sequences that wait."


class OfferWorld:
    """A shell whose folder offers version 1.1 while one import runs and one task failed."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` sets the offer and the work."""
        self.shell = shell

    def arrange(self, clause: Clause) -> Call:
        """Offer version 1.1, put three records in the outbox and list one run and one failure."""
        del clause  # Every clause of the query reads the same offer.
        self.shell.releases.cloud.offer = release("1.1", notes=_NOTES).record
        self.shell.releases.outbox.waiting = 3
        self.shell.start(TaskKind.IMPORT)
        self.shell.start(TaskKind.BACKUP).fail("the disk was removed")
        return Call(self.shell.service, {"member": self.shell.member})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 for the person who opened PACHA."""
        assert precondition.identifier == "P1", precondition.identifier
        return call.arguments["member"] == self.shell.member

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result: the offer's fields, the three waiting records and the one run."""
        del clause, call  # The one result clause reads the one offer.
        return result == UpdateOffer(
            is_latest=False,
            new_version="1.1",
            version_needed="1.1",
            release_notes=_NOTES,
            records_not_sent=3,
            background_work_running=1,
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[OfferWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield OfferWorld(shell)
