"""The contract tests of list_sequence_counts_by_level, an operation of Annotation.

The operation counts the scope's sequences for each evidence level. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_sequence_counts_by_level",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-21 E1.1).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, deployment group, camera, card, individual and deployment that the "
                "filters name exists (UC-21 E1.1)."
            ),
            ocl=(
                "(filters.survey->isEmpty() or SurveyView[filters.survey]->notEmpty()) and "
                "filters.cameras->forAll(c | SurveyView[c]->notEmpty()) and "
                "filters.cards->forAll(c | MediaView[c]->notEmpty()) and "
                "(filters.individual->isEmpty() or individuals[filters.individual]->notEmpty())"
            ),
            param="filters",
        ),
        Clause.precondition(
            "P3",
            "The independence interval is more than 0 minutes (UC-21 E3).",
            ocl="filters.independence_interval > 0",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: level, sequences.",
            ocl=(
                "EvidenceLevel.levels()->collect(l | Tuple{level = l, sequences = "
                "MediaView.sequencesOf(filters)->select(s | atLevel(s, l))->size()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
