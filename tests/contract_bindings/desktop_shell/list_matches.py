"""The contract binding of list_matches: an annotator who may find sequences and not cameras.

The view of the searchable names is a fake that lists one sequence for annotators and one camera
for coordinators. P1 holds for the person who opened PACHA, since the view of the people is not
filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import SearchMatch
from pacha.shared_kernel.enumerations import MatchKind, Role
from pacha.shared_kernel.identifiers import CameraId, SequenceId
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in


class ListMatchesWorld:
    """A shell for an annotator, with a sequence she may find and a camera she may not."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` fills the views."""
        self.shell = shell
        self.sequence = SearchMatch(
            kind=MatchKind.SEQUENCE, name="EST03_R1-0412", item=SequenceId(uuid.uuid4())
        )

    def arrange(self, clause: Clause) -> Call:
        """Let her roles find the sequence only, and type the part «0412»."""
        del clause  # Every clause of the query reads the same state.
        self.shell.views.people.roles = {Role.ANNOTATOR}
        camera = SearchMatch(kind=MatchKind.CAMERA, name="CAM 0412", item=CameraId(uuid.uuid4()))
        self.shell.views.search.visible = [
            (self.sequence, frozenset({Role.ANNOTATOR, Role.COORDINATOR})),
            (camera, frozenset({Role.COORDINATOR})),
        ]
        return Call(self.shell.service, {"member": self.shell.member, "name_part": "0412"})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 for the person who opened PACHA."""
        assert precondition.identifier == "P1", precondition.identifier
        return call.arguments["member"] == self.shell.member

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result: the sequence whose name holds the part, and no camera."""
        del clause, call  # The one result clause reads the one list.
        return result == [self.sequence]

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[ListMatchesWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield ListMatchesWorld(shell)
