"""The contract tests of get_media_wait, an operation of MediaService.

The operation returns the media of the assignment that have not arrived on this computer yet. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_media_wait",
    query=True,
    definitions=(
        Definition(
            "waiting",
            ocl=(
                "AssignmentView[assignment].sequences->collect(id | sequences[id])->select(s | "
                "s.media->exists(m | not MediaStore.holds(m)))"
            ),
            reads="BC1 view and own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            (
                "An assignment with this identifier exists and the annotator holds it (UC-02 pre, "
                "UC-02 E3.2, UC-02 E11.1)."
            ),
            ocl=(
                "AssignmentView[assignment]->notEmpty() and AssignmentView[assignment].holder = "
                "annotator"
            ),
            param="assignment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequences_waiting, "
                "room_needed, free_above_floor."
            ),
            ocl=(
                "Tuple{sequences_waiting = waiting->size(), room_needed = waiting->collect(s | "
                "s.media)->flatten()->reject(m | MediaStore.holds(m))->collect(m | "
                "m.sizeBytes)->sum(), free_above_floor = MediaStore.freeSpace() - 2147483648}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
