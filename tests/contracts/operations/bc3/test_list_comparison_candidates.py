"""The contract tests of list_comparison_candidates, an operation of Models.

The operation lists the Accepted models other than the current species model, which may serve as the
comparison model. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="list_comparison_candidates",
    query=True,
    definitions=(
        Definition(
            "species",
            ocl="FieldView.speciesField()",
            reads="BC1 view",
        ),
    ),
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
        Clause.result(
            "The result holds the fields that its definition gives: model, model_size.",
            ocl=(
                "models->select(m | m.state = #Accepted and m <> species.currentModel and "
                "m.oclIsKindOf(Classifier))->collect(m | Tuple{model = m.id, model_size = "
                "m.modelSize})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
