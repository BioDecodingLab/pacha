"""The contract tests of list_retired_values_proposed, an operation of Models.

The operation lists the retired field values that the model's categories still propose. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_retired_values_proposed",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-26 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-26 E3.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: value.",
            ocl="models[model].mappingValues()->select(v | v.retired)->collect(v | v.id)",
        ),
    ),
)

TestContract = CONTRACT.tests()
