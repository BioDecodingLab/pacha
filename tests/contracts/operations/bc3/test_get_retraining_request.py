"""The contract tests of get_retraining_request, an operation of Models.

The operation returns one retraining request with its scope entries and state. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_retraining_request",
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
            "A retraining request with this identifier exists (UC-34 V3.2, UC-34 E2.3).",
            ocl="retrainingRequests[retraining_request]->notEmpty()",
            param="retraining_request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: request, state, made_by, "
                "made_at, addressed_to, summary_model, model_change, scopes, withdrawal."
            ),
            ocl=(
                "retrainingRequests[retraining_request]->collect(r | Tuple{request = r.id, state = "
                "r.state, made_by = r.madeBy.id, made_at = r.madeAt, addressed_to = "
                "Set{#coordinator, #MLPractitioner}, summary_model = r.concerns.id, model_change = "
                "r.modelChange(), scopes = r.scopes->collect(s | s.asEntry()), withdrawal = "
                "r.withdrawal.asWithdrawal()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
