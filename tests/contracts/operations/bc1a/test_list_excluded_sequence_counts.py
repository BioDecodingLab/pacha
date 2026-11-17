"""The contract tests of list_excluded_sequence_counts, an operation of Annotation.

The operation counts the sequences left out of the ranking for each reason. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_excluded_sequence_counts",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-20 E6.1).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station and deployment that the scope names exists, read through "
                "the Field register view (UC-20 E6.1)."
            ),
            ocl=(
                "scope.survey->isEmpty() or SurveyView[scope.survey]->notEmpty() and "
                "scope.stations->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(d | SurveyView[d]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: reason, count.",
            ocl=(
                "MediaView.exclusionReasons(scope)->collect(r | Tuple{reason = r, count = "
                "MediaView.sequencesExcludedFor(scope, r)->size()})->select(t | t.count > 0)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
