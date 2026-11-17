"""The contract tests of list_unfinished_runs, an operation of Models.

The operation lists the selected runs that have not finished, each with its state. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_unfinished_runs",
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
            "Every training run named exists (UC-31 E1.1).",
            ocl="training_runs->forAll(t | trainingRuns[t]->notEmpty())",
            param="training_runs",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: training_run, state.",
            ocl=(
                "training_runs->select(t | trainingRuns[t].state <> #Finished)->collect(t | "
                "Tuple{training_run = t, state = trainingRuns[t].state})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
