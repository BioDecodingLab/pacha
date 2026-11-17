"""The contract tests of get_update_offer, an operation of DesktopShell.

The operation returns the newer version of PACHA that the shared folder offers, if any. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=DesktopShell,
    operation="get_update_offer",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: is_latest, new_version, "
                "version_needed, release_notes, records_not_sent, background_work_running."
            ),
            ocl=(
                "let r = VersionRecord.newerThanThisVersion() in Tuple{is_latest = r->isEmpty(), "
                "new_version = r.version, version_needed = VersionRecord.neededForStore(), "
                "release_notes = r.releaseNotes, records_not_sent = OutboxView.size(), "
                "background_work_running = tasks->select(t | t.state = #Running)->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
