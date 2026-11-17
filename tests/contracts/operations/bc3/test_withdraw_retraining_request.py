"""The contract tests of withdraw_retraining_request, an operation of Models.

The ML practitioner withdraws a pending retraining request, giving her reason. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="withdraw_retraining_request",
    query=False,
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
            "A retraining request with this identifier exists (UC-34 V3.1).",
            ocl="retrainingRequests[retraining_request]->notEmpty()",
            param="retraining_request",
        ),
        Clause.exception(
            "X1",
            errors.RetrainingRequestNotPending,
            "The request is no longer pending (UC-34 V3, UC-34 V3.1).",
            ocl=(
                "retrainingRequests[retraining_request].state <> #Pending IMPLIES raise "
                "RetrainingRequestNotPending"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new withdrawal exists.",
            ocl="new_withdrawal.new_instance_of(RequestWithdrawal)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The withdrawal records when it was made.",
            ocl="new_withdrawal^set_withdrawnAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The withdrawal keeps her reason.",
            ocl="new_withdrawal^set_reason(reason)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The withdrawal names the person who made it.",
            ocl="new_withdrawal^add_withdrawnBy(ml_practitioner)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The withdrawal names the request it ends.",
            ocl="new_withdrawal^add_request(retrainingRequests[retraining_request])",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
