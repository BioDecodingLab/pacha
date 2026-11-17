"""The contract tests of record_verdict, an operation of Models.

The expert records her verdict on the evaluation, worth accepting or not, with her reasons, signed
by her and dated. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="record_verdict",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-24 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "An evaluation with this identifier exists (UC-24 main.3, UC-24 pre).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.exception(
            "X1",
            errors.EvaluationAlreadyReviewed,
            (
                "Another expert's verdict on the evaluation reached the cloud store first (UC-24 "
                "E3, D-370, D-989)."
            ),
            ocl=(
                "evaluations[evaluation].verdict->notEmpty() IMPLIES raise "
                "EvaluationAlreadyReviewed"
            ),
        ),
        Clause.exception(
            "X2",
            errors.EvaluationDeleted,
            "The practitioner deleted the evaluation while she read it (UC-24 E4, UC-32 V1).",
            ocl="evaluationRemoved(evaluation) IMPLIES raise EvaluationDeleted",
        ),
        Clause.postcondition(
            "Q1",
            "A new verdict exists.",
            ocl="new_verdict.new_instance_of(Verdict)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The verdict is worth accepting or not worth accepting.",
            ocl="new_verdict^set_value(verdict)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The verdict keeps her reasons.",
            ocl="new_verdict^set_reasons(reasons)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The verdict records when she gave it.",
            ocl="new_verdict^set_reviewedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The verdict belongs to the evaluation.",
            ocl="new_verdict^add_evaluation(evaluations[evaluation])",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The verdict names the expert who gave it.",
            ocl="new_verdict^add_reviewedBy(expert)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
