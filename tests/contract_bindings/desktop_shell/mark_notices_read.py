"""The contract binding of mark_notices_read: two notices of refused records, for the member.

A third notice, for another person, stays unread. P1 holds for the person who opened PACHA,
since the view of the people is not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import Notice
from pacha.shared_kernel.identifiers import NoticeId, PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in

_OTHER = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))


class MarkReadWorld:
    """A shell with notices to mark read."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the notices."""
        self.shell = shell
        self.others: set[NoticeId] = set()

    def arrange(self, clause: Clause) -> Call:
        """List three notices and choose the member's two, whatever the clause."""
        del clause  # Every clause of mark_notices_read reads the same notices.
        chosen = {self.shell.refused_notice(3), self.shell.refused_notice(4)}
        self.others = {self.shell.refused_notice(5, _OTHER)}
        return Call(self.shell.service, {"member": self.shell.member, "notices": chosen})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 and P2 in the arranged state."""
        if precondition.identifier == "P1":
            return call.arguments["member"] == self.shell.member
        return len(self._notices(call)) == len(self._chosen(call))

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: her two notices are read, and the other person's stays unread."""
        assert clause.identifier == "Q1", clause.identifier
        others = store.notices_among(self.shell.own.connection, _OTHER, self.others)
        return (
            result is None
            and all(notice.read for notice in self._notices(call))
            and not any(notice.read for notice in others)
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()

    def _chosen(self, call: Call) -> set[NoticeId]:
        notices = call.arguments["notices"]
        assert isinstance(notices, set), notices
        return {NoticeId(notice) for notice in notices}

    def _notices(self, call: Call) -> list[Notice]:
        return store.notices_among(self.shell.own.connection, self.shell.member, self._chosen(call))


@contextmanager
def open_world(folder: Path) -> Iterator[MarkReadWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield MarkReadWorld(shell)
