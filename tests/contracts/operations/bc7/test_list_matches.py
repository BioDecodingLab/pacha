"""The contract tests of list_matches, an operation of DesktopShell.

The operation lists the items her roles let her see whose names contain the typed part. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=DesktopShell,
    operation="list_matches",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-51 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: kind, name, item.",
            ocl=(
                "visibleItemsOf(member)->select(i | i.name.contains(name_part))->collect(i | "
                "Tuple{kind = i.kind, name = i.name, item = i.item})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
