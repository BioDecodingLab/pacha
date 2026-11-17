"""The contract tests of list_runs_without_validation, an operation of Models.

The operation lists the selected runs that trained with no validation stations. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_runs_without_validation",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-31 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "Every training run named exists (UC-31 E4.1).",
            ocl="training_runs->forAll(t | trainingRuns[t]->notEmpty())",
            param="training_runs",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: value.",
            ocl="training_runs->select(t | trainingRuns[t].noValidation)",
        ),
    ),
)

TestContract = CONTRACT.tests()
