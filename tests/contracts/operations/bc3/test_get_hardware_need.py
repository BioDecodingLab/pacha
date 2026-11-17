"""The contract tests of get_hardware_need, an operation of Models.

The operation returns the hardware that the model to import needs and how slowly it would run on
this computer. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_hardware_need",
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
            "The result holds the fields that its definition gives: hardware, slowdown.",
            ocl=(
                "Tuple{hardware = hardwareNeeded(model_to_import), slowdown = "
                "slowdownOn(thisComputer(), model_to_import)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
