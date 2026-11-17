"""The contract tests of list_batches_to_distribute, an operation of Annotation.

The operation lists the batches that wait for people. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_batches_to_distribute",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, kind, surveys, "
                "deployments, cameras, period_start, period_end, sequence_count, asked_fields, "
                "carries_proposals, priority, night_share, difficulty, difficulty_reasons, "
                "field_progress, share_complete, answers_needed, expected_minutes, holders, "
                "short_fields, was_handed_back, silent_assignments, open_fields, held_off."
            ),
            ocl=(
                "batches->select(b | b.state = #Open and b.needsPeople())->collect(b | "
                "b.toDistribute())"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
