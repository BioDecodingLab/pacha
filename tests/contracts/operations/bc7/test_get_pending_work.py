"""The contract tests of get_pending_work, an operation of DesktopShell.

The operation returns the work waiting for the person in each of her roles, her week's figures and
her notices. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=DesktopShell,
    operation="get_pending_work",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-51 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: roles, week_figures, "
                "recent_activity, notices."
            ),
            ocl=(
                "Tuple{roles = PeopleView[member].rolesInForce->collect(r | Tuple{role = r, "
                "next_thing = nextThingOf(r, member), items = pendingItemsOf(r, member)}), "
                "week_figures = weekFiguresOf(member), recent_activity = recentActivityOf(member), "
                "notices = Notice.allInstances()->select(n | n.person = member and not n.read)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
