"""The contract tests of list_freed_weights, an operation of Models.

The operation lists the weight files that the last deletion freed, with the space each freed. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_freed_weights",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-27 V2.2).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: model, space_freed.",
            ocl=(
                "FileDeletedForGood.allInstances()->collect(g | Tuple{model = g.model.id, "
                "space_freed = g.spaceFreed})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
