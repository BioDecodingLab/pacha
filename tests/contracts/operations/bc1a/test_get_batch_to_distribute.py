"""The contract tests of get_batch_to_distribute, an operation of Annotation.

The operation returns one batch with the people it still needs. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_batch_to_distribute",
    query=True,
    definitions=(
        Definition(
            "a_batch",
            ocl="batches[batch]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 V9.2).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-07 V9.2).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, kind, surveys, "
                "deployments, cameras, period_start, period_end, sequence_count, asked_fields, "
                "carries_proposals, priority, night_share, difficulty, difficulty_reasons, "
                "field_progress, share_complete, answers_needed, expected_minutes, holders, "
                "short_fields, was_handed_back, silent_assignments, open_fields, held_off."
            ),
            ocl="a_batch.toDistribute()",
        ),
    ),
)

TestContract = CONTRACT.tests()
