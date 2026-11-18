"""The contract binding of get_pending_work: an annotator and an expert with items, and a notice.

The views of the people and of the waiting work are fakes, since the modules that own them are
built apart. P1 holds for the person who opened PACHA, since the view of the people is not filled
yet. The design names no view for her week's figures and her recent activity, so both stay empty.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from pacha.shared_kernel.dtos import PendingItem, PendingWork
from pacha.shared_kernel.enumerations import PendingItemKind, Role
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in

if TYPE_CHECKING:
    from pacha.shared_kernel.identifiers import NoticeId


def _item(kind: PendingItemKind, count: int, subject: str) -> PendingItem:
    return PendingItem(
        kind=kind, count=count, waited_days=None, time_limit=None, subject=subject, warning=None
    )


class PendingWorkWorld:
    """A shell whose person is an annotator and an expert, with one unread notice."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` fills the views."""
        self.shell = shell
        self.notice: NoticeId | None = None

    def arrange(self, clause: Clause) -> Call:
        """Give the person two roles with one item each, and one unread notice."""
        del clause  # Every clause of the query reads the same state.
        self.shell.views.people.roles = {Role.EXPERT, Role.ANNOTATOR}
        self.shell.views.pending_work.items = {
            Role.ANNOTATOR: [_item(PendingItemKind.BATCH_SEQUENCES_LEFT, 57, "EST03_R1-0421")],
            Role.EXPERT: [_item(PendingItemKind.REVIEW_BATCH_DOUBTS, 62, "EST25-0930-rev1")],
        }
        self.notice = self.shell.refused_notice(3)
        return Call(self.shell.service, {"member": self.shell.member})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 for the person who opened PACHA."""
        assert precondition.identifier == "P1", precondition.identifier
        return call.arguments["member"] == self.shell.member

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result: one entry per role, the first item as the next thing, her notice."""
        del clause, call  # The one result clause reads the one result.
        assert isinstance(result, PendingWork)
        views = self.shell.views
        return (
            [entry.role for entry in result.roles] == [Role.ANNOTATOR, Role.EXPERT]
            and all(
                entry.items == tuple(views.pending_work.items[entry.role])
                and entry.next_thing is not None
                and entry.next_thing.subject == views.pending_work.items[entry.role][0].subject
                for entry in result.roles
            )
            and [notice.notice for notice in result.notices] == [self.notice]
            and result.week_figures == ()
            and result.recent_activity == ()
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[PendingWorkWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield PendingWorkWorld(shell)
