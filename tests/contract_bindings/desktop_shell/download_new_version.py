"""The contract binding of download_new_version: the folder offers version 1.1 to PACHA 1.0.

A success hands a record that the invented release key signed. The exception's condition is a
record that another key signed, so the shell refuses it before it lists anything. Q2 reads the
task as the shell handed it to the port. The binding's fake port never ends the task, so the
handed task and the listed task both show Running, and a real download behaves the same at the
instant of the hand-over, since its copy runs on a thread of its own. P1 holds for the person who
opened PACHA, since the view of the people is not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import TaskKind, TaskState
from tests.contracts.operations.contract import Call, Clause, ClauseKind
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.releases import OTHER_KEY, release


class DownloadWorld:
    """A shell whose folder of releases offers version 1.1 to a PACHA that runs 1.0."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` sets the offer."""
        self.shell = shell

    def arrange(self, clause: Clause) -> Call:
        """Offer version 1.1, signed by the release key unless the clause is the exception."""
        signer = OTHER_KEY if clause.kind is ClauseKind.EXCEPTION else None
        self.shell.releases.cloud.offer = release("1.1", signed_by=signer).record
        return Call(self.shell.service, {"member": self.shell.member})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 for the person who opened PACHA."""
        assert precondition.identifier == "P1", precondition.identifier
        return call.arguments["member"] == self.shell.member

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2: one download task of hers is listed, and it ran when handed over."""
        assert result is None, result
        (handed,) = self.shell.releases.cloud.handed
        listed = self.shell.task(handed.task)
        return {
            "Q1": (
                listed.kind is TaskKind.DOWNLOAD
                and listed.person == call.arguments["member"]
                and handed.offer == self.shell.releases.cloud.offer
            ),
            "Q2": handed.state is TaskState.RUNNING and listed.state is TaskState.RUNNING,
        }[clause.identifier]

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[DownloadWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield DownloadWorld(shell)
