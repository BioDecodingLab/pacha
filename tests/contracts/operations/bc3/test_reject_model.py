"""The contract tests of reject_model, an operation of Models.

The expert rejects the model with her reasons; the model's record stays and its weights may be
deleted. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="reject_model",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-25 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-25 V1.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "The model is Registered (UC-25 pre, UC-25 V1.1).",
            ocl="models[model].state = #Registered",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.ModelAlreadyDecided,
            (
                "Another expert's decision on the model reached the cloud store first (UC-25 E3, "
                "D-841, D-370)."
            ),
            ocl="models[model].decision->notEmpty() IMPLIES raise ModelAlreadyDecided",
        ),
        Clause.postcondition(
            "Q1",
            "A new rejection exists.",
            ocl="new_rejection.new_instance_of(Rejection)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The rejection records when it was made.",
            ocl="new_rejection^set_decidedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The rejection keeps her reasons.",
            ocl="new_rejection^set_reasons(reasons)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The rejection names its model.",
            ocl="new_rejection^add_model(models[model])",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The rejection names the expert who made it.",
            ocl="new_rejection^add_decidedBy(expert)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
