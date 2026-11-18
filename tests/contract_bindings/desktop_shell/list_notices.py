"""The contract binding of list_notices: three notices of hers, one read, and one of another person.

The call asks for the unread notices. The result keeps the unread ones of hers, newest first.
P1 holds for the person who opened PACHA, since the view of the people is not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import NoticeFilter
from pacha.shared_kernel.identifiers import NoticeId, PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in

_OTHER = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))


class ListNoticesWorld:
    """A shell with notices of two people, one of hers marked read."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the notices."""
        self.shell = shell
        self.unread: list[NoticeId] = []

    def arrange(self, clause: Clause) -> Call:
        """List her notices at minutes 1, 5 and 9, read the first, and add another person's."""
        del clause  # Every clause of the query reads the same notices.
        oldest = self.shell.refused_notice(1)
        middle = self.shell.refused_notice(5)
        newest = self.shell.refused_notice(9)
        self.shell.refused_notice(7, _OTHER)
        self.shell.service.mark_notices_read(self.shell.member, {oldest})
        self.unread = [newest, middle]
        return Call(
            self.shell.service, {"member": self.shell.member, "filter": NoticeFilter.UNREAD}
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 for the person who opened PACHA."""
        assert precondition.identifier == "P1", precondition.identifier
        return call.arguments["member"] == self.shell.member

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result: her unread notices, newest first, each marked unread."""
        del clause, call  # The one result clause reads the one list.
        assert isinstance(result, list)
        shown = result
        return [notice.notice for notice in shown] == self.unread and not any(
            notice.read for notice in shown
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[ListNoticesWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield ListNoticesWorld(shell)
