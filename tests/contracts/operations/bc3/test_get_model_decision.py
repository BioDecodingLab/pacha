"""The contract tests of get_model_decision, an operation of Models.

The operation returns the acceptance or rejection of the model and who made it. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_model_decision",
    query=True,
    definitions=(
        Definition(
            "m",
            ocl="models[model]",
            reads="own store",
        ),
        Definition(
            "d",
            ocl="m.decision",
            reads="own store",
        ),
    ),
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
            "A model with this identifier exists (UC-25 V1.2, UC-25 E3.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, state, decided_by, "
                "decided_at, reasons, weights_may_be_deleted."
            ),
            ocl=(
                "Tuple{model = model, state = m.state, decided_by = d.decidedBy.id, decided_at = "
                "d.decidedAt, reasons = if d.oclIsKindOf(Rejection) then d.reasons else null "
                "endif, weights_may_be_deleted = m.state = #Rejected or m.state = #Superseded}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
