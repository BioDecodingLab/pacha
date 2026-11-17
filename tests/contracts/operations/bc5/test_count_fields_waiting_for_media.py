"""The contract tests of count_fields_waiting_for_media, an operation of MediaService.

The operation counts the fields of the person's review assignments that wait for media to arrive.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=MediaService,
    operation="count_fields_waiting_for_media",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-16 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: count.",
            ocl=(
                "AssignmentView.reviewFieldsOf(member)->select(f | "
                "FieldOfASequenceView[f].sequence.media->exists(m | not "
                "MediaStore.holds(m)))->size()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
