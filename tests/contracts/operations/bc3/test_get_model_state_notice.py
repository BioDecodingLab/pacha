"""The contract tests of get_model_state_notice, an operation of Models.

The operation returns why the model cannot be used for this act in its present state. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_model_state_notice",
    query=True,
    definitions=(
        Definition(
            "m",
            ocl="models[model]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-26 E1.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-26 E1.1, UC-27 E1.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, state, "
                "weights_deleted, imported_public."
            ),
            ocl=(
                "Tuple{model = model, state = m.state, weights_deleted = m.weightsRetired, "
                "imported_public = m.importedPublic}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
