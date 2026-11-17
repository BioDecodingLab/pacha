"""The contract tests of get_rescored_evaluation, an operation of Models.

The operation returns the evaluation's scores before and after the changed labels are counted, from
the predictions it keeps. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_rescored_evaluation",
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
            "A person with this identifier exists and holds the expert role (UC-24 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "An evaluation with this identifier exists (UC-24 V2.1, UC-25 E5.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, "
                "changed_test_tracks, original_categories, rescored_categories, "
                "original_recommended, rescored_recommended."
            ),
            ocl=(
                "Tuple{evaluation = evaluation, changed_test_tracks = e.labelsChangedToday, "
                "original_categories = e.categoryReadings(), rescored_categories = "
                "e.rescoredCategoryReadings(), original_recommended = e.recommendedReading(), "
                "rescored_recommended = e.rescoredRecommendedReading()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
