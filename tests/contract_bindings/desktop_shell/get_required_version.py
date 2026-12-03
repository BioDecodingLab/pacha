"""The contract binding of get_required_version: the shared folder of an account needs 1.3.

P1 holds for the storage account that the test names, since the view of the storage accounts is
not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.identifiers import StorageAccountId
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in

_ACCOUNT: Final = StorageAccountId("alba.ferrer@example.org")


class RequiredWorld:
    """A shell whose folder of releases says that the account's files need version 1.3."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` sets the version that the folder requires."""
        self.shell = shell

    def arrange(self, clause: Clause) -> Call:
        """Set the folder's requirement to 1.3."""
        del clause  # Every clause of the query reads the same folder.
        self.shell.releases.cloud.required = "1.3"
        return Call(self.shell.service, {"storage_account": _ACCOUNT})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 for the storage account that the test names."""
        assert precondition.identifier == "P1", precondition.identifier
        return call.arguments["storage_account"] == _ACCOUNT

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result: version 1.3, asked for the account the call names."""
        del clause  # The one result clause reads the one answer.
        return result == "1.3" and self.shell.releases.cloud.asked_for == [
            call.arguments["storage_account"]
        ]

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[RequiredWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield RequiredWorld(shell)
