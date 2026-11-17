"""The contract tests of delete_model, an operation of Models.

The ML practitioner deletes a registered model that was imported by mistake and that no run,
evaluation or decision uses. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="delete_model",
    query=False,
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
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-28 V1.1, UC-29 V2.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.exception(
            "X1",
            errors.ModelInUse,
            (
                "An evaluation, a run, an acceptance, the model's place as the current model of a "
                "job, a registered classifier that reads its boxes or a configured training run "
                "uses the model (UC-28 E9, UC-28 E10, UC-29 V2.1)."
            ),
            ocl="modelUses(model)->notEmpty() IMPLIES raise ModelInUse",
        ),
        Clause.postcondition(
            "Q1",
            "The model is removed.",
            ocl="models[model]^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
