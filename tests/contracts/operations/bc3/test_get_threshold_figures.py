"""The contract tests of get_threshold_figures, an operation of Models.

The operation returns the precision, recall and coverage of a category at a threshold, at the test
stations of the evaluation. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_threshold_figures",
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
            "A person with this identifier exists and holds the expert role (UC-25 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "An evaluation with this identifier exists (UC-25 main.3, UC-25 E2.2, UC-25 E7.2).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.precondition(
            "P3",
            "A category value with this identifier exists (UC-25 main.3, UC-25 E2.2).",
            ocl="FieldValueView[category]->notEmpty()",
            param="category",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: category, threshold, "
                "precision, recall, coverage."
            ),
            ocl=(
                "Tuple{category = category, threshold = if threshold->notEmpty() then threshold "
                "else e.recommendedThreshold(category) endif, precision = e.precisionAt(category, "
                "threshold), recall = e.recallAt(category, threshold), coverage = "
                "e.coverageAt(category, threshold)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
