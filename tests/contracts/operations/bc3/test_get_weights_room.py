"""The contract tests of get_weights_room, an operation of Models.

The operation returns whether this computer has room for the model's weights: their size and the
free room. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_weights_room",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-28 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: weights_size, free_room.",
            ocl=(
                "Tuple{weights_size = declaredSize(model_to_import), free_room = "
                "MediaView.freeRoom()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
