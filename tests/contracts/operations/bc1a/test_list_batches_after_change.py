"""The contract tests of list_batches_after_change, an operation of Annotation.

The operation returns the batches as they would look after the change. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_batches_after_change",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 V9.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every batch and sequence that the change names exists (UC-06 V9.1).",
            ocl="change.batches->forAll(b | batches[b]->notEmpty())",
            param="change",
        ),
        Clause.precondition(
            "P3",
            "Nobody holds a batch of the change and it has no answers (UC-06 V9.1).",
            ocl=(
                "change.batches->forAll(b | batches[b].assignments->select(a | a.state = #Issued "
                "or a.state = #BeingWorked)->isEmpty() and "
                "batches[b].assignments.answers->isEmpty())"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, code, kind, state, "
                "survey, card_or_station, species_group, cameras, period, sequences, "
                "doubtful_fields, fields, carries_proposals, night_share, difficulty, "
                "difficulty_reasons, priority, progress, share_complete, answers_still_needed, "
                "expected_minutes, holders."
            ),
            ocl="change.preview()->collect(b | b.summarise())",
        ),
    ),
)

TestContract = CONTRACT.tests()
