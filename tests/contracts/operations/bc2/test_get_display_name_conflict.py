"""The contract tests of get_display_name_conflict, an operation of Synchronisation.

The operation returns the display name of another member that clashes with hers, if any. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_display_name_conflict",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-44 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: name.",
            ocl=(
                "let mine = people[person].displayName in people->any(q | q.id <> person and "
                "q.displayName = mine and q.countedBefore(people[person]))->collect(q | "
                "q.displayName)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
