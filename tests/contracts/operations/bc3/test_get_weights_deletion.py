"""The contract tests of get_weights_deletion, an operation of Models.

The operation returns the state of the model's weights deletion: waiting for stamps, retired, file
deleted for good or refused. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_weights_deletion",
    query=True,
    definitions=(
        Definition(
            "d",
            ocl="deletionRecordOf(model)",
            reads="own store, BC2 view of the arrival verdict",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert, the ML practitioner or "
                "the coordinator role (UC-27 pre, UC-33 E12.1)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #MLPractitioner or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-27 main.4, UC-33 E12.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P3",
            (
                "A deletion of the model's weights was asked, so its state is waiting for stamps, "
                "refused, retired or deleted for good (UC-27 main.4, UC-27 E3.1, UC-27 E4, UC-27 "
                "E5)."
            ),
            ocl="deletionAsked(model)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, state, asked_by, "
                "asked_at, space_freed, refusal_reason, deleted_at, deleted_by."
            ),
            ocl=(
                "Tuple{model = model, state = d.state, asked_by = d.askedBy, asked_at = d.askedAt, "
                "space_freed = d.spaceFreed, refusal_reason = d.verdict.reason, deleted_at = "
                "d.deletedAt, deleted_by = d.deletedBy}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
