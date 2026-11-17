"""The contract tests of get_evaluation, an operation of Models.

The operation returns one evaluation with its measures, designs, recommended verdict and expert
verdict, and refuses one that the practitioner deleted. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation",
    query=True,
    definitions=(
        Definition(
            "e",
            ocl="evaluations[evaluation]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or the ML practitioner "
                "role (UC-39 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #MLPractitioner)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "The identifier names an evaluation that exists or was deleted (UC-39 V1.1, UC-39 E2).",
            ocl="evaluations[evaluation]->notEmpty() or removalRecordOf(evaluation)->notEmpty()",
            param="evaluation",
        ),
        Clause.exception(
            "X1",
            errors.EvaluationDeleted,
            (
                "The practitioner deleted the evaluation after the actor chose it from the list "
                "(UC-39 E2, UC-32 V1)."
            ),
            ocl="evaluationRemoved(evaluation) IMPLIES raise EvaluationDeleted",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, measures, "
                "designs, tests_not_run, minimum_test_tracks, categories_few_data, "
                "recommended_verdict, expert_verdict."
            ),
            ocl=(
                "Tuple{evaluation = e.id, measures = e.measures(), designs = e.designStatuses(), "
                "tests_not_run = e.testsNotRun(), minimum_test_tracks = e.f1MinimumTestTracks, "
                "categories_few_data = e.categoriesWithFewData(), recommended_verdict = "
                "e.recommendedVerdict, expert_verdict = e.verdict}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
