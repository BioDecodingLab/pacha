"""The contract tests of list_notices, an operation of DesktopShell.

The operation lists the notices for the person, newest first, narrowed by the filter when she gives
one. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=DesktopShell,
    operation="list_notices",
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
                "The result holds the fields that its definition gives: kind, reason, assignment, "
                "field, notice, text, read, raised_at."
            ),
            ocl=(
                "Notice.allInstances()->select(n | n.person = member and (filter->isEmpty() or "
                "filter = #All or not n.read))->sortedBy(raisedAt)->reverse()->collect(n | "
                "Tuple{kind = n.kind, reason = n.reason, assignment = n.assignment, field = "
                "n.field, notice = n.notice, text = n.text, read = n.read, raised_at = "
                "n.raisedAt})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
