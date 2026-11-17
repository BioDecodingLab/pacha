"""The contract tests of get_latest_retraining_request, an operation of Models.

The operation returns the retraining request that the practitioner made last, with its state, scope
entries and withdrawal. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_latest_retraining_request",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-34 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "The person made a retraining request (UC-34 main.4).",
            ocl="retrainingRequests->exists(r | r.madeBy = ml_practitioner)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: request, state, made_by, "
                "made_at, addressed_to, summary_model, model_change, scopes, withdrawal."
            ),
            ocl=(
                "retrainingRequests->select(r | r.madeBy = "
                "ml_practitioner)->sortedBy(madeAt)->last()->collect(r | Tuple{request = r.id, "
                "state = r.state, made_by = r.madeBy.id, made_at = r.madeAt, addressed_to = "
                "Set{#coordinator, #MLPractitioner}, summary_model = r.concerns.id, model_change = "
                "r.modelChange(), scopes = r.scopes->collect(s | s.asEntry()), withdrawal = "
                "r.withdrawal.asWithdrawal()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
