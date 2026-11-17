"""The contract tests of add_scope_to_retraining_request, an operation of Models.

The ML practitioner adds a new scope, with her reasons, to a pending retraining request. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="add_scope_to_retraining_request",
    query=False,
    definitions=(
        Definition(
            "the_request",
            ocl="retrainingRequests[retraining_request]",
            reads="own store",
        ),
    ),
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
            "A retraining request with this identifier exists (UC-34 E2.2).",
            ocl="retrainingRequests[retraining_request]->notEmpty()",
            param="retraining_request",
        ),
        Clause.precondition(
            "P3",
            "Every survey, deployment and target field of the scope exists (UC-34 E2.2).",
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "scope.target_fields->forAll(f | FieldView[f]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.exception(
            "X1",
            errors.RetrainingRequestNotPending,
            (
                "The request is no longer pending (UC-34 E2, the catalog's "
                "add_scope_to_retraining_request)."
            ),
            ocl=(
                "retrainingRequests[retraining_request].state <> #Pending IMPLIES raise "
                "RetrainingRequestNotPending"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new scope exists.",
            ocl="new_scope.new_instance_of(RetrainingScope)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The scope records when it was added.",
            ocl="new_scope^set_addedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The scope keeps her reasons.",
            ocl="new_scope^set_reasons(reasons)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The scope keeps the period she gave.",
            ocl="new_scope^set_period(scope.period)",
            guard="the scope names a period",
        ),
        Clause.postcondition(
            "Q5",
            "The request holds the scope.",
            ocl="the_request^add_scopes(new_scope)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The scope names the person who added it.",
            ocl="new_scope^add_addedBy(ml_practitioner)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The scope names its surveys.",
            ocl="new_scope^add_surveys(scope.surveys)",
            guard="the scope names surveys",
        ),
        Clause.postcondition(
            "Q8",
            "The scope names its deployments.",
            ocl="new_scope^add_deployments(scope.deployments)",
            guard="the scope names deployments",
        ),
        Clause.postcondition(
            "Q9",
            "The scope names the target fields the new dataset should cover.",
            ocl="new_scope^add_targetFields(scope.target_fields)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
