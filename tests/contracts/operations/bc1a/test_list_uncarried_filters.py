"""The contract tests of list_uncarried_filters, an operation of Annotation.

The operation lists the filters that a partition of the given kind would not carry over. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_uncarried_filters",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-52 V3.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment and prioritised set that the scope names "
                "exists, read through the Field register view and Annotation's store (UC-52 V3.1)."
            ),
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and scope.stations->forAll(s "
                "| SurveyView[s]->notEmpty()) and scope.deployments->forAll(d | "
                "SurveyView[d]->notEmpty()) and (scope.prioritised_set->isEmpty() or "
                "prioritisedSets[scope.prioritised_set]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            (
                "When the filters name a card, a batch or a person who answered, each exists "
                "(UC-52 V3.1)."
            ),
            ocl=(
                "(filters.card->isEmpty() or MediaView[filters.card]->notEmpty()) and "
                "(filters.batch->isEmpty() or batches[filters.batch]->notEmpty()) and "
                "(filters.answered_by->isEmpty() or PeopleView[filters.answered_by]->notEmpty())"
            ),
            param="filters",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: result.",
            ocl=(
                "Set{'code', 'card', 'batch', 'where', 'answered_by'}->select(f | filters.isSet(f) "
                "and not PartitionFilters.carries(partition_kind, f))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
