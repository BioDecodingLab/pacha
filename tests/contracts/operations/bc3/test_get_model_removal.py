"""The contract tests of get_model_removal, an operation of Models.

The operation returns the model that the deletion removed, with the size of its weights. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_model_removal",
    query=True,
    definitions=(
        Definition(
            "removed",
            ocl="removalRecordOf(model).model",
            reads="own store, the record of removal",
        ),
    ),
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
            "A model with this identifier exists (UC-28 V1.2, UC-29 V2.2).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P3",
            (
                "The cloud store accepted the deletion, so the record of removal exists (UC-28 "
                "V1.2, UC-28 E10)."
            ),
            ocl="removalRecordOf(model)->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model_name, model_version, "
                "model_size, weights_size."
            ),
            ocl=(
                "Tuple{model_name = removed.name, model_version = removed.version, model_size = "
                "removed.modelSize, weights_size = removedWeightsSize(model)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
