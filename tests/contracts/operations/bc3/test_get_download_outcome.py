"""The contract tests of get_download_outcome, an operation of Models.

The operation returns how the weights download ended: failed or damaged, how much arrived and how
much was expected. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_download_outcome",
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
            (
                "The result holds the fields that its definition gives: download_fault, received, "
                "expected."
            ),
            ocl=(
                "Tuple{download_fault = lastDownload(model_to_import).download_fault, received = "
                "lastDownload(model_to_import).received, expected = "
                "lastDownload(model_to_import).expected}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
