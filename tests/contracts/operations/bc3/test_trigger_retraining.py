"""The contract tests of trigger_retraining, an operation of Models.

The ML practitioner triggers a retraining with her reasons and the scope the new dataset should
cover; PACHA records the request, Pendiente, signed by her. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="trigger_retraining",
    query=False,
    definitions=(
        Definition(
            "the_model",
            ocl="models[summary.model]",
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
            "The model of the correction summary exists (UC-34 main.3, UC-34 E3).",
            ocl="models[summary.model]->notEmpty()",
            param="summary",
        ),
        Clause.precondition(
            "P3",
            "Every survey, deployment and target field of the scope exists (UC-34 main.3).",
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "scope.target_fields->forAll(f | FieldView[f]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.exception(
            "X1",
            errors.RetrainingRequestAlreadyPending,
            "A retraining request is already pending (UC-34 E2, D-845).",
            ocl=(
                "retrainingRequests->exists(r | r.state = #Pending) IMPLIES raise "
                "RetrainingRequestAlreadyPending"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new retraining request exists.",
            ocl="new_request.new_instance_of(RetrainingRequest)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The request records when it was made.",
            ocl="new_request^set_madeAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The request keeps the period of the summary it rests on.",
            ocl=(
                "new_request^set_summaryPeriod(if summary.period->notEmpty() then summary.period "
                "else Interval{summary.model_set_at, TrustedClock.now()} endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The request names the person who made it.",
            ocl="new_request^add_madeBy(ml_practitioner)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The request names the model of the summary.",
            ocl="new_request^add_concerns(the_model)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "A new scope exists.",
            ocl="new_scope.new_instance_of(RetrainingScope)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The scope records when it was added.",
            ocl="new_scope^set_addedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The scope keeps her reasons.",
            ocl="new_scope^set_reasons(reasons)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The scope keeps the period she gave.",
            ocl="new_scope^set_period(scope.period)",
            guard="the scope names a period",
        ),
        Clause.postcondition(
            "Q10",
            "The request holds the scope.",
            ocl="new_request^add_scopes(new_scope)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The scope names the person who added it.",
            ocl="new_scope^add_addedBy(ml_practitioner)",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The scope names its surveys.",
            ocl="new_scope^add_surveys(scope.surveys)",
            guard="the scope names surveys",
        ),
        Clause.postcondition(
            "Q13",
            "The scope names its deployments.",
            ocl="new_scope^add_deployments(scope.deployments)",
            guard="the scope names deployments",
        ),
        Clause.postcondition(
            "Q14",
            "The scope names the target fields the new dataset should cover.",
            ocl="new_scope^add_targetFields(scope.target_fields)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
