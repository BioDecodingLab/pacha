"""The contract tests of list_model_timings, an operation of Models.

The operation lists the measured time of each model per thousand media on this computer. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_model_timings",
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
            "Every model named exists (UC-26 E4.3).",
            ocl="models->forAll(m | models[m]->notEmpty())",
            param="models",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: model, minutes_per1000_media.",
            ocl=(
                "models->collect(m | Tuple{model = m, minutes_per1000_media = "
                "MeasurementLogView.minutesPer1000(m)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
