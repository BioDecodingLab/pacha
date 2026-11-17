"""The contract tests of get_batch_size_range, an operation of Annotation.

The operation returns the smallest and largest batch sizes that fit the scope. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="get_batch_size_range",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 E4.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment, prioritised set and batch that the scope names "
                "exists (UC-06 E4.1)."
            ),
            ocl="scope.survey->isEmpty() or SurveyView[scope.survey]->notEmpty()",
            param="scope",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: min, max.",
            ocl="Tuple{min = 1, max = scopeSize(scope)}",
        ),
    ),
)

TestContract = CONTRACT.tests()
