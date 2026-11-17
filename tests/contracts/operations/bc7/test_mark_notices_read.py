"""The contract tests of mark_notices_read, an operation of DesktopShell.

The person marks notices as read. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=DesktopShell,
    operation="mark_notices_read",
    query=False,
    definitions=(
        Definition(
            "chosen",
            ocl=(
                "Notice.allInstances()->select(n | notices->includes(n.notice) and n.person = "
                "member)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-51 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "Each notice with these identifiers exists and is addressed to her (UC-51 V2.1).",
            ocl="chosen->size() = notices->size()",
            param="notices",
        ),
        Clause.postcondition(
            "Q1",
            "Each notice is read; under all notices it stays listed, shown as read (UC-51 V2.2).",
            ocl="chosen->forAll(n | n^set_read(true))",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
