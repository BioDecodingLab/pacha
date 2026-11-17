"""The contract tests of time_models, an operation of Models.

PACHA times the models on a sample of the organisation's media on this computer, so the comparison
shows their minutes per 1,000 media. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="time_models",
    query=False,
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
            "Every model named exists (UC-26 E4.2).",
            ocl="models->forAll(m | models[m]->notEmpty())",
            param="models",
        ),
        Clause.postcondition(
            "Q1",
            "One timing exists for each model, with its minutes per 1,000 media on this computer.",
            ocl=(
                "models->forAll(m | new_timing.new_instance_of(ModelTiming) and "
                "new_timing^set_model(m) and new_timing^set_minutes_per1000_media(measured(m)))"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
